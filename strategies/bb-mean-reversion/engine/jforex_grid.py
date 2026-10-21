"""Python runs on JForex's bar grid, for validation only (spec jforex-validation, design D9).

On 5m, 15m and 1h, data/raw and JForex share the grid, so the validation run uses the data/raw bars as
they are. On 4h, JForex builds candles on 00:00, 04:00, ..., 20:00 UTC boundaries, while data/raw follows
the New York close grid; this module rebuilds 4h bid and ask bars from the data/raw 5-minute bars (open of
the first 5-minute bar, max high, min low, close of the last), only where 5-minute bars exist. There are no
daily bars in this model, so no daily rebuild.

Where a bar JForex logs differs from the Python bar (for example an hour missing from Dukascopy's tick
store, so the tester saw a flat candle), the validation patches the Python bar with JForex's logged
prices, as the spec requires (the rebuild follows JForex, never the reverse). The patched bars are listed
in the validation report.

The validation run covers the bars from the start of the data to the window's end, so the indicators are
warm, and takes signals from the first bar at or after the window's start, with a fresh 50,000 USD account,
as the JForex run does. Outputs go to outputs/validation/ only; research runs always use the data/raw grid.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from engine import bars, core, swaps
from engine.bars import Bars, PairData

HERE = Path(__file__).resolve().parents[1]
OUT = HERE / "outputs" / "validation"
H4_MS = bars.bar_ms("4h")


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


def patch_bars(b: Bars, patch: dict | None) -> Bars:
    """Replace the bars whose open time is in patch with JForex's logged prices:
    patch[t] = (o, h, l, c, oa, ha, la, ca)."""
    if not patch:
        return b
    arrays = {k: getattr(b, k).copy() for k in b.__dataclass_fields__}
    pos = {int(t): i for i, t in enumerate(b.t)}
    for t, vals in patch.items():
        i = pos.get(int(t))
        if i is None:
            continue
        for k, v in zip(("o", "h", "l", "c", "oa", "ha", "la", "ca"), vals):
            arrays[k][i] = v
    return Bars(**arrays)


def traded_bars(pair: str, tf: str, raw_dir: Path = bars.RAW) -> tuple[Bars, Bars]:
    """(bars on JForex's grid, 5-minute bars) for one pair and timeframe."""
    m5 = bars.load_bars(pair, "5m", raw_dir)
    if tf == "4h":
        return aggregate(m5, H4_MS)[0], m5
    if tf == "5m":
        return m5, m5
    return bars.load_bars(pair, tf, raw_dir), m5


def rebuild(pair: str, tf: str, raw_dir: Path = bars.RAW, patch: dict | None = None) -> PairData:
    b, m5 = traded_bars(pair, tf, raw_dir)
    b = patch_bars(b, patch)
    if tf == "5m":
        m5 = b
        s = np.arange(len(b), dtype="int64")
        return PairData(pair, tf, b, m5, s, s + 1)
    s, e = bars.m5_ranges(b.t, m5.t, bars.bar_ms(tf))
    return PairData(pair, tf, b, m5, s, e)


def conversion(pair: str, tf: str, b: Bars, raw_dir: Path = bars.RAW) -> bars.Conversion:
    conv, rule = bars.CONVERSION[pair]
    if conv is None:
        ones = np.ones(len(b))
        return bars.Conversion(ones, ones.copy(), b.t)
    cb = b if conv == pair else traded_bars(conv, tf, raw_dir)[0]
    # Align the conversion pair's bars on this pair's bars (same open times; carry the last one otherwise).
    k = np.clip(np.searchsorted(cb.t, b.t, side="right") - 1, 0, len(cb.t) - 1)
    mid_c, mid_o = (cb.c[k] + cb.ca[k]) / 2, (cb.o[k] + cb.oa[k]) / 2
    return bars.Conversion(bars.v_from_mid(rule, mid_c), bars.v_from_mid(rule, mid_o), b.t)


def prepare(pair: str, tf: str, start: str, end: str, raw_dir: Path = bars.RAW, patch: dict | None = None):
    """Core inputs on JForex's grid for bars opening up to end (UTC); signals from the first bar >= start.
    Returns (Prepared, start_bar)."""
    from engine.run import Prepared, inputs_from
    d = rebuild(pair, tf, raw_dir, patch)
    n = int(np.searchsorted(d.bars.t, bars.ms(end), side="right"))
    b = d.bars.head(n)
    conv = conversion(pair, tf, b, raw_dir)
    sw = swaps.load(pair, conv)
    grid = ("JForex grid: 4h on 00:00 UTC from data/raw 5m (validation only)" if tf == "4h"
            else "data/raw (same grid as JForex; validation run)")
    inputs = inputs_from(pair, tf, b, d.m5 if tf != "5m" else b, d.m5_start[:n], d.m5_end[:n], conv, sw, grid)
    inputs.meta.update({"patched_bars": sorted(int(t) for t in (patch or {})), "start": start, "end": end})
    prep = Prepared(pair, tf, inputs, PairData(pair, tf, b, d.m5 if tf != "5m" else b, d.m5_start[:n],
                                               d.m5_end[:n]), sw, n)
    start_bar = int(np.searchsorted(b.t, bars.ms(start), side="left"))
    return prep, start_bar


def params(start_bar: int, adx_filter_on: bool = True) -> core.Params:
    return core.Params(start_bar=start_bar, adx_filter_on=adx_filter_on)
