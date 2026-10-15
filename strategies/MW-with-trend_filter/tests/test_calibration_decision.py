"""Specs gap-calibration and decision (tasks 7.1, 7.3 logic, 8.2-8.4)."""

import json

import numpy as np
import pandas as pd
import pytest

from engine import calibration as cal
from engine import decision as dec
from engine.execution import run, tp_types
from test_detector_regression import VECTORS, ny_ms, run_vector
from test_trade_execution import study1_bars
from vectors_util import vector_bars


def ms(s):
    return pd.Timestamp(s, tz="UTC").value // 1_000_000


# --- 7.1 split and percentile

def test_trade_straddling_the_split_is_in_sample():
    assert cal.is_in_sample([ms("2021-08-24 10:00")]).tolist() == [True]


def test_entry_exactly_at_the_split_is_oos():
    assert cal.is_in_sample([ms("2021-08-25 00:00")]).tolist() == [False]
    assert cal.SPLIT_MS == ms("2021-08-25 00:00")


def test_interpolated_value():
    assert cal.percentile_type7([0.06, 0.01, 0.03, 0.05, 0.02, 0.04], 0.40) == pytest.approx(0.03)


def test_between_two_values():
    assert cal.percentile_type7([0.10, 0.20, 0.30, 0.40], 0.40) == pytest.approx(0.22)


def test_type7_matches_numpy_linear():
    x = np.random.default_rng(1).random(57)
    assert cal.percentile_type7(x, 0.4) == pytest.approx(np.percentile(x, 40, method="linear"), rel=1e-15)


def test_n_min_is_93_for_q_040():
    assert cal.n_min(40) == 93


def trades_with(gaps_is, gaps_oos):
    return ([{"entry_t": ms("2018-01-01"), "gap": g} for g in gaps_is]
            + [{"entry_t": ms("2023-01-01"), "gap": g} for g in gaps_oos])


def test_no_oos_data_used():
    a = cal.calibrate(trades_with([0.1, 0.2, 0.3, 0.4], [9.0, 9.0]))
    b = cal.calibrate(trades_with([0.1, 0.2, 0.3, 0.4], [0.0]))
    assert a["min_gap"] == b["min_gap"] == pytest.approx(0.22)
    assert a["n"] == 4


def test_small_sample_warning_and_file(tmp_path):
    small = cal.calibrate(trades_with(list(np.linspace(0, 1, 57)), []))
    big = cal.calibrate(trades_with(list(np.linspace(0, 1, 210)), []))
    assert small["warning"] and small["min_gap"] is not None
    assert big["warning"] is None
    logged = []
    path = tmp_path / "min_gap.json"
    cal.write_min_gap({("EURUSD", "4h"): small, ("EURUSD", "1h"): big}, path, "abc123", log=logged.append)
    assert logged == ["MIN_GAP_WARNING pair=EURUSD tf=4h n=57 n_min=93"]
    data = json.loads(path.read_text())
    assert data["commit"] == "abc123" and data["values"]["EURUSD"]["4h"]["warning"]
    assert cal.read_min_gap(path, "EURUSD", "1h") == big["min_gap"]


# --- 8.2 random direction

def real_member():
    bars = study1_bars()
    from engine.swings import theta_series
    res = run(bars, theta_series(bars.bid[:, 3]), bar_ms=15 * 60_000, mode="trend")
    return bars, tp_types(res.turning_points, len(bars)), res.trades


def test_random_direction_determinism_and_range():
    bars, conf, trades = real_member()
    a = dec.random_direction(bars, conf, trades, replications=200)
    b = dec.random_direction(bars, conf, trades, replications=200)
    assert a == b
    assert 1 / 201 <= a["p_rd"] <= 1


def test_overlap_skipped():
    # two entries one bar apart: whichever direction the first draw takes, its trade is still open at the next
    v = next(x for x in VECTORS if x["name"] == "double_bottom_basic")
    bars = vector_bars(v)
    res = run_vector(v)
    conf = tp_types(res.turning_points, len(bars))
    tr = res.trades[0]
    second = dict(tr, entry_bar=tr["entry_bar"] + 1)
    sims = []
    orig = dec.simulate_trade

    def spy(*a, **k):
        out = orig(*a, **k)
        sims.append(out)
        return out
    dec.simulate_trade = spy
    try:
        dec.random_direction(bars, conf, [tr, second], replications=50)
    finally:
        dec.simulate_trade = orig
    assert all(s["entry_bar"] == tr["entry_bar"] for s in sims)  # the second entry is never simulated


# --- 8.3 random filter

def test_pool_larger_than_k():
    rng = np.random.default_rng(0)
    pool = rng.normal(0, 1, 200)
    member = pool[:140]
    out = dec.random_filter(member, pool, replications=500)
    assert out["reason"] is None and 0 < out["p_rf"] <= 1
    assert dec.random_filter(member, pool, replications=500) == out  # fixed seed


def test_k_above_the_pool_size_fails():
    out = dec.random_filter(np.zeros(10), np.zeros(5))
    assert out["p_rf"] is None and "more than its pool" in out["reason"]


def test_filter_that_picks_the_best_trades_rejects():
    pool = np.linspace(-1, 1, 200)
    assert dec.random_filter(pool[-50:], pool, replications=2000)["p_rf"] == pytest.approx(1 / 2001)


def test_trades_outside_the_pool_counted():
    pool = [{"entry_bar": 10, "dir": 1}, {"entry_bar": 50, "dir": -1}]
    member = [{"entry_bar": 10, "dir": 1}, {"entry_bar": 30, "dir": 1}]
    assert dec.outside_pool(member, pool) == 1


# --- 8.4 Holm and the pass rule

def test_step_down_stops():
    p = {"15m_off": 0.004, "1h_off": 0.011, "4h_off": 0.012, "15m_on": 0.3, "1h_on": 0.5, "4h_on": None}
    out = dec.holm(p)
    assert out["15m_off"] and not out["1h_off"] and not out["4h_off"]
    assert not any(out[k] for k in ("15m_on", "1h_on", "4h_on"))


def test_holm_thresholds():
    p = {"a": 0.0083, "b": 0.0099, "c": 0.0124, "d": 0.0166, "e": 0.0249, "f": 0.0499}
    assert all(dec.holm(p).values())


def test_positive_p_value_but_negative_mean_fails():
    assert dec.label(100, -0.00001, True) == "FAIL"


def test_too_few_trades():
    assert dec.label(23, 0.01, True) == "INSUFFICIENT"
    assert dec.label(30, 0.01, True) == "LEAD"
