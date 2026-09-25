"""Parse JForex Strategy Tester HTML reports and analyse the trades they contain.

A JForex report is a single HTML page with, in order: an account summary, the strategy
parameters, an instrument block, the opened-orders table, the closed-orders table, a
processing-statistics table and an event log. Everything the analysis needs is in
those tables; nothing is re-simulated here.

Conventions
-----------
* ``Profit/Loss`` in the closed-orders table is in account currency (USD) and already
  includes overnight swaps: JForex folds swaps into the reported open price, which is
  why it differs from the entry fill price in the event log.
* Commissions are *not* in the per-trade P&L. They are charged as daily
  ``Commission Fees`` events and are subtracted from the equity curve at their
  timestamps, so that the final point of the curve reconciles with the report's
  ``Final Equity`` (plus any position still open at the end).
* Equity is closed-trade equity. The strategy only ever sizes while flat, so equity at
  entry equals the balance at that moment, which is what the sizing rule uses.
* ``r_multiple`` = trade P&L / (0.5 % of equity at entry), the risk budget defined in
  ``docs/directive.md``. A stop-loss exit should therefore land near -1R.
"""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RISK_FRACTION = 0.005
EXPECTED_INITIAL_EQUITY = 100_000.0

TIMEFRAMES = {
    "5 Mins": ("5m", pd.Timedelta(minutes=5)),
    "15 Mins": ("15m", pd.Timedelta(minutes=15)),
    "Hourly": ("1h", pd.Timedelta(hours=1)),
    "4 Hours": ("4h", pd.Timedelta(hours=4)),
    "Daily": ("1d", pd.Timedelta(days=1)),
}
TIMEFRAME_ORDER = ["5m", "15m", "1h", "4h", "1d"]

CSV_COLUMNS = [
    "execution_id", "symbol", "timeframe", "label", "status", "direction",
    "amount_lots", "units", "entry_fill_price", "open_price", "close_price",
    "pnl_usd", "pnl_pips", "open_time", "close_time", "holding_hours",
    "holding_bars", "exit_reason", "equity_before", "equity_after",
    "return_pct", "r_multiple", "cum_pnl_usd", "cum_pips",
]

_FILLED = re.compile(r"Order \[(\S+?), [^,]+, (BUY|SELL), ([\d.]+) at ([\d.]+)\] filled")
_SUBMITTED = re.compile(r"Order \[(\S+?), [^,]+, (BUY|SELL), ([\d.]+) at [\d.]+\] submitted")
_CLOSED = re.compile(r"Position \[(\S+?),.*?\] closed (?:in result of |by )?(.+?), amount")
_BRACKET_NUMBER = re.compile(r"\[(-?[\d.]+)\]")

EXIT_REASONS = {
    "strategy request": "middle band",
    "stop loss event": "stop loss",
}


# --------------------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------------------
@dataclass
class Report:
    """One Strategy Tester execution, parsed from its HTML file."""

    path: Path
    execution_id: str
    symbol: str
    instrument: str
    param_instrument: str
    timeframe: str
    bar: pd.Timedelta
    range_start: pd.Timestamp
    range_end: pd.Timestamp
    first_tick: pd.Timestamp
    last_tick: pd.Timestamp
    initial_equity: float
    final_equity: float
    commission_total: float
    turnover: float
    parameters: dict
    trades: pd.DataFrame
    open_positions: pd.DataFrame
    events: pd.DataFrame
    notes: list[str] = field(default_factory=list)

    @property
    def csv_name(self) -> str:
        return f"{self.symbol}-{self.execution_id}.csv"

    @property
    def title(self) -> str:
        return f"{self.instrument} {self.timeframe} — run {self.execution_id}"

    @property
    def completed(self) -> bool:
        """The tester reached the end of the requested range (within a weekend)."""
        return self.last_tick >= self.range_end.normalize() - pd.Timedelta(days=4)

    @property
    def fingerprint(self) -> str:
        """Hash of the trade list; identical re-runs share it."""
        if self.trades.empty:
            return ""
        key = self.trades[["label", "open_time", "close_time", "pnl_usd"]].to_csv(index=False)
        return hashlib.md5(f"{self.instrument}{self.timeframe}{key}".encode()).hexdigest()[:10]


def _number(text) -> float:
    if pd.isna(text):
        return np.nan
    return float(str(text).replace("’", "").replace("'", "").replace(",", "").strip())


def _key_value(table: pd.DataFrame) -> dict:
    return {str(k).strip(): v for k, v in zip(table[0], table[1])}


def parse_report(path: str | Path) -> Report:
    path = Path(path)
    html = path.read_text(encoding="utf-8", errors="replace")
    tables = pd.read_html(io.StringIO(html.replace("’", "")))

    summary, params, instrument_block = (_key_value(t) for t in tables[:3])
    by_columns = {tuple(t.columns): t for t in tables[3:]}
    closed = next(t for c, t in by_columns.items() if "Close price" in c)
    opened = next(t for c, t in by_columns.items() if "Profit/Loss at the end" in c)
    events = next((t for c, t in by_columns.items() if "Event type" in c),
                  pd.DataFrame(columns=["Time", "Event type", "Event text"]))
    # Exception events can carry a Long.MAX_VALUE sentinel time; keep them as NaT.
    events = events.assign(Time=pd.to_datetime(events["Time"], errors="coerce"))

    header = re.search(r"report for (.+?) instrument\(s\) from (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) to (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", html)
    instrument = header.group(1)
    period = str(params.get("period"))
    timeframe, bar = TIMEFRAMES.get(period, (period, pd.Timedelta(0)))

    execution_id = re.search(r"(\d{8}_\d{6})", path.stem).group(1)
    report = Report(
        path=path,
        execution_id=execution_id,
        symbol=instrument.replace("/", ""),
        instrument=instrument,
        param_instrument=str(params.get("instrument")),
        timeframe=timeframe,
        bar=bar,
        range_start=pd.Timestamp(header.group(2)),
        range_end=pd.Timestamp(header.group(3)),
        first_tick=pd.Timestamp(instrument_block["First tick time"]),
        last_tick=pd.Timestamp(instrument_block["Last tick time"]),
        initial_equity=_number(summary["Initial Equity"]),
        final_equity=_number(summary["Final Equity"]),
        commission_total=_number(summary["Commission Fees"]),
        turnover=_number(summary["Turnover"]),
        parameters={k: v for k, v in params.items()},
        trades=pd.DataFrame(columns=CSV_COLUMNS),
        open_positions=pd.DataFrame(columns=CSV_COLUMNS),
        events=events,
    )
    report.trades, report.open_positions = _build_trades(report, closed, opened)
    report.notes = _diagnose(report)
    return report


def _event_lookup(events: pd.DataFrame):
    fills, submitted, exits = {}, {}, {}
    for text in events["Event text"].astype(str):
        if m := _FILLED.search(text):
            fills.setdefault(m.group(1), (float(m.group(3)), float(m.group(4))))
        elif m := _SUBMITTED.search(text):
            submitted.setdefault(m.group(1), float(m.group(3)))
        elif m := _CLOSED.search(text):
            reason = m.group(2).strip()
            exits[m.group(1)] = EXIT_REASONS.get(reason, reason)
    return fills, submitted, exits


def _commission_series(events: pd.DataFrame) -> pd.Series:
    fees = events[events["Event type"] == "Commission Fees"]
    values = fees["Event text"].astype(str).str.extract(_BRACKET_NUMBER)[0].astype(float)
    return pd.Series(values.to_numpy(), index=fees["Time"]).sort_index()


def _build_trades(report: Report, closed: pd.DataFrame, opened: pd.DataFrame):
    fills, submitted, exits = _event_lookup(report.events)
    commissions = _commission_series(report.events)
    report._submitted = submitted  # used by the assertions
    report._fills = fills

    def common(df: pd.DataFrame, status: str) -> pd.DataFrame:
        out = pd.DataFrame({
            "execution_id": report.execution_id,
            "symbol": report.symbol,
            "timeframe": report.timeframe,
            "label": df["Label"].astype(str),
            "status": status,
            "direction": df["Direction"].str.upper().map({"BUY": "LONG", "SELL": "SHORT"}),
            "amount_lots": df["Amount"].astype(float),
        })
        out["units"] = (out["amount_lots"] * 1_000_000).round().astype(int)
        out["entry_fill_price"] = out["label"].map(lambda l: fills.get(l, (np.nan, np.nan))[1])
        out["open_price"] = df["Open price"].astype(float)
        out["open_time"] = pd.to_datetime(df["Open date"])
        return out

    if closed.empty:
        trades = pd.DataFrame(columns=CSV_COLUMNS)
    else:
        trades = common(closed, "CLOSED")
        trades["close_price"] = closed["Close price"].astype(float)
        trades["pnl_usd"] = closed["Profit/Loss"].map(_number)
        trades["pnl_pips"] = closed["Profit/Loss in pips"].map(_number)
        trades["close_time"] = pd.to_datetime(closed["Close date"])
        trades["exit_reason"] = trades["label"].map(exits).fillna("unknown")
        trades = trades.sort_values(["close_time", "open_time"]).reset_index(drop=True)

        # Closed-trade equity, net of commissions charged up to each timestamp.
        cum_pnl = trades["pnl_usd"].cumsum()
        comm_at = lambda ts: commissions[commissions.index <= ts].sum()
        pnl_before_open = [trades.loc[trades["close_time"] <= t, "pnl_usd"].sum()
                           for t in trades["open_time"]]
        trades["equity_before"] = [report.initial_equity + p - comm_at(t)
                                   for p, t in zip(pnl_before_open, trades["open_time"])]
        trades["equity_after"] = [report.initial_equity + p - comm_at(t)
                                  for p, t in zip(cum_pnl, trades["close_time"])]
        trades["return_pct"] = 100 * trades["pnl_usd"] / trades["equity_before"]
        trades["r_multiple"] = trades["pnl_usd"] / (RISK_FRACTION * trades["equity_before"])
        trades["cum_pnl_usd"] = cum_pnl
        trades["cum_pips"] = trades["pnl_pips"].cumsum()
        held = trades["close_time"] - trades["open_time"]
        trades["holding_hours"] = held.dt.total_seconds() / 3600
        trades["holding_bars"] = held / report.bar if report.bar > pd.Timedelta(0) else np.nan

    if opened.empty:
        open_positions = pd.DataFrame(columns=CSV_COLUMNS)
    else:
        open_positions = common(opened, "OPEN")
        open_positions["pnl_usd"] = opened["Profit/Loss at the end"].map(_number)
        open_positions["pnl_pips"] = opened["Profit/Loss at the end in pips"].map(_number)
        open_positions["exit_reason"] = "open at end of test"

    return trades.reindex(columns=CSV_COLUMNS), open_positions.reindex(columns=CSV_COLUMNS)


def _diagnose(report: Report) -> list[str]:
    notes = []
    if report.param_instrument != report.instrument:
        notes.append(f"strategy parameter instrument is {report.param_instrument} "
                     f"but the tester ran {report.instrument}")
    if not report.completed:
        notes.append(f"run stopped early: last tick {report.last_tick:%Y-%m-%d %H:%M} "
                     f"vs requested end {report.range_end:%Y-%m-%d}")
    exceptions = report.events[report.events["Event type"] == "Exception"]
    if len(exceptions):
        first = str(exceptions["Event text"].iloc[0]).split("\n")[0][:160]
        notes.append(f"{len(exceptions)} exception event(s), first: {first}")
    if report.trades.empty:
        notes.append("no closed trades")
    return notes


def load_reports(directory: str | Path) -> list[Report]:
    return [parse_report(p) for p in sorted(Path(directory).glob("*.html"))]


# --------------------------------------------------------------------------------------
# CSV export
# --------------------------------------------------------------------------------------
def export_csv(report: Report, directory: str | Path) -> Path:
    """Write closed trades, followed by any position still open at the end of the test."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    rows = pd.concat([report.trades, report.open_positions], ignore_index=True) \
        if not report.open_positions.empty else report.trades
    out = directory / report.csv_name
    rows.reindex(columns=CSV_COLUMNS).to_csv(out, index=False, float_format="%.6f")
    return out


# --------------------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------------------
def _streak(mask: pd.Series) -> int:
    best = run = 0
    for flag in mask:
        run = run + 1 if flag else 0
        best = max(best, run)
    return best


def daily_equity(report: Report) -> pd.Series:
    """Closed-trade equity sampled once per calendar day over the tested period."""
    days = pd.date_range(report.first_tick.normalize(), report.last_tick.normalize(), freq="D")
    commissions = _commission_series(report.events)
    pnl = report.trades.set_index("close_time")["pnl_usd"].astype(float) \
        if not report.trades.empty else pd.Series(dtype=float)
    daily_pnl = pnl.groupby(pnl.index.normalize()).sum().reindex(days, fill_value=0.0)
    daily_comm = commissions.groupby(commissions.index.normalize()).sum().reindex(days, fill_value=0.0)
    return report.initial_equity + (daily_pnl - daily_comm).cumsum()


def drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1


def metrics(report: Report) -> dict:
    t = report.trades
    base = {
        "execution_id": report.execution_id,
        "symbol": report.symbol,
        "timeframe": report.timeframe,
        "trades": len(t),
    }
    if t.empty:
        return base

    pnl, r = t["pnl_usd"].astype(float), t["r_multiple"].astype(float)
    wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
    eq = daily_equity(report)
    dd = drawdown(eq)
    years = max((report.last_tick - report.first_tick).days / 365.25, 1e-9)
    end_equity = eq.iloc[-1]
    daily_ret = eq.pct_change().dropna()
    downside = daily_ret[daily_ret < 0].std()

    # Longest time spent below a previous equity peak.
    under = dd < 0
    dd_days = (under.groupby((~under).cumsum()).cumsum()).max() if under.any() else 0

    exposure = (t["close_time"] - t["open_time"]).sum() / (report.last_tick - report.first_tick)
    stops = t[t["exit_reason"] == "stop loss"]

    return base | {
        "longs": int((t["direction"] == "LONG").sum()),
        "shorts": int((t["direction"] == "SHORT").sum()),
        "net_pnl_usd": pnl.sum(),
        "commission_usd": report.commission_total,
        "final_equity": report.final_equity,
        "total_return_pct": 100 * (end_equity / report.initial_equity - 1),
        "cagr_pct": 100 * ((end_equity / report.initial_equity) ** (1 / years) - 1)
        if end_equity > 0 else -100.0,
        "win_rate_pct": 100 * len(wins) / len(t),
        "profit_factor": wins.sum() / -losses.sum() if losses.sum() < 0 else np.inf,
        "avg_win_usd": wins.mean() if len(wins) else 0.0,
        "avg_loss_usd": losses.mean() if len(losses) else 0.0,
        "payoff_ratio": wins.mean() / -losses.mean() if len(wins) and losses.mean() < 0 else np.nan,
        "expectancy_usd": pnl.mean(),
        "expectancy_R": r.mean(),
        "sqn": np.sqrt(len(r)) * r.mean() / r.std() if len(r) > 1 and r.std() > 0 else np.nan,
        "net_pips": t["pnl_pips"].sum(),
        "avg_pips": t["pnl_pips"].mean(),
        "largest_win_usd": pnl.max(),
        "largest_loss_usd": pnl.min(),
        "max_consec_wins": _streak(pnl > 0),
        "max_consec_losses": _streak(pnl <= 0),
        "max_drawdown_pct": 100 * dd.min(),
        "max_dd_duration_days": int(dd_days),
        "sharpe_daily_ann": np.sqrt(365) * daily_ret.mean() / daily_ret.std()
        if daily_ret.std() > 0 else np.nan,
        "sortino_daily_ann": np.sqrt(365) * daily_ret.mean() / downside
        if downside and downside > 0 else np.nan,
        "calmar": (100 * ((end_equity / report.initial_equity) ** (1 / years) - 1)) / -(100 * dd.min())
        if dd.min() < 0 and end_equity > 0 else np.nan,
        "avg_holding_bars": t["holding_bars"].mean(),
        "exposure_pct": 100 * exposure,
        "stop_loss_exits_pct": 100 * len(stops) / len(t),
        "stop_loss_avg_R": stops["r_multiple"].mean() if len(stops) else np.nan,
        "long_pnl_usd": pnl[t["direction"] == "LONG"].sum(),
        "short_pnl_usd": pnl[t["direction"] == "SHORT"].sum(),
    }


def summary_table(reports: list[Report]) -> pd.DataFrame:
    rows = []
    seen: dict[str, str] = {}
    for rep in reports:
        m = metrics(rep)
        fp = rep.fingerprint
        m["duplicate_of"] = seen.get(fp, "") if fp else ""
        if fp and fp not in seen:
            seen[fp] = rep.execution_id
        m["notes"] = "; ".join(rep.notes)
        rows.append(m)
    return pd.DataFrame(rows).set_index("execution_id")


def assertions(report: Report) -> dict:
    """The run assertions from docs/directive.md that can be checked from the report."""
    t = report.trades
    stops = t[t["exit_reason"] == "stop loss"] if not t.empty else t
    mismatched = [l for l, amt in getattr(report, "_submitted", {}).items()
                  if l in report._fills and abs(report._fills[l][0] - amt) > 1e-9]
    return {
        "execution_id": report.execution_id,
        "symbol": report.symbol,
        "timeframe": report.timeframe,
        "initial_equity": report.initial_equity,
        "initial_equity_ok": report.initial_equity == EXPECTED_INITIAL_EQUITY,
        "range": f"{report.range_start:%Y-%m-%d} → {report.range_end:%Y-%m-%d}",
        "completed": report.completed,
        "instrument_param_ok": report.param_instrument == report.instrument,
        "stop_exits": len(stops),
        "stop_loss_pct_of_equity_mean": (-100 * stops["pnl_usd"] / stops["equity_before"]).mean()
        if len(stops) else np.nan,
        "stop_loss_pct_of_equity_max": (-100 * stops["pnl_usd"] / stops["equity_before"]).max()
        if len(stops) else np.nan,
        "requested_eq_filled_amount": not mismatched,
    }


def assertions_table(reports: list[Report]) -> pd.DataFrame:
    return pd.DataFrame([assertions(r) for r in reports]).set_index("execution_id")


def canonical_runs(reports: list[Report]) -> list[Report]:
    """Latest completed run with trades for each (symbol, timeframe) pair."""
    best: dict[tuple, Report] = {}
    for rep in reports:
        if rep.trades.empty or not rep.completed:
            continue
        best[(rep.symbol, rep.timeframe)] = rep  # reports are sorted by filename → time
    return sorted(best.values(),
                  key=lambda r: (r.symbol, TIMEFRAME_ORDER.index(r.timeframe)
                                 if r.timeframe in TIMEFRAME_ORDER else 99))


# --------------------------------------------------------------------------------------
# Tables by period / direction
# --------------------------------------------------------------------------------------
def by_direction(report: Report) -> pd.DataFrame:
    t = report.trades
    g = t.groupby("direction")
    return pd.DataFrame({
        "trades": g.size(),
        "win_rate_pct": g["pnl_usd"].apply(lambda s: 100 * (s > 0).mean()),
        "net_pnl_usd": g["pnl_usd"].sum(),
        "expectancy_R": g["r_multiple"].mean(),
        "net_pips": g["pnl_pips"].sum(),
        "avg_holding_bars": g["holding_bars"].mean(),
    })


def by_exit_reason(report: Report) -> pd.DataFrame:
    g = report.trades.groupby("exit_reason")
    return pd.DataFrame({
        "trades": g.size(),
        "win_rate_pct": g["pnl_usd"].apply(lambda s: 100 * (s > 0).mean()),
        "net_pnl_usd": g["pnl_usd"].sum(),
        "avg_R": g["r_multiple"].mean(),
        "avg_holding_bars": g["holding_bars"].mean(),
    })


def by_year(report: Report) -> pd.DataFrame:
    t = report.trades.assign(year=report.trades["close_time"].dt.year)
    g = t.groupby("year")
    return pd.DataFrame({
        "trades": g.size(),
        "win_rate_pct": g["pnl_usd"].apply(lambda s: 100 * (s > 0).mean()),
        "net_pnl_usd": g["pnl_usd"].sum(),
        "sum_R": g["r_multiple"].sum(),
        "net_pips": g["pnl_pips"].sum(),
    })


# --------------------------------------------------------------------------------------
# Charts
# --------------------------------------------------------------------------------------
COLORS = {"net": "#1f4e79", "LONG": "#2e8b57", "SHORT": "#c0504d",
          "stop loss": "#c0504d", "middle band": "#1f4e79", "dd": "#c0504d"}


def plot_execution(report: Report):
    """P&L dashboard for one execution: P&L curve, drawdown and return diagnostics."""
    t = report.trades
    fig = plt.figure(figsize=(15, 11), constrained_layout=True)
    gs = fig.add_gridspec(4, 4, height_ratios=[3, 1.1, 2, 2])
    fig.suptitle(f"{report.title}   ·   {len(t)} trades   ·   "
                 f"{report.first_tick:%Y-%m-%d} → {report.last_tick:%Y-%m-%d}", fontsize=13)

    # --- P&L curve ---------------------------------------------------------------
    ax = fig.add_subplot(gs[0, :])
    start = pd.Series([0.0], index=[report.first_tick])
    net = pd.concat([start, t.set_index("close_time")["cum_pnl_usd"]])
    ax.step(net.index, net.values, where="post", color=COLORS["net"], lw=2.2, label="Net P&L (all trades)")
    for side in ("LONG", "SHORT"):
        s = t[t["direction"] == side]
        if len(s):
            curve = pd.concat([start, s.set_index("close_time")["pnl_usd"].cumsum()])
            ax.step(curve.index, curve.values, where="post", color=COLORS[side], lw=1.1,
                    alpha=0.8, label=f"{side.lower()} only")
    ax.plot(net.index, net.cummax().values, color="grey", lw=0.8, ls=":", label="running peak")
    ax.axhline(0, color="black", lw=0.6)
    ax.set_ylabel("Cumulative P&L (USD)")
    ax.set_title("P&L curve — closed trades, swaps included, before commissions", loc="left")
    ax.grid(alpha=0.3)
    ax2 = ax.twinx()
    pips = pd.concat([start, t.set_index("close_time")["cum_pips"]])
    ax2.step(pips.index, pips.values, where="post", color="#e69f00", lw=0.9, alpha=0.55,
             label="cumulative pips (right axis)")
    ax2.set_ylabel("Cumulative pips", color="#e69f00")
    ax2.tick_params(axis="y", colors="#e69f00")
    handles = ax.get_legend_handles_labels()[0] + ax2.get_legend_handles_labels()[0]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.06), fontsize=9,
              ncols=5, frameon=False)

    # --- Drawdown ---------------------------------------------------------------
    axd = fig.add_subplot(gs[1, :], sharex=ax)
    dd = 100 * drawdown(daily_equity(report))
    axd.fill_between(dd.index, dd.values, 0, color=COLORS["dd"], alpha=0.35)
    axd.set_ylabel("Drawdown %")
    axd.set_title(f"Underwater equity (net of commissions) — max {dd.min():.1f}%", loc="left", fontsize=10)
    axd.grid(alpha=0.3)
    axd.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    # --- R distribution ---------------------------------------------------------
    axh = fig.add_subplot(gs[2, 0:2])
    bins = np.linspace(min(-1.5, t["r_multiple"].min()), max(1.5, t["r_multiple"].max()), 40)
    for reason, grp in t.groupby("exit_reason"):
        axh.hist(grp["r_multiple"], bins=bins, alpha=0.65, label=f"{reason} ({len(grp)})",
                 color=COLORS.get(reason, "grey"))
    axh.axvline(0, color="black", lw=0.6)
    axh.axvline(t["r_multiple"].mean(), color="#e69f00", lw=1.5, ls="--",
                label=f"mean {t['r_multiple'].mean():+.2f}R")
    axh.set_title("Trade returns in R (1R = 0.5% of equity at entry)", loc="left", fontsize=10)
    axh.set_xlabel("R-multiple")
    axh.legend(fontsize=8)
    axh.grid(alpha=0.3)

    # --- Trade sequence ---------------------------------------------------------
    axs = fig.add_subplot(gs[2, 2:4])
    colors = np.where(t["pnl_usd"] > 0, COLORS["LONG"], COLORS["SHORT"])
    axs.bar(np.arange(len(t)), t["return_pct"], color=colors, width=1.0)
    roll = t["r_multiple"].rolling(max(5, len(t) // 20), min_periods=1).mean()
    axs3 = axs.twinx()
    axs3.plot(np.arange(len(t)), roll, color="#e69f00", lw=1.3)
    axs3.axhline(0, color="#e69f00", lw=0.5, ls=":")
    axs3.set_ylabel("rolling mean R", color="#e69f00")
    axs.set_title("Return per trade (% of equity) and rolling expectancy", loc="left", fontsize=10)
    axs.set_xlabel("trade #")
    axs.set_ylabel("% of equity")
    axs.grid(alpha=0.3)

    # --- Holding time vs R ------------------------------------------------------
    axk = fig.add_subplot(gs[3, 0:2])
    for side in ("LONG", "SHORT"):
        s = t[t["direction"] == side]
        axk.scatter(s["holding_bars"], s["r_multiple"], s=12, alpha=0.6,
                    color=COLORS[side], label=side.lower())
    axk.axhline(0, color="black", lw=0.6)
    axk.set_xscale("log")
    axk.set_xlabel(f"holding time in {report.timeframe} bars (calendar time, incl. weekends; log)")
    axk.set_ylabel("R-multiple")
    axk.set_title("Holding time vs outcome", loc="left", fontsize=10)
    axk.legend(fontsize=8)
    axk.grid(alpha=0.3)

    # --- Yearly P&L by direction ------------------------------------------------
    axy = fig.add_subplot(gs[3, 2:4])
    yearly = (t.assign(year=t["close_time"].dt.year)
                .pivot_table(index="year", columns="direction", values="pnl_usd",
                             aggfunc="sum", fill_value=0.0))
    x = np.arange(len(yearly))
    width = 0.4
    for i, side in enumerate(("LONG", "SHORT")):
        if side in yearly:
            axy.bar(x + (i - 0.5) * width, yearly[side], width, color=COLORS[side], label=side.lower())
    axy.plot(x, yearly.sum(axis=1), "o-", color=COLORS["net"], label="net")
    axy.axhline(0, color="black", lw=0.6)
    axy.set_xticks(x, yearly.index.astype(str))
    axy.set_title("P&L by calendar year of exit", loc="left", fontsize=10)
    axy.set_ylabel("USD")
    axy.legend(fontsize=8)
    axy.grid(alpha=0.3, axis="y")
    return fig


def plot_pnl_overview(reports: list[Report]):
    """One panel per symbol, one P&L curve per timeframe (canonical runs only)."""
    runs = canonical_runs(reports)
    symbols = sorted({r.symbol for r in runs})
    cols = 2
    rows = int(np.ceil(len(symbols) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(15, 4.2 * rows), squeeze=False,
                             constrained_layout=True)
    palette = dict(zip(TIMEFRAME_ORDER, ["#8c564b", "#c0504d", "#e69f00", "#2e8b57", "#1f4e79"]))
    for ax, sym in zip(axes.flat, symbols):
        for rep in (r for r in runs if r.symbol == sym):
            eq = daily_equity(rep)
            ax.plot(eq.index, 100 * (eq / rep.initial_equity - 1), lw=1.4,
                    color=palette.get(rep.timeframe), label=f"{rep.timeframe} ({len(rep.trades)} tr)")
        ax.axhline(0, color="black", lw=0.6)
        ax.set_title(sym, loc="left")
        ax.set_ylabel("Net return on initial equity %")
        ax.legend(fontsize=8, ncols=3)
        ax.grid(alpha=0.3)
    for ax in list(axes.flat)[len(symbols):]:
        ax.set_visible(False)
    fig.suptitle("P&L curves by symbol and timeframe (latest completed run per pair, net of commissions)",
                 fontsize=13)
    return fig


def plot_metric_heatmaps(summary: pd.DataFrame, reports: list[Report],
                         metrics_to_plot=("expectancy_R", "profit_factor", "win_rate_pct",
                                          "max_drawdown_pct")):
    ids = [r.execution_id for r in canonical_runs(reports)]
    s = summary.loc[ids]
    fig, axes = plt.subplots(1, len(metrics_to_plot), figsize=(4.4 * len(metrics_to_plot), 3.8),
                             constrained_layout=True)
    for ax, name in zip(np.atleast_1d(axes), metrics_to_plot):
        grid = s.pivot_table(index="symbol", columns="timeframe", values=name)
        grid = grid.reindex(columns=[c for c in TIMEFRAME_ORDER if c in grid.columns])
        center = {"expectancy_R": 0, "profit_factor": 1, "win_rate_pct": 50}.get(name)
        values = grid.to_numpy(dtype=float)
        if center is not None:
            span = np.nanmax(np.abs(values - center)) or 1
            im = ax.imshow(values, cmap="RdYlGn", vmin=center - span, vmax=center + span)
        else:
            im = ax.imshow(values, cmap="Reds_r")
        ax.set_xticks(range(grid.shape[1]), grid.columns)
        ax.set_yticks(range(grid.shape[0]), grid.index)
        for i in range(grid.shape[0]):
            for j in range(grid.shape[1]):
                if not np.isnan(values[i, j]):
                    ax.text(j, i, f"{values[i, j]:.2f}", ha="center", va="center", fontsize=9)
        ax.set_title(name)
        fig.colorbar(im, ax=ax, shrink=0.7)
    fig.suptitle("Metric grid, symbol × timeframe (latest completed run per pair)")
    return fig


def plot_r_by_timeframe(reports: list[Report]):
    """Distribution of per-trade R pooled by timeframe — sizing-independent comparison."""
    runs = canonical_runs(reports)
    pooled = pd.concat([r.trades for r in runs], ignore_index=True)
    order = [tf for tf in TIMEFRAME_ORDER if tf in set(pooled["timeframe"])]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(15, 4.5), constrained_layout=True)
    a1.boxplot([pooled.loc[pooled["timeframe"] == tf, "r_multiple"] for tf in order],
               tick_labels=order, showfliers=False)
    a1.axhline(0, color="black", lw=0.6)
    a1.set_title("Per-trade R by timeframe (all symbols pooled, outliers hidden)", loc="left")
    a1.set_ylabel("R-multiple")
    a1.grid(alpha=0.3)
    stats = pooled.groupby("timeframe")["r_multiple"].agg(["mean", "sem", "count"]).reindex(order)
    a2.errorbar(order, stats["mean"], yerr=1.96 * stats["sem"], fmt="o", capsize=5, color=COLORS["net"])
    a2.axhline(0, color="black", lw=0.6)
    for x, (m, n) in enumerate(zip(stats["mean"], stats["count"])):
        a2.annotate(f"n={n}", (x, m), textcoords="offset points", xytext=(8, 0), fontsize=8)
    a2.set_xlim(-0.5, len(order) - 0.3)
    a2.set_title("Mean R per trade with 95% CI", loc="left")
    a2.grid(alpha=0.3)
    return fig, stats


# --------------------------------------------------------------------------------------
# Notebook rendering
# --------------------------------------------------------------------------------------
KEY_METRICS = [
    "trades", "longs", "shorts", "net_pnl_usd", "commission_usd", "final_equity",
    "total_return_pct", "cagr_pct", "max_drawdown_pct", "max_dd_duration_days",
    "win_rate_pct", "profit_factor", "payoff_ratio", "avg_win_usd", "avg_loss_usd",
    "expectancy_usd", "expectancy_R", "sqn", "sharpe_daily_ann", "sortino_daily_ann",
    "calmar", "net_pips", "avg_pips", "largest_win_usd", "largest_loss_usd",
    "max_consec_wins", "max_consec_losses", "avg_holding_bars", "exposure_pct",
    "stop_loss_exits_pct", "stop_loss_avg_R", "long_pnl_usd", "short_pnl_usd",
]


def show_execution(report: Report) -> None:
    from IPython.display import Markdown, display

    m = metrics(report)
    display(Markdown(
        f"**File** `{report.path.name}` → **CSV** `{report.csv_name}` · "
        f"period {report.first_tick:%Y-%m-%d} → {report.last_tick:%Y-%m-%d} · "
        f"initial equity {report.initial_equity:,.0f} USD"
        + (f" · ⚠ {'; '.join(report.notes)}" if report.notes else "")))
    if report.trades.empty:
        return
    left = pd.Series({k: m.get(k) for k in KEY_METRICS}, name="value").to_frame()
    half = (len(left) + 1) // 2
    side_by_side = pd.concat([left.iloc[:half].reset_index(names="metric"),
                              left.iloc[half:].reset_index(names="metric ")], axis=1)
    display(side_by_side.style.format(precision=2, na_rep="").hide(axis="index"))
    for name, table in (("By direction", by_direction(report)),
                        ("By exit reason", by_exit_reason(report)),
                        ("By calendar year of exit", by_year(report))):
        display(Markdown(f"*{name}*"))
        display(table.style.format(precision=2))
    if not report.open_positions.empty:
        display(Markdown("*Position still open at the end of the test (excluded from metrics)*"))
        display(report.open_positions[["label", "direction", "amount_lots", "open_price",
                                       "open_time", "pnl_usd", "pnl_pips"]])
    fig = plot_execution(report)
    plt.show()
    plt.close(fig)
