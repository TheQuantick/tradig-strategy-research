"""Spec trade-execution: indicators, the entry decision with the trend and gap filters, exits and the
look-ahead assertion (tasks 4.1-4.6)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine.bars import Bars
from engine.costs import COMMISSION
from engine.execution import LookAheadError, assert_no_look_ahead, run
from engine.indicators import atr_wilder, sma, trend_and_gap
from test_detector_regression import BAR_MS, VECTORS, ny_ms, run_vector
from vectors_util import vector_bars, vector_theta

ROOT = Path(__file__).resolve().parents[1]
DB = next(v for v in VECTORS if v["name"] == "double_bottom_basic")  # long DB: signal bar 13, entry 14, exit 18


def ind_for(n, agree_at: dict[int, int] | None = None, gap=0.5):
    """Indicator arrays where SMA20 - SMA50 has the given sign at the given bars (+1 / -1 / 0), +1 elsewhere."""
    fast, slow = np.full(n, 1.01), np.full(n, 1.00)
    for bar, sign in (agree_at or {}).items():
        fast[bar] = 1.00 + 0.01 * sign
    return {"sma_fast": fast, "sma_slow": slow, "gap": np.full(n, float(gap))}


# --- 4.1 indicators

def test_gap_value():
    assert abs(150.200 - 150.100) / 0.500 == pytest.approx(0.2)
    bid = np.tile([150.0, 150.25, 149.75, 150.0], (60, 1))
    bid[:, 3] = np.r_[np.full(30, 150.0), np.full(30, 150.5)]
    out = trend_and_gap(bid)
    t = 59
    assert out["gap"][t] == pytest.approx(abs(out["sma_fast"][t] - out["sma_slow"][t]) / out["atr"][t], rel=1e-15)


def test_sma_window_and_warm_up():
    close = np.arange(1.0, 61.0)
    s = sma(close, 20)
    assert np.isnan(s[:19]).all()
    assert s[19] == pytest.approx(np.mean(close[:20]))
    assert s[59] == pytest.approx(np.mean(close[40:60]))


def test_atr_seed_and_recursion_by_hand():
    rng = np.random.default_rng(7)
    c = 1.1 + np.cumsum(rng.normal(0, 1e-3, 40))
    h, l = c + 0.002, c - 0.0015
    bid = np.column_stack([c, h, l, c])
    a = atr_wilder(bid)
    tr = [max(h[k] - l[k], abs(h[k] - c[k - 1]), abs(l[k] - c[k - 1])) for k in range(1, 40)]
    assert np.isnan(a[:14]).all()
    want = sum(tr[:14]) / 14
    assert a[14] == pytest.approx(want, rel=1e-14)
    for k in range(15, 40):
        want = (13 * want + tr[k - 1]) / 14
        assert a[k] == pytest.approx(want, rel=1e-12)


# --- 4.2 entry decision

def outcomes(res):
    return [(e["bar"], e["outcome"]) for e in res.breakouts()]


def test_trend_agrees():
    n = len(DB["bars"])
    res = run_vector(DB, mode="trend", ind=ind_for(n, {13: +1}))
    assert outcomes(res) == [(13, "taken")]
    assert [(tr["signal_bar"], tr["entry_bar"], tr["dir"]) for tr in res.trades] == [(13, 14, 1)]


def test_trend_disagrees_consumes_the_setup():
    n = len(DB["bars"])
    res = run_vector(DB, mode="trend", ind=ind_for(n, {13: -1}))
    assert outcomes(res) == [(13, "rejected_trend")]
    assert res.trades == []
    rej = [e for e in res.setup_events() if e["kind"] == "reject"]
    assert [(e["bar"], e["cause"]) for e in rej] == [(13, "rejected_trend")]
    # later closes above the same neckline open nothing: the setup is gone
    neck = rej[0]["neckline"]
    later = [i for i, b in enumerate(DB["bars"]) if i > 13 and b["bid"][3] > neck]
    assert later, "vector should close above the neckline again after the breakout"
    assert all(e["bar"] == 13 for e in res.breakouts())


def test_equal_averages_reject():
    n = len(DB["bars"])
    res = run_vector(DB, mode="trend", ind=ind_for(n, {13: 0}))
    assert outcomes(res) == [(13, "rejected_trend")]


def test_gap_at_the_cut_off_trades_and_below_rejects():
    n = len(DB["bars"])
    ind = ind_for(n, {13: +1}, gap=0.25)
    assert outcomes(run_vector(DB, mode="trend+gap", min_gap=0.25, ind=ind)) == [(13, "taken")]
    assert outcomes(run_vector(DB, mode="trend+gap", min_gap=np.nextafter(0.25, 1), ind=ind)) == [(13, "rejected_gap")]


def test_gap_mode_needs_min_gap():
    with pytest.raises(ValueError, match="min_gap"):
        run_vector(DB, mode="trend+gap", ind=ind_for(len(DB["bars"])))


def test_trend_check_before_gap_check():
    n = len(DB["bars"])
    res = run_vector(DB, mode="trend+gap", min_gap=1.0, ind=ind_for(n, {13: -1}, gap=0.0))
    assert outcomes(res) == [(13, "rejected_trend")]


def test_gap_logged_in_every_mode():
    n = len(DB["bars"])
    ind = ind_for(n, {13: +1}, gap=0.37)
    for mode, kw in (("none", {}), ("trend", {}), ("trend+gap", {"min_gap": 0.1})):
        res = run_vector(DB, mode=mode, ind=ind, **kw)
        assert res.breakouts()[0]["gap"] == 0.37
        assert res.trades[0]["gap"] == 0.37


# --- 4.3 exits and position rules: with the trend agreeing at every breakout, mode trend = mode none

def agreeing_ind(v):
    base = run_vector(v, mode="none", ind=ind_for(len(v["bars"])))
    return base, ind_for(len(v["bars"]), {e["bar"]: e["dir"] for e in base.breakouts()})


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_trend_mode_equals_unfiltered_when_trend_always_agrees(v):
    base, ind = agreeing_ind(v)
    res = run_vector(v, mode="trend", ind=ind)
    keys = ("dir", "signal_bar", "entry_bar", "entry_fill", "stop", "exit_bar", "exit_fill", "exit_reason", "ret")
    assert [{k: tr[k] for k in keys} for tr in res.trades] == [{k: tr[k] for k in keys} for tr in base.trades]


def test_scenarios_covered_by_vectors():
    covers = {c for v in VECTORS for c in v["covers"]}
    for needed in ("stop_gap", "time_stop", "same_bar_reversal", "study_start", "discarded_setup"):
        assert any(needed in c for c in covers), needed


def test_trend_flip_during_a_trade_changes_nothing():
    n = len(DB["bars"])
    ind = ind_for(n, {13: +1, 15: -1, 16: -1, 17: -1})
    res = run_vector(DB, mode="trend", ind=ind)
    base = run_vector(DB, mode="none")
    assert [(tr["exit_bar"], tr["exit_reason"]) for tr in res.trades] == [(tr["exit_bar"], tr["exit_reason"]) for tr in base.trades]


def test_stop_exactly_touched_does_not_trigger():
    bars = vector_bars(DB)
    base = run_vector(DB, mode="none")
    tr = base.trades[0]
    bid = bars.bid.copy()
    bid[tr["entry_bar"] + 1, 2] = tr["stop"]  # bid low exactly at the stop
    b2 = Bars(bars.t, bid, bars.ask)
    res = run(b2, vector_theta(DB, b2.bid[:, 3]), bar_ms=BAR_MS, mode="none",
              study_start_ms=ny_ms(DB["params"]["study_start_ny"]))
    assert [(x["exit_bar"], x["exit_reason"]) for x in res.trades] == [(tr["exit_bar"], tr["exit_reason"])]
    bid[tr["entry_bar"] + 1, 2] = np.nextafter(tr["stop"], 0)  # one tick below: stop
    b3 = Bars(bars.t, bid, bars.ask)
    res = run(b3, vector_theta(DB, b3.bid[:, 3]), bar_ms=BAR_MS, mode="none",
              study_start_ms=ny_ms(DB["params"]["study_start_ny"]))
    assert res.trades[0]["exit_reason"] == "stop" and res.trades[0]["exit_bar"] == tr["entry_bar"] + 1


def test_warm_up_breakout_logged_before_study():
    v = next(x for x in VECTORS if x["name"] == "study_start")
    base, ind = agreeing_ind(v)
    res = run_vector(v, mode="trend", ind=ind)
    assert any(o == "before_study" for _, o in outcomes(res))


# --- 4.4 benchmarks

def test_unfiltered_rule_trades_a_trend_rejected_breakout():
    n = len(DB["bars"])
    ind = ind_for(n, {13: -1})
    assert run_vector(DB, mode="trend", ind=ind).trades == []
    assert len(run_vector(DB, mode="none", ind=ind).trades) == 1


# --- 4.5 trade log and cost accounting

@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_gross_minus_net_is_commission_minus_swaps(v):
    for tr in run_vector(v).trades:
        assert tr["gross"] - tr["ret"] == pytest.approx(COMMISSION - tr["swap"], abs=1e-12)


def study1_bars(pair="USDJPY"):
    """Study 1's local 15m export (gitignored); only used as realistic input for engine-level checks."""
    p = ROOT.parent / "MW-patterns-forex" / "data" / "bars" / f"{pair}_15m.parquet"
    if not p.exists():
        pytest.skip("study 1 bars not present in this checkout")
    df = pd.read_parquet(p)
    df = df[(df.bid_volume > 0) & (df.ask_volume > 0)]
    df = df[df.time_ms < pd.Timestamp("2016-01-01", tz="UTC").value // 1_000_000].reset_index(drop=True)
    return Bars(df.time_ms.to_numpy("int64"), df[["bid_open", "bid_high", "bid_low", "bid_close"]].to_numpy(float),
                df[["ask_open", "ask_high", "ask_low", "ask_close"]].to_numpy(float))


def test_engine_on_real_usdjpy_bars_logs_and_accounts():
    from engine.bars import load_swaps
    from engine.swings import theta_series
    bars = study1_bars()
    swaps = load_swaps("USDJPY", ROOT / "data")
    theta = theta_series(bars.bid[:, 3])
    res = run(bars, theta, swaps, bar_ms=15 * 60_000, mode="trend")
    assert len(res.trades) > 100
    assert_no_look_ahead(res)
    outs = {e["outcome"] for e in res.breakouts()}
    assert {"taken", "rejected_trend"} <= outs
    for tr in res.trades:
        assert tr["gross"] - tr["ret"] == pytest.approx(COMMISSION - tr["swap"], abs=1e-12)
        assert (tr["sma_fast"] > tr["sma_slow"]) == (tr["dir"] == 1)
    # every trade's breakout is logged as taken, at its signal bar
    taken = {e["bar"] for e in res.breakouts() if e["outcome"] == "taken"}
    assert {tr["signal_bar"] for tr in res.trades} <= taken


# --- 4.6 look-ahead assertion

def test_look_ahead_assertion_stops_on_entry_at_signal_bar():
    res = run_vector(DB)
    assert_no_look_ahead(res)
    res.trades[0]["entry_bar"] = res.trades[0]["signal_bar"]
    with pytest.raises(LookAheadError, match="trade 0"):
        assert_no_look_ahead(res)
