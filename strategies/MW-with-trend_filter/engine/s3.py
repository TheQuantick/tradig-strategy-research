"""Always-in swing following benchmark (spec trade-execution, "Benchmarks").

Adapted from mw-s1-freeze engine/s3.py (see PROVENANCE.md): the study start is a UTC instant.


Same bars, turning points, fills and costs as S1-modified. At the close of each
bar that confirms a turning point (from the first one whose confirmation bar opens
on or after the study start), S3 targets long after a swing low and short after a
swing high, filling at the next open and reversing any open position, exit first.
No stop, time stop or take-profit. Each reversal is one closed trade and one new
trade. A position open at the last bar is closed at its close (end_of_data).
"""

from __future__ import annotations

import numpy as np

from engine.bars import Bars
from engine.costs import SwapTable, trade_return
from engine.execution import STUDY_START_MS
from engine.swings import TurningPoint


def run_s3(bars: Bars, tps: list[TurningPoint], swaps: SwapTable | None = None, bar_ms: int = 0,
           study_start_ms: int = STUDY_START_MS) -> list[dict]:
    swaps = swaps or SwapTable.empty()
    start_ms = study_start_ms
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)
    trades: list[dict] = []
    pos = None  # (direction, entry_bar, entry_fill)

    def close(exit_bar: int, fill: float, reason: str, exit_t: int):
        d, eb, ef = pos
        swap = swaps.total(d, int(t[eb]), exit_t)
        trades.append({"dir": d, "entry_bar": eb, "entry_t": int(t[eb]), "entry_fill": ef, "exit_bar": exit_bar,
                       "exit_t": exit_t, "exit_fill": fill, "exit_reason": reason,
                       "gross": d * float(np.log(fill / ef)), "swap": swap, "ret": trade_return(d, ef, fill, swap)})

    for tp in tps:
        c = tp.confirm_bar
        if t[c] < start_ms:
            continue
        target = 1 if tp.type == "L" else -1
        if pos is not None and pos[0] == target:
            continue  # cannot happen with alternating points; kept for safety
        if c + 1 >= n:
            break  # no next open: the open position, if any, is closed at end of data below
        o = c + 1
        if pos is not None:
            close(o, float(bid[o, 0] if pos[0] == 1 else ask[o, 0]), "reversal", int(t[o]))
        pos = (target, o, float(ask[o, 0] if target == 1 else bid[o, 0]))

    if pos is not None:
        last = n - 1
        close(last, float(bid[last, 3] if pos[0] == 1 else ask[last, 3]), "end_of_data", int(t[last]) + bar_ms)
    return trades
