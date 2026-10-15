"""Compare JForex's own 1h and 4h candles with the aggregated bar files (spec market-data; task 2.7).

    uv run python -m engine.check_aggregation --from '2016-02-01 00:00' --to '2016-04-01 00:00' [PAIR ...]

Reads outputs/aggregation-check/{PAIR}_{1h|4h}.csv (written by java/jforex/CandleExporter.java) and the bar
files of data/bars. Over the valid candles of the window (bid and ask volume > 0), every bar must be present on
both sides and match on bid and ask open, high, low and close exactly. The result of each pair is recorded in
data/manifest.json under aggregation_checks; a failed pair is blocked by engine.bars.load_bars.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from engine.bars import PAIRS, load_raw, sha256, valid_bars

PRICES = [f"{s}_{k}" for s in ("bid", "ask") for k in ("open", "high", "low", "close")]


def compare(jforex: pd.DataFrame, ours: pd.DataFrame, start_ms: int, end_ms: int) -> dict:
    jf, _ = valid_bars(jforex[(jforex.time_ms >= start_ms) & (jforex.time_ms < end_ms)].reset_index(drop=True))
    us = ours[(ours.time_ms >= start_ms) & (ours.time_ms < end_ms)].reset_index(drop=True)
    m = jf.merge(us, on="time_ms", how="outer", suffixes=("_jf", "_us"), indicator=True)
    one_side = m[m["_merge"] != "both"]
    both = m[m["_merge"] == "both"]
    diffs = []
    for c in PRICES:
        bad = both[both[f"{c}_jf"] != both[f"{c}_us"]]
        diffs += [f"{c} at {pd.Timestamp(int(t), unit='ms', tz='UTC').isoformat()}" for t in bad["time_ms"].head(5)]
    return {"jforex_valid": len(jf), "aggregated": len(us), "one_side_only": len(one_side),
            "price_mismatches": len(diffs), "examples": diffs[:5] + [f"only in {r['_merge']} at {int(r['time_ms'])}" for _, r in one_side.head(3).iterrows()],
            "passed": len(one_side) == 0 and not diffs}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    ap.add_argument("--from", dest="start", required=True)
    ap.add_argument("--to", dest="end", required=True)
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--exports", type=Path, default=Path("outputs/aggregation-check"))
    args = ap.parse_args(argv)
    start = pd.Timestamp(args.start, tz="UTC").value // 1_000_000
    end = pd.Timestamp(args.end, tz="UTC").value // 1_000_000
    manifest_path = args.data / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    checks = manifest.setdefault("aggregation_checks", {})
    failed = []
    for pair in args.pairs:
        for tf in ("1h", "4h"):
            path = args.exports / f"{pair}_{tf}.csv"
            if not path.exists():
                res = {"passed": False, "examples": [f"missing export {path}"]}
            else:
                res = compare(pd.read_csv(path), load_raw(pair, tf, args.data), start, end)
                res["export_sha256"] = sha256(path)
            res["window_utc"] = [args.start, args.end]
            res["status"] = "passed" if res["passed"] else "failed"
            checks[f"{pair}_{tf}"] = res
            print(f"{pair} {tf}: {'pass' if res['passed'] else 'FAIL'} "
                  f"({res.get('jforex_valid')} JForex valid, {res.get('aggregated')} aggregated) {res['examples'][:2]}")
            if not res["passed"]:
                failed.append(f"{pair}_{tf}")
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    if failed:
        raise SystemExit(f"aggregation check failed: {failed}")


if __name__ == "__main__":
    main()
