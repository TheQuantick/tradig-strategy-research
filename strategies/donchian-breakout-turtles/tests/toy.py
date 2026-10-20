"""Synthetic inputs for the simulation core: hand-built 4h bars, optional 5-minute bars."""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import core
from engine.bars import H4_MS

T0 = int(pd.Timestamp("2020-01-06 01:00", tz="UTC").value // 1_000_000)   # a Monday


def chan(x, n, fn):
    s = pd.Series(np.asarray(x, float))
    return np.array((s.rolling(n).max() if fn == "max" else s.rolling(n).min()).shift(1), dtype=float)


def make(bars4, spread=0.0, entry=20, exit_=10, mid=55, fail=55, adx=30.0, n_fixed=0.25, m5=None,
         v=1.0, sw_t=None, sw_long=None, sw_short=None, t4=None):
    """bars4: list of (O, H, L, C) bid bars. Ask = bid + spread. m5: optional {4h index: [(O, H, L, C), ...]}
    bid 5-minute bars, ask = bid + spread. adx: a constant ADX[t-1], or an array."""
    b = np.asarray(bars4, float)
    n = len(b)
    o, h, l, c = b.T
    t4 = np.asarray(t4, dtype=np.int64) if t4 is not None else T0 + H4_MS * np.arange(n, dtype=np.int64)
    rows, ms, me = [], np.zeros(n, np.int64), np.zeros(n, np.int64)
    for t in range(n):
        ms[t] = len(rows)
        for j, bar in enumerate((m5 or {}).get(t, [])):
            rows.append((t4[t] + 300_000 * j, *bar))
        me[t] = len(rows)
    m = np.asarray(rows, float) if rows else np.zeros((1, 5))
    hh_mid, ll_mid = chan(h, mid, "max"), chan(l, mid, "min")
    sw_t = np.zeros(0, np.int64) if sw_t is None else np.asarray(sw_t, np.int64)
    cum = lambda x: np.concatenate([[0.0], np.cumsum(np.asarray(x, float))])  # noqa: E731
    return core.Inputs(
        t4=t4, o=o, h=h, l=l, c=c, oa=o + spread, ha=h + spread, la=l + spread, ca=c + spread,
        hh10=chan(h, exit_, "max"), ll10=chan(l, exit_, "min"), hh20=chan(h, entry, "max"), ll20=chan(l, entry, "min"),
        hh55=chan(h, fail, "max"), ll55=chan(l, fail, "min"), mid55=(hh_mid + ll_mid) / 2,
        adx1=np.full(n, float(adx)) if np.isscalar(adx) else np.asarray(adx, float),
        didx=np.full(n, 200, np.int64), n_daily=np.full(1000, n_fixed),
        chan_end=np.arange(n, dtype=np.int64) - 1, adx_end=np.arange(n, dtype=np.int64) - 1,
        m5s=ms, m5e=me, t5=m[:, 0].astype(np.int64), o5=m[:, 1], h5=m[:, 2], l5=m[:, 3],
        oa5=m[:, 1] + spread, ha5=m[:, 2] + spread, la5=m[:, 3] + spread,
        v_close=np.full(n, v), v_open=np.full(n, v), sw_t=sw_t,
        cum_long=cum(sw_long if sw_long is not None else []), cum_short=cum(sw_short if sw_short is not None else []),
        year_first=np.zeros(n, np.bool_))


def params(**kw):
    base = dict(start_bar=0, min_daily_index=0, commission=0.0)
    base.update(kw)
    return core.Params(**base)


def positions(res):
    return pd.DataFrame(res.positions, columns=POS_COLS)


POS_COLS = ["sig", "dir", "kind", "entry_bar", "entry_t", "entry_px", "N", "U", "v_sig", "units", "reason",
            "exit_bar", "exit_t", "exit_px", "v_exit", "exit_spread", "gross_q", "gross", "comm", "swap", "net", "R",
            "risk", "equity", "es", "kdd", "qstar", "add_skips", "adx_pass", "mid_pass", "last_winner", "unit0",
            "fallback", "hold_bars", "exit_j"]
UNIT_COLS = ["pos", "idx", "bar", "t", "px", "spread", "v", "notional", "comm_in", "comm_out", "swap", "gross_q",
             "level", "stop", "j"]
SHADOW_COLS = ["sig", "dir", "fill_bar", "fill_t", "fill", "N", "stop", "end_bar", "end", "exit_px", "win", "R",
               "adx_pass", "mid_pass"]


def units(res):
    return pd.DataFrame(res.units, columns=UNIT_COLS)


def shadows(res):
    return pd.DataFrame(res.shadows, columns=SHADOW_COLS)


def script(prices, events=None, n_fixed=0.25, spread=0.0, m5=None, adx=30.0, **kw):
    """Bars whose signals are scripted through the indicator arrays, so each scenario is exact.

    prices: per 4h bar a float (a bar with O = H = L = C) or an (O, H, L, C) tuple (bid; ask = bid + spread).
    events: {bar: "L,XL,..."}. By default no channel fires and MID55 = C (so no filtered breakout).
      L / S      20-bar breakout long / short that passes MID55 (HH20 / LL20 and MID55 0.5 beyond C)
      FL / FS    55-bar failsafe long / short (HH55 / LL55 0.5 beyond C); a failsafe is also a breakout
      XL / XS    E2 exit for a long / short (LL10 above C / HH10 below C)
      EQ20       HH20 = C exactly, MID55 passes          EQMID   HH20 passes, MID55 = C exactly
      EQ55       HH55 = C exactly (HH20 and MID55 pass)  EQ10    LL10 = C exactly
    """
    rows = [(p, p, p, p) if np.isscalar(p) else p for p in prices]
    inp = make(rows, spread=spread, n_fixed=n_fixed, m5=m5, adx=adx, **kw)
    c = inp.c
    big = 1e9
    inp.hh20[:] = big; inp.hh55[:] = big; inp.hh10[:] = big
    inp.ll20[:] = -big; inp.ll55[:] = -big; inp.ll10[:] = -big
    inp.mid55[:] = c
    for t, ev in (events or {}).items():
        for e in ev.split(","):
            e = e.strip()
            if e in ("L", "FL"):
                inp.hh20[t] = c[t] - 0.5; inp.mid55[t] = c[t] - 0.5
            if e in ("S", "FS"):
                inp.ll20[t] = c[t] + 0.5; inp.mid55[t] = c[t] + 0.5
            if e == "FL":
                inp.hh55[t] = c[t] - 0.5
            if e == "FS":
                inp.ll55[t] = c[t] + 0.5
            if e == "XL":
                inp.ll10[t] = c[t] + 0.5
            if e == "XS":
                inp.hh10[t] = c[t] - 0.5
            if e == "EQ20":
                inp.hh20[t] = c[t]; inp.mid55[t] = c[t] - 0.5
            if e == "EQMID":
                inp.hh20[t] = c[t] - 0.5; inp.mid55[t] = c[t]
            if e == "EQ55":
                inp.hh20[t] = c[t] - 0.5; inp.mid55[t] = c[t] - 0.5; inp.hh55[t] = c[t]
            if e == "EQ10":
                inp.ll10[t] = c[t]
    return inp


def lw(res):
    """lastWinner changes as (bar, value, source)."""
    return [(int(b), bool(v), int(s)) for b, v, s in res.last_winner]
