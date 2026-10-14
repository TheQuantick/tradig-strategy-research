"""Tests for analysis/study3_tests.py (tasks 5.1-5.4), on synthetic data only: nothing here reads the study window."""

import numpy as np
import pandas as pd
import pytest

from analysis.s2_controls import random_masks
from analysis.study3_tests import (family, falling_years, h1_checks, h2_checks, max_drawdown, min_detectable,
                                   one_pair_pool, p_rd, p_rf, power_statement, scaled, time_in_market)
from engine.s2_daily import DailyTriples


# ---------------------------------------------------------------- 5.1 p_rd

def test_p_rd_reproducible():
    rng = np.random.default_rng(1)
    lo, sh = rng.normal(0, 1e-3, 300), rng.normal(0, 1e-3, 300)
    a = p_rd(lo, sh, 1e-4, 2000, seed=7)
    b = p_rd(lo, sh, 1e-4, 2000, seed=7)
    assert a == b


def test_p_rd_symmetric_null_is_about_half():
    rng = np.random.default_rng(2)
    lo = rng.normal(0, 1e-3, 500)
    res = p_rd(lo, -lo, 0.0, 10_000, seed=3)        # ret_long = -ret_short: the null is symmetric around 0
    assert abs(res["null_mean"]) < 3 * res["se"] / np.sqrt(10_000) + 1e-6
    assert 0.47 < res["p_rd"] < 0.53


def test_p_rd_formula_by_hand():
    # Long and short outcomes equal: every replication's statistic is 0.01, so all 10 are >= 0.01 -> (1 + 10) / 11 = 1.
    assert p_rd([0.01, 0.01], [0.01, 0.01], 0.01, 10, seed=0)["p_rd"] == 1.0
    # Observed above anything a replication can reach (max 0.02): none counts -> (1 + 0) / 11.
    assert p_rd([0.02, 0.02], [0.0, 0.0], 0.03, 10, seed=0)["p_rd"] == pytest.approx(1 / 11)
    # Two crossovers, long +0.02 / short 0: a replication's mean is 0, 0.01 or 0.02. With observed 0.02 only
    # "both long" counts, so the count is that of draws with both coins long.
    res = p_rd([0.02, 0.02], [0.0, 0.0], 0.02, 1000, seed=5)
    coin = np.random.default_rng(5).random((1000, 2)) < 0.5
    assert res["p_rd"] == pytest.approx((1 + coin.all(axis=1).sum()) / 1001)


def test_p_rd_chunking_does_not_change_result():
    rng = np.random.default_rng(4)
    lo, sh = rng.normal(0, 1e-3, 50), rng.normal(0, 1e-3, 50)
    assert p_rd(lo, sh, 0.0, 1000, seed=9, chunk=1000)["p_rd"] == p_rd(lo, sh, 0.0, 1000, seed=9, chunk=1000)["p_rd"]


# ---------------------------------------------------------------- 5.2 p_rf

def synthetic_pool(n=60, seed=0):
    rng = np.random.default_rng(seed)
    days = pd.DatetimeIndex(pd.bdate_range("2020-01-01", periods=n + 5))
    trades = [{"dir": int(d), "cross_bar": 10 * k, "ret": float(r)}
              for k, (d, r) in enumerate(zip(rng.choice([-1, 1], n), rng.normal(0, 1e-3, n)))]
    tri = DailyTriples(days, np.arange(n, dtype=np.int64), np.arange(n, dtype=np.int64),
                       np.array([t["ret"] for t in trades]))
    dirs = np.array([t["dir"] for t in trades])
    mask = np.zeros(n, bool)
    mask[np.flatnonzero(dirs == 1)[:10]] = True
    mask[np.flatnonzero(dirs == -1)[:8]] = True
    return one_pair_pool(trades, mask, tri)


def test_p_rf_keeps_long_and_short_counts():
    pool = synthetic_pool()
    assert (int((pool.masks["S2-0G"] & (pool.dirs == 1)).sum()), int((pool.masks["S2-0G"] & (pool.dirs == -1)).sum())) == (10, 8)
    for m in random_masks(pool, "S2-0G", 500, np.random.default_rng(11)):
        assert int((m & (pool.dirs == 1)).sum()) == 10
        assert int((m & (pool.dirs == -1)).sum()) == 8


def test_p_rf_reproducible():
    pool = synthetic_pool()
    a, b = p_rf(pool, 500, seed=21), p_rf(pool, 500, seed=21)
    assert a == b
    assert (a["kept_long"], a["kept_short"]) == (10, 8)


# ---------------------------------------------------------------- 5.3 Holm, checks, power

def ok():
    return {k: {"x": True} for k in ("H1-15m", "H1-1h", "H2")}


def test_holm_all_steps_pass():
    f = family({"H1-1h": 0.010, "H1-15m": 0.020, "H2": 0.030}, ok())
    assert all(f[k]["passed"] for k in f)
    assert [f[k]["threshold"] for k in ("H1-1h", "H1-15m", "H2")] == pytest.approx([0.05 / 3, 0.025, 0.05])


def test_holm_stop_at_first_failure():
    f = family({"H2": 0.001, "H1-1h": 0.030, "H1-15m": 0.040}, ok())
    assert f["H2"]["passed"] and not f["H1-1h"]["passed"] and not f["H1-15m"]["passed"]


def test_holm_smallest_fails():
    f = family({"H1-1h": 0.020, "H1-15m": 0.030, "H2": 0.040}, ok())
    assert not any(f[k]["passed"] for k in f)


def test_family_is_exactly_three_tests():
    with pytest.raises(ValueError):
        family({"H1-1h": 0.01, "H2": 0.01}, ok())


def test_h1_positive_but_not_significant():
    c = ok() | {"H1-1h": h1_checks(0.0002)}
    f = family({"H1-1h": 0.09, "H1-15m": 0.5, "H2": 0.5}, c)
    assert c["H1-1h"]["mean_above_zero"] and not f["H1-1h"]["passed_test"]


def test_h2_filter_only_reduces_losses():
    c = h2_checks(-0.00002, -0.00010)
    assert not c["s20g_mean_above_zero"] and c["s20g_mean_above_s20"]
    f = family({"H1-1h": 0.5, "H1-15m": 0.5, "H2": 0.001}, ok() | {"H2": c})
    assert f["H2"]["passed"] and not f["H2"]["passed_test"]


def test_power_value():
    assert min_detectable(0.0001) == pytest.approx(0.000297)          # 2.970 x 0.010% = 0.0297% per trade
    assert power_statement(0.0003, 0.0, 0.0001, passed=False)["verdict"] == "no effect of that size"
    assert power_statement(0.0001, 0.0, 0.0001, passed=False)["verdict"] == "too little data to tell"
    assert "verdict" not in power_statement(0.0005, 0.0, 0.0001, passed=True)


# ---------------------------------------------------------------- 5.4 reported results

def test_scaled_buy_and_hold():
    assert scaled(0.200, 0.95) == pytest.approx(0.190)


def test_falling_year_rule():
    ny = pd.DatetimeIndex(["2019-01-02 00:00", "2019-06-01 00:00", "2019-12-31 16:00", "2020-01-02 00:00",
                           "2020-12-31 16:00"]).tz_localize("America/New_York")
    t = ny.tz_convert("UTC").as_unit("ms").asi8.astype(np.int64)
    fy = falling_years(t, np.array([109.60, 112.00, 108.70, 108.70, 103.30]), int(t[0]))
    assert bool(fy.loc[2019, "falling"]) and fy.loc[2019, "first_close"] == 109.60 and fy.loc[2019, "last_close"] == 108.70
    assert bool(fy.loc[2020, "falling"])
    fy = falling_years(t, np.array([109.60, 100.00, 109.70, 108.70, 108.70]), int(t[0]))
    assert not fy.loc[2019, "falling"] and not fy.loc[2020, "falling"]       # equal is not below


def test_window_start_trims_first_year():
    ny = pd.DatetimeIndex(["2013-12-31 10:00", "2014-01-02 00:00", "2014-12-31 16:00"]).tz_localize("America/New_York")
    t = ny.tz_convert("UTC").as_unit("ms").asi8.astype(np.int64)
    fy = falling_years(t, np.array([90.0, 105.0, 104.0]), int(t[1]))
    assert list(fy.index) == [2014] and bool(fy.loc[2014, "falling"])


def test_time_in_market_and_drawdown():
    t15 = np.arange(0, 100, dtype=np.int64) * 900_000
    trades = [{"entry_t": 10 * 900_000, "exit_t": 30 * 900_000}, {"entry_t": 30 * 900_000, "exit_t": 35 * 900_000}]
    assert time_in_market(trades, t15) == pytest.approx(0.25)                 # bars 10..34, no double count at 30
    assert max_drawdown(np.array([0.01, -0.02, 0.005, -0.01, 0.03])) == pytest.approx(-0.025)
