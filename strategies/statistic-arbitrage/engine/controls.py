"""The bootstrap p-value, copied from the BB mean-reversion engine (design D1).

Kept from `bb-mr-freeze:strategies/bb-mean-reversion/engine/controls.py`: `BootResult` and `bootstrap_p`
only. The seed constant is still the BB value; this study's seeds (design D9) and runs R and D are added
in section 6.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SEED_BOOT = 20261023
DRAWS = 10_000


# --- Bootstrap p-value ------------------------------------------------------------------------------

@dataclass
class BootResult:
    mean_r: float
    p_value: float
    seed: int
    draws: int
    n_positions: int


def bootstrap_p(r: np.ndarray, seed: int = SEED_BOOT, draws: int = DRAWS) -> BootResult:
    """One-sided: the share of resampled net mean R (positions with replacement) at or below 0."""
    r = np.asarray(r, float)
    if len(r) == 0:
        return BootResult(float("nan"), float("nan"), seed, draws, 0)
    rng = np.random.Generator(np.random.PCG64(seed))
    means = np.empty(draws)
    for lo in range(0, draws, 500):                 # in blocks, to bound memory on the 5-minute run
        hi = min(draws, lo + 500)
        means[lo:hi] = r[rng.integers(0, len(r), (hi - lo, len(r)))].mean(axis=1)
    return BootResult(float(r.mean()), float((means <= 0).mean()), seed, draws, len(r))
