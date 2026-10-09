"""σ, θ and confirmed turning points on bid prices (spec swing-pattern-detection).

- σ_t: sample standard deviation (n - 1) of the 100 bid close-to-close log returns
  ending at bar t; defined from bar 100. θ_t = 5 σ_t. Computed in a fixed order
  (sequential sums: the mean, then the squared deviations, oldest to newest) so the
  Java reference can reproduce it exactly.
- Running extremes on bid highs and lows, moved only by a strictly better price;
  a swing high H set on bar b is confirmed at the first tested bar t whose bid close C
  has ln H - ln C >= θ_b (lows mirror this).
- The two-sided search starts at the first bar with θ (bar 100, or bar 0 with an
  overridden θ). If both sides would confirm on one bar, the earlier extreme bar wins,
  the high on a tie. At most one turning point per bar: after a confirmation at bar t
  with extreme bar b, the opposite running extreme is initialised over bars b+1..t and
  tested from bar t+1.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SIGMA_WINDOW = 100
THETA_MULT = 5.0


@dataclass(frozen=True)
class TurningPoint:
    type: str          # "H" or "L"
    price: float
    extreme_bar: int
    confirm_bar: int


def sigma_series(close: np.ndarray, window: int = SIGMA_WINDOW) -> np.ndarray:
    """σ at every bar (NaN before bar `window`)."""
    close = np.asarray(close, dtype=float)
    n = len(close)
    out = np.full(n, np.nan)
    if n <= window:
        return out
    r = np.diff(np.log(close))  # r[i] is the return ending at bar i + 1
    chunk = 20_000
    for start in range(0, len(r) - window + 1, chunk):
        stop = min(start + chunk, len(r) - window + 1)
        w = np.lib.stride_tricks.sliding_window_view(r[start:stop + window - 1], window)
        mean = np.cumsum(w, axis=1)[:, -1] / window
        dev = w - mean[:, None]
        var = np.cumsum(dev * dev, axis=1)[:, -1] / (window - 1)
        out[start + window:stop + window] = np.sqrt(var)
    return out


def theta_series(close: np.ndarray, theta: float | None = None, series=None,
                 window: int = SIGMA_WINDOW, mult: float = THETA_MULT) -> np.ndarray:
    """θ at every bar: an overridden series or constant (test vectors), else mult x σ."""
    n = len(close)
    if series is not None:
        return np.array([np.nan if v is None else v for v in series], dtype=float)[:n]
    if theta is not None:
        return np.full(n, float(theta))
    return mult * sigma_series(close, window)


def detect(bid: np.ndarray, theta: np.ndarray) -> list[TurningPoint]:
    """Confirmed turning points of bid bars (n, 4: open, high, low, close) given θ per bar."""
    high, low, close = bid[:, 1], bid[:, 2], bid[:, 3]
    log_close = np.log(close)
    n = len(close)
    ok = np.flatnonzero(~np.isnan(theta))
    if len(ok) == 0:
        return []
    start = int(ok[0])
    tps: list[TurningPoint] = []

    mode = "both"
    h_px, h_bar = high[start], start
    l_px, l_bar = low[start], start
    i = start
    while i < n:
        if mode == "both":
            if i > start:
                if high[i] > h_px:
                    h_px, h_bar = high[i], i
                if low[i] < l_px:
                    l_px, l_bar = low[i], i
            hit_h = np.log(h_px) - log_close[i] >= theta[h_bar]
            hit_l = log_close[i] - np.log(l_px) >= theta[l_bar]
            if hit_h and (not hit_l or h_bar <= l_bar):
                tps.append(TurningPoint("H", float(h_px), h_bar, i))
                mode, (run_px, run_bar) = "L", _init(low, h_bar + 1, i, np.argmin)
            elif hit_l:
                tps.append(TurningPoint("L", float(l_px), l_bar, i))
                mode, (run_px, run_bar) = "H", _init(high, l_bar + 1, i, np.argmax)
            i += 1
            continue

        # seeking one side; bar i is after the last confirmation
        if mode == "H":
            if run_bar < 0 or high[i] > run_px:
                run_px, run_bar = high[i], i
            if np.log(run_px) - log_close[i] >= theta[run_bar]:
                tps.append(TurningPoint("H", float(run_px), run_bar, i))
                mode, (run_px, run_bar) = "L", _init(low, run_bar + 1, i, np.argmin)
        else:
            if run_bar < 0 or low[i] < run_px:
                run_px, run_bar = low[i], i
            if log_close[i] - np.log(run_px) >= theta[run_bar]:
                tps.append(TurningPoint("L", float(run_px), run_bar, i))
                mode, (run_px, run_bar) = "H", _init(high, run_bar + 1, i, np.argmax)
        i += 1
    return tps


def _init(prices: np.ndarray, first: int, last: int, arg) -> tuple[float, int]:
    """Running extreme over bars first..last (first bar reaching it); (nan, -1) when the range is empty."""
    if first > last:
        return float("nan"), -1
    k = first + int(arg(prices[first:last + 1]))  # argmax/argmin return the first occurrence
    return float(prices[k]), k
