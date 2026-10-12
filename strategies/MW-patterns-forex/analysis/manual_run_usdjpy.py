"""Performance analysis of the manual JForex runs on USDJPY (outputs/manual-run).

Reads the tester's message CSVs (MW_EVENT trade lines) and HTML reports, and writes tables to
outputs/manual-run/analysis-usdjpy/. Not part of S1 or S2: these runs are a post-freeze cross-check.

Money conventions:
- net_usd = pnl_usd - commission_usd, where pnl_usd is IOrder.getProfitLossInUSD (price move plus JForex swaps).
  This reconciles with the report: final equity - initial equity = sum(pnl_usd) - commission.
- Returns are in % of the 100,000 USD notional per trade (additive, fixed size), as in the S2 study.
- The JForex tester charges today's swap rates in every year. swap_model_usd re-prices each trade's rollovers
  with the project's historical swap table (data/swaps, BIS policy rates + markup).
- Daily series: each trade is marked to market at the 17:00 New York close (engine.costs.trade_daily, no swaps),
  and the difference to the trade's JForex net is booked on its exit session, so daily sums equal the JForex net.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import filter_15m, load_15m
from engine.costs import SwapTable, bar_session, session_marks, trade_daily
from engine.swaps import pip_size

BASE = Path("outputs/manual-run")
OUT = BASE / "analysis-usdjpy"
NOTIONAL = 100_000.0
PAIR = "USDJPY"
TF_NAMES = {"4 Hours": "4h", "Hourly": "1h", "15 Mins": "15m", "5 Mins": "5m"}
N_PERM = 10_000


def kv(s: str) -> dict:
    return dict(p.split("=", 1) for p in re.split(r" (?=\w+=)", s.strip()))


def parse_messages(path: Path) -> tuple[dict, dict, pd.DataFrame, list[str]]:
    header, summary, trades, other = {}, {}, [], []
    for line in open(path):
        _, _, msg = line.rstrip("\n").partition(",")
        if msg.startswith("RUN_HEADER"):
            header = kv(msg[len("RUN_HEADER"):])
        elif msg.startswith("RUN_SUMMARY"):
            summary = kv(msg[len("RUN_SUMMARY"):])
        elif msg.startswith("MW_EVENT "):
            e = json.loads(msg[len("MW_EVENT "):])
            if e["ev"] == "trade":
                trades.append(e)
        else:
            other.append(msg)
    return header, summary, pd.DataFrame(trades), other


def parse_report(path: Path) -> tuple[dict, pd.DataFrame]:
    t = open(path).read()
    num = (lambda s: float(s.replace("’", "").replace(",", "")) if s else np.nan)

    def field(name):
        m = re.search(re.escape(name) + r"\s*</t[dh]>\s*<t[dh][^>]*>([^<]*)<", t, re.S | re.I)
        return html.unescape(m.group(1)).strip() if m else None

    rows = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S | re.I):
        c = [html.unescape(re.sub("<[^>]+>", "", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S | re.I)]
        if len(c) >= 9 and c[0].startswith("mws") and c[2] in ("BUY", "SELL"):
            rows.append({"label": c[0], "pl_report": num(c[5])})
    meta = {"initial": num(field("Initial Equity")), "final": num(field("Final Equity")),
            "commission": num(field("Commission Fees"))}
    return meta, pd.DataFrame(rows)


def load_runs() -> list[dict]:
    runs = []
    for path in sorted((BASE / "messages").glob("Mw*.csv")):
        header, summary, tr, other = parse_messages(path)
        if header.get("instrument") != "USD/JPY":
            continue
        strat = header["strategy"]
        tf = header.get("tf") or TF_NAMES[header["period"]]
        version = header.get("version", "S0-native")
        report = BASE / "reports" / (path.stem + ".html")
        meta, rep = parse_report(report) if report.exists() else ({}, pd.DataFrame())
        rejected = [m for m in other if m.startswith("ORDER_REJECTED")]
        filled = tr[tr["entry_fill"].notna()].copy()
        runs.append({"file": path.stem, "strategy": strat, "version": version, "tf": tf, "header": header,
                     "summary": summary, "trades": filled, "n_unfilled": len(tr) - len(filled), "rejected": rejected,
                     "report": meta, "report_trades": rep})
    return runs


def enrich(tr: pd.DataFrame, swaps: SwapTable) -> pd.DataFrame:
    tr = tr.copy()
    tr["net_usd"] = tr["pnl_usd"] - tr["commission_usd"]
    tr["price_usd"] = tr["dir"] * (tr["exit_fill"] - tr["entry_fill"]) * tr["units"] / tr["exit_fill"]
    tr["swap_usd"] = tr["pnl_usd"] - tr["price_usd"]
    tr["swap_model_usd"] = [swaps.total(int(d), int(a), int(b)) * u for d, a, b, u in
                            zip(tr["dir"], tr["entry_t"], tr["exit_t"], tr["units"])]
    tr["net_hist_usd"] = tr["price_usd"] - tr["commission_usd"] + tr["swap_model_usd"]
    tr["ret"] = tr["net_usd"] / NOTIONAL
    tr["ret_hist"] = tr["net_hist_usd"] / NOTIONAL
    tr["entry"] = pd.to_datetime(tr["entry_t"], unit="ms", utc=True)
    tr["exit"] = pd.to_datetime(tr["exit_t"], unit="ms", utc=True)
    tr["hold_days"] = (tr["exit_t"] - tr["entry_t"]) / 86_400_000
    tr["year"] = tr["exit"].dt.year
    tr["side"] = np.where(tr["dir"] == 1, "long", "short")
    tr["underlying"] = np.log(tr["exit_fill"] / tr["entry_fill"])     # move of USDJPY over the trade, long sign
    return tr


def daily(tr: pd.DataFrame, marks: pd.DataFrame, col: str = "ret") -> pd.Series:
    """Daily marked-to-market series whose per-trade sums equal tr[col]."""
    out = np.zeros(len(marks))
    idx = marks.index
    bid, ask = marks["bid_close"].to_numpy(float), marks["ask_close"].to_numpy(float)
    d0s = idx.searchsorted(pd.DatetimeIndex(bar_session(tr["entry_t"]).astype("datetime64[ns]")), side="left")
    d1s = idx.searchsorted(pd.DatetimeIndex(bar_session(tr["exit_t"]).astype("datetime64[ns]")), side="right") - 1
    for r, a, b in zip(tr.itertuples(), d0s, d1s):
        # Sessions missing from the 15m data (holidays) snap to the next session for the entry, the previous for the exit.
        a, b = min(a, len(idx) - 1), max(b, 0)
        if b <= a:
            out[a] += getattr(r, col)
            continue
        close = (bid if r.dir == 1 else ask)[a:b]
        legs = r.dir * np.log(close / np.concatenate([[r.entry_fill], close[:-1]]))
        out[a:b] += legs
        out[b] += getattr(r, col) - legs.sum()
    return pd.Series(out, index=idx)


def bar_pnl(tr: pd.DataFrame, raw: pd.DataFrame, swaps: SwapTable) -> pd.DataFrame:
    """Each trade's P&L split over the 15-minute bars it was open in (fraction of notional, historical swaps).

    Open positions are marked at the mid close, so a spread that widens and narrows again (as at the 17:00 New York
    rollover) does not show up as a loss in one hour and a gain in the next. The spread actually paid stays in the
    entry and exit bars, because the first and last legs run from and to the real fills.

    Columns: price (the position's mark-to-market move in the bar), fills (the part of price earned in the entry and
    exit bars, from the fill to the bar's mid close and back: spread, slippage and that bar's move), commission (half at the entry bar, half at the
    exit bar), swap (each rollover in the bar it falls in) and net (their sum). The rows of a trade add up to its
    ret_hist, up to the small gap between log returns and USD P&L, which is booked in the exit bar."""
    t = raw["time_ms"].to_numpy(np.int64)
    lp = np.log((raw["bid_close"].to_numpy(float) + raw["ask_close"].to_numpy(float)) / 2)
    price, fills, comm, swap = (np.zeros(len(t)) for _ in range(4))
    a_idx = np.searchsorted(t, tr["entry_t"].to_numpy(np.int64), side="right") - 1
    b_idx = np.searchsorted(t, tr["exit_t"].to_numpy(np.int64), side="right") - 1
    for r, a, b in zip(tr.itertuples(), a_idx, b_idx):
        ef, xf = np.log(r.entry_fill), np.log(r.exit_fill)
        if a == b:
            legs = np.array([xf - ef])
        else:
            legs = np.concatenate([[lp[a] - ef], np.diff(lp[a:b]), [xf - lp[b - 1]]])
        price[a:b + 1] += r.dir * legs
        fills[a] += r.dir * legs[0]
        if b != a:
            fills[b] += r.dir * legs[-1]
        c = r.commission_usd / NOTIONAL
        comm[a] -= c / 2
        comm[b] -= c / 2
        rt, amounts = swaps.held(int(r.dir), int(r.entry_t), int(r.exit_t))
        if len(rt):
            np.add.at(swap, np.searchsorted(t, rt, side="right") - 1, amounts)
        price[b] += r.ret_hist - (r.dir * legs.sum() - c + amounts.sum())
    out = pd.DataFrame({"time": pd.to_datetime(t, unit="ms", utc=True), "price": price, "fills": fills,
                        "commission": comm, "swap": swap})
    out["holding"] = out["price"] - out["fills"]
    out["net"] = out["price"] + out["commission"] + out["swap"]
    return out[(out[["price", "commission", "swap"]] != 0).any(axis=1)].reset_index(drop=True)


def drawdown(cum: pd.Series) -> tuple[float, int, pd.Timestamp, pd.Timestamp]:
    peak = cum.cummax()
    dd = cum - peak
    trough = dd.idxmin()
    start = cum.loc[:trough].idxmax()
    under = (dd < 0).astype(int)
    longest = int(under.groupby((under == 0).cumsum()).sum().max())
    return float(dd.min()), longest, start, trough


def sharpe(x: pd.Series) -> float:
    years = (x.index[-1] - x.index[0]).days / 365.25
    return float(x.mean() / x.std(ddof=1) * np.sqrt(len(x) / years))


def perm_p(tr: pd.DataFrame, rng: np.random.Generator) -> tuple[float, float]:
    """Direction tests on the price move, costs unchanged: (p shuffle, p coin flip).

    Shuffle keeps the number of longs and shorts and reassigns them to the trades at random; coin flip draws each
    direction at random. p is the share of draws whose summed directional move is >= the actual one."""
    u, d = tr["underlying"].to_numpy(), tr["dir"].to_numpy()
    actual = float((d * u).sum())
    shuf = np.array([(rng.permutation(d) * u).sum() for _ in range(N_PERM)])
    coin = (rng.choice([-1, 1], size=(N_PERM, len(u))) * u).sum(axis=1)
    return float((shuf >= actual).mean()), float((coin >= actual).mean())


def summarise(run: dict, marks: pd.DataFrame, rng: np.random.Generator) -> dict:
    tr = run["trades"]
    wins, losses = tr[tr["net_usd"] > 0], tr[tr["net_usd"] <= 0]
    dly = daily(tr, marks)
    dly_hist = daily(tr, marks, "ret_hist")
    dd, dd_len, dd_start, dd_trough = drawdown(dly.cumsum())
    in_mkt = np.zeros(len(marks), bool)
    for r in tr.itertuples():
        a, b = bar_session([r.entry_t])[0], bar_session([r.exit_t])[0]
        in_mkt |= (marks.index >= pd.Timestamp(a)) & (marks.index <= pd.Timestamp(b))
    streak = (tr["net_usd"] <= 0).astype(int)
    p_shuf, p_coin = perm_p(tr, rng)
    n = len(tr)
    t_stat = tr["ret"].mean() / tr["ret"].std(ddof=1) * np.sqrt(n)
    rep_net = run["report"].get("final", np.nan) - run["report"].get("initial", np.nan)
    return {
        "run": run["file"], "strategy": run["strategy"], "version": run["version"], "tf": run["tf"],
        "first_entry": tr["entry"].min().date(), "last_exit": tr["exit"].max().date(),
        "trades": n, "longs": int((tr["dir"] == 1).sum()), "shorts": int((tr["dir"] == -1).sum()),
        "rejected_orders": len(run["rejected"]),
        "net_usd": tr["net_usd"].sum(), "report_net_usd": rep_net,
        "net_pct": 100 * tr["ret"].sum(), "price_pct": 100 * tr["price_usd"].sum() / NOTIONAL,
        "swap_pct": 100 * tr["swap_usd"].sum() / NOTIONAL, "commission_pct": -100 * tr["commission_usd"].sum() / NOTIONAL,
        "swap_model_pct": 100 * tr["swap_model_usd"].sum() / NOTIONAL, "net_hist_pct": 100 * tr["ret_hist"].sum(),
        "long_net_pct": 100 * tr.loc[tr["dir"] == 1, "ret"].sum(), "short_net_pct": 100 * tr.loc[tr["dir"] == -1, "ret"].sum(),
        "long_net_hist_pct": 100 * tr.loc[tr["dir"] == 1, "ret_hist"].sum(),
        "short_net_hist_pct": 100 * tr.loc[tr["dir"] == -1, "ret_hist"].sum(),
        "mean_trade_pct": 100 * tr["ret"].mean(), "t_stat": t_stat,
        "win_rate": len(wins) / n, "avg_win_usd": wins["net_usd"].mean(), "avg_loss_usd": losses["net_usd"].mean(),
        "profit_factor": wins["net_usd"].sum() / -losses["net_usd"].sum(),
        "best_usd": tr["net_usd"].max(), "worst_usd": tr["net_usd"].min(),
        "max_loss_streak": int(streak.groupby((streak == 0).cumsum()).sum().max()),
        "stop_share": float((tr["exit_reason"] == "stop").mean()),
        "avg_hold_days": tr["hold_days"].mean(), "median_hold_days": tr["hold_days"].median(),
        "time_in_market": float(in_mkt.mean()),
        "sharpe": sharpe(dly), "sharpe_hist_swaps": sharpe(dly_hist),
        "max_dd_pct": 100 * dd, "max_dd_start": dd_start.date(), "max_dd_trough": dd_trough.date(),
        "longest_underwater_sessions": dd_len,
        "p_dir_shuffle": p_shuf, "p_dir_coin": p_coin,
    }, dly, dly_hist


def buy_and_hold(raw: pd.DataFrame, marks: pd.DataFrame, swaps: SwapTable, start_ms: int, end_ms: int) -> pd.Series:
    """Long 100,000 USD of USDJPY from the first 15m open at or after start_ms to the last 15m close before end_ms,
    with commission and historical model swaps. Daily series in fraction of notional."""
    a = raw[raw["time_ms"] >= start_ms].iloc[0]
    b = raw[raw["time_ms"] < end_ms].iloc[-1]
    return trade_daily(1, int(a["time_ms"]), float(a["ask_open"]), int(b["time_ms"]) + 15 * 60_000,
                       float(b["bid_close"]), marks, swaps, exit_at_close=True).reindex(marks.index, fill_value=0.0)


def python_engine_check(runs: list[dict]) -> pd.DataFrame:
    """Same-window comparison of the JForex S2 runs with the Python engine's USDJPY trades (outputs/s2/usdjpy)."""
    rows = []
    for run in runs:
        if run["strategy"] != "MwS2Strategy":
            continue
        tr = run["trades"]
        py = pd.read_csv(f"outputs/s2/usdjpy/{run['tf']}/trades.csv")
        py = py[py[run["version"]]]
        lo, hi = tr["entry_t"].min(), tr["exit_t"].max()
        py = py[(py["entry_t"] >= lo - 60_000) & (py["exit_t"] <= hi)]
        key = (lambda s: (s // 60_000).astype(np.int64))
        jf_keys, py_keys = set(key(tr["entry_t"])), set(key(py["entry_t"]))
        rows.append({"version": run["version"], "tf": run["tf"], "jforex_trades": len(tr), "python_trades": len(py),
                     "same_entry_minute": len(jf_keys & py_keys),
                     "jforex_net_hist_pct": 100 * tr["ret_hist"].sum(), "python_net_pct": 100 * py["ret"].sum(),
                     "jforex_price_pct": 100 * tr["price_usd"].sum() / NOTIONAL, "python_gross_pct": 100 * py["gross"].sum()})
    return pd.DataFrame(rows)


def native_check(runs: list[dict]) -> pd.DataFrame:
    """MwS0Native against MwS2Strategy S2-0, over the window both are trading."""
    by = {(r["version"], r["tf"]): r["trades"] for r in runs}
    rows = []
    for tf in ("4h", "1h", "15m"):
        if ("S0-native", tf) not in by or ("S2-0", tf) not in by:
            continue
        nat, s20 = by[("S0-native", tf)], by[("S2-0", tf)]
        lo = max(nat["entry_t"].min(), s20["entry_t"].min())
        nat, s20 = nat[nat["entry_t"] >= lo], s20[s20["entry_t"] >= lo]
        key = (lambda s: set((s // 60_000).astype(np.int64)))
        common = key(nat["entry_t"]) & key(s20["entry_t"])
        rows.append({"tf": tf, "from": pd.to_datetime(lo, unit="ms").date(), "native_trades": len(nat),
                     "s2_0_trades": len(s20), "same_entry_minute": len(common),
                     "native_net_pct": 100 * nat["ret"].sum(), "s2_0_net_pct": 100 * s20["ret"].sum()})
    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261012)
    raw = filter_15m(load_15m(PAIR, Path("data"))).reset_index(drop=True)
    swaps = SwapTable.from_frame(pd.read_parquet(Path("data/swaps") / f"{PAIR}_swaps.parquet"), pip_size(PAIR))
    runs = load_runs()
    for r in runs:
        r["trades"] = enrich(r["trades"], swaps)
        rep = r["report_trades"]
        if len(rep):
            m = r["trades"].merge(rep, on="label")
            r["report_check"] = {"matched": len(m), "max_abs_pl_diff_usd": float((m["pnl_usd"] - m["pl_report"]).abs().max())}
    start_ms = min(int(r["trades"]["entry_t"].min()) for r in runs)
    end_ms = max(int(r["trades"]["exit_t"].max()) for r in runs) + 1
    marks = session_marks(raw)
    marks = marks[(marks.index >= pd.Timestamp(bar_session([start_ms])[0]))
                  & (marks.index <= pd.Timestamp(bar_session([end_ms])[0]))]

    rows, dailies, years, sides = [], {}, [], []
    for r in runs:
        s, dly, dly_hist = summarise(r, marks, rng)
        s.update({f"report_{k}": v for k, v in r.get("report_check", {}).items()})
        rows.append(s)
        name = f"{r['version']}_{r['tf']}"
        dailies[name], dailies[name + "_hist"] = dly, dly_hist
        y = r["trades"].groupby(["year", "side"])["ret"].sum().unstack(fill_value=0) * 100
        y["total"] = y.sum(axis=1)
        y.insert(0, "run", name)
        years.append(y.reset_index())
        g = r["trades"].groupby("side").agg(trades=("ret", "size"), net_pct=("ret", lambda x: 100 * x.sum()),
                                            mean_pct=("ret", lambda x: 100 * x.mean()), win_rate=("net_usd", lambda x: (x > 0).mean()),
                                            swap_pct=("swap_usd", lambda x: 100 * x.sum() / NOTIONAL),
                                            swap_model_pct=("swap_model_usd", lambda x: 100 * x.sum() / NOTIONAL))
        g.insert(0, "run", name)
        sides.append(g.reset_index())
        r["trades"].to_csv(OUT / f"trades_{name}.csv", index=False)

    bh = buy_and_hold(raw, marks, swaps, start_ms, end_ms)
    bh_noswap = buy_and_hold(raw, marks, SwapTable.empty(), start_ms, end_ms)
    dailies["buy_and_hold"], dailies["buy_and_hold_noswap"] = bh, bh_noswap
    bh_dd = drawdown(bh.cumsum())
    bench = pd.DataFrame([{"series": k, "net_pct": 100 * v.sum(), "sharpe": sharpe(v), "max_dd_pct": 100 * drawdown(v.cumsum())[0]}
                          for k, v in (("buy_and_hold_hist_swaps", bh), ("buy_and_hold_no_swaps", bh_noswap))])
    summary = pd.DataFrame(rows)
    summary["bh_same_exposure_pct"] = summary["time_in_market"] * 100 * bh.sum()

    summary.to_csv(OUT / "summary.csv", index=False)
    pd.concat(years).to_csv(OUT / "by_year.csv", index=False)
    pd.concat(sides).to_csv(OUT / "by_side.csv", index=False)
    pd.DataFrame(dailies).to_csv(OUT / "daily.csv")
    bench.to_csv(OUT / "benchmark.csv", index=False)
    native_check(runs).to_csv(OUT / "native_vs_s2_0.csv", index=False)
    python_engine_check(runs).to_csv(OUT / "jforex_vs_python.csv", index=False)
    print(f"wrote {OUT}; buy-and-hold max DD {100 * bh_dd[0]:.2f}% ({bh_dd[2].date()} to {bh_dd[3].date()})")


if __name__ == "__main__":
    main()
