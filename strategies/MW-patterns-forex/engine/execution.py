"""S1-modified bar by bar (specs swing-pattern-detection, trade-execution; design D6).

One pair and timeframe, bars-only fills. Within a bar the steps run in the order
of the shared event log (tests/vectors/README.md):

1. fills at the open: a scheduled exit (bid for longs, ask for shorts), then a
   scheduled entry (ask for longs, bid for shorts);
2. the stop: a long's stop triggers when the bid low is strictly below it and fills
   at min(stop, bid open); a short's when the ask high is strictly above it, at
   max(stop, ask open);
3. the turning point confirmed at the close, if any;
4. exits triggered at the close: an opposite turning point, or the time stop (exit
   at the open of entry bar + 60); the stop, if it triggered, takes precedence;
5. cancellation of earlier setups: close beyond the stop level, new turning point,
   then (after the signal check) expiry on the 60th bar;
6. activation of setups completed by the turning point, or discard if a position is
   open and its exit was not triggered on this bar;
7. signals: the first active setup (activation order) with a close strictly beyond
   its neckline is taken, the others discarded; the entry fills at the next open,
   unless that open is before the study start.

A position open at the last bar, or whose exit would fill after it, is closed at
the last bar's close and flagged end_of_data.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from engine.bars import NY, Bars
from engine.costs import SwapTable, trade_return
from engine.setups import match
from engine.swings import TurningPoint, detect

EXPIRY_BARS = 60
TIME_STOP_BARS = 60
STUDY_START_NY = "2014-01-01T00:00"
ORDER = {"DB": 0, "DT": 0, "HS": 1, "IHS": 1}


@dataclass
class ActiveSetup:
    id: int
    kind: str
    direction: int
    neckline: float
    stop: float
    activation_bar: int


@dataclass
class Position:
    setup: str
    direction: int
    signal_bar: int
    entry_bar: int
    entry_fill: float
    stop: float


@dataclass
class Result:
    turning_points: list[TurningPoint]
    events: list[dict] = field(default_factory=list)
    trades: list[dict] = field(default_factory=list)

    def setup_events(self) -> list[dict]:
        return [e for e in self.events if e["ev"] == "setup"]


def study_start_ms(study_start_ny: str = STUDY_START_NY) -> int:
    return pd.Timestamp(study_start_ny, tz=NY).value // 1_000_000


def run_s1(bars: Bars, theta: np.ndarray, swaps: SwapTable | None = None, bar_ms: int = 0,
           expiry_bars: int = EXPIRY_BARS, time_stop_bars: int = TIME_STOP_BARS,
           study_start_ny: str = STUDY_START_NY) -> Result:
    """Run S1-modified on one pair and timeframe. bar_ms is the bar length, used for the end-of-data close time."""
    swaps = swaps or SwapTable.empty()
    start_ms = study_start_ms(study_start_ny)
    tps = detect(bars.bid, theta)
    tp_at = {tp.confirm_bar: tp for tp in tps}
    tp_index = {tp.confirm_bar: k for k, tp in enumerate(tps)}
    res = Result(tps)
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)

    pos: Position | None = None
    pending_exit: str | None = None     # reason of an exit scheduled for the next open
    pending_entry: Position | None = None
    active: list[ActiveSetup] = []
    next_id = 1

    def close_trade(exit_bar: int, fill: float, reason: str, exit_t: int):
        nonlocal pos
        swap = swaps.total(pos.direction, int(t[pos.entry_bar]), exit_t)
        gross = pos.direction * float(np.log(fill / pos.entry_fill))
        tr = {"setup": pos.setup, "dir": pos.direction, "signal_bar": pos.signal_bar, "entry_bar": pos.entry_bar,
              "entry_t": int(t[pos.entry_bar]), "entry_fill": pos.entry_fill, "stop": pos.stop, "exit_bar": exit_bar,
              "exit_t": exit_t, "exit_fill": fill, "exit_reason": reason, "gross": gross, "swap": swap,
              "ret": trade_return(pos.direction, pos.entry_fill, fill, swap)}
        res.trades.append(tr)
        res.events.append({"ev": "trade", "id": len(res.trades), **tr})
        pos = None

    def setup_event(bar, kind, s: ActiveSetup, cause=None):
        e = {"ev": "setup", "kind": kind, "setup": s.kind, "id": s.id, "bar": bar, "t": int(t[bar]),
             "neckline": s.neckline, "stop": s.stop}
        if cause:
            e["cause"] = cause
        res.events.append(e)

    for i in range(n):
        # 1. fills at the open
        if pending_exit is not None:
            fill = bid[i, 0] if pos.direction == 1 else ask[i, 0]
            close_trade(i, float(fill), pending_exit, int(t[i]))
            pending_exit = None
        if pending_entry is not None:
            pending_entry.entry_bar = i
            pending_entry.entry_fill = float(ask[i, 0] if pending_entry.direction == 1 else bid[i, 0])
            pos, pending_entry = pending_entry, None

        # 2. the stop
        exit_triggered = False
        if pos is not None:
            if pos.direction == 1 and bid[i, 2] < pos.stop:
                close_trade(i, float(min(pos.stop, bid[i, 0])), "stop", int(t[i]))
                exit_triggered = True
            elif pos.direction == -1 and ask[i, 1] > pos.stop:
                close_trade(i, float(max(pos.stop, ask[i, 0])), "stop", int(t[i]))
                exit_triggered = True

        # 3. turning point at the close
        tp = tp_at.get(i)
        if tp is not None:
            res.events.append({"ev": "tp", "type": tp.type, "price": tp.price, "extreme_bar": tp.extreme_bar,
                               "confirm_bar": tp.confirm_bar, "extreme_t": int(t[tp.extreme_bar]), "confirm_t": int(t[i])})

        # 4. exits triggered at the close
        if pos is not None:
            opposite = tp is not None and tp.type == ("H" if pos.direction == 1 else "L")
            if opposite:
                pending_exit = "opposite_tp"
            elif i == pos.entry_bar + time_stop_bars - 1:
                pending_exit = "time"
            exit_triggered = exit_triggered or pending_exit is not None
        position_open = pos is not None and not exit_triggered

        # 5. cancellations (before the signal check)
        close = bid[i, 3]
        survivors = []
        for s in active:
            beyond_stop = close < s.stop if s.direction == 1 else close > s.stop
            if beyond_stop:
                setup_event(i, "cancel", s, "stop_close")
            elif tp is not None:
                setup_event(i, "cancel", s, "new_tp")
            else:
                survivors.append(s)
        active = survivors

        # 6. activations
        if tp is not None:
            shapes = match(tps[:tp_index[i] + 1], float(theta[tp.extreme_bar]))
            for sh in sorted(shapes, key=lambda x: ORDER[x.kind]):
                s = ActiveSetup(next_id, sh.kind, sh.direction, sh.neckline, sh.stop, i)
                next_id += 1
                if position_open:
                    setup_event(i, "discard", s, "position_open")
                else:
                    setup_event(i, "activate", s)
                    active.append(s)

        # 7. signals, then expiry
        signals = [s for s in active if (close > s.neckline if s.direction == 1 else close < s.neckline)]
        if signals:
            taken = signals[0]
            for s in signals[1:]:
                setup_event(i, "discard", s, "not_taken")
            if i + 1 >= n:
                setup_event(i, "signal", taken, "end_of_data")
            elif t[i + 1] < start_ms:
                setup_event(i, "signal", taken, "before_study")
            else:
                setup_event(i, "signal", taken)
                pending_entry = Position(taken.kind, taken.direction, i, -1, float("nan"), taken.stop)
            active = [s for s in active if s not in signals]
        survivors = []
        for s in active:
            if i - s.activation_bar + 1 >= expiry_bars:
                setup_event(i, "cancel", s, "expiry")
            else:
                survivors.append(s)
        active = survivors

    if pos is not None:
        last = n - 1
        fill = bid[last, 3] if pos.direction == 1 else ask[last, 3]
        close_trade(last, float(fill), "end_of_data", int(t[last]) + bar_ms)
    return res


def tp_types(tps: list[TurningPoint], n: int) -> np.ndarray:
    """Per bar: 1 if a swing high is confirmed at its close, -1 for a swing low, 0 otherwise."""
    out = np.zeros(n, dtype=np.int8)
    for tp in tps:
        out[tp.confirm_bar] = 1 if tp.type == "H" else -1
    return out


def simulate_trade(bars: Bars, confirmed: np.ndarray, entry_bar: int, direction: int, stop: float,
                   swaps: SwapTable | None = None, bar_ms: int = 0, time_stop_bars: int = TIME_STOP_BARS) -> dict:
    """One trade entered at the open of entry_bar, managed by S1-modified's exit rules (stop, opposite
    turning point, time stop, end of data). Used for the random-direction controls; on S1's own entries
    it reproduces run_s1's trades. free_from is the first bar at which another entry may fill."""
    swaps = swaps or SwapTable.empty()
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)
    fill = float(ask[entry_bar, 0] if direction == 1 else bid[entry_bar, 0])
    opposite = 1 if direction == 1 else -1  # a swing high closes a long, a swing low a short
    for i in range(entry_bar, n):
        if direction == 1 and bid[i, 2] < stop:
            x, reason, xt, free = float(min(stop, bid[i, 0])), "stop", int(t[i]), i + 1
            break
        if direction == -1 and ask[i, 1] > stop:
            x, reason, xt, free = float(max(stop, ask[i, 0])), "stop", int(t[i]), i + 1
            break
        due = "opposite_tp" if confirmed[i] == opposite else ("time" if i == entry_bar + time_stop_bars - 1 else None)
        if due and i + 1 < n:
            o = i + 1
            x, reason, xt, free, i = float(bid[o, 0] if direction == 1 else ask[o, 0]), due, int(t[o]), o, o
            break
    else:
        i = n - 1
        x, reason, xt, free = float(bid[i, 3] if direction == 1 else ask[i, 3]), "end_of_data", int(t[i]) + bar_ms, n
    swap = swaps.total(direction, int(t[entry_bar]), xt)
    return {"dir": direction, "entry_bar": entry_bar, "entry_fill": fill, "stop": stop, "exit_bar": i, "exit_t": xt,
            "exit_fill": x, "exit_reason": reason, "swap": swap, "gross": direction * float(np.log(x / fill)),
            "ret": trade_return(direction, fill, x, swap), "free_from": free}
