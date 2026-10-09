"""Tests for analysis/bootstrap.py and analysis/decision.py (task 8.2)."""

import numpy as np
import pandas as pd
import pytest

from analysis.bootstrap import DayTrades, mean_block_length, paired_bootstrap, stationary_indices
from analysis.decision import go_decision, holm, min_detectable_mean, p_tf


def test_step_down_stops():
    # spec scenario: 4h 0.004, 1d 0.020, 1h 0.030, 15m 0.200, all means positive
    d = go_decision({"4h": 0.004, "1d": 0.020, "1h": 0.030, "15m": 0.200}, {tf: 0.001 for tf in ("15m", "1h", "4h", "1d")})
    assert d["4h"]["go"] and d["4h"]["threshold"] == 0.0125
    assert not d["1d"]["go"] and d["1d"]["threshold"] == pytest.approx(0.05 / 3)
    assert not d["1h"]["go"] and not d["15m"]["go"]


def test_negative_mean_is_no_go():
    d = go_decision({"4h": 0.001, "1d": 0.5, "1h": 0.5, "15m": 0.5}, {"4h": -0.0001, "1d": 0.1, "1h": 0.1, "15m": 0.1})
    assert d["4h"]["passed"] and not d["4h"]["go"]


def test_holm_thresholds_and_per_pair_rule():
    h = holm({"a": 0.01, "b": 0.02, "c": 0.03, "d": 0.04})
    assert [h[k]["threshold"] for k in "abcd"] == pytest.approx([0.0125, 0.05 / 3, 0.025, 0.05])
    assert [h[k]["passed"] for k in "abcd"] == [True, False, False, False]  # 0.02 is not below 0.0167: stop
    pairs = {f"P{i}": 0.5 for i in range(10)}
    pairs["P0"] = 0.008  # spec scenario: best pair 0.008 is not below 0.05 / 10
    assert not holm(pairs)["P0"]["passed"]


def test_p_tf_is_max():
    assert p_tf(0.01, 0.03, 0.02) == 0.03


def test_block_lengths():
    assert [mean_block_length(tf) for tf in ("15m", "1h", "4h", "1d")] == [20, 20, 20, 60]


def test_power_formula():
    # (z(0.9875) + z(0.8)) * 0.02 / sqrt(400)
    assert min_detectable_mean(0.02, 400, 0.0125) == pytest.approx((2.2414027 + 0.8416212) * 0.001, rel=1e-6)


def synthetic(seed, n_days=1500):
    rng = np.random.default_rng(seed)
    days = pd.bdate_range("2014-01-02", periods=n_days)
    d3 = rng.normal(0, 0.003, n_days)
    entry3 = rng.choice(days, 600)
    r3 = rng.normal(0.0, 0.01, 600)
    return rng, days, d3, entry3, r3


def test_bootstrap_reproducible_and_s1_equal_s3_near_half():
    rng, days, d3, entry3, r3 = synthetic(1)
    perm = rng.permutation(len(days))
    d1 = d3[perm]  # the same daily returns on shuffled days: equal mean and Sharpe
    entry1 = rng.permutation(entry3)  # the same trades on shuffled entry days: equal mean per trade
    t1, t3 = DayTrades.build(days, entry1, r3), DayTrades.build(days, entry3, r3)
    a = paired_bootstrap(days, d1, d3, t1, t3, "4h", n_resamples=2000, seed=5)
    b = paired_bootstrap(days, d1, d3, t1, t3, "4h", n_resamples=2000, seed=5)
    assert a["p_S3mean"] == b["p_S3mean"] and a["p_S3sharpe"] == b["p_S3sharpe"]
    assert abs(a["observed_sharpe_diff"]) < 1e-9 and abs(a["observed_mean_diff"]) < 1e-12
    assert 0.4 < a["p_S3sharpe"] < 0.6 and 0.4 < a["p_S3mean"] < 0.6


def test_bootstrap_detects_a_clear_edge():
    rng, days, d3, entry3, r3 = synthetic(2)
    d1 = d3 + 0.001
    t1, t3 = DayTrades.build(days, entry3, r3 + 0.005), DayTrades.build(days, entry3, r3)
    res = paired_bootstrap(days, d1, d3, t1, t3, "1d", n_resamples=1000, seed=1)
    assert res["p_S3sharpe"] < 0.01 and res["p_S3mean"] < 0.01


def test_stationary_indices_mean_block():
    idx = stationary_indices(5000, 20, 20, np.random.default_rng(0))
    jumps = np.mean(np.diff(idx, axis=1) % 5000 != 1)
    assert jumps == pytest.approx(1 / 20, rel=0.1)
