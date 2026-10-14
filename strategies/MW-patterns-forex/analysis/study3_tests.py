"""Study 3 (directive-s3 v1): the tests, Holm, power and the reported results (spec study3-tests; design D4-D6).

- p_rd (H1, per timeframe): 10,000 coin-flip replications over each S2-0 crossover's long and short outcome; the
  statistic is the mean net return per trade. p_rd = (1 + #{replications >= S2-0's mean}) / 10,001.
- p_rf (H2, 1h): the frozen S2 random filter on a one-pair Pool with masks S2-0 and S2-0G; the statistic is the
  Sharpe ratio of the kept trades' daily marked-to-market series, annualised as in S2.
- Holm over the three tests at 0.05 (the frozen analysis.decision.holm). A test passes only if its own checks hold
  and its p-value passes its Holm step.
- Power: the smallest effect detected 80% of the time is (2.128 + 0.842) x SE, SE the standard deviation of the
  statistic across the replications. The two quantiles are the spec's rounded values.

Seeds: base 20261013; p_rd + 1 on 15m and + 2 on 1h, p_rf + 3, the extra H2 from 2021-03-01 + 4.

Only `analysis.study3_run.run`, after its freeze guard, may call `study`.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.decision import holm
from analysis.s2_controls import Pool, annualisation, random_filter
from analysis.bootstrap import sharpe
from engine.costs import SwapTable, bar_session, session_marks, trade_daily
from engine.execution import study_start_ms
from engine.s2_daily import DailyTriples
from engine.study3 import LATE_H2_START_NY, PERIODS, late_h2, ny_ms, outcome_returns, period_of

ALPHA = 0.05
Z_HOLM, Z_POWER = 2.128, 0.842          # one-sided normal quantiles at 0.05 / 3 and at 0.80 (spec "Power statement")
BASE_SEED = 20261013
N_REP = 10_000
TESTS = ("H1-15m", "H1-1h", "H2")


def seeds() -> dict[str, int]:
    return {"p_rd_15m": BASE_SEED + 1, "p_rd_1h": BASE_SEED + 2, "p_rf": BASE_SEED + 3, "p_rf_late": BASE_SEED + 4}


# ---------------------------------------------------------------- the tests

def p_rd(ret_long: np.ndarray, ret_short: np.ndarray, observed: float, n_rep: int = N_REP, seed: int = 0,
         chunk: int = 200) -> dict:
    """Random-direction test: per replication, each crossover is long or short with probability 1/2."""
    lo, sh = np.asarray(ret_long, float), np.asarray(ret_short, float)
    rng = np.random.default_rng(seed)
    stats, done = [], 0
    while done < n_rep:
        m = min(chunk, n_rep - done)
        coin = rng.random((m, len(lo))) < 0.5
        stats.append(np.where(coin, lo, sh).mean(axis=1))
        done += m
    stats = np.concatenate(stats)
    return {"p_rd": float((1 + np.sum(stats >= observed)) / (1 + n_rep)), "observed": float(observed),
            "null_mean": float(stats.mean()), "se": float(stats.std(ddof=1)), "n_rep": n_rep, "n_trades": len(lo)}


def one_pair_pool(trades: list[dict], mask: np.ndarray, triples: DailyTriples, pair: str = "USDJPY") -> Pool:
    n = len(trades)
    return Pool.build([{"pair": pair, "trades": trades, "triples": triples, "score": np.zeros(n),
                        "masks": {"S2-0": np.ones(n, dtype=bool), "S2-0G": np.asarray(mask, bool)}}])


def p_rf(pool: Pool, n_rep: int = N_REP, seed: int = 0) -> dict:
    rf = random_filter(pool, "S2-0G", n_rep, seed)
    return {"p_rf": rf["p_rf"], "observed": rf["observed_sharpe"], "null_mean": rf["null_mean"], "se": rf["null_sd"],
            "n_rep": n_rep, "n_kept": int(pool.masks["S2-0G"].sum()), "n_candidates": len(pool.dirs),
            "kept_long": int((pool.masks["S2-0G"] & (pool.dirs == 1)).sum()),
            "kept_short": int((pool.masks["S2-0G"] & (pool.dirs == -1)).sum())}


def h1_checks(mean: float) -> dict:
    return {"mean_above_zero": bool(mean > 0)}


def h2_checks(mean_g: float, mean_0: float) -> dict:
    return {"s20g_mean_above_zero": bool(mean_g > 0), "s20g_mean_above_s20": bool(mean_g > mean_0)}


def family(p: dict[str, float], checks: dict[str, dict], alpha: float = ALPHA) -> dict[str, dict]:
    """Holm over the three tests; a test passes only if its own checks hold and its p-value passes its step."""
    if set(p) != set(TESTS):
        raise ValueError(f"the family is exactly {TESTS}")
    h = holm(p, alpha)
    return {k: h[k] | {"checks": checks[k], "checks_hold": all(checks[k].values()),
                       "passed_test": bool(h[k]["passed"] and all(checks[k].values()))} for k in TESTS}


def min_detectable(se: float) -> float:
    return (Z_HOLM + Z_POWER) * se


def power_statement(observed: float, null_mean: float, se: float, passed: bool) -> dict:
    mde = min_detectable(se)
    effect = observed - null_mean
    out = {"se": se, "min_detectable_effect": mde, "observed_effect": effect}
    if not passed:
        out["verdict"] = "too little data to tell" if effect < mde else "no effect of that size"
    return out


# ---------------------------------------------------------------- reported results

def scaled(bh_total: float, time_in_market: float) -> float:
    return bh_total * time_in_market


def falling_years(t_ms: np.ndarray, close: np.ndarray, start_ms: int) -> pd.DataFrame:
    """Per New York calendar year: the first and last 1h bid close (from the window's first bar), and whether it fell."""
    t = np.asarray(t_ms, dtype=np.int64)
    keep = t >= start_ms
    ny = pd.DatetimeIndex(pd.to_datetime(t[keep], unit="ms", utc=True)).tz_convert("America/New_York")
    df = pd.DataFrame({"year": ny.year, "close": np.asarray(close, float)[keep]})
    g = df.groupby("year")["close"]
    out = pd.DataFrame({"first_close": g.first(), "last_close": g.last()})
    out["falling"] = out["last_close"] < out["first_close"]
    return out


def max_drawdown(daily: np.ndarray) -> float:
    cum = np.cumsum(np.asarray(daily, float))
    if not len(cum):
        return 0.0
    return float((cum - np.maximum.accumulate(np.maximum(cum, 0.0))).min())


def time_in_market(trades: list[dict], t15: np.ndarray) -> float:
    """Share of the 15-minute bars in t15 during which one of the trades holds a position (entry_t <= t < exit_t)."""
    if not len(t15):
        return 0.0
    held = 0
    for tr in trades:
        held += np.searchsorted(t15, tr["exit_t"], side="left") - np.searchsorted(t15, tr["entry_t"], side="left")
    return float(held / len(t15))


def bounds(name: str, end_ms: int) -> tuple[int, int]:
    """[start, end) of the window or a stability period, UTC ms."""
    if name == "window":
        return ny_ms(PERIODS[0][1]), end_ms
    i = [p for p, _ in PERIODS].index(name)
    return ny_ms(PERIODS[i][1]), (ny_ms(PERIODS[i + 1][1]) if i + 1 < len(PERIODS) else end_ms)


def buy_and_hold(raw: pd.DataFrame, marks: pd.DataFrame, swaps: SwapTable, start_ms: int, end_ms: int) -> pd.Series:
    """Long 100,000 USD of USDJPY from the first 15m open at or after start_ms to the last 15m close before end_ms,
    with commission and historical model swaps. Daily series in fraction of notional.

    Copied from analysis/manual_run_usdjpy.buy_and_hold (design D6): that module is not frozen."""
    a = raw[raw["time_ms"] >= start_ms].iloc[0]
    b = raw[raw["time_ms"] < end_ms].iloc[-1]
    return trade_daily(1, int(a["time_ms"]), float(a["ask_open"]), int(b["time_ms"]) + 15 * 60_000,
                       float(b["bid_close"]), marks, swaps, exit_at_close=True).reindex(marks.index, fill_value=0.0)


def strategy_figures(trades: list[dict], triples: DailyTriples, sel: np.ndarray, t15: np.ndarray, lo: int, hi: int,
                     held: np.ndarray | None = None) -> dict:
    """Figures of the selected trades: n, mean, Sharpe, max drawdown, win rate, swap share, and the time in the market
    over the 15-minute bars in [lo, hi) of the trades in `held` (default: the selected ones), whenever they entered."""
    sel = np.asarray(sel, bool)
    held = sel if held is None else np.asarray(held, bool)
    ret = np.array([t["ret"] for t in trades], float)[sel]
    swap = np.array([t["swap"] for t in trades], float)[sel]
    chosen = [t for t, s in zip(trades, held) if s]
    daily = triples.series(sel)
    days = triples.days
    first = np.searchsorted(days, pd.Timestamp(bar_session([lo])[0]))
    last = np.searchsorted(days, pd.Timestamp(bar_session([hi - 1])[0]), side="right")
    used = np.flatnonzero(np.isin(triples.trade, np.flatnonzero(sel)))
    if len(used):
        last = max(last, int(triples.day[used].max()) + 1)
    d = daily[first:last]
    ann = annualisation(days[first:last]) if last - first > 1 else float("nan")
    tm = t15[(t15 >= lo) & (t15 < hi)]
    return {"n": int(sel.sum()), "mean": float(ret.mean()) if len(ret) else None,
            "total": float(ret.sum()), "sharpe": float(sharpe(d, ann)) if len(d) > 1 and d.std(ddof=1) > 0 else None,
            "max_drawdown": max_drawdown(d), "win_rate": float((ret > 0).mean()) if len(ret) else None,
            "time_in_market": time_in_market(chosen, tm),
            "swap_total": float(swap.sum()), "swap_share": float(swap.sum() / ret.sum()) if ret.sum() != 0 else None}


def per_year(trades: list[dict], triples: DailyTriples, sel: np.ndarray) -> pd.DataFrame:
    """P&L per calendar year of the session, from the daily marked-to-market series: total, longs, shorts."""
    dirs = np.array([t["dir"] for t in trades], int)
    sel = np.asarray(sel, bool)
    cols = {"total": sel, "long": sel & (dirs == 1), "short": sel & (dirs == -1)}
    df = pd.DataFrame({k: triples.series(m) for k, m in cols.items()}, index=triples.days)
    return df.groupby(df.index.year).sum()


# ---------------------------------------------------------------- the study

def study(head: str, n_rep: int = N_REP, out: Path = Path("outputs/study3/run"), loader=None) -> dict:
    """The one study run (task 8.1). Called only by analysis.study3_run.run after its freeze guard.

    loader(tf) returns the bars of one timeframe; the default reads the USDJPY export. Tests pass synthetic bars."""
    from analysis.study import BAR_MS, END_NY, STUDY_START_NY, end_ms
    from analysis.study3_run import load, run_tf

    out.mkdir(parents=True, exist_ok=True)
    sd = seeds()
    end = end_ms(END_NY)
    start = study_start_ms(STUDY_START_NY)
    header = {"commit": head, "freeze_tag": "mw-s3-freeze", "seeds": sd, "n_rep": n_rep,
              "study_start_ny": STUDY_START_NY, "end_ny": END_NY, "gap_cutoff": 0.042,
              "note": "Exploratory study: the hypotheses came from this data (spec study3-tests, 'What a pass means')."}

    runs = {}
    for tf in ("15m", "1h"):
        d = (loader or load)(tf)
        r, oc = run_tf(d)
        marks = session_marks(d["raw"])
        marks = marks[marks.index >= pd.Timestamp(bar_session([start])[0])]
        runs[tf] = {"d": d, "r": r, "oc": oc, "marks": marks,
                    "triples": DailyTriples.build(r.trades, marks, d["swaps"]),
                    "t15": d["raw"]["time_ms"].to_numpy(np.int64)}

    # H1: p_rd per timeframe
    tests, checks, p = {}, {}, {}
    for tf in ("15m", "1h"):
        r, oc = runs[tf]["r"], runs[tf]["oc"]
        lr, sr = outcome_returns(oc)
        mean = float(np.mean([t["ret"] for t in r.trades]))
        tests[f"H1-{tf}"] = p_rd(lr, sr, mean, n_rep, sd[f"p_rd_{tf}"])
        checks[f"H1-{tf}"] = h1_checks(mean)
        p[f"H1-{tf}"] = tests[f"H1-{tf}"]["p_rd"]

    # H2: p_rf on 1h
    h = runs["1h"]
    r1 = h["r"]
    ret1 = np.array([t["ret"] for t in r1.trades], float)
    pool = one_pair_pool(r1.trades, r1.mask, h["triples"])
    tests["H2"] = p_rf(pool, n_rep, sd["p_rf"])
    checks["H2"] = h2_checks(float(ret1[r1.mask].mean()), float(ret1.mean()))
    p["H2"] = tests["H2"]["p_rf"]

    fam = family(p, checks)
    for k in TESTS:
        t = tests[k]
        fam[k]["power"] = power_statement(t["observed"], t["null_mean"], t["se"], fam[k]["passed_test"])
        fam[k]["test"] = t

    # extra: H2 on trades entered from 2021-03-01, no Holm, own seed
    late = late_h2([t["entry_t"] for t in r1.trades])
    late_trades = [t for t, k in zip(r1.trades, late) if k]
    late_marks = h["marks"][h["marks"].index >= pd.Timestamp(bar_session([ny_ms(LATE_H2_START_NY)])[0])]
    late_pool = one_pair_pool(late_trades, r1.mask[late], DailyTriples.build(late_trades, late_marks, h["d"]["swaps"]))
    late_test = p_rf(late_pool, n_rep, sd["p_rf_late"])
    late_checks = h2_checks(float(ret1[late & r1.mask].mean()), float(ret1[late].mean()))
    extra_h2 = {"from_ny": LATE_H2_START_NY, "test": late_test, "checks": late_checks,
                "checks_hold": all(late_checks.values()), "p_below_0.05": late_test["p_rf"] < 0.05,
                "note": "Reported only: not in the family, no Holm correction."}

    # reported results
    strategies = {"S2-0 15m": (runs["15m"], np.ones(len(runs["15m"]["r"].trades), bool)),
                  "S2-0 1h": (h, np.ones(len(r1.trades), bool)), "S2-0G 1h": (h, r1.mask)}
    report, years = {}, []
    for name, (rr, base) in strategies.items():
        trades = rr["r"].trades
        dirs = np.array([t["dir"] for t in trades], int)
        per = period_of([t["entry_t"] for t in trades]) if trades else np.array([])
        report[name] = {}
        for prd in ("window", *(q for q, _ in PERIODS)):
            lo, hi = bounds(prd, end)
            in_p = base if prd == "window" else base & (per == prd)
            report[name][prd] = {side: strategy_figures(trades, rr["triples"], in_p & dm, rr["t15"], lo, hi, base & dm)
                                 for side, dm in (("all", dirs != 0), ("long", dirs == 1), ("short", dirs == -1))}
        y = per_year(trades, rr["triples"], base)
        y.insert(0, "strategy", name)
        years.append(y.reset_index(names="year"))

    # the gap filter
    per1 = period_of([t["entry_t"] for t in r1.trades])
    gap_filter = {}
    for prd in ("window", *(q for q, _ in PERIODS)):
        m = np.ones(len(ret1), bool) if prd == "window" else per1 == prd
        kept, skip = m & r1.mask, m & ~r1.mask
        gap_filter[prd] = {"kept": int(kept.sum()), "skipped": int(skip.sum()),
                           "share_of_s20_pnl_kept": float(ret1[kept].sum() / ret1[m].sum()) if ret1[m].sum() else None,
                           "skipped_mean": float(ret1[skip].mean()) if skip.any() else None,
                           "skipped_total": float(ret1[skip].sum())}

    # buy-and-hold, in full and scaled to S2-0's time in the market
    raw, swaps = runs["15m"]["d"]["raw"], runs["15m"]["d"]["swaps"]
    marks_all = session_marks(raw)
    bh = {}
    for prd in ("window", *(q for q, _ in PERIODS)):
        lo, hi = bounds(prd, end)
        total = float(buy_and_hold(raw, marks_all, swaps, lo, hi).sum())
        bh[prd] = {"total": total, **{f"scaled_S2-0 {tf}": scaled(total, report[f"S2-0 {tf}"][prd]["all"]["time_in_market"])
                                      for tf in ("15m", "1h")}}

    # years where USDJPY fell
    fy = falling_years(h["d"]["bars"].t, h["d"]["bars"].bid[:, 3], start)
    yr = pd.concat(years)
    falling = {int(y): {"first_close": float(row.first_close), "last_close": float(row.last_close),
                        **{n: {k: float(v) for k, v in yr[(yr["strategy"] == n) & (yr["year"] == y)]
                               [["total", "long", "short"]].iloc[0].items()} if ((yr["strategy"] == n) & (yr["year"] == y)).any()
                           else None for n in ("S2-0 15m", "S2-0 1h")}}
               for y, row in fy[fy["falling"]].iterrows()}

    result = header | {"family": fam, "extra_h2_from_2021_03_01": extra_h2, "reported": report,
                       "gap_filter": gap_filter, "buy_and_hold": bh, "falling_years": falling,
                       "years": {"first_last_close": {int(k): v for k, v in fy.to_dict("index").items()}}}
    (out / "results.json").write_text(json.dumps(result, indent=1, default=float) + "\n")
    yr.insert(0, "commit", head)
    yr.to_csv(out / "pnl_by_year.csv", index=False)
    for tf in ("15m", "1h"):
        rr = runs[tf]
        df = pd.DataFrame(rr["r"].trades)
        df.insert(0, "commit", head)
        df["period"] = period_of(df["entry_t"])
        df["gap"], df["S2-0G"] = rr["r"].gap, rr["r"].mask if tf == "1h" else False
        lr, sr = outcome_returns(rr["oc"])
        df["ret_long"], df["ret_short"] = lr, sr
        df.to_csv(out / f"trades_{tf}.csv", index=False)
        daily = pd.DataFrame({"S2-0": rr["triples"].series()}, index=rr["triples"].days)
        if tf == "1h":
            daily["S2-0G"] = rr["triples"].series(rr["r"].mask)
        daily.insert(0, "commit", head)
        daily.index.name = "session"
        daily.to_csv(out / f"daily_{tf}.csv")
    return result
