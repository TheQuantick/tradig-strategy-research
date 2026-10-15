"""Trend and gap indicators on bid bars (spec trade-execution, "Indicators").

- SMA20, SMA50: arithmetic mean of the last 20 (50) valid bid closes, bar t included.
- ATR(14): Wilder. TR_t = max(H - L, |H - C_{t-1}|, |L - C_{t-1}|) from bar 1; the first
  ATR (bar 14) is the plain mean of TR_1..TR_14, then ATR_t = (13 ATR_{t-1} + TR_t) / 14.
- MA gap: |SMA20 - SMA50| / ATR, double precision.

Every value at index t uses bars 0..t only. Undefined values are NaN.
"""

from __future__ import annotations

import numpy as np

SMA_FAST = 20
SMA_SLOW = 50
ATR_PERIOD = 14


def sma(close: np.ndarray, n: int) -> np.ndarray:
    close = np.asarray(close, dtype=float)
    out = np.full(len(close), np.nan)
    if len(close) >= n:
        out[n - 1:] = np.lib.stride_tricks.sliding_window_view(close, n).mean(axis=1)
    return out


def atr_wilder(bid: np.ndarray, n: int = ATR_PERIOD) -> np.ndarray:
    """Wilder's ATR on (n, 4) bid bars of open, high, low, close."""
    h, l, c = bid[:, 1], bid[:, 2], bid[:, 3]
    out = np.full(len(c), np.nan)
    if len(c) <= n:
        return out
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))  # tr[k] is TR at bar k+1
    a = float(tr[:n].mean())
    out[n] = a
    for k in range(n, len(tr)):
        a = (13.0 * a + tr[k]) / 14.0 if n == 14 else ((n - 1) * a + tr[k]) / n
        out[k + 1] = a
    return out


def trend_and_gap(bid: np.ndarray) -> dict[str, np.ndarray]:
    close = bid[:, 3]
    fast, slow = sma(close, SMA_FAST), sma(close, SMA_SLOW)
    atr = atr_wilder(bid)
    with np.errstate(invalid="ignore", divide="ignore"):
        gap = np.abs(fast - slow) / atr
    return {"sma_fast": fast, "sma_slow": slow, "atr": atr, "gap": gap}
