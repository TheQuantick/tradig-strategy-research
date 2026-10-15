"""Study pipeline: calibration (IS only), freeze check, OOS runs, controls and decision (design D5; tasks 7.2-8.4).

    uv run python -m engine.pipeline calibrate     # gap-off runs; writes only IS gaps and trade counts + min_gap.json
    uv run python -m engine.pipeline oos           # from a clean, committed tree: all versions, controls, decision.json

calibrate never writes an OOS metric: before the freeze only IS gaps, IS trade counts and min_gap exist.
oos refuses to start from a working tree with uncommitted changes under engine/ or data/manifest.json, and
records the commit in every output.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from engine import calibration as cal
from engine import decision as dec
from engine.bars import BAR_MS, PAIRS, TIMEFRAMES, aggregation_check, load_bars, load_swaps
from engine.execution import assert_no_look_ahead, run, tp_types
from engine.s3 import run_s3
from engine.swings import theta_series

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ("off", "on")


class DirtyTreeError(RuntimeError):
    pass


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def require_clean_tree() -> str:
    """The HEAD commit, after checking engine/ and the data manifest have no uncommitted changes."""
    dirty = git("status", "--porcelain", "--", "engine", "data/manifest.json", "openspec")
    if dirty:
        raise DirtyTreeError(f"uncommitted changes, refusing to run:\n{dirty}")
    return git("rev-parse", "HEAD")


def require_aggregation_checks(data_dir: Path = ROOT / "data", pairs=PAIRS) -> None:
    """Every pair's 1h and 4h bars must have passed the check against JForex's own candles (spec market-data)."""
    def ok(c):
        return c is not None and (c.get("passed") or c.get("status") == "not_checked")
    bad = [f"{p}_{tf}" for p in pairs for tf in ("1h", "4h") if not ok(aggregation_check(p, tf, data_dir))]
    if bad:
        raise RuntimeError(f"aggregation not checked or failed for {bad}; run java/tester/check-candles.sh")


def run_mode(pair: str, tf: str, mode: str, min_gap: float | None = None, data_dir: Path = ROOT / "data"):
    bars = load_bars(pair, tf, data_dir)
    swaps = load_swaps(pair, data_dir)
    res = run(bars, theta_series(bars.bid[:, 3]), swaps, bar_ms=BAR_MS[tf], mode=mode, min_gap=min_gap)
    assert_no_look_ahead(res)
    return bars, swaps, res


def calibrate(out_dir: Path, commit: str, pairs=PAIRS, timeframes=TIMEFRAMES) -> dict:
    require_aggregation_checks(pairs=pairs)
    rows = {}
    for pair in pairs:
        for tf in timeframes:
            _, _, res = run_mode(pair, tf, "trend")
            rows[(pair, tf)] = cal.calibrate(res.trades)
            print(f"{pair} {tf}: IS trades {rows[(pair, tf)]['n']} min_gap {rows[(pair, tf)]['min_gap']}")
    cal.write_min_gap(rows, out_dir / "min_gap.json", commit)
    return rows


def oos_trades(trades: list[dict]) -> list[dict]:
    return [tr for tr in trades if not cal.is_in_sample([tr["entry_t"]])[0]]


def oos(out_dir: Path, replications: int = dec.REPLICATIONS, pairs=PAIRS, timeframes=TIMEFRAMES) -> dict:
    commit = require_clean_tree()
    require_aggregation_checks(pairs=pairs)
    min_gap_path = out_dir / "min_gap.json"
    if git("status", "--porcelain", "--", str(min_gap_path.relative_to(ROOT))):
        raise DirtyTreeError(f"{min_gap_path} is not committed: record the freeze first")
    decision = {"commit": commit, "replications": replications, "pairs": {}}
    for pair in pairs:
        members, pvals = {}, {}
        for tf in timeframes:
            bars, swaps, none = run_mode(pair, tf, "none")
            _, _, off = run_mode(pair, tf, "trend")
            _, _, on = run_mode(pair, tf, "trend+gap", cal.read_min_gap(min_gap_path, pair, tf))
            conf = tp_types(none.turning_points, len(bars))
            s3 = run_s3(bars, none.turning_points, swaps, BAR_MS[tf])
            tf_dir = out_dir / "oos" / pair / tf
            tf_dir.mkdir(parents=True, exist_ok=True)
            for name, res in (("unfiltered", none), ("gap_off", off), ("gap_on", on)):
                pd.DataFrame(res.trades).assign(commit=commit).to_parquet(tf_dir / f"trades_{name}.parquet", index=False)
                pd.DataFrame(res.breakouts()).assign(commit=commit).to_parquet(tf_dir / f"breakouts_{name}.parquet", index=False)
            pd.DataFrame(s3).assign(commit=commit).to_parquet(tf_dir / "trades_swing_following.parquet", index=False)
            for version, res, pool in (("off", off, none), ("on", on, off)):
                key = f"{tf}_{version}"
                oos_tr, pool_oos = oos_trades(res.trades), oos_trades(pool.trades)
                rets = [tr["ret"] for tr in oos_tr]
                m = {"n": len(oos_tr), "net_mean": float(np.mean(rets)) if rets else None,
                     "outside_pool": dec.outside_pool(oos_tr, pool_oos), "p_rd": None, "p_rf": None, "reason": None}
                if oos_tr:
                    m["p_rd"] = dec.random_direction(bars, conf, oos_tr, swaps, BAR_MS[tf], replications)["p_rd"]
                    rf = dec.random_filter(rets, [tr["ret"] for tr in pool_oos], replications)
                    m["p_rf"], m["reason"] = rf["p_rf"], rf["reason"]
                else:
                    m["reason"] = "no OOS trades"
                m["p"] = None if m["p_rd"] is None or m["p_rf"] is None else max(m["p_rd"], m["p_rf"])
                members[key], pvals[key] = m, m["p"]
                print(f"{pair} {key}: n={m['n']} p={m['p']}")
        holm = dec.holm(pvals)
        for key, m in members.items():
            m["holm_pass"] = holm[key]
            m["label"] = dec.label(m["n"], m["net_mean"], holm[key])
        decision["pairs"][pair] = members
    (out_dir / "decision.json").write_text(json.dumps(decision, indent=1) + "\n")
    return decision


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("step", choices=("calibrate", "oos"))
    ap.add_argument("--out", type=Path, default=ROOT / "outputs")
    ap.add_argument("--replications", type=int, default=dec.REPLICATIONS)
    args = ap.parse_args(argv)
    if args.step == "calibrate":
        calibrate(args.out, git("rev-parse", "HEAD"))
    else:
        oos(args.out, args.replications)


if __name__ == "__main__":
    main()
