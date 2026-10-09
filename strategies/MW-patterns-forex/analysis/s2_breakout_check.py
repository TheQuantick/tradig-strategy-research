"""Check S2's breakout list against the frozen S1 run on USDJPY (task 3.2; spec s2-reference-validation,
"Breakout list matches the frozen S1 run").

For each timeframe, over the whole data window:
- the breakout list equals the frozen engine's "signal" events reduced to one per bar;
- the S1 event log has no "position_open" discard and no bar with both directions (the guards);
- each breakout whose next bar opens on or after 2014-01-01, except one on the last bar, matches one trade
  of the frozen S1 USDJPY outputs (outputs/usdjpy/<tf>/s1_trades.csv) by its signal bar and direction.

USDJPY only: S2 code may not touch the pooled pairs before the freeze.

Run: uv run python -m analysis.s2_breakout_check
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.study import END_NY, STUDY_START_NY, TIMEFRAMES, end_ms
from engine.bars import aggregate, filter_15m, load_15m, to_bars
from engine.execution import study_start_ms
from engine.s2_signals import DIRECTION, breakout_list, breakouts
from engine.swings import theta_series

PAIR = "USDJPY"


def check(tf: str, data: Path = Path("data"), s1_outputs: Path = Path("outputs/usdjpy")) -> dict:
    raw = filter_15m(load_15m(PAIR, data))
    raw = raw[raw["time_ms"] < end_ms(END_NY)].reset_index(drop=True)
    b = to_bars(aggregate(raw, tf))
    brk, res = breakouts(b, theta_series(b.bid[:, 3]), label=f"{PAIR} {tf}")

    signals = np.zeros(len(b), dtype=np.int8)
    for e in res.setup_events():
        if e["kind"] == "signal":
            signals[e["bar"]] = DIRECTION[e["setup"]]
    assert np.array_equal(brk, signals)
    discards = sum(e["kind"] == "discard" and e.get("cause") == "position_open" for e in res.setup_events())
    assert discards == 0

    start = study_start_ms(STUDY_START_NY)
    idx = np.flatnonzero(brk)
    tradable = [(int(i), int(brk[i])) for i in idx if i + 1 < len(b) and b.t[i + 1] >= start]
    s1 = pd.read_csv(s1_outputs / tf / "s1_trades.csv")
    s1_trades = list(zip(s1["signal_bar"].astype(int), s1["dir"].astype(int)))
    assert tradable == s1_trades, f"{tf}: breakouts and frozen S1 trades differ"

    out = Path("outputs/s2/validation")
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"breakouts_{PAIR}_{tf}.jsonl", "w") as f:
        for e in breakout_list(brk, b.t):
            f.write(json.dumps(e) + "\n")
    return {"timeframe": tf, "bars": len(b), "breakouts": len(idx), "long": int((brk == 1).sum()),
            "short": int((brk == -1).sum()), "before_study": int(sum(b.t[i + 1] < start for i in idx if i + 1 < len(b))),
            "on_last_bar": int(brk[-1] != 0), "s1_trades_matched": len(s1_trades), "position_open_discards": discards}


def main():
    rows = [check(tf) for tf in TIMEFRAMES]
    Path("outputs/s2/validation/breakouts_USDJPY_summary.json").write_text(json.dumps(rows, indent=1) + "\n")
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
