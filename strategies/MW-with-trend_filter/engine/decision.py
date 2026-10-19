"""Controls, member p-values, Holm within each pair and the pass rule (spec decision; design D7).

Members: per pair, {15m, 1h, 4h} x {gap off, gap on}; each pair is its own family of 6.

- Random direction (p_rd), seed 20261015: walk the member's OOS entry bars in order, draw long or short
  with probability 1/2, stop at the same distance (entry +/- |entry - stop|), same exits, fills and
  costs; an entry is skipped while the previous replicated trade is still open.
- Random filter (p_rf), seed 20261016: draw exactly K of the pool's OOS trades without replacement
  (K = the member's OOS trade count); pool = unfiltered rule (gap off) or gap-off version (gap on).
- p = max(p_rd, p_rf); Holm step-down within the pair; pass = n >= 30 and net mean > 0 and Holm pass.
"""

from __future__ import annotations

import numpy as np

from engine.bars import Bars
from engine.costs import SwapTable
from engine.execution import simulate_trade

SEED_RD = 20261015
SEED_RF = 20261016
REPLICATIONS = 10_000
MIN_TRADES = 30
ALPHA = 0.05


def p_one_sided(replicated_means: np.ndarray, observed: float) -> float:
    return float((1 + np.sum(replicated_means >= observed)) / (1 + len(replicated_means)))


def random_direction(bars: Bars, confirmed: np.ndarray, trades: list[dict], swaps: SwapTable | None = None,
                     bar_ms: int = 0, replications: int = REPLICATIONS, seed: int = SEED_RD,
                     time_stop_bars: int = 60) -> dict:
    """p_rd for one member, re-simulating each replication from the member's actual entries."""
    entries = sorted((tr["entry_bar"], abs(tr["entry_fill"] - tr["stop"])) for tr in trades)
    observed = float(np.mean([tr["ret"] for tr in trades]))
    rng = np.random.Generator(np.random.PCG64(seed))
    bid, ask = bars.bid, bars.ask
    cache: dict[tuple[int, int], dict] = {}
    means = np.empty(replications)
    for r in range(replications):
        dirs = rng.integers(0, 2, len(entries)) * 2 - 1
        free, total, count = 0, 0.0, 0
        for (eb, dist), d in zip(entries, dirs):
            if eb < free:
                continue
            key = (eb, int(d))
            if key not in cache:
                fill = ask[eb, 0] if d == 1 else bid[eb, 0]
                cache[key] = simulate_trade(bars, confirmed, eb, int(d), float(fill - d * dist), swaps, bar_ms, time_stop_bars)
            sim = cache[key]
            total += sim["ret"]
            count += 1
            free = sim["free_from"]
        means[r] = total / count if count else -np.inf
    return {"p_rd": p_one_sided(means, observed), "observed": observed}


def random_filter(member_returns, pool_returns, replications: int = REPLICATIONS, seed: int = SEED_RF) -> dict:
    """p_rf: K = len(member_returns) draws without replacement from the pool, per replication."""
    member = np.asarray(member_returns, dtype=float)
    pool = np.asarray(pool_returns, dtype=float)
    k = len(member)
    if k > len(pool):
        return {"p_rf": None, "observed": float(member.mean()) if k else None,
                "reason": f"member has {k} OOS trades, more than its pool's {len(pool)}"}
    rng = np.random.Generator(np.random.PCG64(seed))
    means = np.array([pool[rng.choice(len(pool), k, replace=False)].mean() for _ in range(replications)])
    return {"p_rf": p_one_sided(means, float(member.mean())), "observed": float(member.mean()), "reason": None}


def outside_pool(member_trades: list[dict], pool_trades: list[dict]) -> int:
    """Member trades with no pool trade at the same entry bar and direction (the pool's rule was still in a trade)."""
    pool = {(tr["entry_bar"], tr["dir"]) for tr in pool_trades}
    return sum((tr["entry_bar"], tr["dir"]) not in pool for tr in member_trades)


def holm(pvalues: dict[str, float | None], alpha: float = ALPHA) -> dict[str, bool]:
    """Holm step-down over one pair's members. A member with no p-value fails and sorts last."""
    order = sorted(pvalues, key=lambda m: (pvalues[m] is None, pvalues[m] if pvalues[m] is not None else 0.0, m))
    m = len(order)
    passed, stop = {}, False
    for k, name in enumerate(order, start=1):
        p = pvalues[name]
        ok = not stop and p is not None and p < alpha / (m - k + 1)
        stop = stop or not ok
        passed[name] = ok
    return passed


def label(n_trades: int, net_mean: float | None, holm_pass: bool) -> str:
    if n_trades < MIN_TRADES:
        return "INSUFFICIENT"
    if net_mean is not None and net_mean > 0 and holm_pass:
        return "LEAD"
    return "FAIL"
