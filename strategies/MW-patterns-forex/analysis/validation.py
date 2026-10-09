"""Python against the Java reference, event log by event log (spec reference-validation; tasks 7.1, 7.2).

Run:
  uv run python -m analysis.validation trades USDJPY 4h 2019-01-01T00:00 2020-12-31T17:00 outputs/validation/java.jsonl
  uv run python -m analysis.validation bars USDJPY 4h outputs/validation/java_bars_4h.csv

`trades` runs the Python engine on the same window and compares the turning points, setup events and
trades with the Java log: identical bars, kinds, reasons and ids; fill prices within 0.1 pip; returns
within 1e-8. `bars` compares Python's aggregated bars with the Java reference's dump.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import Bars, aggregate, filter_15m, load_15m, to_bars
from engine.costs import SwapTable
from engine.execution import run_s1
from engine.swaps import pip_size
from engine.swings import theta_series

BAR_MS = {"15m": 15 * 60_000, "1h": 3_600_000, "4h": 4 * 3_600_000, "1d": 86_400_000}
NY = "America/New_York"


def ny_ms(local: str) -> int:
    return pd.Timestamp(local, tz=NY).value // 1_000_000


def python_run(pair: str, tf: str, study_start_ny: str, end_ny: str, data: Path = Path("data")):
    b = to_bars(aggregate(filter_15m(load_15m(pair, data)), tf))
    keep = b.t < ny_ms(end_ny)
    b = Bars(t=b.t[keep], bid=b.bid[keep], ask=b.ask[keep])
    swaps = SwapTable.from_frame(pd.read_parquet(data / "swaps" / f"{pair}_swaps.parquet"), pip_size(pair))
    return run_s1(b, theta_series(b.bid[:, 3]), swaps, bar_ms=BAR_MS[tf], study_start_ny=study_start_ny)


def compare_events(py_events: list[dict], java_events: list[dict], pip: float) -> list[str]:
    """Differences between the two logs (empty if they agree)."""
    problems = []
    for kind in ("tp", "setup", "trade"):
        a = [e for e in py_events if e["ev"] == kind]
        b = [e for e in java_events if e["ev"] == kind]
        if len(a) != len(b):
            problems.append(f"{kind}: python {len(a)} java {len(b)}")
        for k, (x, y) in enumerate(zip(a, b)):
            for key in x:
                if key == "ev":
                    continue
                vx, vy = x[key], y.get(key)
                if key in ("entry_fill", "exit_fill", "price", "neckline", "stop"):
                    ok = vy is not None and abs(vx - vy) <= 0.1 * pip
                elif key in ("ret", "gross", "swap"):
                    ok = vy is not None and abs(vx - vy) <= 1e-8
                else:
                    ok = vx == vy
                if not ok:
                    problems.append(f"{kind} {k} {key}: python {vx} java {vy}")
                    break
            if len(problems) > 20:
                return problems
    return problems


def compare_bars(pair: str, tf: str, java_csv: Path, data: Path = Path("data")) -> list[str]:
    py = aggregate(filter_15m(load_15m(pair, data)), tf).reset_index(drop=True)
    jv = pd.read_csv(java_csv)
    problems = []
    if len(py) != len(jv):
        problems.append(f"bars: python {len(py)} java {len(jv)}")
    n = min(len(py), len(jv))
    if not np.array_equal(py["time_ms"].to_numpy()[:n], jv["time_ms"].to_numpy()[:n]):
        i = int(np.flatnonzero(py["time_ms"].to_numpy()[:n] != jv["time_ms"].to_numpy()[:n])[0])
        problems.append(f"first time difference at bar {i}: python {py['time_ms'][i]} java {jv['time_ms'][i]}")
    for c in ("bid_open", "bid_high", "bid_low", "bid_close", "ask_open", "ask_high", "ask_low", "ask_close"):
        d = py[c].to_numpy()[:n] != jv[c].to_numpy()[:n]
        if d.any():
            problems.append(f"{c}: {int(d.sum())} bars differ, first at {int(np.flatnonzero(d)[0])}")
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trades")
    for a in ("pair", "tf", "study_start_ny", "end_ny", "java_log"):
        t.add_argument(a)
    t.add_argument("--python-log")
    b = sub.add_parser("bars")
    for a in ("pair", "tf", "java_csv"):
        b.add_argument(a)
    args = ap.parse_args(argv)
    if args.cmd == "trades":
        res = python_run(args.pair, args.tf, args.study_start_ny, args.end_ny)
        if args.python_log:
            Path(args.python_log).write_text("".join(json.dumps(e) + "\n" for e in res.events))
        java = [json.loads(line) for line in Path(args.java_log).read_text().splitlines() if line.strip()]
        problems = compare_events(res.events, java, pip_size(args.pair))
        print(f"{args.pair} {args.tf}: python {len(res.trades)} trades, {len(res.turning_points)} turning points; "
              f"{'MATCH' if not problems else 'MISMATCH'}")
    else:
        problems = compare_bars(args.pair, args.tf, Path(args.java_csv))
        print(f"{args.pair} {args.tf} bars: {'IDENTICAL' if not problems else 'DIFFERENT'}")
    for p in problems:
        print("  " + p)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
