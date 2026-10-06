"""Parse BbTurtleBreakout Historical Tester logs and reduce them to run metrics.

Source of truth for which runs exist is `docs/run-sheet.md`; only rows whose
ASSERTIONS column reads PASS are loaded. Each log is the tester's message CSV
(`timestamp,message`), one line per strategy `println`.

Conventions (pinned here, used by every table and figure):

* **Net P&L** is `POSITION_CLOSED net`: fill-to-fill P&L after commission. Fills
  are at bid/ask, so the spread is already inside it.
* **Gross P&L** is `POSITION_CLOSED pnl`: the same before commission (spread
  still included; the tester has no spread-free price to subtract it from).
* **Equity curves are realised**: they step at position closes only. The
  strategy's own `RUN_DIAGNOSTICS maxDrawdown` is marked more often and is
  reported beside the realised figure.
* **Daily grid** for Sharpe: realised equity on Monday-Friday calendar days,
  forward-filled, annualised with sqrt(260). Risk-free rate 0.
* **Years** are calendar: span in days / 365.25.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MESSAGES = ROOT / "outputs" / "messages"

STARTING_EQUITY = 50_000.0
RUN_ORDER = ["R0", "R1", "R2"]
MODE_OF_RUN = {"R0": "FIXED", "R1": "UNITS_ONLY", "R2": "FULL"}
MODE_NAME = {"UNITS_ONLY": "R1", "FULL": "FULL"}  # in labels of studies that mix modes
PERIOD_OF_TF = {"1d": "Daily", "4h": "4 Hours", "1h": "Hourly", "15m": "15 Mins", "5m": "5 Mins"}
# Consistency rule, related-instrument part: both quoted in USD (design D5).
RELATED_INSTRUMENT = {"EUR/USD": "GBP/USD", "GBP/USD": "EUR/USD"}


@dataclass(frozen=True)
class Study:
    """One evaluation: which run sheet, which window, which grid, which m.

    `start` and `end` are the tester window's first and last calendar day (GMT).
    """
    name: str
    run_sheet: Path
    start: str
    end: str
    instruments: tuple[str, ...]
    timeframes: tuple[str, ...]
    m: int
    min_positions: int = 30
    messages: Path = MESSAGES
    # Exit rule every run of the study must report; logs without `exitMode` predate it.
    exit_mode: str = "MIDDLE_BAND"
    # Regime-filter study (TSR-9): every run has `mode`, and the sheet's run column is OFF/ON for `regimeFilter`.
    regime_runs: bool = False
    # Strategy mode every run of a regime study must report (R1 in TSR-9, FULL in its follow-up);
    # None: the study mixes modes and each run must report its sheet row's mode.
    mode: str | None = "UNITS_ONLY"
    # Account the runs start from: 50,000 USD for FX; the crypto study uses a scaled account
    # (add-crypto-regime-holdout design.md D7), so equity curves and checks read it from here.
    starting_equity: float = STARTING_EQUITY

    @property
    def window(self) -> str:
        return f"{self.start} → {self.end}"


TSR4 = Study(name="TSR-4 one-year", run_sheet=ROOT / "docs" / "run-sheet.md",
             start="2025-09-01", end="2026-09-28",
             instruments=("EUR/USD", "USD/JPY", "GBP/USD", "USD/CHF"),
             timeframes=("1d", "4h", "1h", "15m", "5m"), m=20)
REDUCED = Study(name="TSR-7 reduced scope", run_sheet=ROOT / "docs" / "run-sheet-reduced-scope.md",
                start="2020-09-01", end="2026-09-22",
                instruments=("EUR/USD", "USD/JPY", "GBP/USD"),
                timeframes=("1d", "4h", "1h"), m=9)
EXIT_INSIDE = Study(name="Exit first close inside", run_sheet=ROOT / "docs" / "run-sheet-exit-inside.md",
                    start="2020-09-01", end="2026-09-22",
                    instruments=("EUR/USD", "USD/JPY", "GBP/USD"),
                    timeframes=("1d", "4h", "1h"), m=9,
                    messages=ROOT / "outputs" / "messages-exit-inside", exit_mode="FIRST_CLOSE_INSIDE")
HOLDOUT = Study(name="Regime filter holdout", run_sheet=ROOT / "docs" / "run-sheet-holdout.md",
                start="2014-09-01", end="2020-08-31",
                instruments=("EUR/USD", "USD/JPY", "GBP/USD"),
                timeframes=("4h", "1h"), m=6,
                messages=ROOT / "outputs" / "messages-holdout", regime_runs=True)
HOLDOUT_FULL = Study(name="Regime filter holdout, FULL", run_sheet=ROOT / "docs" / "run-sheet-holdout-full.md",
                     start="2014-09-01", end="2020-08-31",
                     instruments=("EUR/USD", "USD/JPY", "GBP/USD"),
                     timeframes=("4h", "1h"), m=6,
                     messages=ROOT / "outputs" / "messages-holdout-full", regime_runs=True, mode="FULL")
HOLDOUT_NEW_PAIRS = Study(name="Regime filter holdout, new pairs",
                          run_sheet=ROOT / "docs" / "run-sheet-holdout-new-pairs.md",
                          start="2014-09-01", end="2020-08-31",
                          instruments=("AUD/USD", "NZD/USD", "USD/CAD"),
                          timeframes=("4h", "1h"), m=6,
                          messages=ROOT / "outputs" / "messages-holdout-new-pairs", regime_runs=True, mode=None)
# Crypto strategy (TSR-10, add-crypto-regime-holdout): the 7-day era only (design D4), R1 and FULL
# rows in one sheet (mode from each row), and the scaled 1e11 USD account (design D7).
HOLDOUT_CRYPTO = Study(name="Regime filter holdout, crypto",
                       run_sheet=ROOT / "docs" / "run-sheet-holdout-crypto.md",
                       start="2019-07-01", end="2026-09-22",
                       instruments=("BTC/USD", "ETH/USD"),
                       timeframes=("4h", "1h"), m=4,
                       messages=ROOT / "outputs" / "messages-holdout-crypto", regime_runs=True, mode=None,
                       starting_equity=100_000_000_000.0)

_KV = re.compile(r"(\w+)=(.*?)(?=\s\w+=|$)")


def parse_kv(text: str) -> dict[str, str]:
    """`a=1 b=4 Hours c=[1,2]` -> {'a': '1', 'b': '4 Hours', 'c': '[1,2]'}."""
    return {k: v.strip() for k, v in _KV.findall(text)}


def _num(v: str):
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan if v in ("n/a", None) else v


# --------------------------------------------------------------------------- run sheet


def load_run_sheet(study: Study) -> pd.DataFrame:
    """Every row of the study's run table, with the log path resolved.

    `path_note` records a correction: rows whose sheet path points at
    `outputs/reports/*.csv` (where only the HTML report lives) are read from
    the study's messages folder with the same file name.
    """
    rows = []
    for line in study.run_sheet.read_text().splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 10 or not cells[0].isdigit():
            continue
        n, inst, tf, run, mode, fixed, _strat, log, assertions, notes = cells
        p = Path(log) if log else None
        note = ""
        if p is not None and not p.exists():
            alt = study.messages / p.name
            if alt.exists():
                note = f"sheet path {p.parent.name}/ -> {study.messages.name}/"
                p = alt
        rows.append(dict(row=int(n), instrument=inst, tf=tf, run=run.strip("*"), mode=mode,
                         assertions=assertions, notes=notes, log=p, path_note=note))
    return pd.DataFrame(rows).set_index("row")


# --------------------------------------------------------------------------- one log


@dataclass
class Run:
    row: int
    instrument: str
    tf: str
    run: str
    log: Path
    sheet_notes: str = ""
    path_note: str = ""
    header: dict = field(default_factory=dict)
    params: dict = field(default_factory=dict)
    summary: dict = field(default_factory=dict)
    diagnostics: dict = field(default_factory=dict)
    binding: dict = field(default_factory=dict)
    added_units: dict = field(default_factory=dict)
    pnl_by_units: pd.DataFrame | None = None
    matched_size: float = np.nan
    assertions: str = ""
    positions: pd.DataFrame | None = None
    open_at_end_pnl: float = 0.0
    tag_counts: dict = field(default_factory=dict)
    sha256: str = ""
    # The sheet row's mode, and whether the study mixes modes (then the label names the mode).
    sheet_mode: str = ""
    mixed_modes: bool = False

    @property
    def label(self) -> str:
        if self.mixed_modes:
            return f"{self.instrument} {self.tf} {MODE_NAME.get(self.sheet_mode, self.sheet_mode)} {self.run}"
        return f"{self.instrument} {self.tf} {self.run}"

    @property
    def mode(self) -> str:
        return self.header.get("mode", "")

    @property
    def exit_mode(self) -> str:
        return self.header.get("exitMode", "MIDDLE_BAND")

    @property
    def regime_filter(self) -> bool:
        """`regimeFilter` from the header; logs that predate it ran without the filter."""
        return self.header.get("regimeFilter", "false") == "true"


_GUI_STAMP = re.compile(r"^\d{4}\.\d{2}\.\d{2} \d{2}:\d{2}:\d{2},")


def parse_log(path: Path) -> dict:
    """All structured content of one tester log.

    Two forms: the GUI tester's message CSV (`yyyy.MM.dd HH:mm:ss,message`) and the
    headless runner's plain log (`message`, no timestamp). A headless position's exit
    time is its last `UNIT_CLOSED t=`, which equals the GUI line stamp on every
    TSR-4/7/8 position.
    """
    out = dict(header={}, params={}, summary={}, diagnostics={}, binding={}, added_units={},
               pnl_by_units=[], matched_size=np.nan, assertions="", fills={}, dv={}, closes=[], tags={},
               regimes=[], regime={})
    raw = path.read_bytes()
    out["sha256"] = hashlib.sha256(raw).hexdigest()
    pending_dv = np.nan  # from the last ENTER line, claimed by the next Unit 1 fill
    regime_by_bar = {}  # REGIME line by signal bar, claimed by that signal's Unit 1 fill
    unit_close = {}  # last UNIT_CLOSED time per position, in the GUI stamp format
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if _GUI_STAMP.match(line):
            stamp, _, msg = line.partition(",")
        else:
            stamp, msg = "", line
        tag, _, rest = msg.partition(" ")
        out["tags"][tag] = out["tags"].get(tag, 0) + 1
        if tag == "RUN_HEADER":
            out["header"] = parse_kv(rest)
        elif tag == "RUN_PARAMS":
            out["params"] = parse_kv(rest)
        elif tag == "RUN_SUMMARY":
            out["summary"] = parse_kv(rest)
        elif tag == "RUN_DIAGNOSTICS":
            out["diagnostics"] = {k: _num(v) for k, v in parse_kv(rest).items()}
        elif tag == "BINDING":
            out["binding"] = {k: _num(v) for k, v in parse_kv(rest).items()}
        elif tag == "ADDED_UNITS":
            out["added_units"] = {k: _num(v) for k, v in parse_kv(rest).items()}
        elif tag == "PNL_BY_UNITS":
            out["pnl_by_units"].append({k: _num(v) for k, v in parse_kv(rest).items()})
        elif tag == "MATCHED_SIZE":
            out["matched_size"] = _num(parse_kv(rest).get("fixedUnits"))
        elif tag == "ASSERTIONS":
            out["assertions"] = rest.split(" ", 1)[0]
        elif tag == "OPEN_AT_END":
            out["open_at_end"] = out.get("open_at_end", 0.0) + float(parse_kv(rest).get("unrealizedPnl", "nan"))
        elif tag == "ENTER":
            pending_dv = float(parse_kv(rest).get("dv", "nan"))
        elif tag == "FILL":
            kv = parse_kv(rest)
            if kv.get("unit") == "1":
                out["fills"][int(kv["pos"])] = kv["t"]
                out["dv"][int(kv["pos"])] = pending_dv
                pending_dv = np.nan
                if kv.get("signalBar") in regime_by_bar:
                    out["regime"][int(kv["pos"])] = regime_by_bar.pop(kv["signalBar"])
        elif tag == "REGIME":
            kv = parse_kv(rest)
            out["regimes"].append(kv)
            regime_by_bar[kv["t"]] = kv
        elif tag == "UNIT_CLOSED":
            kv = parse_kv(rest)
            unit_close[kv["pos"]] = kv["t"].replace("-", ".")
        elif tag == "POSITION_CLOSED":
            kv = parse_kv(rest)
            kv["exit_time"] = stamp or unit_close.get(kv["pos"], "")
            out["closes"].append(kv)
    return out


REGIME_COLS = ["volPct", "volPass", "trendPass", "pass", "action"]


def _positions(closes: list[dict], fills: dict, dv: dict | None = None,
               regime: dict | None = None) -> pd.DataFrame:
    cols = ["pos", "side", "cause", "units", "n", "unitSize", "pnl", "commission", "net", "z",
            "equityAtEntry", "equity"]
    if not closes:
        return pd.DataFrame(columns=cols + ["entry_time", "exit_time", "hold_hours", "unitNet", "dv", "pnl_n"])
    df = pd.DataFrame(closes)
    for c in ["pos", "units"]:
        df[c] = df[c].astype(int)
    # A float: crypto Unit sizes are amounts (add-crypto-regime-holdout design D2); FX sizes parse to the same values.
    df["unitSize"] = df["unitSize"].astype(float)
    for c in ["n", "pnl", "commission", "net", "z", "equityAtEntry", "equity"]:
        df[c] = df[c].astype(float)
    df["unitNet"] = df["unitNet"].map(lambda s: [float(x) for x in s.strip("[]").split(",") if x])
    df["exit_time"] = pd.to_datetime(df["exit_time"], format="%Y.%m.%d %H:%M:%S")
    df["entry_time"] = pd.to_datetime(df["pos"].map(fills), format="%Y-%m-%d %H:%M:%S")
    df["hold_hours"] = (df["exit_time"] - df["entry_time"]).dt.total_seconds() / 3600
    # P&L in N, net of commission: dv is the account-currency value of a 1 N move per unit at entry.
    df["dv"] = df["pos"].map(dv or {}).astype(float)
    df["pnl_n"] = df["net"] / (df["unitSize"] * df["dv"])
    extra = []
    if regime:
        # The REGIME line of the signal each position was opened from (TSR-9 logs only).
        tags = df["pos"].map(lambda p: regime.get(p, {}))
        df["volPct"] = tags.map(lambda t: float(t.get("volPct", "nan")))
        for c in ["volPass", "trendPass", "pass"]:
            df[c] = tags.map(lambda t, c=c: t.get(c) == "true")
        df["action"] = tags.map(lambda t: t.get("action", ""))
        extra = REGIME_COLS
    return df[cols + ["entry_time", "exit_time", "hold_hours", "unitNet", "dv", "pnl_n"] + extra] \
        .sort_values("exit_time").reset_index(drop=True)


def load_pass_runs(study: Study, sheet: pd.DataFrame | None = None) -> list[Run]:
    """Parse every run whose sheet row reads PASS, in sheet order."""
    sheet = load_run_sheet(study) if sheet is None else sheet
    runs = []
    for row, r in sheet[sheet["assertions"] == "PASS"].iterrows():
        p = parse_log(r["log"])
        run = Run(row=row, instrument=r["instrument"], tf=r["tf"], run=r["run"], log=r["log"],
                  sheet_notes=r["notes"], path_note=r["path_note"], header=p["header"],
                  params=p["params"], summary=p["summary"], diagnostics=p["diagnostics"],
                  binding=p["binding"], added_units=p["added_units"],
                  pnl_by_units=pd.DataFrame(p["pnl_by_units"]), matched_size=p["matched_size"],
                  assertions=p["assertions"], positions=_positions(p["closes"], p["fills"], p["dv"], p["regime"]),
                  open_at_end_pnl=p.get("open_at_end", 0.0), tag_counts=p["tags"], sha256=p["sha256"],
                  sheet_mode=r["mode"], mixed_modes=study.regime_runs and study.mode is None)
        runs.append(run)
    return runs


# --------------------------------------------------------------------------- checks


def validation_table(runs: list[Run], study: Study) -> pd.DataFrame:
    """Does each log say what its sheet row says, and does it reconcile with itself?

    `issues` lists anything worth a reader's attention; an empty cell means none.
    """
    rows = []
    by_combo = {(r.instrument, r.tf, r.run): r for r in runs}
    for r in runs:
        h, s, d = r.header, r.summary, r.diagnostics
        issues = []
        if h.get("instrument") != r.instrument:
            issues.append(f"header instrument {h.get('instrument')}")
        if h.get("period") != PERIOD_OF_TF[r.tf]:
            issues.append(f"header period {h.get('period')}")
        expected_mode = (study.mode or r.sheet_mode) if study.regime_runs else MODE_OF_RUN[r.run]
        if h.get("mode") != expected_mode:
            issues.append(f"header mode {h.get('mode')}")
        if study.regime_runs and r.regime_filter != (r.run == "ON"):
            issues.append(f"header regimeFilter {h.get('regimeFilter')} != sheet {r.run}")
        if r.exit_mode != study.exit_mode:
            issues.append(f"header exitMode {r.exit_mode}")
        if h.get("riskPerN") != "0.01" or h.get("accountCurrency") != "USD" \
                or float(h.get("startingEquity", 0)) != study.starting_equity:
            issues.append("header riskPerN/currency/equity differ from run sheet")
        if r.run != "R0" and h.get("fixedUnits") != "0":
            issues.append(f"fixedUnits={h.get('fixedUnits')} (ignored outside FIXED)")
        if r.run == "R0":
            r1 = by_combo.get((r.instrument, r.tf, "R1"))
            if r1 is None:
                issues.append("R1 not PASS: fixedUnits unverified")
            elif float(h.get("fixedUnits", 0)) != r1.matched_size:
                issues.append(f"fixedUnits {h.get('fixedUnits')} != R1 MATCHED_SIZE {r1.matched_size:.0f}")
        if not s.get("rangeStart", "").startswith(study.start):
            issues.append(f"rangeStart {s.get('rangeStart')}")
        if s.get("rangeEnd", "")[:10] > study.end:
            issues.append(f"rangeEnd {s.get('rangeEnd')} after {study.end}")
        if r.tag_counts.get("DAILY_WINDOW"):
            issues.append(f"dumpDailyWindow on ({r.tag_counts['DAILY_WINDOW']} lines)")
        if r.tag_counts.get("OPEN_AT_END"):
            issues.append(f"position open at end (unrealised {r.open_at_end_pnl:+.2f})")
        sum_net = r.positions["net"].sum()
        if abs(sum_net - d.get("netPnl", np.nan)) > 0.05:
            issues.append(f"sum(net) {sum_net:.2f} != netPnl {d.get('netPnl')}")
        if len(r.positions) != d.get("positions"):
            issues.append("position count != RUN_DIAGNOSTICS")
        if r.sheet_notes:
            issues.append(f"sheet: {r.sheet_notes}")
        if r.path_note:
            issues.append(r.path_note)
        rows.append(dict(row=r.row, run=r.label, mode=r.mode, positions=len(r.positions),
                         rangeStart=s.get("rangeStart"), rangeEnd=s.get("rangeEnd"),
                         assertions=r.assertions, sum_net=round(sum_net, 2),
                         netPnl_log=d.get("netPnl"), issues="; ".join(issues)))
    return pd.DataFrame(rows).set_index("row")


# --------------------------------------------------------------------------- metrics


def daily_equity(r: Run, study: Study) -> pd.Series:
    """Realised equity on the study window's Monday-Friday grid, forward-filled."""
    grid = pd.bdate_range(study.start, study.end)
    eq = pd.Series(study.starting_equity + r.positions["net"].cumsum().to_numpy(),
                   index=r.positions["exit_time"].dt.normalize())
    eq = eq.groupby(level=0).last()
    return eq.reindex(grid.union(eq.index)).ffill().fillna(study.starting_equity).reindex(grid)


def _max_dd(equity: np.ndarray) -> tuple[float, float]:
    peak = np.maximum.accumulate(equity)
    dd = peak - equity
    i = int(dd.argmax()) if len(dd) else 0
    return (float(dd.max()) if len(dd) else 0.0, float(dd[i] / peak[i]) if len(dd) and peak[i] else 0.0)


def run_metrics(r: Run, study: Study) -> dict:
    p = r.positions
    net, gross = p["net"], p["pnl"]
    wins, losses = net[net > 0], net[net <= 0]
    realised = np.concatenate([[study.starting_equity], study.starting_equity + net.cumsum().to_numpy()])
    dd_usd, dd_pct = _max_dd(realised)
    daily = daily_equity(r, study)
    ret = daily.pct_change().dropna()
    sharpe = float(ret.mean() / ret.std() * np.sqrt(260)) if ret.std() > 0 else np.nan
    years = (daily.index[-1] - daily.index[0]).days / 365.25
    added = p["unitNet"].map(lambda u: sum(u[1:]))
    d, b = r.diagnostics, r.binding
    return {
        "row": r.row, "instrument": r.instrument, "tf": r.tf, "run": r.run, "mode": r.mode,
        "positions": len(p),
        "insufficient": len(p) < study.min_positions,
        "net_pnl": net.sum(),
        "open_pnl_at_end": r.open_at_end_pnl,
        "equity_change_mtm": d.get("equityChange"),
        "sign_flips_with_open": np.sign(net.sum()) != np.sign(d.get("equityChange", np.nan)),
        "gross_pnl_before_commission": gross.sum(),
        "commission": p["commission"].sum(),
        "spread_cost_est": d.get("spreadCostEst"),
        "return_pct": 100 * net.sum() / study.starting_equity,
        "win_rate_pct": 100 * len(wins) / len(p) if len(p) else np.nan,
        "avg_win": wins.mean(),
        "avg_loss": losses.mean(),
        "profit_factor_net": wins.sum() / -losses.sum() if losses.sum() < 0 else np.nan,
        "expectancy": net.mean(),
        "stdev_losses": losses.std(ddof=1) if len(losses) > 1 else np.nan,
        "largest_loss": net.min(),
        "max_dd_realised_usd": dd_usd,
        "max_dd_realised_pct": 100 * dd_pct,
        "max_dd_log_usd": d.get("maxDrawdown"),
        "sharpe_daily_net": sharpe,
        "sharpe_se": 1 / np.sqrt(years) if years > 0 else np.nan,
        "cov_n_z": d.get("covNZ"),
        "added_units_pnl": added.sum(),
        "adds": int(p["units"].sum() - len(p)),
        "reach2_pct": b.get("reach2"), "reach3_pct": b.get("reach3"), "reach4_pct": b.get("reach4"),
        "exit_stop_pct": b.get("exitStop"), "exit_host_pct": b.get("exitHost"),
        "hold_median_h": p["hold_hours"].median(),
        "hold_p90_h": p["hold_hours"].quantile(0.9),
        "fills": d.get("fills"),
    }


def metrics_table(runs: list[Run], study: Study) -> pd.DataFrame:
    return pd.DataFrame([run_metrics(r, study) for r in runs]).set_index("row")


def pnl_by_units_table(runs: list[Run]) -> pd.DataFrame:
    """Net P&L by Units at exit (1-4), R2 runs only; recomputed from positions."""
    rows = []
    for r in runs:
        if r.run != "R2":
            continue
        g = r.positions.groupby("units")["net"]
        for k in range(1, 5):
            s = g.get_group(k) if k in g.groups else pd.Series(dtype=float)
            rows.append(dict(combo=f"{r.instrument} {r.tf}", units=k, count=len(s), total=s.sum(),
                             mean=s.mean() if len(s) else np.nan))
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- pre-registered comparisons


def falsification_table(metrics: pd.DataFrame, study: Study) -> pd.DataFrame:
    """Spec section 2 checks per instrument x timeframe, using PASS runs only.

    (A) holds if R1 stdev of losing positions < R0's.
    (B) holds if the summed net P&L of added Units (2-4) in R2 > 0.
    Overall holds if R2 net P&L > R0 net P&L.
    A check whose runs are not all PASS is `n/a`.
    """
    rows = []
    for inst in study.instruments:
        for tf in study.timeframes:
            m = metrics[(metrics["instrument"] == inst) & (metrics["tf"] == tf)].reset_index().set_index("run")
            get = lambda run, col: m.at[run, col] if run in m.index else np.nan
            have = set(m.index)
            a = ("holds" if get("R1", "stdev_losses") < get("R0", "stdev_losses") else "falsified") \
                if {"R0", "R1"} <= have else "n/a"
            b = ("holds" if get("R2", "added_units_pnl") > 0 else "falsified") if "R2" in have else "n/a"
            o = ("holds" if get("R2", "net_pnl") > get("R0", "net_pnl") else "falsified") \
                if {"R0", "R2"} <= have else "n/a"
            rows.append(dict(
                instrument=inst, tf=tf, runs_pass=",".join(sorted(have)) or "-",
                R0_row=get("R0", "row"), R1_row=get("R1", "row"), R2_row=get("R2", "row"),
                insufficient=bool(m["insufficient"].any()) if len(m) else np.nan,
                R0_net=get("R0", "net_pnl"), R1_net=get("R1", "net_pnl"), R2_net=get("R2", "net_pnl"),
                A_R1_minus_R0_net=get("R1", "net_pnl") - get("R0", "net_pnl"),
                A_stdev_losses_R0=get("R0", "stdev_losses"), A_stdev_losses_R1=get("R1", "stdev_losses"),
                A_cov_n_z_R1=get("R1", "cov_n_z"),
                B_R2_minus_R1_net=get("R2", "net_pnl") - get("R1", "net_pnl"),
                B_added_units_pnl_R2=get("R2", "added_units_pnl"),
                A=a, B=b, overall=o))
    return pd.DataFrame(rows)


def consistency_table(falsification: pd.DataFrame, study: Study) -> pd.DataFrame:
    """Spec section 9 consistency rule on the sign of R2 - R1, in two parts.

    * Adjacent timeframes of the same instrument: `adjacent_*` and `consistent`.
    * The related instrument on the same timeframe (`RELATED_INSTRUMENT`):
      `related_*`; `n/a` when the instrument has no related one in the study
      or the related combination has no sign.

    Only combinations with both R1 and R2 PASS have a sign.
    """
    tfs = list(study.timeframes)
    sign = falsification.pivot(index="instrument", columns="tf", values="B_R2_minus_R1_net")
    sign = np.sign(sign.reindex(index=list(study.instruments), columns=tfs))
    rows = []
    for inst in study.instruments:
        for i, tf in enumerate(tfs):
            s = sign.at[inst, tf]
            if np.isnan(s):
                continue
            nbrs = [tfs[j] for j in (i - 1, i + 1) if 0 <= j < len(tfs)]
            known = [sign.at[inst, t] for t in nbrs if not np.isnan(sign.at[inst, t])]
            rel = RELATED_INSTRUMENT.get(inst)
            rel_s = sign.at[rel, tf] if rel in sign.index else np.nan
            rows.append(dict(instrument=inst, tf=tf, sign_R2_minus_R1="+" if s > 0 else "-",
                             adjacent_known=len(known),
                             adjacent_same_sign=sum(k == s for k in known),
                             consistent=bool(known) and all(k == s for k in known),
                             related_instrument=rel if rel in sign.index else "n/a",
                             related_sign="n/a" if np.isnan(rel_s) else ("+" if rel_s > 0 else "-"),
                             related_consistent="n/a" if np.isnan(rel_s) else bool(rel_s == s)))
    return pd.DataFrame(rows)


def results_table(falsification: pd.DataFrame, consistency: pd.DataFrame, metrics: pd.DataFrame,
                  study: Study) -> pd.DataFrame:
    """One row per instrument x timeframe: the checks, binding rates, data flags and consistency.

    Every number comes from `falsification` (which names the R0/R1/R2 run-sheet rows)
    or from those rows' `metrics`; consistency cells are `n/a` where no R2 - R1 sign exists.
    """
    def at(row, col):
        return metrics.at[row, col] if row in metrics.index else np.nan

    cons = consistency.set_index(["instrument", "tf"])
    rows = []
    for _, f in falsification.iterrows():
        key = (f["instrument"], f["tf"])
        c = cons.loc[key] if key in cons.index else None
        r0, r1, r2 = f["R0_row"], f["R1_row"], f["R2_row"]
        rows.append(dict(
            instrument=f["instrument"], tf=f["tf"], rows=f"{r0:.0f}/{r1:.0f}/{r2:.0f}" if not np.isnan([r0, r1, r2]).any() else "-",
            positions=at(r1, "positions"), insufficient_data=f["insufficient"],
            A_R1_minus_R0_net=f["A_R1_minus_R0_net"],
            A_stdev_ratio_R1_R0=f["A_stdev_losses_R1"] / f["A_stdev_losses_R0"], A=f["A"],
            B_R2_minus_R1_net=f["B_R2_minus_R1_net"], B_added_units_pnl_R2=f["B_added_units_pnl_R2"], B=f["B"],
            R2_minus_R0_net=f["R2_net"] - f["R0_net"], overall=f["overall"],
            R2_reach2_pct=at(r2, "reach2_pct"), R2_reach3_pct=at(r2, "reach3_pct"), R2_reach4_pct=at(r2, "reach4_pct"),
            exit_stop_pct_R0=at(r0, "exit_stop_pct"), exit_stop_pct_R1=at(r1, "exit_stop_pct"),
            exit_stop_pct_R2=at(r2, "exit_stop_pct"),
            consistent_adjacent_tf="n/a" if c is None else c["consistent"],
            consistent_related_instrument="n/a" if c is None else c["related_consistent"],
            m=study.m))
    return pd.DataFrame(rows)


def provenance(runs: list[Run]) -> pd.DataFrame:
    return pd.DataFrame([dict(row=r.row, run=r.label, file=r.log.name, bytes=r.log.stat().st_size,
                              sha256=r.sha256[:16]) for r in runs]).set_index("row")


def config_hash(runs: list[Run]) -> str:
    h = hashlib.sha256()
    for r in runs:
        h.update(r.sha256.encode())
    return h.hexdigest()[:12]


def concentration_table(runs: list[Run]) -> pd.DataFrame:
    """How much of a run's net P&L rests on its best positions."""
    rows = []
    for r in runs:
        net = r.positions["net"].sort_values(ascending=False)
        rows.append(dict(row=r.row, run=r.label, mode=r.mode, positions=len(net), net_pnl=net.sum(),
                         best_position=net.iloc[0], net_without_best=net.iloc[1:].sum(),
                         top5_sum=net.iloc[:5].sum(), net_without_top5=net.iloc[5:].sum(),
                         four_unit_positions=int((r.positions["units"] == 4).sum()),
                         four_unit_net=r.positions.loc[r.positions["units"] == 4, "net"].sum()))
    return pd.DataFrame(rows).set_index("row")
