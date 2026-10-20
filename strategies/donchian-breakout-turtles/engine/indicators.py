"""Indicators behind every signal and size (spec indicators, design D2).

All are flat numpy arrays on the 4h grid, indexed by the signal bar t, built before the
event loop:

- Donchian channels on bid 4h bars over the n bars before t:
  HHn[t] = max(H[t-n .. t-1]), LLn[t] = min(L[t-n .. t-1]), MID55 = (HH55 + LL55) / 2.
  That is rolling(n).max().shift(1). Without the shift the signal bar would be inside its
  own channel and C[t] > HH20[t] could never hold.
- Wilder ADX(14) as defined by TA-Lib, on bid 4h H/L/C. adx1[t] = ADX[t-1].
- N per daily index d: the Turtle N over the 150 daily bars d-149 .. d. Bar d-149 only
  supplies a previous close, so the window has 149 true ranges. N is seeded with the mean
  of the first 20 and then N = (19 N + TR) / 20. Each d is computed from scratch, because
  the spec fixes the window rather than one long recursion.
- didx[t]: the last daily bar whose close time is at or before the open of t.

Each array also has the index of the last bar it read, so the lookahead assertion can
check the logged inputs after a run.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit

from engine.bars import H4_MS, Bars, Daily

ADX_PERIOD = 14
N_PERIOD = 20
N_WINDOW = 150
CHANNELS = (10, 20, 55)


class LookaheadError(AssertionError):
    """A decision read data it could not have had."""


def channel_high(h: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(h).rolling(n).max().shift(1).to_numpy()


def channel_low(l: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(l).rolling(n).min().shift(1).to_numpy()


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
    alpha = 2 / 15, is a different indicator).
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
        if abs(tr) >= 1e-8:
            mdi = 100.0 * (mdm / tr)
            pdi = 100.0 * (pdm / tr)
            s = mdi + pdi
            if abs(s) >= 1e-8:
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
def turtle_n(high, low, close, period=20):
    """N over one whole window: TR from bar 1 on, seed = mean of TR[1..period], then (19 N + TR) / 20.
    Returns the N series (NaN before index period)."""
    m = len(close)
    out = np.full(m, np.nan)
    if m <= period:
        return out
    s = 0.0
    for i in range(1, period + 1):
        s += _true_range(high[i], low[i], close[i - 1])
    v = s / period
    out[period] = v
    for i in range(period + 1, m):
        v = ((period - 1) * v + _true_range(high[i], low[i], close[i - 1])) / period
        out[i] = v
    return out


@njit(cache=True)
def n_by_daily(high, low, close, window=150, period=20):
    """N for every daily index d over the window d - window + 1 .. d; NaN where fewer bars exist."""
    m = len(close)
    out = np.full(m, np.nan)
    for d in range(window - 1, m):
        lo = d - window + 1
        out[d] = turtle_n(high[lo:d + 1], low[lo:d + 1], close[lo:d + 1], period)[-1]
    return out


def daily_index(t4: np.ndarray, daily_close: np.ndarray) -> np.ndarray:
    """didx[t]: last daily bar closed at or before the open of 4h bar t (-1 if none)."""
    return (np.searchsorted(daily_close, t4, side="right") - 1).astype("int64")


@dataclass(frozen=True)
class Indicators:
    hh10: np.ndarray
    ll10: np.ndarray
    hh20: np.ndarray
    ll20: np.ndarray
    hh55: np.ndarray
    ll55: np.ndarray
    mid55: np.ndarray
    adx1: np.ndarray          # ADX[t-1]
    didx: np.ndarray          # last daily bar closed at or before open(t)
    n_daily: np.ndarray       # N per daily index (150-bar window ending there)
    chan_end: np.ndarray      # last 4h bar index read by the channels at t (t - 1)
    adx_end: np.ndarray       # last 4h bar index read by adx1 at t (t - 1)


def compute(h4: Bars, daily: Daily) -> Indicators:
    hh = {n: channel_high(h4.h, n) for n in CHANNELS}
    ll = {n: channel_low(h4.l, n) for n in CHANNELS}
    a = adx(h4.h, h4.l, h4.c, ADX_PERIOD)
    adx1 = np.concatenate([[np.nan], a[:-1]])
    idx = np.arange(len(h4), dtype="int64")
    return Indicators(hh[10], ll[10], hh[20], ll[20], hh[55], ll[55], (hh[55] + ll[55]) / 2, adx1,
                      daily_index(h4.t, daily.t_close), n_by_daily(daily.h, daily.l, daily.c, N_WINDOW, N_PERIOD),
                      idx - 1, idx - 1)


def check_lookahead(signals: pd.DataFrame, t4: np.ndarray, daily_close: np.ndarray) -> None:
    """Assert, for every logged signal, that its inputs and fill respect the information set at t.

    signals has one row per signal with: t (signal bar index), chan_end, adx_end, close_idx,
    daily_last (index of the last daily bar used, -1 if none) and fill_t (fill instant, UTC ms).
    The close of bar t is open(t) + 4 h; every fill must come at or after it.
    """
    s = signals
    t = s["t"].to_numpy(dtype="int64")
    bad = []
    if (s["chan_end"].to_numpy() != t - 1).any():
        bad.append("channels do not end at t-1")
    if (s["adx_end"].to_numpy() != t - 1).any():
        bad.append("ADX does not end at t-1")
    if (s["close_idx"].to_numpy() != t).any():
        bad.append("close is not from t")
    d = s["daily_last"].to_numpy(dtype="int64")
    used = d >= 0
    if (daily_close[d[used]] > t4[t[used]]).any():
        bad.append("a daily bar closed after the open of t")
    fill = s["fill_t"].to_numpy(dtype="int64")
    has_fill = fill >= 0
    if (fill[has_fill] < t4[t[has_fill]] + H4_MS).any():
        first = int(t[has_fill][np.argmax(fill[has_fill] < t4[t[has_fill]] + H4_MS)])
        bad.append(f"a fill comes before the close of its signal bar (first at bar {first})")
    if bad:
        raise LookaheadError("lookahead: " + "; ".join(bad))
