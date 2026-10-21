"""Spec study-decision: bootstrap, run R (forced entries, direction, determinism, calibration), H2. IS only."""

import numpy as np
import pytest

from engine import controls, core, run

UNTIL = run.OOS_START


@pytest.fixture(scope="module")
def f_4h():
    return run.run_pair("EURUSD", "4h", "F", UNTIL, None)


@pytest.mark.parametrize("tf", ["1h", "5m"])
def test_same_management(tf):
    """Forcing the control's entry bars and directions to run F's reproduces F's positions, fills and P&L."""
    prep, f = run.run_pair("EURUSD", tf, "F", UNTIL, None)
    res = controls.forced(prep, f)
    a, b = f["positions"], res.positions
    assert len(b) == len(a) > 0
    cols = [core.P_SIG, core.P_DIR, core.P_ENTRY_BAR, core.P_ENTRY_PX, core.P_STOP, core.P_U, core.P_GROSS,
            core.P_COMM, core.P_SWAP, core.P_NET, core.P_R, core.P_EXIT_T]
    assert np.array_equal(a.to_numpy()[:, cols], b[:, cols])
    assert np.array_equal(f["halves"].to_numpy(), res.halves, equal_nan=True)


def test_direction_toward_the_middle_band(f_4h):
    prep, f = f_4h
    x = prep.inputs
    n = len(x.t0)
    res = core.run(x, core.Params(), core.RANDOM, draws=np.zeros(n), p_enter=np.full(n, 0.5))
    assert len(res.positions) > 50
    for p in res.positions:
        t = int(p[core.P_SIG])
        assert x.adx[t] < 25
        assert p[core.P_DIR] == (-1 if x.c[t] > x.mid[t] else 1)
        assert x.c[t] != x.mid[t]


def test_run_r_determinism(f_4h):
    prep, f = f_4h
    p, _ = controls.entry_probability(prep, f)
    a = controls._replay_stats(prep, p, 7, 40, core.Params(), controls._cap(f))
    b = controls._replay_stats(prep, p, 7, 40, core.Params(), controls._cap(f))
    assert np.array_equal(a, b, equal_nan=True)
    c = controls._replay_stats(prep, p, 8, 40, core.Params(), controls._cap(f))
    assert not np.array_equal(a, c, equal_nan=True)


def test_replays_match_the_full_core(f_4h):
    """The lean replay path (full = False) gives the same positions as the full core with the same draws."""
    prep, f = f_4h
    p, _ = controls.entry_probability(prep, f)
    n = len(prep.inputs.t0)
    child = np.random.SeedSequence(7).spawn(1)[0]
    d = np.random.Generator(np.random.PCG64(child)).random(n)
    full = core.run(prep.inputs, core.Params(), core.RANDOM, draws=d, p_enter=p)
    st = controls._replay_stats(prep, p, 7, 1, core.Params(), controls._cap(f))
    assert st[0, 2] == len(full.positions) and st[0, 3] == pytest.approx(full.positions[:, core.P_R].mean(), abs=1e-12)


def test_calibration(f_4h):
    """The pilots' mean entries end within 1% of run F's; seed, pilot count and steps are recorded."""
    prep, f = f_4h
    p, info = controls.calibrate(prep, f, pilot=200)
    c = info["calibration"]
    assert c["seed"] == controls.SEED_CALIBRATION and c["pilot_replays"] == 200 and len(c["steps"]) >= 1
    assert abs(c["steps"][-1]["ratio_IS"] - 1) <= 0.01
    assert info["IS"]["entries"] == len(f["positions"])
    assert 0 < info["IS"]["p_calibrated"] <= 1


def test_bootstrap_determinism():
    r = np.random.default_rng(1).normal(0.15, 1.0, 300)
    a, b = controls.bootstrap_p(r), controls.bootstrap_p(r)
    assert a.p_value == b.p_value and a.seed == controls.SEED_BOOT
    assert 0 < a.p_value < 0.5
    assert controls.bootstrap_p(r - 1.0).p_value > 0.99


def test_interval_touching_zero():
    assert not controls.h2_supported(-0.01)
    assert controls.h2_supported(0.001)
    rng = np.random.default_rng(2)
    h = controls.h2_bootstrap(rng.normal(0.3, 1, 400), rng.normal(0.0, 1, 400))
    h2 = controls.h2_bootstrap(rng.normal(0.3, 1, 400), rng.normal(0.0, 1, 400))
    assert h.seed == controls.SEED_H2 and h.lo < h.diff < h.hi
    assert controls.h2_bootstrap([0.1, 0.2], [0.0]).lo == controls.h2_bootstrap([0.1, 0.2], [0.0]).lo
    assert h2.n_low_adx == 400


def test_h2_split():
    import pandas as pd
    pos = pd.DataFrame({"adx": [10.0, 25.0, 30.0, 24.99], "R": [1.0, 2.0, 3.0, 4.0]})
    low, high = controls.h2_split(pos)
    assert low.tolist() == [1.0, 4.0] and high.tolist() == [2.0, 3.0]
