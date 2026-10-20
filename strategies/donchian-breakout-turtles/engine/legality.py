"""State legality over a run's transition log (spec signal-state-machine, Section 3.7).

Each logged transition must be one of the table's rows, and each must start in the state the
previous one ended in. In particular there is no direct reversal, no entry while a position
is open, no shadow while a real position is open, and never more than 4 Units. Any other
transition stops the run.
"""

from __future__ import annotations

import pandas as pd

from engine import core as c

FLAT_STATES = (c.ST_FLAT, c.ST_SHADOW, c.ST_SHADOW_PENDING)
SHADOW_STATES = (c.ST_SHADOW, c.ST_SHADOW_PENDING)


class IllegalTransition(AssertionError):
    pass


def _legal(ev, frm, fd, fu, to, td, tu, max_units) -> bool:
    flat_from = fd == 0 and fu == 0
    flat_to = td == 0 and tu == 0
    if ev == c.EV_ENTRY:
        return frm == c.ST_FLAT and flat_from and to == c.ST_OPEN and td in (1, -1) and tu == 1
    if ev == c.EV_ENTRY_FAILSAFE_SHADOW:
        return frm in SHADOW_STATES and flat_from and to == c.ST_OPEN and td in (1, -1) and tu == 1
    if ev == c.EV_SHADOW_OPEN:
        return frm == c.ST_FLAT and to == c.ST_SHADOW and flat_from and flat_to
    if ev == c.EV_SKIP_ENTRY:
        return frm in FLAT_STATES and to == frm and flat_from and flat_to
    if ev == c.EV_SHADOW_STOP:
        return frm == c.ST_SHADOW and to == c.ST_FLAT and flat_from and flat_to
    if ev == c.EV_SHADOW_EXIT_SIGNAL:
        return frm == c.ST_SHADOW and to == c.ST_SHADOW_PENDING and flat_from and flat_to
    if ev == c.EV_SHADOW_FILL:
        return frm == c.ST_SHADOW_PENDING and to == c.ST_FLAT and flat_from and flat_to
    if ev == c.EV_SHADOW_DROP_EOD:
        return frm in SHADOW_STATES and to == c.ST_FLAT and flat_from and flat_to
    if ev == c.EV_BO_IGNORED_SHADOW:
        return frm in SHADOW_STATES and to == frm and flat_from and flat_to
    if ev == c.EV_ADD:
        return frm == to == c.ST_OPEN and fd == td != 0 and 1 <= fu < max_units and tu == fu + 1
    if ev == c.EV_ADD_SKIP:
        return frm == to == c.ST_OPEN and fd == td != 0 and 1 <= fu < max_units and tu == fu
    if ev in (c.EV_E1, c.EV_E2, c.EV_E3):
        return frm == c.ST_OPEN and fd != 0 and 1 <= fu <= max_units and to == c.ST_FLAT and flat_to
    return False


def check(tr: pd.DataFrame, max_units: int = 4) -> int:
    """Raise IllegalTransition on the first transition not in the table; return the number checked."""
    prev = (c.ST_FLAT, 0, 0)
    for i, r in enumerate(tr[["bar", "event", "from", "from_dir", "from_units", "to", "to_dir", "to_units"]]
                          .itertuples(index=False, name=None)):
        bar, ev, frm, fd, fu, to, td, tu = (int(x) for x in r)
        if (frm, fd, fu) != prev:
            raise IllegalTransition(f"row {i} (bar {bar}): starts in {(frm, fd, fu)}, previous ended in {prev}")
        if not _legal(ev, frm, fd, fu, to, td, tu, max_units):
            raise IllegalTransition(f"row {i} (bar {bar}): event {ev} from {(frm, fd, fu)} to {(to, td, tu)} "
                                    "is not in the state table")
        prev = (to, td, tu)
    return len(tr)
