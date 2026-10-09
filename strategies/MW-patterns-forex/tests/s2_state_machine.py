"""Test-only bar-by-bar simulation of one S2 version (task 4.4; design D3).

It walks the bars in order with an explicit position, a pending exit and a pending
entry, as the rules read in spec s2-trade-execution, instead of building one
trade per crossover. It shares only the signals (SMA comparison, crossovers,
ATR) and the filter decisions with engine/s2.py, so agreement checks the trade
pass and its "versions are subsets" shortcut.
"""

from __future__ import annotations

import numpy as np

from engine.bars import Bars
from engine.costs import SwapTable, trade_return
from engine.execution import study_start_ms
from engine.s2 import Params, decide, signals


def simulate(bars: Bars, brk: np.ndarray, p: Params, version: str, swaps: SwapTable | None = None,
             bar_ms: int = 0) -> list[dict]:
    swaps = swaps or SwapTable.empty()
    sig = signals(bars, p)
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)
    start = study_start_ms(p.study_start_ny)
    cbar, cdir = sig.cross_bar[sig.counted], sig.cross_dir[sig.counted]
    accepted = decide(cbar, cdir, brk, p.window)[version]
    at_bar = {int(b): (int(d), bool(a)) for b, d, a in zip(cbar, cdir, accepted)}

    trades = []
    pos = None            # dict with dir, cross_bar, entry_bar, entry_fill, stop
    pending_exit = False
    pending_entry = None  # (dir, cross_bar)

    def close(i, fill, reason, exit_t):
        nonlocal pos
        swap = swaps.total(pos["dir"], int(t[pos["entry_bar"]]), exit_t)
        trades.append({**pos, "entry_t": int(t[pos["entry_bar"]]), "exit_bar": i, "exit_t": exit_t, "exit_fill": fill,
                       "exit_reason": reason, "gross": pos["dir"] * float(np.log(fill / pos["entry_fill"])),
                       "swap": swap, "ret": trade_return(pos["dir"], pos["entry_fill"], fill, swap)})
        pos = None

    for i in range(n):
        # fills at the open: the exit first, then the entry
        if pending_exit:
            close(i, float(bid[i, 0] if pos["dir"] == 1 else ask[i, 0]), "crossover", int(t[i]))
            pending_exit = False
        if pending_entry is not None:
            d, cb = pending_entry
            fill = float(ask[i, 0] if d == 1 else bid[i, 0])
            pos = {"dir": d, "cross_bar": cb, "entry_bar": i, "entry_fill": fill,
                   "stop": fill - d * p.stop_atr_mult * float(sig.atr[cb])}
            pending_entry = None
        # the stop, inside the bar
        if pos is not None:
            if pos["dir"] == 1 and bid[i, 2] < pos["stop"]:
                close(i, float(min(pos["stop"], bid[i, 0])), "stop", int(t[i]))
            elif pos["dir"] == -1 and ask[i, 1] > pos["stop"]:
                close(i, float(max(pos["stop"], ask[i, 0])), "stop", int(t[i]))
        # a counted crossover at the close
        if i in at_bar:
            d, ok = at_bar[i]
            if pos is not None:
                pending_exit = True
            if ok and t[i] >= start and i + 1 < n:
                pending_entry = (d, i)
    if pos is not None:
        last = n - 1
        close(last, float(bid[last, 3] if pos["dir"] == 1 else ask[last, 3]), "end_of_data", int(t[last]) + bar_ms)
    return trades
