"""Synthetic EUR/USD ticks for the PB pipeline tests.

Bars are written in pips above 1.1000 as (open, high, low, close), the same way the spec's
PB toy series is written. Each bar becomes up to four bid ticks, one minute apart, in the
order open, low, high, close for a bull bar and open, high, low, close for a bear bar.
"""

import pandas as pd

BASE_PRICE = 1.1000
PIP = 0.0001
SPREAD = 0.00005  # ask = bid + half a pip
START = pd.Timestamp("2016-03-01 08:00:00")

# The spec's PB toy series (bars 1 to 10), long side.
TOY_BARS = [
    (0, 20, 0, 18),
    (18, 19, 14, 15),
    (15, 16, 10, 12),
    (12, 15, 11, 14),
    (14, 17, 13, 16),
    (16, 20, 15, 17),
    (17, 19, 16, 18),
    (18, 20, 17, 17),
    (19, 19, 17, 17),
    (18, 20, 18, 20),
]


def _tick_prices(bar):
    o, h, l, c = bar
    order = (o, l, h, c) if c >= o else (o, h, l, c)
    prices = [order[0]]
    for p in order[1:]:
        if p != prices[-1]:
            prices.append(p)
    return prices


def ticks_from_bars(bars):
    rows = []
    for i, bar in enumerate(bars):
        bar_start = START + i * pd.Timedelta("5min")
        for k, pips in enumerate(_tick_prices(bar)):
            bid = round(BASE_PRICE + pips * PIP, 5)
            rows.append((bar_start + k * pd.Timedelta("1min"), round(bid + SPREAD, 5), bid))
    ticks = pd.DataFrame(rows, columns=["time_utc", "ask", "bid"])
    ticks["time_utc"] = ticks["time_utc"].astype("datetime64[ms]")
    return ticks


def toy_pb_ticks():
    """25 flat bars (so the 25-period EMA sits at 17 pips), the PB toy series, then two
    bars in which the trigger fires at 1.1021 and the 20-pip target is reached."""
    flat = [(17, 17, 17, 17)] * 25
    after_signal = [(20, 21, 20, 21), (21, 45, 21, 44)]
    return ticks_from_bars(flat + TOY_BARS + after_signal)
