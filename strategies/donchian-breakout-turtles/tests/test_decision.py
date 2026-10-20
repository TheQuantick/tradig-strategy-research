"""Spec study-decision: windows, Holm over 12, verdict and robustness label."""

import numpy as np
import pandas as pd
import pytest

from engine import bars, decision


def test_straddling_position_is_is():
    assert decision.window_of([bars.ms("2022-07-31 20:00")])[0] == "IS"


def test_first_oos_signal():
    assert decision.window_of([bars.ms("2022-08-01 00:00")])[0] == "OOS"
    assert decision.window_of([bars.ms("2022-07-31 23:59")])[0] == "IS"


def test_too_few_positions():
    assert decision.verdict(29, 0.5, 0.0001, 0.0001) == "INSUFFICIENT"
    assert decision.verdict(30, 0.5, 0.0001, 0.0001) == "LEAD (robust)"


def test_significant_but_negative():
    assert decision.verdict(100, -0.02, 0.001, 0.001) == "FAIL"


def test_robustness_label_only():
    assert decision.verdict(100, 0.3, 0.01, 0.20) == "LEAD (timing not confirmed)"
    assert decision.verdict(100, 0.3, 0.06, 0.001) == "FAIL"           # the label never makes a LEAD


def test_holm_over_12():
    p = {f"P{i}": v for i, v in enumerate([0.001, 0.01, 0.03] + [0.5] * 9)}
    adj = decision.holm(p)
    assert adj["P0"] == pytest.approx(0.012) and adj["P1"] == pytest.approx(0.11) and adj["P2"] == pytest.approx(0.3)
    assert adj["P3"] == 1.0
    # Monotone in the raw order, and m = 12 even if fewer p-values are given.
    assert decision.holm({"a": 0.004})["a"] == pytest.approx(0.048)
    assert decision.holm({"a": 0.01, "b": float("nan")})["b"] == 1.0


def test_u_is_not_a_result():
    rows = [{"pair": p, "n_oos": 40, "mean_r": 0.2, "p_dir": 0.0001, "p_entry": 0.5} for p in bars.PAIRS]
    t = decision.table(rows)
    assert (t["run"] == "F").all() and len(t) == 12
    assert set(t["verdict"]) == {"LEAD (timing not confirmed)"}


def test_cross_pair_overlap():
    h = 3_600_000
    e = {"EURUSD": pd.DataFrame({"entry_t": [0, 100 * h], "dir": [1, -1]}),
         "GBPUSD": pd.DataFrame({"entry_t": [10 * h], "dir": [1]}),
         "AUDJPY": pd.DataFrame({"entry_t": [0], "dir": [1]})}
    o = decision.cross_pair_overlap(e)
    assert o["EURUSD"]["share_overlapping"] == 0.5 and o["GBPUSD"]["share_overlapping"] == 1.0
    assert o["AUDJPY"]["share_overlapping"] == 0.0
