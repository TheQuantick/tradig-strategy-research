"""Task 7.2: bootstrap, GO rule with Holm over three timeframes, and power (analysis/s2_decision.py)."""

from statistics import NormalDist

import numpy as np
import pytest

from analysis.s2_decision import go_decision, min_detectable_sharpe, paired_sharpe, power_statement


def test_holm_step_down_scenario():
    dec = go_decision({"4h": 0.010, "1h": 0.030, "15m": 0.040}, {"4h": 1e-4, "1h": 1e-4, "15m": 1e-4})
    assert dec["4h"]["go"] and dec["4h"]["threshold"] == pytest.approx(0.05 / 3)
    assert not dec["1h"]["go"] and dec["1h"]["threshold"] == pytest.approx(0.025)
    assert not dec["15m"]["go"]


def test_negative_mean_is_no_go():
    dec = go_decision({"4h": 0.001, "1h": 0.002, "15m": 0.003}, {"4h": -0.00002, "1h": 1e-4, "15m": 1e-4})
    assert dec["4h"]["passed"] and not dec["4h"]["go"]
    assert dec["1h"]["go"] and dec["15m"]["go"]


def test_family_is_three_timeframes():
    with pytest.raises(ValueError):
        go_decision({"4h": 0.01, "1h": 0.01, "15m": 0.01, "1d": 0.01}, {"4h": 1, "1h": 1, "15m": 1, "1d": 1})


def test_bootstrap_reproducible():
    rng = np.random.default_rng(1)
    a, b = rng.normal(0, 0.01, 800), rng.normal(0, 0.01, 800)
    r1 = paired_sharpe(a, b, np.sqrt(260), "4h", 1000, seed=5)
    r2 = paired_sharpe(a, b, np.sqrt(260), "4h", 1000, seed=5)
    assert r1["p_sharpe"] == r2["p_sharpe"] and np.array_equal(r1["diffs"], r2["diffs"])


def test_equal_strategies_give_p_near_half_on_average():
    """When S2-A and S2-0 have the same distribution, p_sharpe is about uniform: its average is near 0.5."""
    rng = np.random.default_rng(11)
    ps = []
    for _ in range(60):
        common = rng.normal(0, 0.01, 600)
        a = common + rng.normal(0, 0.005, 600)
        b = common + rng.normal(0, 0.005, 600)
        ps.append(paired_sharpe(a, b, np.sqrt(260), "1h", 400, seed=int(rng.integers(1 << 30)))["p_sharpe"])
    assert np.mean(ps) == pytest.approx(0.5, abs=0.08)


def test_power_formula():
    z = NormalDist().inv_cdf
    assert min_detectable_sharpe(0.2, 0.05 / 3) == pytest.approx((z(1 - 0.05 / 3) + z(0.8)) * 0.2)
    dec = go_decision({"4h": 0.010, "1h": 0.030, "15m": 0.040}, {"4h": 1, "1h": 1, "15m": 1})
    pw = power_statement({"4h": 0.2, "1h": 0.1, "15m": 0.05}, dec)
    assert pw["1h"]["mde_at_threshold"] == pytest.approx((z(1 - 0.025) + z(0.8)) * 0.1)
    assert pw["15m"]["mde_at_strictest"] == pytest.approx((z(1 - 0.05 / 3) + z(0.8)) * 0.05)
