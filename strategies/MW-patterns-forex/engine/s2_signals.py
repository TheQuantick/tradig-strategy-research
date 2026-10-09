"""Breakout list for S2 from the frozen S1-modified engine (spec s2-pattern-signals; design D2).

The frozen `run_s1` is run unchanged, and its setup events of kind "signal" are
the breakouts, whatever their cause (none, "before_study", "end_of_data"). A
double bottom or inverse head-and-shoulders is +1, a double top or
head-and-shoulders -1. Several signals on one bar give one entry.

Two guard assertions stop the run if the reasoning behind "S1 already reports
every breakout" ever fails: no setup discarded because a position was open, and
no bar with breakouts in both directions.
"""

from __future__ import annotations

import numpy as np

from engine.bars import Bars
from engine.execution import STUDY_START_NY, Result, run_s1

DIRECTION = {"DB": 1, "IHS": 1, "DT": -1, "HS": -1}


class BreakoutGuardError(RuntimeError):
    """A guard assertion of spec s2-pattern-signals failed."""


def breakouts_from_events(events: list[dict], n: int, label: str = "") -> np.ndarray:
    """Per bar: +1 for a long breakout, -1 for a short one, 0 for none."""
    out = np.zeros(n, dtype=np.int8)
    for e in events:
        if e["ev"] != "setup":
            continue
        if e["kind"] == "discard" and e.get("cause") == "position_open":
            raise BreakoutGuardError(f"{label}: setup {e['id']} discarded because a position was open (bar {e['bar']})")
        if e["kind"] != "signal":
            continue
        d = DIRECTION[e["setup"]]
        if out[e["bar"]] == -d:
            raise BreakoutGuardError(f"{label}: breakouts in both directions on bar {e['bar']}")
        out[e["bar"]] = d
    return out


def breakouts(bars: Bars, theta: np.ndarray, label: str = "", study_start_ny: str = STUDY_START_NY) -> tuple[np.ndarray, Result]:
    """Run the frozen S1-modified engine on bars and return the per-bar breakout array and S1's result."""
    res = run_s1(bars, theta, study_start_ny=study_start_ny)
    return breakouts_from_events(res.events, len(bars), label), res


def breakout_list(brk: np.ndarray, t: np.ndarray | None = None) -> list[dict]:
    """The breakout array as log entries (shared event format, tests/vectors/s2/README.md)."""
    out = []
    for i in np.flatnonzero(brk):
        e = {"ev": "breakout", "bar": int(i), "dir": int(brk[i])}
        if t is not None:
            e["t"] = int(t[i])
        out.append(e)
    return out
