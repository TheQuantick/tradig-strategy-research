"""Test-only bar-by-bar simulation of S2-0G (task 3.3; design D2).

Adapted from tests/s2_state_machine.py: it walks the bars in order with an explicit position, a pending exit and
a pending entry, as the rules read in specs s2-trade-execution and study3-strategies, instead of masking S2-0's
one-trade-per-crossover list. It shares only the signals (engine.s2) and the MA gap (engine.study3) with the
engine, so agreement checks the mask shortcut and the "a skipped crossover still closes the previous trade" rule.
"""

from __future__ import annotations

import numpy as np

from engine.bars import Bars
from engine.costs import SwapTable, trade_return
from engine.execution import study_start_ms
from engine.s2 import Params, signals
from engine.study3 import GAP_CUTOFF, ma_gap


def simulate(bars: Bars, p: Params, swaps: SwapTable | None = None, bar_ms: int = 0,
             cutoff: float = GAP_CUTOFF) -> list[dict]:
    swaps = swaps or SwapTable.empty()
    sig = signals(bars, p)
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)
    start = study_start_ms(p.study_start_ny)
    cbar, cdir = sig.cross_bar[sig.counted], sig.cross_dir[sig.counted]
    has_atr = ~np.isnan(sig.atr[cbar])
    accepted = np.zeros(len(cbar), dtype=bool)
    if has_atr.any():
        accepted[has_atr] = ma_gap(bars.bid[:, 3], sig.atr, cbar[has_atr], p.sma_fast, p.sma_slow)[2] >= cutoff
    at_bar = {int(b): (int(d), bool(a)) for b, d, a in zip(cbar, cdir, accepted)}

    trades = []
    pos = None
    pending_exit = False
    pending_entry = None

    def close(i, fill, reason, exit_t):
        nonlocal pos
        swap = swaps.total(pos["dir"], int(t[pos["entry_bar"]]), exit_t)
        trades.append({**pos, "entry_t": int(t[pos["entry_bar"]]), "exit_bar": i, "exit_t": exit_t, "exit_fill": fill,
                       "exit_reason": reason, "gross": pos["dir"] * float(np.log(fill / pos["entry_fill"])),
                       "swap": swap, "ret": trade_return(pos["dir"], pos["entry_fill"], fill, swap)})
        pos = None

    for i in range(n):
        if pending_exit:
            close(i, float(bid[i, 0] if pos["dir"] == 1 else ask[i, 0]), "crossover", int(t[i]))
            pending_exit = False
        if pending_entry is not None:
            d, cb = pending_entry
            fill = float(ask[i, 0] if d == 1 else bid[i, 0])
            pos = {"dir": d, "cross_bar": cb, "entry_bar": i, "entry_fill": fill,
                   "stop": fill - d * p.stop_atr_mult * float(sig.atr[cb])}
            pending_entry = None
        if pos is not None:
            if pos["dir"] == 1 and bid[i, 2] < pos["stop"]:
                close(i, float(min(pos["stop"], bid[i, 0])), "stop", int(t[i]))
            elif pos["dir"] == -1 and ask[i, 1] > pos["stop"]:
                close(i, float(max(pos["stop"], ask[i, 0])), "stop", int(t[i]))
        if i in at_bar:
            d, ok = at_bar[i]
            if pos is not None:
                pending_exit = True          # a counted crossover closes the open trade, taken or skipped
            if ok and t[i] >= start and i + 1 < n:
                pending_entry = (d, i)
    if pos is not None:
        last = n - 1
        close(last, float(bid[last, 3] if pos["dir"] == 1 else ask[last, 3]), "end_of_data", int(t[last]) + bar_ms)
    return trades
