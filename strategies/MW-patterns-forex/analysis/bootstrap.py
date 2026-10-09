"""Paired stationary bootstrap of S1-modified against S3 (spec go-decision, "Comparison with S3").

Trading days of the confirmatory window are resampled with the stationary
bootstrap (Politis & Romano 1994; circular, geometric block lengths with the
given mean). Each resample draws the same days for both strategies and all pairs.
Per resample:
- Sharpe difference on the pooled daily series, each Sharpe = mean / sd (n - 1)
  x sqrt(average trading days per year in the window);
- mean-per-trade difference, each trade counted as many times as its entry day is drawn.
p_S3sharpe and p_S3mean are the shares of resamples whose difference (S1 - S3) is <= 0.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

N_RESAMPLES = 10_000
MIN_BLOCK_DAYS = 20
BARS_PER_DAY = {"15m": 96, "1h": 24, "4h": 6, "1d": 1}


def mean_block_length(timeframe: str) -> float:
    """max(20 trading days, 60 bars of the timeframe in trading days)."""
    return max(MIN_BLOCK_DAYS, 60 / BARS_PER_DAY[timeframe])


def stationary_indices(n: int, mean_block: float, n_resamples: int, rng: np.random.Generator) -> np.ndarray:
    """(n_resamples, n) day indices of circular stationary-bootstrap resamples."""
    p_new = 1.0 / mean_block
    idx = np.empty((n_resamples, n), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, n_resamples)
    new = rng.random((n_resamples, n)) < p_new
    starts = rng.integers(0, n, (n_resamples, n))
    for j in range(1, n):
        idx[:, j] = np.where(new[:, j], starts[:, j], (idx[:, j - 1] + 1) % n)
    return idx


@dataclass(frozen=True)
class DayTrades:
    """Per trading day: the sum and number of the trades entered that day."""

    ret_sum: np.ndarray
    count: np.ndarray

    @classmethod
    def build(cls, days: pd.DatetimeIndex, entry_days, rets) -> "DayTrades":
        pos = days.get_indexer(pd.DatetimeIndex(entry_days))
        if (pos < 0).any():
            raise ValueError("a trade's entry day is not a trading day of the window")
        s = np.zeros(len(days))
        c = np.zeros(len(days))
        np.add.at(s, pos, np.asarray(rets, float))
        np.add.at(c, pos, 1)
        return cls(s, c)


def sharpe(x: np.ndarray, ann: float, axis=-1) -> np.ndarray:
    return x.mean(axis=axis) / x.std(axis=axis, ddof=1) * ann


def paired_bootstrap(days: pd.DatetimeIndex, daily_s1, daily_s3, trades_s1: DayTrades, trades_s3: DayTrades,
                     timeframe: str, n_resamples: int = N_RESAMPLES, seed: int = 0, chunk: int = 500) -> dict:
    """p_S3mean, p_S3sharpe and the resampled differences."""
    d1, d3 = np.asarray(daily_s1, float), np.asarray(daily_s3, float)
    n = len(days)
    years = (days[-1] - days[0]).days / 365.25
    ann = np.sqrt(n / years) if years > 0 else np.sqrt(260.0)
    rng = np.random.default_rng(seed)
    L = mean_block_length(timeframe)
    dsh, dmean = [], []
    done = 0
    while done < n_resamples:
        m = min(chunk, n_resamples - done)
        idx = stationary_indices(n, L, m, rng)
        dsh.append(sharpe(d1[idx], ann) - sharpe(d3[idx], ann))
        w = np.stack([np.bincount(row, minlength=n) for row in idx])  # times each day is drawn
        m1 = (w @ trades_s1.ret_sum) / (w @ trades_s1.count)
        m3 = (w @ trades_s3.ret_sum) / (w @ trades_s3.count)
        dmean.append(m1 - m3)
        done += m
    dsh, dmean = np.concatenate(dsh), np.concatenate(dmean)
    return {
        "p_S3sharpe": float(np.mean(dsh <= 0)), "p_S3mean": float(np.mean(dmean <= 0)),
        "mean_block": L, "annualisation": float(ann),
        "observed_sharpe_diff": float(sharpe(d1, ann) - sharpe(d3, ann)),
        "observed_mean_diff": float(trades_s1.ret_sum.sum() / trades_s1.count.sum() - trades_s3.ret_sum.sum() / trades_s3.count.sum()),
        "sharpe_diffs": dsh, "mean_diffs": dmean,
    }
