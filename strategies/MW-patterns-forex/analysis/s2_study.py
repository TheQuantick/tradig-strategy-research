"""Run S2-0, S2-A, S2-B, the controls and the statistics on a set of pairs (tasks 7.3, 8.2; spec s2-go-decision).

For each pair and timeframe: the breakouts (frozen S1 engine), the three versions, every S2-0 trade with its
version masks and momentum score, and its per-trade daily triples. For each timeframe, pooled over the pairs:
p_sharpe (S2-A vs S2-0), p_rf, p, the same two tests for S2-B, the matched momentum control, per-pair tests,
and the extra figures of spec s2-go-decision.

Guard: before the tag mw-s2-freeze exists, only USDJPY may be run.

Run: uv run python -m analysis.s2_study usdjpy        (development pair, task 7.3)
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.decision import holm
from analysis.s2_controls import Pool, momentum_control, momentum_scores, random_filter
from analysis.s2_decision import (ALL_TIMEFRAMES, VERDICT_TIMEFRAMES, go_decision, p_value, paired_sharpe, pair_seed,
                                  power_statement, seeds)
from analysis.study import BAR_MS, END_NY, STUDY_START_NY, end_ms
from engine.bars import aggregate, filter_15m, load_15m, to_bars
from engine.costs import SwapTable, bar_session, session_marks
from engine.execution import study_start_ms
from engine.s2 import VERSIONS, Params, price_scale, run_s2
from engine.s2_daily import DailyTriples
from engine.s2_signals import breakouts
from engine.swaps import pip_size
from engine.swings import sigma_series

FREEZE_TAG = "mw-s2-freeze"
DEV_PAIR = "USDJPY"


class PreFreezeError(RuntimeError):
    pass


def frozen() -> bool:
    out = subprocess.run(["git", "tag", "-l", FREEZE_TAG], capture_output=True, text=True, check=True).stdout
    return out.strip() == FREEZE_TAG


def guard(pair: str) -> None:
    if pair != DEV_PAIR and not frozen():
        raise PreFreezeError(f"{pair}: S2 may run on {DEV_PAIR} only before the tag {FREEZE_TAG} exists")


def run_pair(pair: str, tf: str, data: Path = Path("data"), study_start_ny: str = STUDY_START_NY,
             end_ny: str = END_NY) -> dict:
    guard(pair)
    raw = filter_15m(load_15m(pair, data))
    raw = raw[raw["time_ms"] < end_ms(end_ny)].reset_index(drop=True)
    b = to_bars(aggregate(raw, tf))
    swaps = SwapTable.from_frame(pd.read_parquet(data / "swaps" / f"{pair}_swaps.parquet"), pip_size(pair))
    close = b.bid[:, 3]
    sigma = sigma_series(close)
    brk, _ = breakouts(b, 5.0 * sigma, label=f"{pair} {tf}")
    run = run_s2(b, brk, Params(price_scale=price_scale(pair), study_start_ny=study_start_ny), swaps, BAR_MS[tf])
    marks = session_marks(raw)
    marks = marks[marks.index >= pd.Timestamp(bar_session([study_start_ms(study_start_ny)])[0])]
    trades = run.trades
    cb = np.array([t["cross_bar"] for t in trades], dtype=int)
    dirs = np.array([t["dir"] for t in trades], dtype=int)
    counted = [c for c in run.cross if c["counted"] and c["t"] >= study_start_ms(study_start_ny)]
    return {"pair": pair, "tf": tf, "trades": trades, "masks": run.masks,
            "triples": DailyTriples.build(trades, marks, swaps),
            "score": momentum_scores(close, sigma, cb, dirs) if len(trades) else np.zeros(0),
            "n_breakouts": int((brk != 0).sum()), "n_counted": len(counted),
            "n_recross": int(sum(not c["counted"] for c in run.cross))}


def _mean(x) -> float | None:
    x = np.asarray(x, float)
    return float(x.mean()) if len(x) else None


def version_figures(pool: Pool, v: str) -> dict:
    m = pool.masks[v]
    r = pool.ret
    in_market = len(np.unique(pool.pair[pool.trade[m[pool.trade]]] * len(pool.days) + pool.day[m[pool.trade]]))
    return {"n": int(m.sum()), "mean": _mean(r[m]), "sharpe": pool.sharpe(m),
            "share_accepted": float(m.mean()) if len(m) else None,
            "mean_rejected": _mean(r[~m]), "n_rejected": int((~m).sum()),
            "time_in_market": in_market / (len(pool.pairs) * len(pool.days)),
            "long": {"n": int((m & (pool.dirs == 1)).sum()), "mean": _mean(r[m & (pool.dirs == 1)])},
            "short": {"n": int((m & (pool.dirs == -1)).sum()), "mean": _mean(r[m & (pool.dirs == -1)])}}


def timeframe_tests(items: list[dict], tf: str, n_rep: int = 10_000, per_pair: bool = True) -> dict:
    sd = seeds(tf)
    pool = Pool.build(items)
    d = {v: pool.series(pool.masks[v]) for v in VERSIONS}
    out = {"timeframe": tf, "pairs": pool.pairs, "seeds": sd, "n_days": len(pool.days), "annualisation": pool.ann,
           "versions": {v: version_figures(pool, v) for v in VERSIONS}}
    for v, key in (("S2-A", "random_filter_S2-A"), ("S2-B", "random_filter_S2-B")):
        boot = paired_sharpe(d[v], d["S2-0"], pool.ann, tf, n_rep, sd["bootstrap"])
        rf = random_filter(pool, v, n_rep, sd[key])
        out[v] = {"p_sharpe": boot["p_sharpe"], "observed_sharpe_diff": boot["observed_sharpe_diff"], "se": boot["se"],
                  "mean_block_days": boot["mean_block"], "p_rf": rf["p_rf"], "rf_null_mean": rf["null_mean"],
                  "rf_null_sd": rf["null_sd"], "p": p_value(boot["p_sharpe"], rf["p_rf"])}
    mc = momentum_control(pool, "S2-A")
    out["momentum_control"] = {k: v for k, v in mc.items() if k != "mask"}
    out["momentum_control"]["s2a_beats_control"] = bool(mc["version_sharpe"] > mc["sharpe"])
    out["closed_at_end"] = {v: int(sum(1 for it in items for t, m in zip(it["trades"], it["masks"][v])
                                       if m and t["exit_reason"] == "end_of_data")) for v in VERSIONS}
    out["counts"] = {it["pair"]: {"breakouts": it["n_breakouts"], "counted_crossovers": it["n_counted"],
                                  "recrosses": it["n_recross"]} for it in items}
    if per_pair and len(items) > 1:
        pp = {}
        for j, it in enumerate(items):
            sub = Pool.build([it])
            a0 = {v: sub.series(sub.masks[v]) for v in ("S2-A", "S2-0")}
            boot = paired_sharpe(a0["S2-A"], a0["S2-0"], sub.ann, tf, n_rep, pair_seed(sd["bootstrap"], j))
            rf = random_filter(sub, "S2-A", n_rep, pair_seed(sd["random_filter_S2-A"], j))
            pp[it["pair"]] = {"p_sharpe": boot["p_sharpe"], "p_rf": rf["p_rf"], "p": p_value(boot["p_sharpe"], rf["p_rf"]),
                              "n": int(sub.masks["S2-A"].sum()), "mean": _mean(sub.ret[sub.masks["S2-A"]])}
        h = holm({k: v["p"] for k, v in pp.items()})
        out["per_pair"] = {k: v | {"holm_threshold": h[k]["threshold"], "holm_passed": h[k]["passed"]} for k, v in pp.items()}
    return out, pool


def decide(tests: dict[str, dict]) -> dict:
    """GO table over the verdict timeframes, with the power statement."""
    p = {tf: tests[tf]["S2-A"]["p"] for tf in VERDICT_TIMEFRAMES}
    mean = {tf: tests[tf]["versions"]["S2-A"]["mean"] for tf in VERDICT_TIMEFRAMES}
    mean = {tf: (m if m is not None else float("-inf")) for tf, m in mean.items()}
    dec = go_decision(p, mean)
    pw = power_statement({tf: tests[tf]["S2-A"]["se"] for tf in VERDICT_TIMEFRAMES}, dec)
    return {tf: dec[tf] | {"power": pw[tf]} for tf in VERDICT_TIMEFRAMES}


def write_outputs(out_dir: Path, tf: str, items: list[dict], pool: Pool, tests: dict, header: dict) -> None:
    d = out_dir / tf
    d.mkdir(parents=True, exist_ok=True)
    rows = []
    for it in items:
        for k, t in enumerate(it["trades"]):
            rows.append({"pair": it["pair"], **{x: t[x] for x in ("dir", "cross_bar", "entry_bar", "entry_t", "entry_fill",
                         "stop", "exit_bar", "exit_t", "exit_fill", "exit_reason", "gross", "swap", "ret")},
                         **{v: bool(it["masks"][v][k]) for v in VERSIONS}, "score": float(it["score"][k])})
    df = pd.DataFrame(rows)
    if len(df):
        from analysis.s2_controls import momentum_mask
        df["momentum"] = momentum_mask(pool, "S2-A")
    df.to_csv(d / "trades.csv", index=False)
    daily = pd.DataFrame({f"{v}": pool.series(pool.masks[v]) for v in VERSIONS}, index=pool.days)
    for p, name in enumerate(pool.pairs):
        sub = pool.pair == p
        for v in VERSIONS:
            daily[f"{name}_{v}"] = pool.series(pool.masks[v] & sub)
    daily.index.name = "session"
    daily.to_csv(d / "daily.csv")
    (d / "tests.json").write_text(json.dumps(header | tests, indent=1, default=float) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=["usdjpy"])
    ap.add_argument("--n-rep", type=int, default=10_000)
    ap.add_argument("--out", type=Path, default=Path("outputs/s2/usdjpy"))
    args = ap.parse_args(argv)
    header = {"note": "USDJPY is the development pair, reported on its own; it never enters the GO decision.",
              "study_start_ny": STUDY_START_NY, "end_ny": END_NY}
    all_tests = {}
    for tf in ALL_TIMEFRAMES:
        items = [run_pair(DEV_PAIR, tf)]
        tests, pool = timeframe_tests(items, tf, args.n_rep)
        write_outputs(args.out, tf, items, pool, tests, header)
        all_tests[tf] = tests
        a = tests["S2-A"]
        print(f"{tf}: S2-0 {tests['versions']['S2-0']['n']} S2-A {tests['versions']['S2-A']['n']} "
              f"S2-B {tests['versions']['S2-B']['n']} | p_sharpe {a['p_sharpe']:.4f} p_rf {a['p_rf']:.4f} p {a['p']:.4f}")
    dec = decide(all_tests)
    (args.out / "decision.json").write_text(json.dumps(header | {"decision": dec}, indent=1, default=float) + "\n")


if __name__ == "__main__":
    main()
