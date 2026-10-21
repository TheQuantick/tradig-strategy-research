"""Spec study-decision: windows, Holm over 48, the verdict, the robustness label and the overlaps."""

import numpy as np
import pandas as pd
import pytest

from engine import decision
from engine.bars import ms


def test_straddling_position():
    """A signal bar opening 2022-07-31 23:00 UTC is IS, whenever the position exits."""
    assert decision.window_of([ms("2022-07-31 23:00")], "1h").tolist() == ["IS"]


def test_first_oos_signal():
    assert decision.window_of([ms("2022-08-01 00:00"), ms("2022-08-01 00:05")], "5m").tolist() == ["OOS", "OOS"]


def test_signal_outside_the_usable_history():
    with pytest.raises(ValueError):
        decision.window_of([ms("2014-11-10 01:00")], "4h")


def test_too_few_positions():
    assert decision.verdict(99, 0.5, 0.0, 0.0) == "INSUFFICIENT"
    assert decision.verdict(100, 0.5, 0.0, 0.0) == "LEAD (robust)"


def _rows(p_min=0.0015):
    rows = [{"pair": f"P{i:02d}", "tf": "1h", "n_oos": 200, "mean_r": 0.1, "p_boot": 0.5, "p_entry": 0.5}
            for i in range(47)]
    rows.append({"pair": "BEST", "tf": "1h", "n_oos": 200, "mean_r": 0.2, "p_boot": p_min, "p_entry": 0.001})
    return rows


def test_holm_over_48():
    """The smallest raw bootstrap p-value of the 48 trials, 0.0015, adjusts to 0.072: not a LEAD."""
    t = decision.table(_rows(0.0015)).set_index("pair")
    assert t.loc["BEST", "p_boot_holm"] == pytest.approx(0.072)
    assert t.loc["BEST", "verdict"] == "FAIL"
    assert decision.table(_rows(0.0005)).set_index("pair").loc["BEST", "verdict"].startswith("LEAD")


def test_holm_toy():
    adj = decision.holm({"a": 0.01, "b": 0.04, "c": 0.03}, m=3)
    assert adj == pytest.approx({"a": 0.03, "b": 0.06, "c": 0.06})
    assert decision.holm({"a": float("nan")}, m=48)["a"] == 1.0


def test_robustness_label_only():
    """A LEAD with a Holm-adjusted random-entry p-value of 0.20 is LEAD (timing not confirmed); the label never
    turns a FAIL into a LEAD."""
    assert decision.verdict(150, 0.3, 0.01, 0.20) == "LEAD (timing not confirmed)"
    assert decision.verdict(150, -0.1, 0.01, 0.001) == "FAIL"
    assert decision.verdict(150, 0.3, 0.06, 0.001) == "FAIL"


def test_u_is_not_a_result():
    t = decision.table(_rows())
    assert (t["run"] == "F").all() and len(t) == decision.TRIALS


def test_cross_pair_overlap():
    h = 3_600_000
    e = {"EURUSD": pd.DataFrame({"entry_t": [0, 10 * h], "dir": [1, 1]}),
         "EURGBP": pd.DataFrame({"entry_t": [2 * h, 30 * h], "dir": [1, -1]}),
         "AUDJPY": pd.DataFrame({"entry_t": [0], "dir": [1]})}
    o = decision.cross_pair_overlap(e, h)
    assert o["EURUSD"]["share_overlapping"] == 0.5          # within 2 bars of EURGBP's long; AUDJPY shares nothing
    assert o["AUDJPY"]["share_overlapping"] == 0.0 and o["AUDJPY"]["pairs_sharing_a_currency"] == 0


def test_cross_timeframe_overlap():
    h = 3_600_000
    holds = {"5m": pd.DataFrame({"entry_t": [h], "exit_t": [h + 600_000], "dir": [1]}),
             "1h": pd.DataFrame({"entry_t": [0, 5 * h, 0], "exit_t": [2 * h, 6 * h, 2 * h], "dir": [1, 1, -1]})}
    o = decision.cross_timeframe_overlap(holds)
    assert o["1h"]["share_overlapping_faster"] == pytest.approx(1 / 3)
    assert np.isclose(o["1h"]["oos_positions"], 3)
