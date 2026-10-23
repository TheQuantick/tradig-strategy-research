"""Section 3: indicators (spec spread-indicators)."""

from fractions import Fraction

import numpy as np
import pandas as pd
import pytest

from engine import indicators as ind
from engine import run
from research import statarb


# --- 3.1 Params and windows --------------------------------------------------------------------------

def test_4h_windows():
    w = ind.BASE.windows("4h")
    assert (w.h, w.m, w.t_max) == (126, 1008, 504)


def test_base_windows_all_timeframes():
    got = {tf: ind.BASE.windows(tf) for tf in ("15m", "1h", "4h")}
    assert [(w.h, w.m, w.t_max) for w in got.values()] == [(2016, 16128, 8064), (504, 4032, 2016), (126, 1008, 504)]
    assert ind.BASE == ind.Params(21, 8, 2.0)


def test_horizon_neighbour_windows():
    w = ind.Params(h_days=30).windows("1h")
    assert (w.h, w.m, w.t_max) == (720, 5760, 2880)
    w = ind.Params(h_days=10).windows("1h")
    assert (w.h, w.m, w.t_max) == (240, 1920, 960)
    w = ind.Params(m_mult=16).windows("1h")                 # M neighbour: T_max still follows H
    assert (w.h, w.m, w.t_max) == (504, 8064, 2016)


# --- 3.2 Kalman filter, hedges, spread statistics ----------------------------------------------------

def kalman_by_hand(y, x, m):
    """The spec's five steps in exact rational arithmetic."""
    y, x = [Fraction(v) for v in y], [Fraction(v) for v in x]
    mx = sum(x[:m]) / m
    xc = [v - mx for v in x]
    # Step 2: least squares of y on (1, xc) over bars 0..m-1. xc sums to 0 there, so the normal equations split.
    sxx = sum(v * v for v in xc[:m])
    b = sum(xc[i] * y[i] for i in range(m)) / sxx
    a = sum(y[:m]) / m
    q_a = Fraction(1, m * m)
    q_b = q_a / max(sxx / m, Fraction(1, 10 ** 12))
    p00, p01, p11 = q_a * m, Fraction(0), q_b * m
    out = []
    for t in range(m, len(y)):
        p00 += q_a
        p11 += q_b
        out.append(b)
        xt = xc[t]
        e = y[t] - a - b * xt
        s = p00 + 2 * p01 * xt + p11 * xt * xt + 1
        k0, k1 = (p00 + p01 * xt) / s, (p01 + p11 * xt) / s
        a, b = a + k0 * e, b + k1 * e
        h0, h1 = p00 + xt * p01, p01 + xt * p11
        p00, p01, p11 = p00 - k0 * h0, p01 - k0 * h1, p11 - k1 * h1
    return [float(v) for v in out]


def test_hand_computed_filter():
    y = np.array([0.10, 0.13, 0.11, 0.16, 0.12, 0.18, 0.15, 0.20])
    x = np.array([1.00, 1.02, 1.01, 1.05, 1.03, 1.06, 1.04, 1.08])
    beta = ind.kalman_beta(y, x, 3)
    assert np.isnan(beta[:3]).all()
    assert np.allclose(beta[3:], kalman_by_hand(y, x, 3), rtol=0, atol=1e-12)
    assert len(beta[3:]) == 5


def random_walk_frame(n=600, seed=7):
    rng = np.random.default_rng(seed)
    b = 1.30 * np.exp(np.cumsum(rng.normal(0, 1e-3, n)))
    a = 0.70 * np.exp(np.cumsum(rng.normal(0, 1e-3, n)) + 0.5 * np.log(b / 1.30))
    return a, b


SMALL = ind.Params(h_days=2, m_mult=4)        # on 4h: H = 12, M = 48


@pytest.mark.parametrize("hedge", ["kalman", "ols"])
def test_warm_up_and_same_first_bar(hedge):
    a, b = random_walk_frame()
    x = ind.compute(a, b, "4h", SMALL, hedge)
    m = x.w.m
    assert np.isnan(x.beta[:m]).all() and np.isfinite(x.beta[m:]).all()
    assert np.isnan(x.z[:m]).all() and np.isfinite(x.z[m:]).all()


def test_beta_o_definition():
    a, b = random_walk_frame()
    x = ind.compute(a, b, "4h", SMALL, "ols")
    la, lb = np.log(a), np.log(b)
    for t in (48, 100, 599):
        ya, xb = la[t - 48:t], lb[t - 48:t]
        ref = ((ya - ya.mean()) * (xb - xb.mean())).mean() / xb.var()
        assert x.beta[t] == pytest.approx(ref, rel=1e-9)


def test_spread_statistics_definition():
    a, b = random_walk_frame()
    x = ind.compute(a, b, "4h", SMALL, "kalman")
    la, lb = np.log(a), np.log(b)
    t, h, be = 300, 12, x.beta[300]
    ya, xb = la[t - h:t], lb[t - h:t]
    cxy = ((ya - ya.mean()) * (xb - xb.mean())).mean()
    assert x.alpha[t] == pytest.approx(ya.mean() - be * xb.mean(), rel=1e-12)
    assert x.sigma[t] == pytest.approx(np.sqrt(ya.var() + be ** 2 * xb.var() - 2 * be * cxy), rel=1e-7)
    assert x.z[t] == pytest.approx((la[t] - be * lb[t] - x.alpha[t]) / x.sigma[t], rel=1e-12)


def test_zero_sigma():
    # Both legs flat from the start: sigma = 0 exactly, z is not finite, and no entry can fire.
    a, b = random_walk_frame()
    a[:300], b[:300] = 0.7, 1.3
    x = ind.compute(a, b, "4h", SMALL, "kalman")
    t = 100
    assert x.sigma[t] == 0.0 and not np.isfinite(x.z[t])
    assert not (abs(x.z[t]) >= 2.0)                    # an entry test on a non-finite z is False


def test_flat_window_after_moves():
    # Flat after moving prices: pandas' online variance leaves a ~1e-19 residue, so sigma is ~6e-10, not 0
    # (the discovery expressions are kept, design D3). The spread numerator is then exactly 0, so z = 0: no entry.
    a, b = random_walk_frame()
    a[200:260], b[200:260] = a[200], b[200]
    x = ind.compute(a, b, "4h", SMALL, "ols")
    t = 230
    assert 0 < x.sigma[t] < 1e-8 and x.z[t] == 0.0


@pytest.mark.parametrize("tf", ["15m", "1h", "4h"])
@pytest.mark.parametrize("hedge", ["kalman", "ols"])
def test_bit_for_bit_with_discovery(tf, hedge):
    pf = run.pair_frame("AUDUSD", "USDCAD", tf)
    got = ind.of_frame(pf, ind.BASE, hedge)
    ref = statarb.indicators(statarb.load_pair("AUDUSD", "USDCAD", tf), sign=1.0,
                             p=statarb.params_for(tf, "1M", hedge))
    for k in ("la", "lb", "beta", "alpha", "sigma", "z", "rho"):
        assert np.array_equal(getattr(got, k), ref[k].to_numpy(), equal_nan=True), k


# --- 3.3 Lookahead -----------------------------------------------------------------------------------

def perturbed(a, b, i, factor=1.01):
    a2, b2 = a.copy(), b.copy()
    a2[i] *= factor
    b2[i] /= factor
    return a2, b2


@pytest.mark.parametrize("hedge", ["kalman", "ols"])
def test_changing_the_signal_bars_close(hedge):
    a, b = random_walk_frame()
    t = 300
    x0, x1 = ind.compute(a, b, "4h", SMALL, hedge), ind.compute(*perturbed(a, b, t), "4h", SMALL, hedge)
    for k in ("beta", "alpha", "sigma"):
        assert getattr(x0, k)[t] == getattr(x1, k)[t], k
    assert x0.z[t] != x1.z[t]                          # z does read bar t's close


@pytest.mark.parametrize("hedge", ["kalman", "ols"])
def test_changing_a_later_bar(hedge):
    a, b = random_walk_frame()
    t = 300
    x0 = ind.compute(a, b, "4h", SMALL, hedge)
    for later in (t + 1, t + 50, 599):
        x1 = ind.compute(*perturbed(a, b, later), "4h", SMALL, hedge)
        assert np.array_equal(x0.z[:t + 1], x1.z[:t + 1], equal_nan=True)


def test_changing_the_fill_bars_open():
    # The indicators read mid closes only, so a change to the opens (the fill prices) cannot move a signal.
    pf = run.pair_frame("AUDUSD", "USDCAD", "4h")
    x0 = ind.of_frame(pf)
    a2 = run.Leg(pf.a.pair, pf.a.ob * 1.01, pf.a.oa * 1.01, pf.a.cb, pf.a.ca)
    x1 = ind.of_frame(run.PairFrame(pf.tf, pf.t, a2, pf.b))
    for k in ("beta", "alpha", "sigma", "z", "rho"):
        assert np.array_equal(getattr(x0, k), getattr(x1, k), equal_nan=True), k


def log_row(t, fill, beta_end=None, stats_end=None, z_end=None):
    return {"t": t, "beta_end": t - 1 if beta_end is None else beta_end,
            "stats_end": t - 1 if stats_end is None else stats_end, "z_end": t if z_end is None else z_end,
            "fill": fill}


def test_lookahead_passes_on_a_causal_log():
    ind.check_lookahead(pd.DataFrame([log_row(10, 11), log_row(20, 21), log_row(30, 40)]))


def test_lookahead_fixture():
    # An entry filled on its own signal bar stops the run.
    with pytest.raises(ind.LookaheadError, match="filled at bar 20"):
        ind.check_lookahead(pd.DataFrame([log_row(10, 11), log_row(20, 20)]))


@pytest.mark.parametrize("col", ["beta_end", "stats_end", "z_end"])
def test_lookahead_on_each_input(col):
    row = log_row(10, 11)
    row[col] = 11
    with pytest.raises(ind.LookaheadError):
        ind.check_lookahead(pd.DataFrame([row]))
