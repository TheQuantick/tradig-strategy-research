"""Python against the Java reference, event log by event log (spec reference-validation; tasks 7.1, 7.2).

Run:
  uv run python -m analysis.validation trades USDJPY 4h 2019-01-01T00:00 2020-12-31T17:00 outputs/validation/java.jsonl
  uv run python -m analysis.validation bars USDJPY 4h outputs/validation/java_bars_4h.csv
  uv run python -m analysis.validation ticks outputs/validation/ticks_USDJPY_4h_2015_2020.jsonl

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


def ticks_report(path: Path, usd_per_million: float = 18.0) -> dict:
    """TICKS against BARS for one TICKS-mode log (task 7.3): per-trade return gap (swaps excluded on both
    sides, since the tester applies its own current-rate swaps), commission against usd_per_million per side,
    and USD P&L recomputed to the cent from the fills and the tester's swap-shifted open price."""
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    d = pd.DataFrame(rows)
    gap = d["ret_without_swap"] - (d["bars_ret"] - d["bars_swap"])
    usd_volume = d["units"]  # USD-base pair: USD volume = units on each side
    expected_comm = (2 * usd_volume * usd_per_million / 1e6).round(2)
    pnl = (d["dir"] * d["units"] * (d["exit_fill"] - d["open_price_after_swaps"]) / d["exit_fill"]).round(2)
    year = pd.to_datetime(d["fill_time"], unit="ms", utc=True).dt.year
    per_million = d["commission_usd"] / (2 * usd_volume) * 1e6
    return {
        "log": str(path), "trades": len(d),
        "gap_mean": float(gap.mean()), "gap_sd": float(gap.std(ddof=1)) if len(d) > 1 else 0.0,
        "gap_min": float(gap.min()), "gap_max": float(gap.max()), "gap_zero": int((gap.abs() < 1e-12).sum()),
        "stops_bars": int((d["bars_exit_reason"] == "stop").sum()), "stops_ticks": int((d["closed_by"] == "stop").sum()),
        "commission_match_18": int((d["commission_usd"].round(2) == expected_comm).sum()),
        "commission_per_million_by_year": {int(y): sorted(set(np.round(v, 2))) for y, v in per_million.groupby(year)},
        "pnl_match_cent": int((pnl == d["pnl_usd"].round(2)).sum()),
        "pnl_max_diff": float((pnl - d["pnl_usd"]).abs().max()),
    }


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
    k = sub.add_parser("ticks")
    k.add_argument("log")
    args = ap.parse_args(argv)
    if args.cmd == "ticks":
        print(json.dumps(ticks_report(Path(args.log)), indent=1))
        return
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


EDGE_CASES = ("weekend_gap", "rollover_spread_spike", "entry_on_activation_bar", "setup_cancellation", "time_stop", "stop_on_gap")


def edge_cases(events: list[dict], bars: Bars, start_ms: int, spike_factor: float = 3.0) -> dict[str, list]:
    """Occurrences of the validation edge cases (spec reference-validation) in one run's log.

    - weekend_gap: a trade held from before a Friday 17:00 New York close to after the Sunday open;
    - rollover_spread_spike: a trade filled or stopped on a bar opening at 17:00 New York whose opening
      spread (ask open - bid open) is at least spike_factor x the median opening spread of the run;
    - entry_on_activation_bar: a signal on the setup's activation bar;
    - setup_cancellation: any cancel event;
    - time_stop: a trade closed by the time stop;
    - stop_on_gap: a stop filled at the bar's open, beyond the stop level.
    Only events on bars opening at or after start_ms count (the detector runs from the first bar).
    """
    trades = [e for e in events if e["ev"] == "trade" and e["entry_t"] >= start_ms]
    setups = [e for e in events if e["ev"] == "setup" and e["t"] >= start_ms]
    spread = bars.ask[:, 0] - bars.bid[:, 0]
    med = float(np.median(spread))
    ny = pd.DatetimeIndex(pd.to_datetime(bars.t, unit="ms", utc=True)).tz_convert(NY)
    at17 = (ny.hour == 17) & (ny.minute == 0)
    out = {k: [] for k in EDGE_CASES}
    activated = {e["id"]: e["bar"] for e in setups if e["kind"] == "activate"}
    for e in setups:
        if e["kind"] == "signal" and "cause" not in e and activated.get(e["id"]) == e["bar"]:
            out["entry_on_activation_bar"].append(e["bar"])
        if e["kind"] == "cancel":
            out["setup_cancellation"].append((e["bar"], e.get("cause")))
    for tr in trades:
        e_bar, x_bar = tr["entry_bar"], tr["exit_bar"]
        if x_bar > e_bar and any(((ny[i].dayofweek == 6) and (ny[i - 1].dayofweek == 4)) for i in range(e_bar + 1, x_bar + 1)):
            out["weekend_gap"].append(tr["entry_bar"])
        for b in (e_bar, x_bar):
            if at17[b] and spread[b] >= spike_factor * med:
                out["rollover_spread_spike"].append((tr["entry_bar"], b, round(float(spread[b] / med), 1)))
                break
        if tr["exit_reason"] == "time":
            out["time_stop"].append(tr["entry_bar"])
        if tr["exit_reason"] == "stop" and tr["exit_fill"] != tr["stop"]:
            out["stop_on_gap"].append(tr["entry_bar"])
    return out
