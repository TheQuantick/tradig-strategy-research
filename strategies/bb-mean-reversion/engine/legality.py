"""State legality over a run's transition log (spec signal-state-machine, Section 3.7).

Each logged transition must be one of the table's rows, and each must start in the state the
previous one ended in. In particular: no direct reversal (an entry only starts from FLAT), no entry
while a position is open, half B never closed by target 1, no state with only half A open, and a
stop that never moves. Any other transition stops the run.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import core as c

OPEN = (c.ST_OPEN_AB, c.ST_OPEN_B)


class IllegalTransition(AssertionError):
    pass


def _legal(ev, frm, fd, to, td, half) -> bool:
    if ev == c.EV_ENTRY:
        return frm == c.ST_FLAT and fd == 0 and to == c.ST_OPEN_AB and td in (1, -1)
    if ev == c.EV_SKIP:
        return frm == to == c.ST_FLAT and fd == td == 0
    if ev == c.EV_T1:
        return frm == c.ST_OPEN_AB and to == c.ST_OPEN_B and fd == td != 0 and half == c.HALF_A
    if ev == c.EV_T2:
        return frm in OPEN and fd != 0 and to == c.ST_FLAT and td == 0 and half == c.HALF_B
    if ev in (c.EV_E1, c.EV_E4, c.EV_E5):
        return frm in OPEN and fd != 0 and to == c.ST_FLAT and td == 0
    if ev == c.EV_IGNORED:
        return frm in OPEN and to == frm and fd == td != 0
    return False


def check(tr: pd.DataFrame) -> int:
    """Raise IllegalTransition on the first transition not in the table; return the number checked."""
    prev = (c.ST_FLAT, 0)
    stops: dict[int, float] = {}
    cols = ["bar", "event", "from", "from_dir", "to", "to_dir", "pos", "half", "stop"]
    for i, (bar, ev, frm, fd, to, td, pos, half, stop) in enumerate(tr[cols].itertuples(index=False, name=None)):
        bar, ev, frm, fd, to, td, pos, half = (int(x) for x in (bar, ev, frm, fd, to, td, pos, half))
        if (frm, fd) != prev:
            raise IllegalTransition(f"row {i} (bar {bar}): starts in {(frm, fd)}, previous ended in {prev}")
        if not _legal(ev, frm, fd, to, td, half):
            raise IllegalTransition(f"row {i} (bar {bar}): event {ev} from {(frm, fd)} to {(to, td)} "
                                    f"(half {half}) is not in the state table")
        if not np.isnan(stop):
            if pos in stops and stops[pos] != stop:
                raise IllegalTransition(f"row {i} (bar {bar}): the stop of position {pos} moved "
                                        f"from {stops[pos]} to {stop}")
            stops.setdefault(pos, stop)
        prev = (to, td)
    return len(tr)
