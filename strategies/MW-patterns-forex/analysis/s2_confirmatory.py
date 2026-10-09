"""The S2 confirmatory run (spec s2-go-decision, s2-reference-validation "Freeze"; design D9; task 8.2).

Run once, from the frozen commit:  uv run python -m analysis.s2_confirmatory

1. Before reading any pooled pair's bars: refuse unless the git tag mw-s2-freeze exists, HEAD is that commit
   (or --after-freeze is given, with every change logged in docs/deviations-s2.md), and the strategy folder has no
   uncommitted changes.
2. S2-0, S2-A and S2-B on the ten pooled pairs (all except USDJPY) x four timeframes, entries from 2014-01-01 to
   the end date. Per timeframe: p_sharpe and p_rf for S2-A (and for S2-B, reported only), p, the matched momentum
   control, per-pair tests with Holm across the ten pairs, and the extra figures. Then Holm across 15m, 1h and 4h,
   the GO rule for S2-A and the power statement. 1d and S2-B never enter the decision.
3. Every output carries the freeze hash.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from analysis.s2_decision import ALL_TIMEFRAMES
from analysis.s2_study import DEV_PAIR, FREEZE_TAG, decide, run_pair, timeframe_tests, write_outputs
from analysis.study import END_NY, STUDY_START_NY
from engine.build_bars import PAIRS

POOLED = tuple(p for p in PAIRS if p != DEV_PAIR)
STRATEGY_DIR = Path(__file__).resolve().parents[1]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=STRATEGY_DIR, check=True, capture_output=True, text=True).stdout.strip()


def freeze_check(after_freeze: bool) -> dict:
    """The freeze conditions; exits before any pooled data is read if one fails."""
    try:
        tag = git("rev-list", "-n", "1", FREEZE_TAG)
    except subprocess.CalledProcessError:
        sys.exit(f"REFUSED: git tag {FREEZE_TAG} does not exist; freeze first (task 8.1)")
    dirty = git("status", "--porcelain", "--", ".")
    if dirty:
        sys.exit("REFUSED: uncommitted changes in the strategy folder:\n" + dirty)
    head = git("rev-parse", "HEAD")
    if head != tag and not after_freeze:
        sys.exit(f"REFUSED: HEAD {head[:12]} is not the freeze commit {tag[:12]}; "
                 "log every change in docs/deviations-s2.md and pass --after-freeze")
    return {"freeze_tag": FREEZE_TAG, "freeze_hash": tag, "head": head}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--after-freeze", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("outputs/s2/confirmatory"))
    ap.add_argument("--n-rep", type=int, default=10_000)
    args = ap.parse_args(argv)
    stamp = freeze_check(args.after_freeze)  # nothing pooled is read before this passes
    header = stamp | {"pairs": list(POOLED), "study_start_ny": STUDY_START_NY, "end_ny": END_NY, "n_rep": args.n_rep,
                      "note": "S2-A on 15m, 1h and 4h decides; 1d and S2-B are extra results."}
    tests = {}
    for tf in ALL_TIMEFRAMES:
        items = [run_pair(p, tf) for p in POOLED]
        t, pool = timeframe_tests(items, tf, args.n_rep, per_pair=True)
        write_outputs(args.out, tf, items, pool, t, header)
        tests[tf] = t
        a = t["S2-A"]
        print(f"{tf}: S2-0 {t['versions']['S2-0']['n']} S2-A {t['versions']['S2-A']['n']} S2-B {t['versions']['S2-B']['n']}"
              f" | p_sharpe {a['p_sharpe']:.4f} p_rf {a['p_rf']:.4f} p {a['p']:.4f}", flush=True)
    dec = decide(tests)
    (args.out / "decision.json").write_text(json.dumps(header | {"decision": dec}, indent=1, default=float) + "\n")
    for tf, d in dec.items():
        print(f"{tf}: p {d['p']:.4f} threshold {d['threshold']:.4f} mean {d['mean']:.6f} -> {'GO' if d['go'] else 'NO-GO'}")


if __name__ == "__main__":
    main()
