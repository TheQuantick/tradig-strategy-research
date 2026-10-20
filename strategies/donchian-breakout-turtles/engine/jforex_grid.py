"""JForex-grid mode, for validation only (spec jforex-validation, design D9).

JForex builds 4h candles on 00:00, 04:00, ..., 20:00 UTC boundaries, while the research run
uses the data/raw bars on the New York close grid. To compare the two implementations, this
module rebuilds, from the data/raw 5-minute bid and ask bars:

- 4h bars on 00:00 UTC boundaries (open of the first 5-minute bar, max high, min low, close
  of the last), only where 5-minute bars exist;
- daily bars on the boundary JForex serves with Filter.WEEKENDS, read from the strategy's own
  DAILY log lines (not assumed): 00:00 UTC, measured 2026-10-20. They are aggregated from the
  4h bars (on this grid a day is exactly six 4h buckets). Each daily bar closes 24 h after it
  opens, as in JForex, and the bars of the listed weekdays (UTC day of the open) are dropped.

Where a 4h bar JForex logs differs from the rebuild (for example a Sunday open, or an hour
missing from Dukascopy's tick store, so the tester saw a flat candle while the 5-minute
candles have a range), the validation patches the rebuild with JForex's logged prices, as
the spec requires (the rebuild follows JForex, never the reverse). The patched bars are
listed in the validation report.

The same core then runs on these arrays, with signals from the first 4h bar at or after the
validation start. If the rebuilt bars do not match the bars JForex logs, only this rebuild
changes, never the strategy. Outputs go to outputs/validation/ only; research runs always use
the data/raw grid.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from engine import bars, core, indicators, swaps
from engine.bars import DAY_MS, H4_MS, Bars, Daily, PairData

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "outputs" / "validation"


@dataclass(frozen=True)
class GridSpec:
    """How the JForex daily candles are cut: boundary offset from 00:00 UTC, and weekdays dropped (0 = Monday)."""

    daily_offset_ms: int = 0
    drop_weekdays: tuple[int, ...] = (5,)        # Saturday: no trading on a 00:00 UTC boundary


def aggregate(m5: Bars, bucket_ms: int, offset_ms: int = 0) -> tuple[Bars, np.ndarray]:
    """OHLC per bucket of [offset + k * bucket, offset + (k + 1) * bucket), for buckets with 5-minute bars.
    Returns the bars and the number of 5-minute bars in each."""
    key = (m5.t - offset_ms) // bucket_ms
    starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    ends = np.r_[starts[1:], len(key)]
    t = key[starts] * bucket_ms + offset_ms
    agg = lambda x, f: f.reduceat(x, starts)  # noqa: E731
    out = Bars(t.astype(np.int64), m5.o[starts], agg(m5.h, np.maximum), agg(m5.l, np.minimum), m5.c[ends - 1],
               m5.oa[starts], agg(m5.ha, np.maximum), agg(m5.la, np.minimum), m5.ca[ends - 1])
    return out, (ends - starts)


def patch_bars(h4: Bars, patch: dict | None) -> Bars:
    """Replace the 4h bars whose open time is in patch with JForex's logged prices:
    patch[t] = (o, h, l, c, oa, ha, la, ca)."""
    if not patch:
        return h4
    arrays = {k: getattr(h4, k).copy() for k in h4.__dataclass_fields__}
    pos = {int(t): i for i, t in enumerate(h4.t)}
    for t, vals in patch.items():
        i = pos.get(int(t))
        if i is None:
            continue
        for k, v in zip(("o", "h", "l", "c", "oa", "ha", "la", "ca"), vals):
            arrays[k][i] = v
    return Bars(**arrays)


def rebuild(pair: str, spec: GridSpec = GridSpec(), raw_dir: Path = bars.RAW, patch: dict | None = None) -> PairData:
    m5 = bars.load_5m(pair, raw_dir)
    h4 = patch_bars(aggregate(m5, H4_MS)[0], patch)
    # Daily bars from the (patched) 4h bars: same OHLC as from the 5-minute bars on this grid.
    as5 = Bars(h4.t, h4.o, h4.h, h4.l, h4.c, h4.oa, h4.ha, h4.la, h4.ca)
    dd, _ = aggregate(as5, DAY_MS, spec.daily_offset_ms)
    wd = ((dd.t - spec.daily_offset_ms) // DAY_MS + 3) % 7          # 1970-01-01 was a Thursday (weekday 3)
    keep = ~np.isin(wd, spec.drop_weekdays)
    daily = Daily(dd.t[keep], dd.t[keep] + DAY_MS, dd.h[keep], dd.l[keep], dd.c[keep])
    start, end = bars.m5_ranges(h4.t, m5.t)
    return PairData(pair, h4, daily, m5, start, end)


def conversion(pair: str, h4: Bars, spec: GridSpec, raw_dir: Path = bars.RAW) -> bars.Conversion:
    conv, rule = bars.CONVERSION[pair]
    if conv is None:
        ones = np.ones(len(h4))
        return bars.Conversion(ones, ones.copy(), h4.t)
    cb = h4 if conv == pair else aggregate(bars.load_5m(conv, raw_dir), H4_MS)[0]
    # Align the conversion pair's rebuilt bars on this pair's bars (same open times; carry the last one otherwise).
    k = np.clip(np.searchsorted(cb.t, h4.t, side="right") - 1, 0, len(cb.t) - 1)
    mid_c, mid_o = (cb.c[k] + cb.ca[k]) / 2, (cb.o[k] + cb.oa[k]) / 2
    return bars.Conversion(bars.v_from_mid(rule, mid_c), bars.v_from_mid(rule, mid_o), h4.t)


def prepare(pair: str, start: str, end: str, spec: GridSpec = GridSpec(), raw_dir: Path = bars.RAW,
            patch: dict | None = None):
    """Core inputs on the JForex grid for bars opening in [start, end] UTC; signals from the first bar >= start."""
    from engine.run import Prepared
    d = rebuild(pair, spec, raw_dir, patch)
    h4 = d.h4.head(int(np.searchsorted(d.h4.t, bars.ms(end), side="right")))
    x = indicators.compute(h4, d.daily)
    conv = conversion(pair, h4, spec, raw_dir)
    sw = swaps.load(pair, conv)
    n = len(h4)
    inputs = core.Inputs(
        t4=h4.t, o=h4.o, h=h4.h, l=h4.l, c=h4.c, oa=h4.oa, ha=h4.ha, la=h4.la, ca=h4.ca,
        hh10=x.hh10, ll10=x.ll10, hh20=x.hh20, ll20=x.ll20, hh55=x.hh55, ll55=x.ll55, mid55=x.mid55,
        adx1=x.adx1, didx=x.didx, n_daily=x.n_daily, chan_end=x.chan_end, adx_end=x.adx_end,
        m5s=d.m5_start[:n], m5e=d.m5_end[:n], t5=d.m5.t, o5=d.m5.o, h5=d.m5.h, l5=d.m5.l, oa5=d.m5.oa,
        ha5=d.m5.ha, la5=d.m5.la, v_close=conv.v_close, v_open=conv.v_open, sw_t=sw.t, cum_long=sw.cum_long,
        cum_short=sw.cum_short, year_first=core.year_first_flags(h4.t),
        meta={"pair": pair, "grid": "JForex grid: 4h on 00:00 UTC from data/raw 5m (validation only)",
              "patched_bars": sorted(int(t) for t in (patch or {})),
              "daily_offset_ms": spec.daily_offset_ms, "drop_weekdays": list(spec.drop_weekdays),
              "bars_4h": n, "start": start, "end": end})
    prep = Prepared(pair, inputs, PairData(pair, h4, d.daily, d.m5, d.m5_start[:n], d.m5_end[:n]), sw, n)
    start_bar = int(np.searchsorted(h4.t, bars.ms(start), side="left"))
    return prep, start_bar


def params(start_bar: int, filters_on: bool = True) -> core.Params:
    return core.Params(start_bar=start_bar, filters_on=filters_on)
