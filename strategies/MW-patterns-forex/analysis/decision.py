"""GO rule, Holm step-down and power (spec go-decision).

- p_TF = max(p_rd, p_S3mean, p_S3sharpe) per timeframe (intersection-union test).
- Holm across the four timeframes at alpha = 0.05: sort p_TF ascending and compare the
  k-th smallest with 0.05 / (4 - k + 1), stopping at the first that is not below.
- GO if and only if the timeframe passed the step-down and its pooled net mean per
  trade is greater than 0.
- Minimum detectable net mean per trade: (z(1 - alpha_k) + z(0.80)) x SD / sqrt(n),
  with alpha_k the timeframe's Holm threshold, and at the strictest threshold.
"""

from __future__ import annotations

from statistics import NormalDist

import numpy as np

ALPHA = 0.05
POWER = 0.80
TIMEFRAMES = ("15m", "1h", "4h", "1d")


def p_tf(p_rd: float, p_s3mean: float, p_s3sharpe: float) -> float:
    return max(p_rd, p_s3mean, p_s3sharpe)


def holm(p: dict[str, float], alpha: float = ALPHA) -> dict[str, dict]:
    """Holm step-down: per key, its threshold (by rank) and whether it passed."""
    order = sorted(p, key=lambda k: (p[k], k))
    m = len(order)
    out, failed = {}, False
    for rank, key in enumerate(order, start=1):
        thr = alpha / (m - rank + 1)
        passed = not failed and p[key] < thr
        failed = failed or not passed
        out[key] = {"p": p[key], "rank": rank, "threshold": thr, "passed": passed}
    return out


def go_decision(p_by_tf: dict[str, float], mean_by_tf: dict[str, float], alpha: float = ALPHA) -> dict[str, dict]:
    """GO/NO-GO per timeframe. All four timeframes are in the family."""
    if set(p_by_tf) != set(TIMEFRAMES) or set(mean_by_tf) != set(TIMEFRAMES):
        raise ValueError("the family is the four timeframes 15m, 1h, 4h, 1d")
    h = holm(p_by_tf, alpha)
    return {tf: h[tf] | {"mean": mean_by_tf[tf], "go": h[tf]["passed"] and mean_by_tf[tf] > 0} for tf in TIMEFRAMES}


def min_detectable_mean(sd: float, n: int, alpha_k: float, power: float = POWER) -> float:
    z = NormalDist().inv_cdf
    return (z(1 - alpha_k) + z(power)) * sd / np.sqrt(n)


def power_statement(trade_returns: dict[str, np.ndarray], decision: dict[str, dict], alpha: float = ALPHA) -> dict[str, dict]:
    strictest = alpha / len(TIMEFRAMES)
    out = {}
    for tf, r in trade_returns.items():
        r = np.asarray(r, float)
        sd, n = float(np.std(r, ddof=1)), len(r)
        out[tf] = {"n": n, "sd": sd,
                   "mde_at_threshold": min_detectable_mean(sd, n, decision[tf]["threshold"]),
                   "mde_at_strictest": min_detectable_mean(sd, n, strictest)}
    return out
