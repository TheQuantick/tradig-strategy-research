"""Trade-by-trade comparison of the native JForex strategy with the Python engine (spec reference-validation; task 6.3).

    uv run python -m engine.validate <JForex log> --pair USDJPY --tf 1h --mode trend [--min-gap 0.03]

The JForex log carries MW_EVENT lines and WARMUP_DONE first_replay_t=... first_live_t=.... Python runs on the
same bars: from first_replay_t to the last candle of the log, with entries allowed only when the fill is at or
after first_live_t + 1 ms (the JForex replay never enters). Compared, in order:
- breakouts: same candle time, setup, direction and outcome (a trend flip within NEAR_TIE of price is allowed
  and reported);
- bar-model trades: same signal, entry and exit times, direction and exit reason; fills within 0.1 pip; gross
  return within 1e-8. Net returns are not compared (the tester's swaps are current-rate).
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from engine.bars import BAR_MS, Bars, load_bars, pip_size
from engine.execution import run
from engine.swings import theta_series

MODES = {"none": "NONE", "trend": "TREND", "trend+gap": "TREND_GAP"}
G_TOL = 1e-8
NEAR_TIE = 1e-9
WARMUP = re.compile(r"WARMUP_DONE .*first_replay_t=(?P<first>-?\d+) first_live_t=(?P<live>\d+)")
SUMMARY = re.compile(r"RUN_SUMMARY .*last_t=(?P<last>-?\d+)")


@dataclass
class JForexLog:
    first_replay_t: int
    first_live_t: int
    last_t: int
    events: list[dict]

    def live(self, ev: str, **match) -> list[dict]:
        return [e for e in self.events if e["ev"] == ev and not e.get("replay")
                and all(e.get(k) == v for k, v in match.items())]


def parse_log(path: Path) -> JForexLog:
    first = live = last = None
    events = []
    for line in Path(path).read_text(errors="replace").splitlines():
        if "MW_EVENT " in line:
            events.append(json.loads(line.split("MW_EVENT ", 1)[1]))
        elif (m := WARMUP.search(line)):
            first, live = int(m["first"]), int(m["live"])
        elif (m := SUMMARY.search(line)):
            last = int(m["last"])
    if first is None or last is None:
        raise ValueError(f"{path}: no WARMUP_DONE or RUN_SUMMARY line")
    return JForexLog(first, live, last, events)


@dataclass
class Report:
    breakouts: int = 0
    trades: int = 0
    mismatches: list[str] = field(default_factory=list)
    near_ties: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.mismatches


def python_side(bars: Bars, first_replay_t: int, first_live_t: int, last_t: int, tf: str, mode: str, min_gap):
    keep = (bars.t >= first_replay_t) & (bars.t <= last_t)
    sl = Bars(bars.t[keep], bars.bid[keep], bars.ask[keep])
    return run(sl, theta_series(sl.bid[:, 3]), bar_ms=BAR_MS[tf], mode=mode, min_gap=min_gap,
               study_start_ms=first_live_t + 1)


def compare(log: JForexLog, py, pair: str) -> Report:
    rep = Report()
    pip = pip_size(pair)
    jb = log.live("breakout")
    pb = [e for e in py.breakouts() if e["t"] >= log.first_live_t]
    rep.breakouts = len(jb)
    for k in range(max(len(jb), len(pb))):
        if k >= len(jb) or k >= len(pb):
            rep.mismatches.append(f"breakout count differs: JForex {len(jb)}, Python {len(pb)}")
            break
        j, p = jb[k], pb[k]
        same = (j["t"], j["setup"], j["dir"], j["outcome"]) == (p["t"], p["setup"], p["dir"], p["outcome"])
        if not same:
            diff = abs(p["sma_fast"] - p["sma_slow"])
            if (j["t"], j["setup"]) == (p["t"], p["setup"]) and {j["outcome"], p["outcome"]} <= {"taken", "rejected_trend"} \
                    and diff < NEAR_TIE * abs(p["sma_slow"]):
                rep.near_ties.append(f"breakout t={j['t']}: SMA20-SMA50 = {diff:.3e}, JForex {j['outcome']}, Python {p['outcome']}")
                continue
            rep.mismatches.append(f"breakout {k}: JForex {(j['t'], j['setup'], j['dir'], j['outcome'])} "
                                  f"Python {(p['t'], p['setup'], p['dir'], p['outcome'])}")
            break
    jt = log.live("trade", ledger="bar_model")
    pt = py.trades
    rep.trades = len(jt)
    if len(jt) != len(pt):
        rep.mismatches.append(f"trade count differs: JForex {len(jt)}, Python {len(pt)}")
    for k, (j, p) in enumerate(zip(jt, pt)):
        checks = [("dir", j["dir"], p["dir"]), ("signal_t", j["signal_t"], p["signal_t"]), ("entry_t", j["entry_t"], p["entry_t"]),
                  ("exit_t", j["exit_t"], p["exit_t"]), ("exit_reason", j["exit_reason"], p["exit_reason"])]
        for name, a, b in checks:
            if a != b:
                rep.mismatches.append(f"trade {k} {name}: JForex {a}, Python {b}")
        for name in ("entry_fill", "exit_fill"):
            if abs(j[name] - p[name]) > 0.1 * pip + 1e-12:
                rep.mismatches.append(f"trade {k} {name}: JForex {j[name]}, Python {p[name]} ({abs(j[name] - p[name]) / pip:.2f} pip)")
        if abs(j["gross"] - p["gross"]) > G_TOL:
            rep.mismatches.append(f"trade {k} gross: JForex {j['gross']}, Python {p['gross']}")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log", type=Path)
    ap.add_argument("--pair", default="USDJPY")
    ap.add_argument("--tf", required=True, choices=sorted(BAR_MS))
    ap.add_argument("--mode", required=True, choices=sorted(MODES))
    ap.add_argument("--min-gap", type=float)
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("outputs/validation"))
    args = ap.parse_args(argv)
    log = parse_log(args.log)
    bars = load_bars(args.pair, args.tf, args.data)
    py = python_side(bars, log.first_replay_t, log.first_live_t, log.last_t, args.tf, args.mode, args.min_gap)
    rep = compare(log, py, args.pair)
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"compare_{args.pair}_{args.tf}_{args.mode.replace('+', '_')}.json"
    out.write_text(json.dumps({"log": str(args.log), "passed": rep.passed, "breakouts": rep.breakouts,
                               "trades": rep.trades, "mismatches": rep.mismatches, "near_ties": rep.near_ties}, indent=1) + "\n")
    print(f"{'PASS' if rep.passed else 'FAIL'}: {rep.breakouts} breakouts, {rep.trades} trades, "
          f"{len(rep.mismatches)} mismatches, {len(rep.near_ties)} near-ties -> {out}")
    for m in rep.mismatches[:20]:
        print("  ", m)


if __name__ == "__main__":
    main()
