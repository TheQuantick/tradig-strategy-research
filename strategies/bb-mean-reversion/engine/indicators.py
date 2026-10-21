"""Indicators behind every signal, stop and size (spec indicators, design D2).

All are flat numpy arrays on the traded timeframe's grid, indexed by bar t, built before the
event loop. None is shifted: a decision at the close of t reads the value at t, which includes
bar t's own close and is known at that close.

- Bollinger Bands BB(20, 2) on bid closes: MID[t] = mean of C[t-19 .. t], SD[t] = the population
  standard deviation of the same 20 closes (divide by 20), UB/LB = MID +/- 2 SD.
- Wilder ADX(14) as defined by TA-Lib, on bid H/L/C.
- Wilder ATR(14) as in TA-Lib, on bid H/L/C: TR from bar 1 on, seeded with the mean of the first
  14 TR values, then ATR = (13 ATR + TR) / 14.

The lookahead assertion checks the input indices the core logs for every signal and every
target level after a run (not inside the hot loop).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit

from engine.bars import Bars

BB_PERIOD = 20
BB_K = 2.0
ADX_PERIOD = 14
ATR_PERIOD = 14
# TA-Lib's TA_IS_ZERO threshold in the bundled C library (0.6.x): 1e-14. With the older 1e-8,
# ADX freezes inside long flat stretches (EURUSD 5m, 2024-12-02, no ticks) while TA-Lib keeps
# updating it.
ZERO = 1e-14
PRICE_SCALE = 100_000        # every bar price is a multiple of 1e-5


class LookaheadError(AssertionError):
    """A decision read data it could not have had."""


@njit(cache=True)
def bollinger(close, period=20, k=2.0, ddof=0):
    """(MID, UB, LB) with the standard deviation over the same window; NaN before index period - 1.

    Two passes per window (mean, then squared deviations), so a flat window gives an SD of about
    1e-16 instead of the square root of a rounding error in sum(x^2) - n mean^2.
    The mean is summed on integer prices (every bar price is a multiple of 1e-5), so its only rounding is
    the final division: a mean that is exactly a quoted price compares equal to that price. A float sum
    gave MID = 104.57399999999998 for a USDJPY close of 104.574 whose 20-bar mean is exactly 104.574,
    turning the spec's "close exactly on the middle band: no entry" into a short (JForex has 104.574).
    ddof = 1 gives the sample SD; it exists only to show that the reference test rejects it.
    """
    n = len(close)
    mid = np.full(n, np.nan)
    ub = np.full(n, np.nan)
    lb = np.full(n, np.nan)
    for t in range(period - 1, n):
        si = 0
        for j in range(t - period + 1, t + 1):
            si += np.int64(round(close[j] * PRICE_SCALE))
        m = si / (period * PRICE_SCALE)
        v = 0.0
        for j in range(t - period + 1, t + 1):
            d = close[j] - m
            v += d * d
        sd = np.sqrt(v / (period - ddof))
        mid[t] = m
        ub[t] = m + k * sd
        lb[t] = m - k * sd
    return mid, ub, lb


@njit(cache=True)
def _true_range(h, l, prev_c):
    return max(h - l, abs(h - prev_c), abs(l - prev_c))


@njit(cache=True)
def adx(high, low, close, period=14, alpha=0.0):
    """Wilder ADX in TA-Lib's form; NaN before index 2 * period - 1.

    TA-Lib keeps running sums of +DM, -DM and TR: s = s - s / period + x. It seeds them with the
    sums of the first period - 1 values, sums the DX of the next period bars into the first ADX,
    then ADX = (ADX * (period - 1) + DX) / period. alpha = 0 means Wilder's 1 / period; any other
    alpha replaces 1 / period in both recursions (used only to show that span-based smoothing,
    alpha = 2 / 15, is a different indicator). DI and DX are skipped while TR or +DI + -DI is
    within ZERO of 0, as in TA-Lib.
    """
    n = len(close)
    out = np.full(n, np.nan)
    a = 1.0 / period if alpha == 0.0 else alpha
    if n < 2 * period:
        return out
    pdm = 0.0
    mdm = 0.0
    tr = 0.0
    for i in range(1, period):
        up = high[i] - high[i - 1]
        dn = low[i - 1] - low[i]
        if dn > 0 and up < dn:
            mdm += dn
        elif up > 0 and up > dn:
            pdm += up
        tr += _true_range(high[i], low[i], close[i - 1])
    sum_dx = 0.0
    adx_v = 0.0
    for i in range(period, n):
        up = high[i] - high[i - 1]
        dn = low[i - 1] - low[i]
        pdm -= pdm * a
        mdm -= mdm * a
        if dn > 0 and up < dn:
            mdm += dn
        elif up > 0 and up > dn:
            pdm += up
        tr = tr - tr * a + _true_range(high[i], low[i], close[i - 1])
        dx = np.nan
        if abs(tr) >= ZERO:
            mdi = 100.0 * (mdm / tr)
            pdi = 100.0 * (pdm / tr)
            s = mdi + pdi
            if abs(s) >= ZERO:
                dx = 100.0 * (abs(mdi - pdi) / s)
        if i < 2 * period - 1:
            if dx == dx:
                sum_dx += dx
        elif i == 2 * period - 1:
            if dx == dx:
                sum_dx += dx
            adx_v = sum_dx / period
            out[i] = adx_v
        else:
            if dx == dx:
                adx_v = adx_v + a * (dx - adx_v) if alpha != 0.0 else (adx_v * (period - 1) + dx) / period
            out[i] = adx_v
    return out


@njit(cache=True)
def atr(high, low, close, period=14):
    """Wilder ATR as in TA-Lib: TR from bar 1 on, seed = mean of TR[1 .. period] at index period,
    then ATR = ((period - 1) ATR + TR) / period. NaN before index period."""
    n = len(close)
    out = np.full(n, np.nan)
    if n <= period:
        return out
    s = 0.0
    for i in range(1, period + 1):
        s += _true_range(high[i], low[i], close[i - 1])
    v = s / period
    out[period] = v
    for i in range(period + 1, n):
        v = ((period - 1) * v + _true_range(high[i], low[i], close[i - 1])) / period
        out[i] = v
    return out


@dataclass(frozen=True)
class Indicators:
    mid: np.ndarray
    ub: np.ndarray
    lb: np.ndarray
    adx: np.ndarray
    atr: np.ndarray


def compute(b: Bars) -> Indicators:
    """Every indicator on one pair's bid bars of the traded timeframe."""
    mid, ub, lb = bollinger(b.c, BB_PERIOD, BB_K, 0)
    return Indicators(mid, ub, lb, adx(b.h, b.l, b.c, ADX_PERIOD), atr(b.h, b.l, b.c, ATR_PERIOD))


def check_lookahead(signals: pd.DataFrame, levels: pd.DataFrame, t_open: np.ndarray, length_ms: int) -> None:
    """Assert that every logged input respects the information set at its decision time.

    signals: one row per entry signal with t (signal bar index), band_end, adx_end, atr_end
    (index of the last bar each indicator read), trig_lo and trig_hi (first and last bar the
    trigger read) and fill_t (fill instant, UTC ms; -1 for a skip).
    levels: one row per traded bar with an open position, with k (bar index) and src (the bar
    whose bands gave the target levels used inside k).
    The close of bar t is open(t) + bar length; every fill must come at or after it.
    """
    bad = []
    t = signals["t"].to_numpy(dtype="int64")
    for col, what in (("band_end", "bands"), ("adx_end", "ADX"), ("atr_end", "ATR")):
        if (signals[col].to_numpy(dtype="int64") != t).any():
            bad.append(f"{what} do not end at t")
    if ((signals["trig_lo"].to_numpy(dtype="int64") < t - 1) | (signals["trig_hi"].to_numpy(dtype="int64") > t)).any():
        bad.append("the trigger reads bars other than t-1 and t")
    fill = signals["fill_t"].to_numpy(dtype="int64")
    has = fill >= 0
    early = fill[has] < t_open[t[has]] + length_ms
    if early.any():
        bad.append(f"a fill comes before the close of its signal bar (first at bar {int(t[has][np.argmax(early)])})")
    k = levels["k"].to_numpy(dtype="int64")
    wrong = levels["src"].to_numpy(dtype="int64") != k - 1
    if wrong.any():
        bad.append(f"a target level inside bar k is not from bar k-1 (first at bar {int(k[np.argmax(wrong)])})")
    if bad:
        raise LookaheadError("lookahead: " + "; ".join(bad))
