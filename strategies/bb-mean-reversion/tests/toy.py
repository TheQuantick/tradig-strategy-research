"""Synthetic inputs for the core tests: hand-set bars, bands, ADX and ATR, no data files."""

import numpy as np

from engine import core
from engine.bars import HOUR_MS
from engine.indicators import bollinger

TOY_BARS = [  # spec Section 11.1 test 13: O, H, L, C
    (10.50, 10.50, 10.35, 10.40),
    (10.40, 10.45, 10.15, 10.20),
    (10.20, 10.22, 9.95, 10.00),
    (10.00, 10.10, 9.98, 10.08),
    (10.08, 10.12, 10.05, 10.11),
    (10.12, 10.26, 10.10, 10.25),
]


def make(ohlc, mid=None, ub=None, lb=None, adx=None, atr=None, spread=0.0, m5=None, m5_per_bar=None,
         v=1.0, v_open=None, bar_ms=HOUR_MS, sw_t=None, cum_long=None, cum_short=None, bb=(20, 2.0)):
    """Inputs on an hourly grid starting at 0.

    ohlc: bid bars of the traded timeframe; the ask is bid + spread. Bands default to BB(bb) of the
    closes; ADX defaults to 10 (entries allowed, no E4) and ATR to 0.001.
    m5: optional 5-minute bid bars (O, H, L, C), m5_per_bar of them per traded bar, with the same
    spread. Without m5 each traded bar is its own single intrabar step (the 5-minute-run mapping).
    """
    a = np.asarray(ohlc, dtype=float)
    n = len(a)
    o, h, l, c = (a[:, i].copy() for i in range(4))
    t0 = np.arange(n, dtype="int64") * bar_ms
    if mid is None:
        mid, ub, lb = bollinger(c, bb[0], bb[1], 0)
    full = lambda x, d: np.full(n, d, dtype=float) if x is None else np.asarray(x, dtype=float)  # noqa: E731
    adx = full(adx, 10.0)
    atr = full(atr, 0.001)
    if m5 is None:
        t5, o5, h5, l5 = t0, o, h, l
        m5s = np.arange(n, dtype="int64")
        m5e = m5s + 1
    else:
        b = np.asarray(m5, dtype=float)
        k = m5_per_bar
        t5 = (np.arange(len(b), dtype="int64") // k) * bar_ms + (np.arange(len(b)) % k) * (bar_ms // k)
        o5, h5, l5 = b[:, 0].copy(), b[:, 1].copy(), b[:, 2].copy()
        m5s = np.searchsorted(t5, t0, side="left").astype("int64")
        m5e = np.searchsorted(t5, t0 + bar_ms, side="left").astype("int64")
    vc = np.full(n, v, dtype=float) if np.isscalar(v) else np.asarray(v, dtype=float)
    vo = vc.copy() if v_open is None else np.asarray(v_open, dtype=float)
    sw_t = np.zeros(0, dtype="int64") if sw_t is None else np.asarray(sw_t, dtype="int64")
    cum_long = np.zeros(1) if cum_long is None else np.asarray(cum_long, dtype=float)
    cum_short = np.zeros(1) if cum_short is None else np.asarray(cum_short, dtype=float)
    return core.Inputs(t0, o, h, l, c, o + spread, h + spread, l + spread, c + spread,
                       np.asarray(mid, float), np.asarray(ub, float), np.asarray(lb, float), adx, atr,
                       m5s, m5e, t5, o5, h5, l5, o5 + spread, h5 + spread, l5 + spread,
                       vc, vo, sw_t, cum_long, cum_short, bar_ms)


def toy_inputs():
    return make(TOY_BARS, adx=np.zeros(6), atr=np.full(6, 0.5), bb=(3, 1.0))


TOY_PARAMS = core.Params(start_bar=2, size_fixed=2.0, commission=0.0)
