"""Tests for engine/swings.py (task 5.3): the shared vectors and a no-look-ahead check."""

import statistics

import numpy as np
import pytest

from engine.swings import detect, sigma_series, theta_series
from vectors_util import all_vectors, vector_bars, vector_theta

VECTORS = all_vectors()


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_vector_turning_points(v):
    bars = vector_bars(v)
    theta = vector_theta(v, bars.bid[:, 3])
    got = [{"type": tp.type, "price": tp.price, "extreme_bar": tp.extreme_bar, "confirm_bar": tp.confirm_bar}
           for tp in detect(bars.bid, theta)]
    assert got == v["expected"]["turning_points"]
    for bar, value in v["expected"].get("theta", {}).items():
        assert theta[int(bar)] == pytest.approx(value, rel=1e-12)


def test_sigma_matches_statistics_stdev():
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 1e-3, 400)))
    s = sigma_series(close)
    r = np.diff(np.log(close))
    assert np.isnan(s[:100]).all()
    for t in (100, 101, 250, 399):
        assert s[t] == pytest.approx(statistics.stdev(r[t - 100:t]), rel=1e-12)


def random_bars(n, seed):
    rng = np.random.default_rng(seed)
    c = 1.1 * np.exp(np.cumsum(rng.normal(0, 2e-3, n)))
    o = np.concatenate([[c[0]], c[:-1]])
    h = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 1e-3, n)))
    l = np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 1e-3, n)))
    return np.column_stack([o, h, l, c])


@pytest.mark.parametrize("seed", [1, 2])
def test_no_turning_point_before_its_confirmation_bar(seed):
    bid = random_bars(700, seed)
    full = detect(bid, theta_series(bid[:, 3]))
    assert len(full) > 10
    for k in range(100, 700, 7):
        trunc = detect(bid[:k + 1], theta_series(bid[:k + 1, 3]))
        assert trunc == [tp for tp in full if tp.confirm_bar <= k]


def test_alternation_and_ordering():
    bid = random_bars(2000, 5)
    tps = detect(bid, theta_series(bid[:, 3]))
    assert all(a.type != b.type for a, b in zip(tps, tps[1:]))
    assert all(a.confirm_bar < b.confirm_bar for a, b in zip(tps, tps[1:]))
    assert all(tp.extreme_bar <= tp.confirm_bar for tp in tps)
