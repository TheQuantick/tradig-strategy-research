"""S2: Python against the Java reference, event log by event log (spec s2-reference-validation; tasks 6.1, 6.2).

Run:
  java/tester/ref-s2.sh run /media/mchiuminatto/sdisk/dukascopy USDJPY 4h data/swaps/USDJPY_swaps.csv \
      2015-01-01T00:00 2020-12-31T17:00 outputs/s2/validation/java_USDJPY_4h_2015_2020.jsonl
  uv run python -m analysis.s2_validation trades USDJPY 4h 2015-01-01T00:00 2020-12-31T17:00 \
      outputs/s2/validation/java_USDJPY_4h_2015_2020.jsonl --python-log outputs/s2/validation/python_USDJPY_4h_2015_2020.jsonl
  uv run python -m analysis.s2_validation ticks outputs/s2/validation/ticks_USDJPY_4h_S2-A_2015_2020.jsonl ...

`trades` runs the Python engine on the same window (indicators from the first bar, entries from the sample start,
last bar before the end) and compares breakouts, crossovers (counted flag and the three decisions) and the trades of
S2-0, S2-A and S2-B with the Java log: identical bars, flags, ids and reasons; prices and stops within 0.1 pip;
gross, swap and net returns within 1e-8. It also counts the edge cases the spec requires in the sample.
USDJPY only before the freeze.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import Bars, aggregate, filter_15m, load_15m, to_bars
from engine.costs import SwapTable
from engine.s2 import VERSIONS, Params, event_log, price_scale, run_s2
from engine.s2_signals import breakouts
from engine.swaps import pip_size
from engine.swings import theta_series

BAR_MS = {"15m": 15 * 60_000, "1h": 3_600_000, "4h": 4 * 3_600_000, "1d": 86_400_000}
NY = "America/New_York"
PRICE_KEYS = ("entry_fill", "exit_fill", "stop")
RETURN_KEYS = ("gross", "swap", "ret")


def ny_ms(local: str) -> int:
    return pd.Timestamp(local, tz=NY).value // 1_000_000


def python_run(pair: str, tf: str, study_start_ny: str, end_ny: str, data: Path = Path("data")):
    if pair != "USDJPY":
        raise SystemExit("S2 code may run on USDJPY only before the freeze")
    b = to_bars(aggregate(filter_15m(load_15m(pair, data)), tf))
    keep = b.t < ny_ms(end_ny)
    b = Bars(t=b.t[keep], bid=b.bid[keep], ask=b.ask[keep])
    swaps = SwapTable.from_frame(pd.read_parquet(data / "swaps" / f"{pair}_swaps.parquet"), pip_size(pair))
    brk, _ = breakouts(b, theta_series(b.bid[:, 3]), label=f"{pair} {tf}")
    run = run_s2(b, brk, Params(price_scale=price_scale(pair), study_start_ny=study_start_ny), swaps, BAR_MS[tf])
    return b, run


def compare_events(py: list[dict], java: list[dict], pip: float) -> list[str]:
    """Differences between the two logs (empty if they agree)."""
    problems = []
    for kind in ("breakout", "cross", "trade"):
        a = [e for e in py if e["ev"] == kind]
        b = [e for e in java if e["ev"] == kind]
        if len(a) != len(b):
            problems.append(f"{kind}: python {len(a)} java {len(b)}")
        for k, (x, y) in enumerate(zip(a, b)):
            for key in set(x) | set(y):
                vx, vy = x.get(key), y.get(key)
                if vx is None or vy is None:
                    ok = vx is None and vy is None
                elif key in PRICE_KEYS:
                    ok = abs(vx - vy) <= 0.1 * pip
                elif key in RETURN_KEYS:
                    ok = abs(vx - vy) <= 1e-8
                else:
                    ok = vx == vy
                if not ok:
                    problems.append(f"{kind} #{k} {key}: python {vx} java {vy}")
                    break
            if len(problems) > 20:
                return problems
    return problems


def edge_cases(b: Bars, run, start_ms: int) -> dict:
    """Counts of the spec's edge cases among the sample's crossovers and trades (all versions)."""
    t = b.t
    ny = pd.to_datetime(t, unit="ms", utc=True).tz_convert(NY)
    spread = b.ask[:, 0] - b.bid[:, 0]
    spike = (ny.hour == 17) & (ny.minute == 0) & (spread >= 3 * np.median(spread))
    gap_after = np.zeros(len(t), dtype=bool)
    gap_after[1:] = (t[1:] - t[:-1]) > 24 * 3_600_000          # bar after the weekend (or a holiday)
    counted = [c for c in run.cross if c["counted"] and c["t"] >= start_ms]
    by_bar = {c["bar"]: c for c in counted}
    brk = run.brk
    out = {"weekend_gap": 0, "rollover_spread_spike": 0, "stop_on_gap": 0, "close_and_reverse": 0,
           "stop_and_crossover_same_bar": 0, "rejected_crossover_closes_trade": 0,
           "breakout_on_crossover_bar": int(sum(brk[c["bar"]] == c["dir"] for c in counted)),
           "breakout_19_bars_before": int(sum(c["bar"] >= 19 and brk[c["bar"] - 19] != 0 for c in counted)),
           "breakout_20_bars_before": int(sum(c["bar"] >= 20 and brk[c["bar"] - 20] != 0 for c in counted)),
           "same_direction_recross": int(sum(not c["counted"] and c["t"] >= start_ms for c in run.cross))}
    for v in VERSIONS:
        trades = run.version_trades(v)
        entries = {tr["entry_bar"] for tr in trades}
        for tr in trades:
            span = slice(tr["entry_bar"] + 1, tr["exit_bar"] + 1)
            out["weekend_gap"] += int(gap_after[span].any())
            out["rollover_spread_spike"] += int(spike[tr["entry_bar"]] or spike[tr["exit_bar"]])
            if tr["exit_reason"] == "stop":
                i = tr["exit_bar"]
                out["stop_on_gap"] += int(tr["exit_fill"] != tr["stop"])
                out["stop_and_crossover_same_bar"] += int(i in by_bar)
            if tr["exit_reason"] == "crossover":
                c = by_bar.get(tr["exit_bar"] - 1)
                out["close_and_reverse"] += int(tr["exit_bar"] in entries)
                out["rejected_crossover_closes_trade"] += int(c is not None and not c[v])
    return out


def cmd_trades(args):
    b, run = python_run(args.pair, args.tf, args.start, args.end)
    py = event_log(run, b.t)
    if args.python_log:
        with open(args.python_log, "w") as f:
            for e in py:
                f.write(json.dumps(e) + "\n")
    java = [json.loads(line) for line in open(args.java_log)]
    problems = compare_events(py, java, pip_size(args.pair))
    edges = edge_cases(b, run, ny_ms(args.start))
    n = {v: len(run.version_trades(v)) for v in VERSIONS}
    print(json.dumps({"pair": args.pair, "timeframe": args.tf, "start": args.start, "end": args.end, "trades": n,
                      "breakouts": int((run.brk != 0).sum()), "crossovers": len(run.cross),
                      "match": not problems, "edge_cases": edges}))
    for p in problems:
        print("MISMATCH", p)
    raise SystemExit(0 if not problems else 1)


def cmd_ticks(args):
    rows = []
    for path in args.logs:
        tk = [json.loads(line) for line in open(path)]
        gap = np.array([e["ret_without_swap"] - (e["bars_ret"] - e["bars_swap"]) for e in tk])
        stops = [e for e in tk if e["bars_exit_reason"] == "stop"]
        rows.append({"log": Path(path).name, "trades": len(tk),
                     "mean_gap": float(gap.mean()) if len(gap) else None,
                     "sd_gap": float(gap.std(ddof=1)) if len(gap) > 1 else None,
                     "max_abs_gap": float(np.abs(gap).max()) if len(gap) else None,
                     "zero_gap": int((np.abs(gap) < 1e-12).sum()),
                     "bars_stops": len(stops), "tester_stops": sum(e["closed_by"] == "stop" for e in stops)})
    for r in rows:
        print(json.dumps(r))


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("trades")
    for a in ("pair", "tf", "start", "end", "java_log"):
        t.add_argument(a)
    t.add_argument("--python-log")
    k = sub.add_parser("ticks")
    k.add_argument("logs", nargs="+")
    args = ap.parse_args(argv)
    {"trades": cmd_trades, "ticks": cmd_ticks}[args.cmd](args)


if __name__ == "__main__":
    main()
