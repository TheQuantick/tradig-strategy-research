"""Rolling features for the two search families (Workflow step 3).

All features are causal: the value at bar t uses closes up to and including t, and
is acted on at the open of bar t+1.  Conventions follow the house indicator tiers
(EMA = pandas ewm(adjust=False); rolling std ddof=0; skew/kurt = pandas sample
convention).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg

RETURN_STATS = ("mean", "vol", "skew", "kurt", "acf1", "acf4")
WINDOWS = (12, 30, 60, 120, 240)
MA_SLOWS = (20, 40, 60, 80, 120)
MA_PAIRS = ((5, 20), (10, 40), (20, 80), (10, 20), (20, 60))
Z_THRESHOLDS = (1.0, 1.5, 2.0, 2.5)
GAP_THRESHOLDS = (0.5, 1.0, 1.5)
DISPERSION_WINDOW = 240


def rolling_stat(r: pd.Series, stat: str, w: int) -> pd.Series:
    if stat == "mean":
        return r.rolling(w).mean()
    if stat == "vol":
        return r.rolling(w).std(ddof=0)
    if stat == "skew":
        return r.rolling(w).skew()
    if stat == "kurt":
        return r.rolling(w).kurt()
    if stat.startswith("acf"):
        lag = int(stat[3:])
        return r.rolling(w).corr(r.shift(lag))
    raise ValueError(stat)


def trailing_tercile_side(x: pd.Series, side: str,
                          lookback: int = cfg.TERCILE_LOOKBACK_BARS) -> np.ndarray:
    """True where x sits in the top ('high') or bottom ('low') tercile of its own
    trailing `lookback` values, current bar inclusive."""
    q = x.rolling(lookback, min_periods=lookback).quantile(2 / 3 if side == "high" else 1 / 3)
    out = (x >= q) if side == "high" else (x <= q)
    return (out & x.notna() & q.notna()).to_numpy()


def wilder_atr(bars: pd.DataFrame, period: int = cfg.ATR_PERIOD) -> pd.Series:
    """House Eq. (14)-(15): Wilder's ATR, i.e. ewm(alpha=1/period, adjust=False) over
    true range -- NOT a simple mean of TR, which is the usual silent substitution."""
    prev_close = bars["close"].shift()
    tr = pd.concat([bars["high"] - bars["low"],
                    (bars["high"] - prev_close).abs(),
                    (bars["low"] - prev_close).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False).mean()


def build_frame(bars4h: pd.DataFrame) -> dict:
    """Every feature the grid needs, computed once per instrument."""
    close = bars4h["close"]
    r = np.log(close).diff()
    # ATR at the signal bar t sizes that trade's barriers; the fill is at t+1, so the
    # barrier distance is known before it is acted on.
    f = {"r": r, "close": close, "atr": wilder_atr(bars4h)}

    for stat in RETURN_STATS:
        for w in WINDOWS:
            f[f"stat::{stat}::{w}"] = rolling_stat(r, stat, w)
    for w in WINDOWS:
        # trailing w-bar return: the direction input for the return-distribution family
        f[f"trend::{w}"] = np.sign(close / close.shift(w) - 1.0)

    for s in MA_SLOWS:
        ema = close.ewm(span=s, adjust=False).mean()
        f[f"ema::{s}"] = ema
        f[f"emaslope::{s}"] = np.sign(ema.diff())
        d = close - ema
        f[f"z::{s}"] = d / d.rolling(DISPERSION_WINDOW).std(ddof=0)
    for fast, slow in MA_PAIRS:
        g = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
        f[f"gap::{fast}::{slow}"] = g / g.rolling(DISPERSION_WINDOW).std(ddof=0)
    return f
