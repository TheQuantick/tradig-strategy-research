"""The confirmatory run (spec go-decision, reference-validation "Freeze"; design D9; task 9.1).

Run once, from the frozen commit:  uv run python -m analysis.confirmatory

1. Before reading any pooled pair's bars: refuse unless the git tag mw-s1-freeze exists, HEAD is that
   commit (or --after-freeze is given, with every change logged in docs/deviations.md), and the
   strategy folder has no uncommitted changes.
2. S1-modified and S3 on the ten pooled pairs (all except USDJPY) x four timeframes, entries from
   2014-01-01 to the end date; then, per timeframe, random direction (method B), sign flip (method A),
   the paired bootstrap against S3 and p_TF; Holm across the timeframes, the GO rule and the power
   statement; per-pair random-direction p-values with Holm across the ten pairs, and long/short results.
3. Every output carries the freeze hash.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.controls import precompute, random_direction_test
from analysis.decision import go_decision, holm, power_statement
from analysis.study import BASE_SEED, END_NY, STUDY_START_NY, TIMEFRAMES, pooled_tests, run_pair
from engine.build_bars import PAIRS

FREEZE_TAG = "mw-s1-freeze"
POOLED = tuple(p for p in PAIRS if p != "USDJPY")
STRATEGY_DIR = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=STRATEGY_DIR, check=True, capture_output=True, text=True).stdout.strip()


def freeze_check(after_freeze: bool) -> dict:
    """The freeze conditions; exits before any pooled data is read if one fails."""
    try:
        tag = git("rev-list", "-n", "1", FREEZE_TAG)
    except subprocess.CalledProcessError:
        sys.exit(f"REFUSED: git tag {FREEZE_TAG} does not exist; freeze first (task 8.4)")
    dirty = git("status", "--porcelain", "--", ".")
    if dirty:
        sys.exit("REFUSED: uncommitted changes in the strategy folder:\n" + dirty)
    head = git("rev-parse", "HEAD")
    if head != tag and not after_freeze:
        sys.exit(f"REFUSED: HEAD {head[:12]} is not the freeze commit {tag[:12]}; "
                 "log every change in docs/deviations.md and pass --after-freeze")
    return {"freeze_tag": FREEZE_TAG, "freeze_hash": tag, "head": head}


def per_pair_secondaries(runs, tf: str, n_rep: int, seed: int) -> dict:
    """Random-direction p per pair (method B on that pair alone) with Holm across the ten pairs."""
    p, rows = {}, {}
    for k, r in enumerate(runs):
        rets = [t["ret"] for t in r.s1]
        if not rets:
            continue
        out, _ = precompute(r.s1, {r.pair: r.pair_data})
        p_rd, _ = random_direction_test(out, float(np.mean(rets)), n_rep, seed + 1000 + k)
        p[r.pair] = p_rd
        rows[r.pair] = {"n": len(rets), "mean": float(np.mean(rets)), "p_rd": p_rd,
                        "n_s3": len(r.s3), "mean_s3": float(np.mean([t["ret"] for t in r.s3])) if r.s3 else None}
    h = holm(p) if p else {}
    for pair in rows:
        rows[pair] |= {"holm_threshold": h[pair]["threshold"], "holm_passed": h[pair]["passed"]}
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--after-freeze", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("outputs/confirmatory"))
    ap.add_argument("--n-rep", type=int, default=10_000)
    args = ap.parse_args(argv)
    stamp = freeze_check(args.after_freeze)  # nothing pooled is read before this passes
    print(f"FREEZE {stamp['freeze_hash']} HEAD {stamp['head']}")
    header = stamp | {"study_start_ny": STUDY_START_NY, "end_ny": END_NY, "pairs": list(POOLED),
                      "base_seed": BASE_SEED, "n_replications": args.n_rep, "n_resamples": args.n_rep}

    tests, trade_rets = {}, {}
    for tf in TIMEFRAMES:
        runs = [run_pair(pair, tf) for pair in POOLED]
        t = pooled_tests(runs, tf, args.n_rep, args.n_rep)
        t["per_pair"] = per_pair_secondaries(runs, tf, args.n_rep, t["seeds"]["method_b"])
        tests[tf] = t
        trade_rets[tf] = np.array([tr["ret"] for r in runs for tr in r.s1])
        d = args.out / tf
        d.mkdir(parents=True, exist_ok=True)
        for name, rows in (("s1_trades", [tr for r in runs for tr in r.s1]), ("s3_trades", [tr for r in runs for tr in r.s3])):
            pd.DataFrame(rows).assign(freeze=stamp["freeze_hash"]).to_csv(d / f"{name}.csv", index=False)
        daily = pd.DataFrame({f"{r.pair}_s1": r.daily_s1 for r in runs} | {f"{r.pair}_s3": r.daily_s3 for r in runs})
        daily.index.name = "session"
        daily.assign(freeze=stamp["freeze_hash"]).to_csv(d / "daily.csv")
        (d / "tests.json").write_text(json.dumps(header | t, indent=1, default=float) + "\n")
        print(f"{tf}: S1 {t['n_s1']} trades mean {t['mean_s1']:+.6f}; p_rd {t['p_rd']:.4f} p_S3mean {t['p_S3mean']:.4f} "
              f"p_S3sharpe {t['p_S3sharpe']:.4f} p_TF {t['p_TF']:.4f} (p_A {t['p_A']:.4f})")

    decision = go_decision({tf: tests[tf]["p_TF"] for tf in TIMEFRAMES}, {tf: tests[tf]["mean_s1"] for tf in TIMEFRAMES})
    power = power_statement(trade_rets, decision)
    flags = {tf: tests[tf]["p_A"] < decision[tf]["threshold"] <= tests[tf]["p_rd"] for tf in TIMEFRAMES}
    result = header | {"decision": decision, "power": power, "sign_flip_rejects_but_random_direction_does_not": flags}
    (args.out / "decision.json").write_text(json.dumps(result, indent=1, default=float) + "\n")
    for tf in TIMEFRAMES:
        d = decision[tf]
        print(f"{tf}: p_TF {d['p']:.4f} threshold {d['threshold']:.4f} mean {d['mean']:+.6f} -> {'GO' if d['go'] else 'NO-GO'}; "
              f"MDE {power[tf]['mde_at_threshold']:.5f}")


if __name__ == "__main__":
    main()
