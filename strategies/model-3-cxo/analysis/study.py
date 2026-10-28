"""Run S1-modified, S3, the controls and the bootstrap on a set of pairs (tasks 8.3, 9.1).

For each pair and timeframe: S1-modified and S3 with costs and swaps, their daily
marked-to-market series over the trading sessions of the window, and the long and
short outcomes of every S1 entry (random-direction method B). For each timeframe,
pooled over the pairs: p_rd (method B), p_A (sign flip), the paired bootstrap
against S3 (p_S3mean, p_S3sharpe) and p_TF.

Seeds: base 20261007 (design D9); timeframe k of (15m, 1h, 4h, 1d) uses
base + 100 k for method B, + 1 for method A and + 2 for the bootstrap.

Run: uv run python -m analysis.study usdjpy        (development pair, task 8.3)
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.bootstrap import DayTrades, paired_bootstrap
from analysis.controls import PairData, precompute, random_direction_test, sign_flip_test
from analysis.decision import p_tf
from engine.bars import Bars, aggregate, filter_15m, load_15m, to_bars
from engine.costs import SwapTable, bar_session, daily_series, session_marks
from engine.execution import run_s1, study_start_ms, tp_types
from engine.s3 import run_s3
from engine.swaps import pip_size
from engine.swings import theta_series

TIMEFRAMES = ("15m", "1h", "4h", "1d")
BAR_MS = {"15m": 15 * 60_000, "1h": 3_600_000, "4h": 4 * 3_600_000, "1d": 86_400_000}
BASE_SEED = 20261007
STUDY_START_NY = "2014-01-01T00:00"
END_NY = "2026-09-30T17:00"
NY = "America/New_York"


def seeds(tf: str) -> dict[str, int]:
    k = TIMEFRAMES.index(tf)
    s = BASE_SEED + 100 * k
    return {"method_b": s, "method_a": s + 1, "bootstrap": s + 2}


def end_ms(end_ny: str = END_NY) -> int:
    return pd.Timestamp(end_ny, tz=NY).value // 1_000_000


@dataclass
class PairRun:
    pair: str
    tf: str
    s1: list[dict]
    s3: list[dict]
    daily_s1: pd.Series
    daily_s3: pd.Series
    pair_data: PairData


def run_pair(pair: str, tf: str, data: Path = Path("data"), study_start_ny: str = STUDY_START_NY,
             end_ny: str = END_NY) -> PairRun:
    raw = filter_15m(load_15m(pair, data))
    cut = end_ms(end_ny)
    raw = raw[raw["time_ms"] < cut].reset_index(drop=True)
    b = to_bars(aggregate(raw, tf))
    swaps = SwapTable.from_frame(pd.read_parquet(data / "swaps" / f"{pair}_swaps.parquet"), pip_size(pair))
    theta = theta_series(b.bid[:, 3])
    res = run_s1(b, theta, swaps, bar_ms=BAR_MS[tf], study_start_ny=study_start_ny)
    s3 = run_s3(b, res.turning_points, swaps, bar_ms=BAR_MS[tf], study_start_ny=study_start_ny)
    marks = session_marks(raw)
    start_session = pd.Timestamp(bar_session([study_start_ms(study_start_ny)])[0])
    marks = marks[marks.index >= start_session]
    s1 = [dict(tr, pair=pair) for tr in res.trades]
    s3 = [dict(tr, pair=pair) for tr in s3]
    return PairRun(pair, tf, s1, s3, daily_series(s1, marks, swaps), daily_series(s3, marks, swaps),
                   PairData(b, tp_types(res.turning_points, len(b)), swaps, BAR_MS[tf]))


def entry_days(trades: list[dict]) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(bar_session([t["entry_t"] for t in trades]).astype("datetime64[ns]"))


def pooled_tests(runs: list[PairRun], tf: str, n_rep: int = 10_000, n_boot: int = 10_000) -> dict:
    """The three decision tests and the sign-flip cross-check, pooled over the runs' pairs."""
    sd = seeds(tf)
    s1 = [t for r in runs for t in r.s1]
    s3 = [t for r in runs for t in r.s3]
    rets = np.array([t["ret"] for t in s1])
    observed = float(rets.mean()) if len(rets) else float("nan")
    out, names = precompute(s1, {r.pair: r.pair_data for r in runs})
    p_rd, rd_stats = random_direction_test(out, observed, n_rep, sd["method_b"])
    p_a, _ = sign_flip_test([t["gross"] for t in s1], [t["swap"] for t in s1], n_rep, sd["method_a"])
    days = runs[0].daily_s1.index
    for r in runs[1:]:
        days = days.union(r.daily_s1.index)
    d1 = sum(r.daily_s1.reindex(days, fill_value=0.0) for r in runs)
    d3 = sum(r.daily_s3.reindex(days, fill_value=0.0) for r in runs)
    t1 = DayTrades.build(days, entry_days(s1), [t["ret"] for t in s1])
    t3 = DayTrades.build(days, entry_days(s3), [t["ret"] for t in s3])
    boot = paired_bootstrap(days, d1.to_numpy(), d3.to_numpy(), t1, t3, tf, n_boot, sd["bootstrap"])
    return {
        "timeframe": tf, "pairs": [r.pair for r in runs], "seeds": sd,
        "n_s1": len(s1), "n_s3": len(s3), "mean_s1": observed,
        "mean_s3": float(np.mean([t["ret"] for t in s3])) if s3 else float("nan"),
        "sd_s1": float(np.std(rets, ddof=1)) if len(rets) > 1 else float("nan"),
        "p_rd": p_rd, "rd_null_mean": float(np.nanmean(rd_stats)),
        "p_A": p_a, "p_S3mean": boot["p_S3mean"], "p_S3sharpe": boot["p_S3sharpe"],
        "p_TF": p_tf(p_rd, boot["p_S3mean"], boot["p_S3sharpe"]),
        "sharpe_diff": boot["observed_sharpe_diff"], "mean_diff": boot["observed_mean_diff"],
        "mean_block_days": boot["mean_block"], "annualisation": boot["annualisation"],
        "n_days": len(days),
        "long": {"n": int(sum(t["dir"] == 1 for t in s1)), "mean": float(np.mean([t["ret"] for t in s1 if t["dir"] == 1])) if any(t["dir"] == 1 for t in s1) else None},
        "short": {"n": int(sum(t["dir"] == -1 for t in s1)), "mean": float(np.mean([t["ret"] for t in s1 if t["dir"] == -1])) if any(t["dir"] == -1 for t in s1) else None},
        "closed_at_end": int(sum(t["exit_reason"] == "end_of_data" for t in s1)),
    }


def write_outputs(out_dir: Path, tf: str, runs: list[PairRun], tests: dict, header: dict) -> None:
    d = out_dir / tf
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([t for r in runs for t in r.s1]).to_csv(d / "s1_trades.csv", index=False)
    pd.DataFrame([t for r in runs for t in r.s3]).to_csv(d / "s3_trades.csv", index=False)
    daily = pd.DataFrame({f"{r.pair}_s1": r.daily_s1 for r in runs} | {f"{r.pair}_s3": r.daily_s3 for r in runs})
    daily.index.name = "session"
    daily.to_csv(d / "daily.csv")
    (d / "tests.json").write_text(json.dumps(header | tests, indent=1, default=float) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=["usdjpy"])
    ap.add_argument("--n-rep", type=int, default=10_000)
    ap.add_argument("--out", type=Path, default=Path("outputs/usdjpy"))
    args = ap.parse_args(argv)
    header = {"note": "USDJPY is the development pair, reported on its own; it never enters the GO decision.",
              "study_start_ny": STUDY_START_NY, "end_ny": END_NY}
    for tf in TIMEFRAMES:
        run = run_pair("USDJPY", tf)
        tests = pooled_tests([run], tf, args.n_rep, args.n_rep)
        write_outputs(args.out, tf, [run], tests, header)
        print(f"USDJPY {tf}: S1 {tests['n_s1']} trades mean {tests['mean_s1']:+.5f}, S3 {tests['n_s3']} mean {tests['mean_s3']:+.5f}; "
              f"p_rd {tests['p_rd']:.4f} p_A {tests['p_A']:.4f} p_S3mean {tests['p_S3mean']:.4f} p_S3sharpe {tests['p_S3sharpe']:.4f} p_TF {tests['p_TF']:.4f}")


if __name__ == "__main__":
    main()
