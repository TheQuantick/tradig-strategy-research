"""Random-direction controls (spec go-decision; design D7).

Method B (decides): at every S1-modified entry, a replication draws long or short
with probability 1/2. The replicated trade fills at its own side's open, with its
stop at the S1 trade's stop distance from its own fill, and exits by S1-modified's
rules for its direction. A replication skips an entry while its own previous trade
on that pair is still open (same-open exit and entry allowed). Statistic: pooled net
mean return per trade; p_rd = (1 + #{replications >= observed}) / (n + 1).

Each entry's long and short outcome depends only on the entry and the direction, so
both are simulated once (precompute) and the replications run together as arrays.

Method A (reported only): every S1-modified trade's gross log return has its sign
flipped with probability 1/2, commission and swaps charged unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from engine.costs import COMMISSION
from engine.execution import simulate_trade

N_REPLICATIONS = 10_000


@dataclass(frozen=True)
class PairData:
    """What the controls need from one pair: bars, confirmed turning-point types per bar, swaps."""

    bars: object
    confirmed: np.ndarray
    swaps: object = None
    bar_ms: int = 0


@dataclass(frozen=True)
class Outcomes:
    """Long (column 0) and short (column 1) outcome of every entry, entries in time order."""

    pair: np.ndarray        # pair index per entry
    entry_bar: np.ndarray
    ret: np.ndarray         # (k, 2)
    free_from: np.ndarray   # (k, 2): first bar at which the pair may enter again


def precompute(entries: list[dict], pairs: dict[str, PairData], time_stop_bars: int = 60) -> tuple[Outcomes, list[str]]:
    """entries: S1-modified trades with pair, entry_bar, entry_t, entry_fill, stop."""
    names = sorted(pairs)
    order = sorted(range(len(entries)), key=lambda k: (entries[k]["entry_t"], names.index(entries[k]["pair"])))
    k = len(entries)
    pair_ix, bars_ix = np.zeros(k, int), np.zeros(k, int)
    ret, free = np.zeros((k, 2)), np.zeros((k, 2), int)
    for row, j in enumerate(order):
        e = entries[j]
        pd_ = pairs[e["pair"]]
        b = e["entry_bar"]
        dist = abs(e["entry_fill"] - e["stop"])
        for col, d in enumerate((1, -1)):
            fill = pd_.bars.ask[b, 0] if d == 1 else pd_.bars.bid[b, 0]
            sim = simulate_trade(pd_.bars, pd_.confirmed, b, d, fill - d * dist, pd_.swaps, pd_.bar_ms, time_stop_bars)
            ret[row, col], free[row, col] = sim["ret"], sim["free_from"]
        pair_ix[row], bars_ix[row] = names.index(e["pair"]), b
    return Outcomes(pair_ix, bars_ix, ret, free), names


def draws(seed: int, n_rep: int, n_entries: int):
    """Direction draws, one column per entry in time order: True = long. Column by column, so any prefix of
    replications sees the same draws."""
    rng = np.random.default_rng(seed)
    for _ in range(n_entries):
        yield rng.random(n_rep) < 0.5


def random_direction_stats(out: Outcomes, n_rep: int = N_REPLICATIONS, seed: int = 0) -> np.ndarray:
    """Pooled net mean per trade of each replication."""
    n_pairs = int(out.pair.max()) + 1 if len(out.pair) else 0
    free = np.zeros((n_pairs, n_rep), dtype=np.int64)
    total = np.zeros(n_rep)
    count = np.zeros(n_rep, dtype=np.int64)
    for k, long_ in enumerate(draws(seed, n_rep, len(out.pair))):
        p, b = out.pair[k], out.entry_bar[k]
        taken = free[p] <= b
        col = np.where(long_, 0, 1)
        r = out.ret[k, col]
        total += np.where(taken, r, 0.0)
        count += taken
        free[p] = np.where(taken, out.free_from[k, col], free[p])
    with np.errstate(invalid="ignore", divide="ignore"):
        return total / count


def p_value(stats: np.ndarray, observed: float) -> float:
    return float((1 + np.sum(stats >= observed)) / (len(stats) + 1))


def random_direction_test(out: Outcomes, observed_mean: float, n_rep: int = N_REPLICATIONS, seed: int = 0):
    stats = random_direction_stats(out, n_rep, seed)
    return p_value(stats, observed_mean), stats


def sign_flip_test(gross: np.ndarray, swap: np.ndarray, n_rep: int = N_REPLICATIONS, seed: int = 0):
    """Method A: p_A and the replication statistics."""
    gross, swap = np.asarray(gross, float), np.asarray(swap, float)
    observed = float(np.mean(gross - COMMISSION + swap))
    rng = np.random.default_rng(seed)
    stats = np.empty(n_rep)
    for i in range(n_rep):
        signs = np.where(rng.random(len(gross)) < 0.5, 1.0, -1.0)
        stats[i] = np.mean(signs * gross - COMMISSION + swap)
    return p_value(stats, observed), stats
