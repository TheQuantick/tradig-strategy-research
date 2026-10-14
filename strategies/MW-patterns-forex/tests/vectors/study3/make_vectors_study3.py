"""Write the study 3 shared test vectors (design D8) to tests/vectors/study3/*.json.

Every expected crossover, MA gap, decision, trade and opposite-direction outcome
below is derived by hand from docs/directive-s3.md and the study 3 specs, with the
reasoning next to the bars. This file is not an engine. Helpers re-check the hand
arithmetic, so a slip fails here instead of becoming a wrong contract:
- `check_crossovers` recomputes the integer SMA comparison (the frozen S2-0 rule);
- `exact_gap` recomputes |SMA_fast - SMA_slow| / ATR in exact rational arithmetic;
- `atr_series` applies Wilder's ATR as in spec s2-trade-execution.

The vectors use SMA lengths 2/4 (as most S2 vectors do), so a crossover takes a few
bars instead of fifty; the gap is then |SMA2 - SMA4| / ATR(14). Every bar has the
bid high and low at 100.125 and 99.875 (or a fixed band around a later level), so
every true range is exactly 0.25 in binary and ATR(14) is exactly 0.25. After a
flat stretch at level L (a tie), one close at L + delta makes a crossover with
SMA2 - SMA4 = delta / 4, so the MA gap is |delta| / (4 x 0.25) = |delta|.

Run: uv run python tests/vectors/study3/make_vectors_study3.py
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
SPREAD = 0.02
COMMISSION = 0.000036
CUTOFF = 0.042
START_NY = "2019-01-14T01:00"
PARAMS = {"sma_fast": 2, "sma_slow": 4, "price_scale": 1000, "atr_period": 14, "stop_atr_mult": 3,
          "gap_cutoff": CUTOFF, "study_start_ny": "2014-01-01T00:00", "bar_minutes": 60}
VECTORS = []


# ---------------------------------------------------------------- helpers

def is_weekend(t: datetime) -> bool:
    """Friday 17:00 to Sunday 17:00 New York."""
    wd, h = t.weekday(), t.hour
    return (wd == 4 and h >= 17) or wd == 5 or (wd == 6 and h < 17)


def times(n: int, start_ny: str = START_NY) -> list[str]:
    """n hourly bar open times (UTC) from start_ny, skipping weekends."""
    t = datetime.fromisoformat(start_ny).replace(tzinfo=NY)
    out = []
    while len(out) < n:
        if not is_weekend(t):
            out.append(t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        t = (t.replace(tzinfo=None) + timedelta(hours=1)).replace(tzinfo=NY)
    return out


def utc_of(ny: str) -> str:
    return datetime.fromisoformat(ny).replace(tzinfo=NY).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_bars(closes, bands=None, special=None):
    """Bid rows: open = previous close, high/low = the band (default 100.125 / 99.875). Ask = bid + 0.02.

    bands maps a first bar index to a (high, low) band used from that bar on; special maps a bar to (o, h, l, c)."""
    bands = dict(bands or {})
    special = special or {}
    band = (100.125, 99.875)
    rows = []
    for i, c in enumerate(closes):
        band = bands.get(i, band)
        o = closes[i - 1] if i else c
        rows.append(special.get(i, (o, band[0], band[1], c)))
    bars = []
    for t, (o, h, l, c) in zip(times(len(rows)), rows):
        assert l <= min(o, c) and h >= max(o, c), (t, o, h, l, c)
        b = [o, h, l, c]
        bars.append({"t": t, "bid": b, "ask": [round(x + SPREAD, 6) for x in b]})
    return bars


def px(bars, i, side, k):
    return bars[i][side]["ohlc".index(k)]


def check_crossovers(bars, claimed, f=2, s=4, scale=1000):
    """Assert the claimed crossovers [(bar, dir, counted), ...] against the integer SMA rule of the frozen S2-0."""
    pts = [round(b["bid"][3] * scale) for b in bars]

    def sign(t):
        d = s * sum(pts[t - f + 1:t + 1]) - f * sum(pts[t - s + 1:t + 1])
        return (d > 0) - (d < 0)

    got, last = [], 0
    for t in range(s, len(bars)):
        a, b = sign(t - 1), sign(t)
        d = 1 if (b > 0 and a <= 0) else (-1 if (b < 0 and a >= 0) else 0)
        if d:
            got.append((t, d, d != last))
            if d != last:
                last = d
    assert got == claimed, f"crossovers {got} != claimed {claimed}"
    return [{"bar": t, "dir": d, "counted": c} for t, d, c in claimed]


def atr_series(bars, p=14):
    """Wilder's ATR on bid bars: first at bar p (mean of TR 1..p), then ((p-1) x prev + TR) / p."""
    tr = [None]
    for i in range(1, len(bars)):
        h, l, pc = px(bars, i, "bid", "h"), px(bars, i, "bid", "l"), px(bars, i - 1, "bid", "c")
        tr.append(max(h - l, abs(h - pc), abs(l - pc)))
    out = [None] * len(bars)
    s = 0.0
    for i in range(1, p + 1):
        s += tr[i]
    out[p] = s / p
    for i in range(p + 1, len(bars)):
        out[i] = ((p - 1) * out[i - 1] + tr[i]) / p
    return out


def exact_gap(bars, t, atr, f=2, s=4):
    """|SMA_f - SMA_s| / ATR at bar t, in exact rationals from the decimal closes (ATR must be exact)."""
    c = [Fraction(str(b["bid"][3])) for b in bars]
    fast, slow = sum(c[t - f + 1:t + 1]) / f, sum(c[t - s + 1:t + 1]) / s
    a = Fraction(atr)
    return fast, slow, abs(fast - slow) / a


def gap_row(bars, atr, t, d, expect):
    fast, slow, g = exact_gap(bars, t, atr[t])
    assert g == Fraction(str(expect)), (t, g, expect)
    return {"bar": t, "dir": d, "sma_fast": float(fast), "sma_slow": float(slow), "atr": atr[t], "gap": float(g),
            "take": g >= Fraction(str(CUTOFF))}


def check_doubles(closes, t, atr, f=2, s=4):
    """Assert the gap at bar t is >= the cut-off in double precision for three ways of taking the averages."""
    def running(p):
        tot, out = 0.0, None
        for i, x in enumerate(closes[:t + 1]):
            tot += x
            if i >= p - 1:
                out = tot / p
                tot -= closes[i - p + 1]
        return out

    plain = abs(sum(closes[t - f + 1:t + 1]) / f - sum(closes[t - s + 1:t + 1]) / s) / atr
    talib = abs(running(f) - running(s)) / atr
    assert plain >= CUTOFF and talib >= CUTOFF, (plain, talib)


def ret(direction, entry, exit_, swap=0.0):
    return direction * math.log(exit_ / entry) - COMMISSION + swap


def leg(bars, atr, direction, cross_bar, exit_bar, reason, exit_fill=None):
    """One trade (or opposite-direction outcome). Entry at the open after the crossover at the own side's open."""
    entry_bar = cross_bar + 1
    entry_fill = px(bars, entry_bar, "ask" if direction == 1 else "bid", "o")
    stop = entry_fill - direction * 3 * atr[cross_bar]
    side = "bid" if direction == 1 else "ask"
    if exit_fill is None:
        exit_fill = px(bars, exit_bar, side, "o" if reason == "crossover" else "c")
        assert reason in ("crossover", "end_of_data")
    out = {"dir": direction, "cross_bar": cross_bar, "entry_bar": entry_bar, "entry_fill": entry_fill, "stop": stop,
           "exit_bar": exit_bar, "exit_fill": exit_fill, "exit_reason": reason, "swap": 0.0,
           "ret": ret(direction, entry_fill, exit_fill)}
    last = exit_bar if reason in ("end_of_data", "stop") else exit_bar - 1
    for i in range(entry_bar, last + (0 if reason == "stop" else 1)):  # no earlier stop
        if direction == 1:
            assert not px(bars, i, "bid", "l") < stop, (out, i)
        else:
            assert not px(bars, i, "ask", "h") > stop, (out, i)
    return out


def stopped(bars, atr, direction, cross_bar, i):
    """A leg stopped in bar i: triggers on the bid low (long) / ask high (short); a gap past the stop fills at the open."""
    entry_fill = px(bars, cross_bar + 1, "ask" if direction == 1 else "bid", "o")
    stop = entry_fill - direction * 3 * atr[cross_bar]
    if direction == 1:
        assert px(bars, i, "bid", "l") < stop
        fill = min(stop, px(bars, i, "bid", "o"))
    else:
        assert px(bars, i, "ask", "h") > stop
        fill = max(stop, px(bars, i, "ask", "o"))
    return leg(bars, atr, direction, cross_bar, i, "stop", fill)


def outcome(real, opposite):
    """Long and short outcome of one S2-0 crossover: the real trade and its opposite-direction twin."""
    lg, sh = (real, opposite) if real["dir"] == 1 else (opposite, real)
    assert lg["dir"] == 1 and sh["dir"] == -1 and lg["cross_bar"] == sh["cross_bar"]
    return {"cross_bar": real["cross_bar"], "long": lg, "short": sh}


def vector(name, covers, description, bars, crossovers, gaps, trades, outcomes):
    VECTORS.append({"name": name, "covers": covers, "description": description, "params": dict(PARAMS), "bars": bars,
                    "swaps": [], "expected": {"crossovers": crossovers, "gaps": gaps, "trades": trades,
                                              "outcomes": outcomes}})


# ---------------------------------------------------------------- vectors

# 1. Gap exactly at the cut-off (take), gap below it (skip) with the open trade still closing, and an opposite outcome
#    that runs to the end of data.
#   0-15: 99.908 (ties from bar 3).
#   16: 99.950 -> SMA2 - SMA4 = 0.042 / 4 = 0.0105; long crossover, gap 0.0105 / 0.25 = 0.042 exactly: take.
#   17-19: 99.950 (19: all four equal, a tie).
#   20: 99.910 -> SMA2 = 99.930, SMA4 = 99.940; short crossover, gap 0.010 / 0.25 = 0.040: skip.
#   21-23: 99.910 (23: tie).  24: 99.960 -> long crossover, gap 0.050: take.  25-27: 99.960, end of data.
#   Why 99.908: the gap is a small difference of two averages near 100, so in double precision it carries a rounding
#   error of about 1e-13. At most levels an exact 0.042 computes as 0.04199999999997 and would be skipped. At 99.908
#   it computes as 0.04200000000003 whether the averages are taken as numpy means, plain sums or TA-Lib's running
#   sums (JForex's SMA), so both implementations must take it (`check_doubles`).
closes = [99.908] * 16 + [99.950] * 4 + [99.910] * 4 + [99.960] * 4
b = make_bars(closes)
atr = atr_series(b)
assert all(a == 0.25 for a in atr[14:])
cx = check_crossovers(b, [(16, 1, True), (20, -1, True), (24, 1, True)])
gaps = [gap_row(b, atr, 16, 1, "0.042"), gap_row(b, atr, 20, -1, "0.04"), gap_row(b, atr, 24, 1, "0.05")]
assert [g["take"] for g in gaps] == [True, False, True]
check_doubles(closes, 16, 0.25)
l16 = leg(b, atr, 1, 16, 21, "crossover")          # ask 99.970, stop 99.220, out at bid open of 21 = 99.910
s20 = leg(b, atr, -1, 20, 25, "crossover")         # bid 99.910, stop 100.660, out at ask open of 25 = 99.980
l24 = leg(b, atr, 1, 24, 27, "end_of_data")        # ask 99.980, out at bid close of 27 = 99.960
o16 = leg(b, atr, -1, 16, 21, "crossover")         # short at the bid 99.950, stop 100.700, out at ask open 99.930
o20 = leg(b, atr, 1, 20, 25, "crossover")          # long at the ask 99.930, stop 99.180, out at bid open 99.960
o24 = leg(b, atr, -1, 24, 27, "end_of_data")       # short at the bid 99.960, out at ask close of 27 = 99.980
assert (o16["entry_fill"], o16["stop"]) == (99.950, 99.950 + 0.75)
vector("gap_cutoff_and_skip_closes",
       ["gap_at_cutoff_take", "gap_below_cutoff_skip", "skip_closes_previous_trade", "opposite_of_long_entry",
        "opposite_to_end_of_data"],
       "Long crossover on 16 with an MA gap of exactly 0.042: S2-0G takes it. Short crossover on 20 with a gap of 0.040: "
       "S2-0G skips it, and its long from 16 still closes at the bid open of 21; S2-0 reverses. Long crossover on 24, gap "
       "0.050: both take it, and it runs to the end of data. The opposite outcome of the long on 16 is a short at the bid "
       "(99.950) with its stop 3 x 0.25 above its own fill; the opposite of the long on 24 runs to the end of data.",
       b, cx, gaps, {"S2-0": [l16, s20, l24], "S2-0G": [l16, l24]},
       [outcome(l16, o16), outcome(s20, o20), outcome(l24, o24)])

# 2. The opposite outcome of a short entry, stopped on a gap at the bar's open.
#   0-15: 100.000. 16: 99.950 -> short crossover, gap 0.050: take. S2-0's short sells at the bid open of 17 (99.950).
#   The opposite long buys at the ask open of 17 (99.970); stop 99.970 - 0.75 = 99.220.
#   18: gap down, bid 99.000 / 99.100 / 98.900 / 99.000: the low 98.900 < 99.220 triggers it, and the open 99.000 is
#   already past the stop, so it fills at 99.000. 19-21: 99.000 (band 99.125 / 98.875); 21 is a tie, no crossover.
#   S2-0's short (stop 99.950 + 0.75 = 100.700) runs to the end of data: ask close of 21 = 99.020.
closes = [100.000] * 16 + [99.950, 99.950] + [99.000] * 4
b = make_bars(closes, bands={19: (99.125, 98.875)}, special={18: (99.000, 99.100, 98.900, 99.000)})
atr = atr_series(b)
assert atr[16] == 0.25
cx = check_crossovers(b, [(16, -1, True)])
gaps = [gap_row(b, atr, 16, -1, "0.05")]
s16 = leg(b, atr, -1, 16, 21, "end_of_data")
o16 = stopped(b, atr, 1, 16, 18)
assert o16["exit_fill"] == 99.000 and o16["stop"] > 99.000
vector("opposite_of_short_gap_stop", ["opposite_of_short_entry", "opposite_stop_on_gap"],
       "Short crossover on 16 (gap 0.050). Its opposite outcome is a long at the ask open of 17 (99.970) with its stop "
       "at 99.220; bar 18 opens at 99.000, below the stop, so the long is stopped there at the open. The real short "
       "runs to the end of data.",
       b, cx, gaps, {"S2-0": [s16], "S2-0G": [s16]}, [outcome(s16, o16)])


# 3. ATR is Wilder's recursion from the first bar, not a plain mean of the last 14 true ranges.
#   0-29: 100.000 on the usual band, except bar 2 with a wick to 101.000 / 99.000 (TR 2.0). ATR(14) on bar 14 is the
#   mean of TR 1..14 = (13 x 0.25 + 2.0) / 14 = 0.375, then Wilder's steps with TR 0.25 bring it down slowly:
#   on bar 30 it is 0.25 + 0.125 x (13/14)^16 = 0.2809..., while the last 14 true ranges average exactly 0.25.
#   30: 100.050 -> long crossover, SMA2 - SMA4 = 0.0125; gap = 0.0125 / 0.2809 = 0.0445: take. With a plain 14-bar
#   mean it would be 0.050, and the stop would sit 0.75 instead of 0.843 below the entry.
closes = [100.000] * 30 + [100.050] * 3
b = make_bars(closes, special={2: (100.000, 101.000, 99.000, 100.000)})
atr = atr_series(b)
assert atr[14] == (13 * 0.25 + 2.0) / 14
assert abs(atr[30] - (0.25 + 0.125 * (13 / 14) ** 16)) < 1e-12
cx = check_crossovers(b, [(30, 1, True)])
c = [x["bid"][3] for x in b]
g = abs((c[29] + c[30]) / 2 - sum(c[27:31]) / 4) / atr[30]
assert abs(g - 0.0125 / atr[30]) < 1e-12 and g >= CUTOFF
gaps = [{"bar": 30, "dir": 1, "sma_fast": 100.025, "sma_slow": 100.0125, "atr": atr[30], "gap": 0.0125 / atr[30],
         "take": True}]
l30 = leg(b, atr, 1, 30, 32, "end_of_data")
o30 = leg(b, atr, -1, 30, 32, "end_of_data")
vector("atr_wilder_from_first_bar", ["atr_wilder_recursion"],
       "A TR of 2.0 on bar 2 still weighs in Wilder's ATR on bar 30 (0.2809...), though the last 14 true ranges are all "
       "0.25. The long crossover on 30 has a gap of 0.0125 / 0.2809 = 0.0445, and its stop is 3 x 0.2809 below the "
       "entry. A plain 14-bar mean would give 0.25.",
       b, cx, gaps, {"S2-0": [l30], "S2-0G": [l30]}, [outcome(l30, o30)])


# 3. Stability periods and the 2021-03-01 boundary of the extra H2 test, from the entry bar's open time (New York).
def entry(ny, period, late, exit_ny=None, note=""):
    return {"entry_t": utc_of(ny), "entry_ny": ny, "exit_t": utc_of(exit_ny) if exit_ny else None,
            "period": period, "late_h2": late, "note": note}


VECTORS.append({
    "name": "period_boundaries", "covers": ["period_last_bar_before", "period_first_bar_after", "period_spanning_trade",
                                            "late_h2_boundary"],
    "description": "Entry times on either side of the P1/P2 and P2/P3 boundaries and of 2021-03-01 00:00 New York. "
                   "A trade belongs to the period in which its entry bar opens, whenever it exits.",
    "params": dict(PARAMS), "bars": [], "swaps": [],
    "expected": {"entries": [
        entry("2014-01-01T00:00", "P1", False, note="first instant of the window"),
        entry("2018-03-30T16:00", "P1", False, note="last 1h bar before the weekend ahead of 2018-04-01"),
        entry("2018-03-31T23:00", "P1", False, note="spec scenario 'Last bar of P1'"),
        entry("2018-03-30T16:00", "P1", False, exit_ny="2018-04-03T10:00", note="spans P1 and P2: counts in P1"),
        entry("2018-04-01T00:00", "P2", False, note="spec scenario 'First bar of P2'"),
        entry("2018-04-01T17:00", "P2", False, note="first 1h bar after the boundary (Sunday open)"),
        entry("2021-02-28T23:00", "P2", False, note="last 1h bar before 2021-03-01: not in the extra H2"),
        entry("2021-03-01T00:00", "P2", True, note="first 1h bar of 2021-03-01: in the extra H2"),
        entry("2022-06-30T23:00", "P2", True, note="last 1h bar of P2"),
        entry("2022-06-30T23:45", "P2", True, note="last 15m bar of P2"),
        entry("2022-07-01T00:00", "P3", True, note="first bar of P3"),
    ]}})


def main():
    names = [v["name"] for v in VECTORS]
    assert len(names) == len(set(names))
    for v in VECTORS:
        (OUT / f"{v['name']}.json").write_text(json.dumps(v, indent=1) + "\n")
    print(f"wrote {len(VECTORS)} vectors to {OUT}")


if __name__ == "__main__":
    main()
