"""Tests for analysis/controls.py (task 8.1)."""

import numpy as np
import pytest

from analysis.controls import PairData, draws, precompute, random_direction_stats, sign_flip_test
from engine.bars import Bars
from engine.costs import COMMISSION
from engine.swings import detect, theta_series
from engine.execution import tp_types


def walk(n, seed, drift=0.0):
    rng = np.random.default_rng(seed)
    c = 1.1 * np.exp(np.cumsum(rng.normal(drift, 2e-3, n)))
    o = np.concatenate([[c[0]], c[:-1]])
    h = np.maximum(o, c) * np.exp(np.abs(rng.normal(0, 8e-4, n)))
    l = np.minimum(o, c) * np.exp(-np.abs(rng.normal(0, 8e-4, n)))
    bid = np.column_stack([o, h, l, c])
    t = np.arange(n, dtype=np.int64) * 3_600_000 + 1_500_000_000_000
    return Bars(t=t, bid=bid, ask=bid + 0.0001)


def pair_and_entries(n, seed, n_entries):
    bars = walk(n, seed)
    conf = tp_types(detect(bars.bid, theta_series(bars.bid[:, 3])), n)
    rng = np.random.default_rng(seed + 1000)
    bars_ix = np.sort(rng.choice(np.arange(120, n - 1), n_entries, replace=False))
    entries = []
    for b in bars_ix:
        d = 1 if rng.random() < 0.5 else -1
        fill = bars.ask[b, 0] if d == 1 else bars.bid[b, 0]
        entries.append({"pair": f"P{seed}", "entry_bar": int(b), "entry_t": int(bars.t[b]), "entry_fill": fill,
                        "stop": fill - d * 0.01})
    return PairData(bars, conf), entries


def direct_replication(pairs, entries, longs):
    """Independent re-simulation of one replication, bar by bar, without the precomputed outcomes."""
    rets = []
    for name, pdata in pairs.items():
        bars, conf = pdata.bars, pdata.confirmed
        mine = [(k, e) for k, e in enumerate(entries) if e["pair"] == name]
        busy_until = -1  # first bar at which a new entry may fill
        for k, e in mine:
            b = e["entry_bar"]
            if b < busy_until:
                continue
            d = 1 if longs[k] else -1
            dist = abs(e["entry_fill"] - e["stop"])
            fill = bars.ask[b, 0] if d == 1 else bars.bid[b, 0]
            stop = fill - d * dist
            i = b
            while True:
                if d == 1 and bars.bid[i, 2] < stop:
                    x = min(stop, bars.bid[i, 0]); busy_until = i + 1; break
                if d == -1 and bars.ask[i, 1] > stop:
                    x = max(stop, bars.ask[i, 0]); busy_until = i + 1; break
                exit_now = (conf[i] == d) or (i == b + 59)
                if i == len(bars.t) - 1:
                    x = bars.bid[i, 3] if d == 1 else bars.ask[i, 3]; busy_until = len(bars.t); break
                if exit_now:
                    x = bars.bid[i + 1, 0] if d == 1 else bars.ask[i + 1, 0]; busy_until = i + 1; break
                i += 1
            rets.append(d * np.log(x / fill) - COMMISSION)
    return np.mean(rets)


def test_array_replications_match_direct_resimulation():
    p1, e1 = pair_and_entries(3000, 1, 60)
    p2, e2 = pair_and_entries(3000, 2, 60)
    pairs = {"P1": p1, "P2": p2}
    entries = e1 + e2
    out, names = precompute(entries, pairs)
    stats = random_direction_stats(out, n_rep=5, seed=11)
    # the same draws, mapped back from time order to the entries list
    order = sorted(range(len(entries)), key=lambda k: (entries[k]["entry_t"], names.index(entries[k]["pair"])))
    cols = np.array(list(draws(11, 5, len(entries))))  # (entries in time order, reps)
    for rep in range(5):
        longs = np.empty(len(entries), bool)
        longs[order] = cols[:, rep]
        assert stats[rep] == pytest.approx(direct_replication(pairs, entries, longs), abs=1e-14)


def test_random_direction_p_roughly_uniform_under_the_null():
    ps = []
    for run in range(200):
        pdata, entries = pair_and_entries(1500, 100 + run, 30)
        out, _ = precompute(entries, {f"P{100 + run}": pdata})
        stats = random_direction_stats(out, n_rep=200, seed=run)
        observed = random_direction_stats(out, n_rep=1, seed=10_000 + run)[0]  # a random-direction "strategy"
        ps.append((1 + np.sum(stats >= observed)) / 201)
    ps = np.array(ps)
    assert 0.05 <= np.mean(ps < 0.1) <= 0.17
    assert 0.40 <= np.mean(ps < 0.5) <= 0.60
    assert 0.83 <= np.mean(ps < 0.9) <= 0.95


def test_reproducible_with_seed():
    pdata, entries = pair_and_entries(2000, 5, 40)
    out, _ = precompute(entries, {"P5": pdata})
    a = random_direction_stats(out, n_rep=300, seed=7)
    b = random_direction_stats(out, n_rep=300, seed=7)
    assert np.array_equal(a, b)


def test_sign_flip():
    gross = np.array([0.01, -0.004, 0.006, 0.002])
    swap = np.array([0.0, 1e-5, -2e-5, 0.0])
    p, stats = sign_flip_test(gross, swap, n_rep=2000, seed=1)
    assert p == sign_flip_test(gross, swap, n_rep=2000, seed=1)[0]
    # with 4 trades there are 16 sign patterns; the observed (all signs kept) is the best but one pattern
    assert 0.05 < p < 0.2
