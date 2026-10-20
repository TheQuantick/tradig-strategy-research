"""Spec study-decision: random-direction flips, run R, forced entries, H2 bootstrap (pre-freeze: IS data only)."""

import numpy as np
import pandas as pd
import pytest

from engine import controls, core, run


@pytest.fixture(scope="module")
def eurusd_f():
    return run.run_pair("EURUSD", "F", run.OOS_START, out=None)


def test_flip_determinism(eurusd_f):
    prep, f = eurusd_f
    pos, un = f["positions"], f["units"]
    rf = controls.flipped_r(prep, pos, un)
    a = controls.random_direction(pos["R"].to_numpy(), rf)
    b = controls.random_direction(pos["R"].to_numpy(), rf)
    assert a.p_value == b.p_value and np.array_equal(a.draws_mean_r, b.draws_mean_r) and a.seed == 20261019
    c = controls.random_direction(pos["R"].to_numpy(), rf, seed=1)
    assert not np.array_equal(a.draws_mean_r, c.draws_mean_r)


def test_swaps_follow_the_flipped_side(eurusd_f):
    """A long Unit flipped to a short is charged the table's short swap for the same rollovers."""
    prep, f = eurusd_f
    pos, un = f["positions"], f["units"]
    k = int(pos.index[(pos["dir"] == 1) & (pos["hold_bars"] > 12)][0])
    p, u = pos.loc[k], un[un["pos"] == k]
    sw = prep.swaps
    lo, hi = np.searchsorted(sw.t, u["t"].iloc[0], "right"), np.searchsorted(sw.t, p["exit_t"], "right")
    assert hi > lo                                                     # held through rollovers
    rf = controls.flipped_r(prep, pos.loc[[k]], un)[0]
    # Rebuild the flipped R by hand with the short column.
    p_in = u["px"].to_numpy() - u["spread"].to_numpy()
    p_out = p["exit_px"] + p["exit_spread"]
    gross = -p["U"] * (p_out - p_in).sum() * p["v_exit"]
    short_credit = sum(sw.usd_short[np.searchsorted(sw.t, t, "right"):hi].sum() for t in u["t"])
    assert rf == pytest.approx((gross - p["comm"] + p["U"] * short_credit) / p["risk"], rel=1e-12)
    # And it differs from using the long column.
    long_credit = sum(sw.usd_long[np.searchsorted(sw.t, t, "right"):hi].sum() for t in u["t"])
    assert short_credit != long_credit


def test_flip_reprices_market_fills_on_the_other_side():
    """A long entered at O_ask and closed at O becomes a short sold at O and bought back at O_ask."""
    pos = pd.DataFrame({"dir": [1], "U": [1000.0], "exit_px": [1.2000], "exit_spread": [0.0002], "v_exit": [1.0],
                        "comm": [0.0], "risk": [100.0], "exit_t": [0]})
    un = pd.DataFrame({"pos": [0], "px": [1.1002], "spread": [0.0002], "t": [0]})

    class P:
        class swaps:
            @staticmethod
            def credit(d, a, b):
                return np.zeros(len(a))
    r = controls.flipped_r(P, pos, un)[0]
    # Short sold at 1.1000 (bid), bought back at 1.2002 (ask): -0.1002 x 1000 = -100.2 USD = -1.002 R.
    assert r == pytest.approx(-1.002)


def test_same_management_forced_entries_reproduce_run_f(eurusd_f):
    prep, f = eurusd_f
    res = controls.forced(prep, f)
    fr = run.frames(res, prep.inputs.t4)
    a, b = f["positions"].drop(columns=["kind", "last_winner"]), fr["positions"].drop(columns=["kind", "last_winner"])
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    pd.testing.assert_frame_equal(f["units"], fr["units"], check_exact=True)
    assert (fr["positions"]["kind"] == core.K_FORCED).all()


def test_entry_probability(eurusd_f):
    prep, f = eurusd_f
    p, info = controls.entry_probability(prep, f)
    assert info["IS"]["entries"] == len(f["positions"])
    assert 0 < info["IS"]["p"] < 1 and (p[300:prep.n_is] == info["IS"]["p"]).all() and (p[:300] == 0).all()


def test_run_r_determinism(eurusd_f):
    prep, f = eurusd_f
    a = controls.run_r(prep, f, 0.0, replays=6, chunk=4, pilot=40)
    b = controls.run_r(prep, f, 0.0, replays=6, chunk=3, pilot=40)
    assert np.array_equal(a.stats, b.stats, equal_nan=True) and a.seed == 20261020
    assert a.p_enter == b.p_enter


def test_uncalibrated_p_overshoots_entries(eurusd_f):
    """The spec's raw p_w gives replays about 12% more entries than run F (they hold for less time)."""
    prep, f = eurusd_f
    r = controls.run_r(prep, f, 0.0, replays=200, calibrated=False)
    assert r.stats[:, 2].mean() / len(f["positions"]) - 1 > 0.05


def test_entry_count_after_calibration(eurusd_f):
    """Calibrated on pilots (seed 20261022), the scored replays' mean entries are within 5% of run F's."""
    prep, f = eurusd_f
    r = controls.run_r(prep, f, 0.0, replays=300, pilot=300)
    cal = r.p_enter["calibration"]
    assert cal["seed"] == 20261022 and abs(cal["steps"][-1]["ratio_IS"] - 1) <= 0.01
    assert r.p_enter["IS"]["p_calibrated"] < r.p_enter["IS"]["p"]
    assert abs(r.stats[:, 2].mean() / len(f["positions"]) - 1) < 0.05


def test_h2_interval_touching_zero():
    assert controls.h2_supported(-0.01) is False
    assert controls.h2_supported(0.0) is False
    assert controls.h2_supported(0.02) is True
    rng = np.random.default_rng(0)
    h = controls.h2_bootstrap(rng.normal(0.1, 1, 200), rng.normal(0.0, 1, 200))
    h2 = controls.h2_bootstrap(rng.normal(0.1, 1, 200), rng.normal(0.0, 1, 200))
    assert h.lo < h.diff < h.hi and h.seed == 20261021
    a, b = np.arange(10.0), np.arange(10.0) - 1
    assert controls.h2_bootstrap(a, b) == controls.h2_bootstrap(a, b)
