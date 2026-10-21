import numpy as np
import pandas as pd
import pytest

from research import statarb as s


def _random_walks(n, seed):
    rng = np.random.default_rng(seed)
    return np.cumsum(rng.normal(size=n)), np.cumsum(rng.normal(size=n))


def _pair_frame(la, lb, spread=0.0):
    """Synthetic aligned pair frame from log mid prices; bid/ask are mid -+ spread / 2."""
    idx = pd.date_range("2020-01-01", periods=len(la), freq="h", tz="UTC")
    d = pd.DataFrame(index=idx)
    for leg, lp in (("a", la), ("b", lb)):
        mid = np.exp(lp)
        d[f"{leg}_mid"] = mid
        for f in ("open", "close"):
            d[f"{leg}_{f}_bid"] = mid - spread / 2
            d[f"{leg}_{f}_ask"] = mid + spread / 2
    return d


def test_eg_critical_matches_mackinnon_table():
    assert s.eg_critical(499) == pytest.approx(-3.33613 - 6.1101 / 499 - 6.823 / 499 ** 2)


def test_eg_test_matches_statsmodels():
    sm = pytest.importorskip("statsmodels.tsa.stattools")
    x, noise = _random_walks(400, 1)
    y = 0.5 + 1.3 * x + np.random.default_rng(2).normal(size=400)
    t, beta = s.eg_test(y, x)
    assert t == pytest.approx(sm.coint(y, x, trend="c", maxlag=1, autolag=None)[0], rel=1e-9)
    assert beta == pytest.approx(1.3, abs=0.05)


def test_eg_test_separates_cointegrated_from_independent_walks():
    x, z = _random_walks(500, 3)
    y = 2.0 * x + np.random.default_rng(4).normal(size=500)
    assert s.eg_test(y, x)[0] < s.eg_critical(499)
    assert s.eg_test(z, x)[0] > s.eg_critical(499)


def test_indicators_are_causal():
    la, lb = _random_walks(800, 5)
    la, lb = la * 0.001, lb * 0.001
    base = s.indicators(_pair_frame(la, lb), sign=1.0)
    la2 = la.copy()
    la2[700:] += 0.05                      # change the future only
    alt = s.indicators(_pair_frame(la2, lb), sign=1.0)
    cols = ["rho", "beta", "alpha", "sigma", "z"]
    pd.testing.assert_frame_equal(base[cols].iloc[:700], alt[cols].iloc[:700])


def test_capped_returns_limits_a_spike():
    r = pd.Series(np.r_[np.full(60, 0.001) * np.tile([1, -1], 30), 1.0])
    capped = s.capped_returns(r, window=50, cap=4.0)
    assert capped.iat[-1] == pytest.approx(4.0 * r.iloc[10:60].std())


def test_regimes_use_hysteresis():
    rho = pd.Series([0.2, 0.8, 0.5, 0.25, 0.5, 0.75])
    assert s.regimes(rho).tolist() == [0, 1, 1, 0, 0, 1]


def test_find_episodes_needs_high_low_high_with_minimum_lengths():
    rho = pd.Series([0.9] * 60 + [0.1] * 12 + [0.9] * 60)
    (ep,) = s.find_episodes(rho)
    assert (ep.high1_start, ep.low_start, ep.low_end, ep.high2_end) == (0, 60, 71, 131)
    assert ep.rho_min == pytest.approx(0.1)
    assert s.find_episodes(pd.Series([0.9] * 60 + [0.1] * 5 + [0.9] * 60)) == []
    assert s.find_episodes(pd.Series([0.9] * 30 + [0.1] * 12 + [0.9] * 60)) == []


def test_simulate_fills_next_open_and_exits_at_target():
    n = 10
    la, lb = np.zeros(n), np.zeros(n)
    d = _pair_frame(la, lb, spread=0.0)
    ind = pd.DataFrame({"la": la, "lb": lb, "alpha": 0.0, "beta": 1.0, "sigma": 0.01,
                        "z": np.nan}, index=d.index)
    ind.loc[ind.index[2], "z"] = 2.5        # short-spread signal at bar 2's close
    ind.loc[ind.index[2], "la"] = 0.025
    ind.loc[ind.index[3], "la"] = 0.01      # frozen z = 1.0, still open
    (tr,) = s.simulate(d, ind)
    assert (tr.side, tr.signal, tr.entry) == (-1, 2, 3)
    assert (tr.exit_signal, tr.exit, tr.reason) == (4, 5, "target")


def test_simulate_stop_and_costs():
    n = 10
    la, lb = np.zeros(n), np.zeros(n)
    la[2], la[3], la[4:] = 0.025, 0.03, 0.04  # spread keeps widening: frozen z = 4 against a short
    d = _pair_frame(la, lb, spread=0.0002)
    ind = pd.DataFrame({"la": la, "lb": lb, "alpha": 0.0, "beta": 1.0, "sigma": 0.01,
                        "z": np.nan}, index=d.index)
    ind.loc[ind.index[2], "z"] = 2.5
    (tr,) = s.simulate(d, ind)
    assert tr.reason == "stop" and tr.exit_signal == 4 and tr.exit == 5
    assert tr.gross == pytest.approx(-(0.04 - 0.03))   # A opens: entry bar 3, exit bar 5
    assert tr.net < tr.gross                # paying bid/ask on both legs
