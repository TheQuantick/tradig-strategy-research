"""Section 6: controls (spec study-decision)."""

import numpy as np
import pandas as pd
import pytest

from engine import controls, core
from engine import indicators as ind
from engine import run


@pytest.fixture(scope="module")
def dev_4h():
    pf, inp = run.prepare("AUDUSD", "USDCAD", "4h")
    return pf, inp, core.simulate(inp)


def with_indicators(inp, x):
    return core.Inputs(inp.t, inp.a_ob, inp.a_oa, inp.b_ob, inp.b_oa, x, inp.swap_a, inp.swap_b, inp.pip_a, inp.pip_b)


# --- 6.1 Run S ---------------------------------------------------------------------------------------

def test_run_s_equals_run_f_when_the_hedges_agree(dev_4h):
    _, inp, f = dev_4h
    x = inp.ind
    same = ind.Indicators("ols", x.w, x.la, x.lb, x.beta, x.alpha, x.sigma, x.z, x.rho)   # beta_o = beta everywhere
    s = core.simulate(with_indicators(inp, same))
    pd.testing.assert_frame_equal(s.trades, f.trades, check_exact=True)


def test_run_s_uses_beta_o_everywhere(dev_4h, tmp_path):
    pf, _, _ = dev_4h
    s, man = run.run_cell("AUDUSD", "USDCAD", "4h", "S", out_dir=tmp_path,
                          prepared=run.prepare("AUDUSD", "USDCAD", "4h", hedge="ols", pf=pf))
    x = ind.of_frame(pf, hedge="ols")
    tr = s.trades
    assert man["hedge"] == "ols" and len(tr) == 297                  # the discovery count of run S on 4h
    assert np.array_equal(tr.beta.to_numpy(), x.beta[tr.signal.to_numpy()])
    assert np.allclose(tr.commission, 0.00007 * (1 + tr.beta.abs()), rtol=1e-15, atol=0)


# --- 6.2 Run R ---------------------------------------------------------------------------------------

def test_run_r_shares_run_fs_exit_and_cost_code(dev_4h):
    # Draws of 0 exactly at run F's signal bars and 1 elsewhere: with p in (0, 1), run R enters where run F does
    # (those bars are eligible and run F also bets toward the mean), so every later trade must match too.
    _, inp, f = dev_4h
    u = np.ones(len(inp.t))
    u[f.trades.signal.to_numpy()] = 0.0
    r = core.simulate(inp, mode=core.RANDOM, u=u, p_enter=0.5)
    pd.testing.assert_frame_equal(r.trades, f.trades, check_exact=True)


def test_replays_do_not_depend_on_chunking(dev_4h, monkeypatch):
    _, inp, f = dev_4h
    p = len(f.trades) / f.eligible_flat_closes
    a = controls.replay_stats(inp, p, 7, 40)
    monkeypatch.setattr(controls, "DRAW_BYTES", 8 * len(inp.t) * 3)          # chunks of 3 replays
    b = controls.replay_stats(inp, p, 7, 40)
    assert np.array_equal(a, b, equal_nan=True)
    assert np.array_equal(a[10:20], controls.replay_stats(inp, p, 7, 10, first=10), equal_nan=True)


@pytest.fixture(scope="module")
def run_r_4h(dev_4h):
    _, inp, f = dev_4h
    return controls.run_r(inp, f)


def test_calibration(run_r_4h, dev_4h):
    r = run_r_4h
    assert abs(r.steps[-1]["pilot_entries_over_f"] - 1) <= 0.01
    assert abs(r.mean_entries / r.entries_f - 1) <= 0.01            # the scored replays, not only the pilots
    assert r.p_start == pytest.approx(292 / dev_4h[2].eligible_flat_closes)
    assert (r.seed, r.pilot_seed, r.replays, len(r.stats)) == (20261023, 20261024, 10_000, 10_000)
    assert 0.0 <= r.p_value <= 1.0


def test_calibration_does_not_converge(dev_4h):
    _, inp, f = dev_4h
    with pytest.raises(controls.CalibrationError, match="did not reach"):
        controls.calibrate(inp, f, pilot=50, tol=1e-6, steps=2)


def test_run_r_is_deterministic(dev_4h):
    _, inp, f = dev_4h
    a = controls.run_r(inp, f, replays=200, pilot=200)
    b = controls.run_r(inp, f, replays=200, pilot=200)
    assert np.array_equal(a.stats, b.stats, equal_nan=True) and a.p_value == b.p_value


# --- 6.3 Run D ---------------------------------------------------------------------------------------

def test_run_d_keeps_run_fs_bars_and_recomputes_costs(dev_4h):
    _, inp, f = dev_4h
    tr = f.trades
    b, e, x, s = (tr[c].to_numpy() for c in ("beta", "entry", "exit", "side"))
    own = core.fixed(inp, s, b, e, x)
    cols = ["gross", "fills", "spread", "commission", "swap_a", "swap_b", "net"]
    assert np.array_equal(own, tr[cols].to_numpy())                   # run F's own sides give run F exactly
    flip = core.fixed(inp, -s, b, e, x)
    assert np.allclose(flip[:, 0], -own[:, 0], rtol=1e-15, atol=0)     # gross flips sign
    assert np.array_equal(flip[:, 3], own[:, 3])                       # commission depends on |beta| only
    assert not np.allclose(flip[:, 2], own[:, 2])                      # spread paid on the other side
    assert not np.allclose(flip[:, 4] + flip[:, 5], own[:, 4] + own[:, 5])   # swaps for the other side


def test_run_d(dev_4h):
    _, inp, f = dev_4h
    sides = controls.run_d_sides(len(f.trades), replays=500)
    assert set(np.unique(sides)) == {-1, 1} and abs(sides.mean()) < 0.02
    a = controls.run_d(inp, f, replays=500)
    b = controls.run_d(inp, f, replays=500)
    assert np.array_equal(a.means, b.means) and a.seed == 20261026
    assert a.observed == f.trades.net.mean() and 0 <= a.share_at_or_above <= 1


# --- 6.5 H1 and H2 bootstraps ------------------------------------------------------------------------

def test_h1_bootstrap():
    r = np.random.default_rng(1).normal(0.0005, 0.01, 400)
    a, b = controls.bootstrap_p(r), controls.bootstrap_p(r)
    assert a.seed == 20261022 and a.p_value == b.p_value and a.mean_r == r.mean()
    assert controls.bootstrap_p(np.full(50, -1e-4)).p_value == 1.0
    assert controls.bootstrap_p(np.full(50, 1e-4)).p_value == 0.0


def test_month_drawn_twice(monkeypatch):
    # Two months. F: month 0 has +3 (one trade), month 1 has -1 (one trade). S: nothing in month 0, 0 in month 1.
    # A resample drawing month 0 twice: F mean = (3 + 3) / 2 = 3, S has no trade -> undefined, counted at or below 0.
    # A resample drawing [0, 1]: F mean = (3 - 1) / 2 = 1, S mean = 0, d = 1 > 0.
    # A resample drawing month 1 twice: F mean = -1, S mean = 0, d = -1.
    class Fixed:
        def __init__(self, rows):
            self.rows, self.i = rows, 0

        def integers(self, lo, hi, shape):
            out = np.array([self.rows[(self.i + k) % len(self.rows)] for k in range(shape[0])])
            self.i += shape[0]
            return out

    monkeypatch.setattr(controls.np.random, "Generator", lambda *_: Fixed([[0, 1], [1, 1], [0, 0]]))
    res = controls.h2_bootstrap(np.array([3.0, -1.0]), np.array([0, 1]), np.array([0.0]), np.array([1]), 2, draws=3)
    assert res.d == pytest.approx(1.0) and res.p_value == pytest.approx(2 / 3)

    # And directly: a month drawn twice enters both runs twice.
    sf = np.bincount([0, 1], [3.0, -1.0], 2)
    nf = np.bincount([0, 1], minlength=2)
    idx = np.array([0, 0])
    assert sf[idx].sum() == 6.0 and nf[idx].sum() == 2


def test_h2_zero_when_s_equals_f(dev_4h):
    pf, inp, f = dev_4h
    m = controls.months_between(int(pf.t[inp.ind.w.m]), int(pf.t[-1]))
    k = controls.month_index(pf.t[f.trades.signal.to_numpy()], m)
    net = f.trades.net.to_numpy()
    res = controls.h2_bootstrap(net, k, net, k, len(m))
    assert res.d == 0.0 and res.p_value == 1.0            # d = 0 on every resample (at or below 0)
    rng = np.random.Generator(np.random.PCG64(controls.SEED_H2))
    idx = rng.integers(0, len(m), (1000, len(m)))
    sf, nf = np.bincount(k, net, len(m)), np.bincount(k, minlength=len(m))
    dd = sf[idx].sum(1) / nf[idx].sum(1) - sf[idx].sum(1) / nf[idx].sum(1)
    assert (dd == 0).all()


def test_h2_is_deterministic(dev_4h):
    pf, inp, f = dev_4h
    _, inp_s = run.prepare("AUDUSD", "USDCAD", "4h", hedge="ols", pf=pf)
    s = core.simulate(inp_s)
    m = controls.months_between(int(pf.t[inp.ind.w.m]), int(pf.t[-1]))
    kf = controls.month_index(pf.t[f.trades.signal.to_numpy()], m)
    ks = controls.month_index(pf.t[s.trades.signal.to_numpy()], m)
    a = controls.h2_bootstrap(f.trades.net, kf, s.trades.net, ks, len(m))
    b = controls.h2_bootstrap(f.trades.net, kf, s.trades.net, ks, len(m))
    assert a == b and a.seed == 20261025 and a.months == len(m)
    assert a.d == pytest.approx(f.trades.net.mean() - s.trades.net.mean())
