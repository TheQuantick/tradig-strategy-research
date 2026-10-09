"""Tests for engine/s2_signals.py (task 3.1, spec s2-pattern-signals)."""

import numpy as np
import pytest

from engine.execution import run_s1
from engine.s2_signals import BreakoutGuardError, breakout_list, breakouts, breakouts_from_events
from vectors_util import all_vectors, vector_bars, vector_theta


def setup_ev(bar, kind, setup, cause=None, sid=1):
    e = {"ev": "setup", "kind": kind, "setup": setup, "id": sid, "bar": bar, "t": 0, "neckline": 1.0, "stop": 1.0}
    if cause:
        e["cause"] = cause
    return e


def test_twin_setups_give_one_entry():
    events = [setup_ev(3, "activate", "DB", sid=1), setup_ev(3, "activate", "IHS", sid=2),
              setup_ev(5, "signal", "DB", sid=1), setup_ev(5, "discard", "IHS", "not_taken", sid=2)]
    brk = breakouts_from_events(events, 8)
    assert brk.tolist() == [0, 0, 0, 0, 0, 1, 0, 0]
    assert breakout_list(brk) == [{"ev": "breakout", "bar": 5, "dir": 1}]


def test_two_same_direction_signals_on_one_bar():
    events = [setup_ev(4, "signal", "DT", sid=1), setup_ev(4, "signal", "HS", sid=2)]
    assert breakouts_from_events(events, 6).tolist() == [0, 0, 0, 0, -1, 0]


def test_warm_up_and_end_of_data_signals_kept():
    events = [setup_ev(2, "signal", "IHS", "before_study"), setup_ev(7, "signal", "HS", "end_of_data", sid=2)]
    assert breakouts_from_events(events, 8).tolist() == [0, 0, 1, 0, 0, 0, 0, -1]


def test_cancellations_and_activations_are_not_breakouts():
    events = [setup_ev(1, "activate", "DB"), setup_ev(2, "cancel", "DB", "new_tp"), setup_ev(3, "cancel", "DT", "expiry")]
    assert not breakouts_from_events(events, 5).any()


def test_guard_opposite_directions_on_one_bar():
    events = [setup_ev(4, "signal", "DB", sid=1), setup_ev(4, "signal", "HS", sid=2)]
    with pytest.raises(BreakoutGuardError, match="both directions on bar 4"):
        breakouts_from_events(events, 6, "EURUSD 4h")


def test_guard_position_open_discard():
    events = [setup_ev(4, "discard", "DB", "position_open")]
    with pytest.raises(BreakoutGuardError, match="position was open"):
        breakouts_from_events(events, 6, "EURUSD 4h")


@pytest.mark.parametrize("v", all_vectors(), ids=lambda v: v["name"])
def test_s1_vectors_breakouts_are_s1_signal_bars(v):
    """On every S1 vector, the breakouts are exactly the bars of S1's expected signal events."""
    bars, p = vector_bars(v), v["params"]
    res = run_s1(bars, vector_theta(v, bars.bid[:, 3]), expiry_bars=p["setup_expiry_bars"],
                 time_stop_bars=p["time_stop_bars"], study_start_ny=p["study_start_ny"])
    brk = breakouts_from_events(res.events, len(bars), v["name"])
    want = np.zeros(len(bars), dtype=np.int8)
    for e in v["expected"]["setup_events"]:
        if e["kind"] == "signal":
            want[e["bar"]] = 1 if e["setup"] in ("DB", "IHS") else -1
    assert brk.tolist() == want.tolist()


def test_breakouts_runs_frozen_s1_with_default_parameters():
    v = next(v for v in all_vectors() if v["name"] == "double_bottom_basic")
    bars = vector_bars(v)
    brk, res = breakouts(bars, vector_theta(v, bars.bid[:, 3]))
    assert np.flatnonzero(brk).tolist() == [e["bar"] for e in res.setup_events() if e["kind"] == "signal"]
