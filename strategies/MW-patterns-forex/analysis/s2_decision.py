"""GO rule for S2-A, Holm across 15m, 1h and 4h, power, and per-pair tests (spec s2-go-decision; design D5).

- p_sharpe: paired stationary bootstrap of the pooled daily series of S2-A and S2-0 over the trading days of
  the window (the frozen S1 `stationary_indices` and `mean_block_length`), 10,000 resamples, fixed seed; the
  share of resamples with Sharpe(S2-A) - Sharpe(S2-0) <= 0.
- p = max(p_sharpe, p_rf) per timeframe (intersection-union test).
- Holm across the three verdict timeframes at alpha = 0.05 (0.0167, 0.025, 0.05); GO if and only if the
  timeframe passed the step-down and S2-A's pooled net mean per trade is greater than 0.
- Minimum detectable Sharpe improvement: (z(1 - 0.0167) + z(0.80)) x SE, SE the standard deviation of the
  resampled Sharpe differences; also at the threshold the timeframe was compared with.

Seeds: base 20261009 (design D5); timeframe k of (15m, 1h, 4h, 1d) uses base + 100 k for the bootstrap,
+ 1 for S2-A's random filters and + 2 for S2-B's; pair j in the per-pair tests adds 10 + j.
"""

from __future__ import annotations

from statistics import NormalDist

import numpy as np

from analysis.bootstrap import mean_block_length, sharpe, stationary_indices
from analysis.decision import holm

ALPHA = 0.05
POWER = 0.80
VERDICT_TIMEFRAMES = ("15m", "1h", "4h")
ALL_TIMEFRAMES = ("15m", "1h", "4h", "1d")
BASE_SEED = 20261009
N_RESAMPLES = 10_000


def seeds(tf: str) -> dict[str, int]:
    s = BASE_SEED + 100 * ALL_TIMEFRAMES.index(tf)
    return {"bootstrap": s, "random_filter_S2-A": s + 1, "random_filter_S2-B": s + 2}


def pair_seed(seed: int, j: int) -> int:
    return seed + 10 + j


def paired_sharpe(daily_a: np.ndarray, daily_0: np.ndarray, ann: float, timeframe: str,
                  n_resamples: int = N_RESAMPLES, seed: int = 0, chunk: int = 500) -> dict:
    a, b = np.asarray(daily_a, float), np.asarray(daily_0, float)
    n = len(a)
    rng = np.random.default_rng(seed)
    L = mean_block_length(timeframe)
    diffs, done = [], 0
    while done < n_resamples:
        m = min(chunk, n_resamples - done)
        idx = stationary_indices(n, L, m, rng)
        diffs.append(sharpe(a[idx], ann) - sharpe(b[idx], ann))
        done += m
    diffs = np.concatenate(diffs)
    return {"p_sharpe": float(np.mean(~(diffs > 0))), "observed_sharpe_diff": float(sharpe(a, ann) - sharpe(b, ann)),
            "se": float(np.nanstd(diffs, ddof=1)), "mean_block": L, "n_resamples": n_resamples, "diffs": diffs}


def p_value(p_sharpe: float, p_rf: float) -> float:
    return max(p_sharpe, p_rf)


def go_decision(p_by_tf: dict[str, float], mean_by_tf: dict[str, float], alpha: float = ALPHA) -> dict[str, dict]:
    if set(p_by_tf) != set(VERDICT_TIMEFRAMES) or set(mean_by_tf) != set(VERDICT_TIMEFRAMES):
        raise ValueError("the family is the three timeframes 15m, 1h, 4h")
    h = holm(p_by_tf, alpha)
    return {tf: h[tf] | {"mean": mean_by_tf[tf], "go": h[tf]["passed"] and mean_by_tf[tf] > 0}
            for tf in VERDICT_TIMEFRAMES}


def min_detectable_sharpe(se: float, alpha_k: float, power: float = POWER) -> float:
    z = NormalDist().inv_cdf
    return (z(1 - alpha_k) + z(power)) * se


def power_statement(se_by_tf: dict[str, float], decision: dict[str, dict], alpha: float = ALPHA) -> dict[str, dict]:
    strictest = alpha / len(VERDICT_TIMEFRAMES)
    return {tf: {"se": se, "mde_at_strictest": min_detectable_sharpe(se, strictest),
                 "mde_at_threshold": min_detectable_sharpe(se, decision[tf]["threshold"])}
            for tf, se in se_by_tf.items()}
