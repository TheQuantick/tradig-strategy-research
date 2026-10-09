"""Write the S2 shared test vectors (design D7) to tests/vectors/s2/*.json.

Every expected crossover, filter decision and trade below is derived by hand from
the S2 specs, with the reasoning next to the bars. This file is not an engine.
Three helpers re-check the hand arithmetic, so a slip fails here instead of
becoming a wrong contract:
- `check_crossovers` recomputes the integer SMA comparison and asserts the claimed
  crossovers;
- `atr_series` applies the spec's ATR formula, which the expected stops use;
- `check_tr` asserts the hand-claimed true ranges of the ATR vector.

Most vectors override the SMA lengths with 2/4 (params sma_fast/sma_slow), so a
crossover takes a few bars instead of fifty; `sma_default_20_50` uses the frozen
20/50. The filter window (20), ATR period (14) and stop multiple (3) are the
frozen values everywhere. Breakouts are given directly: the detector is the
frozen S1 engine and is checked against S1 separately (task 3.2).

Run: uv run python tests/vectors/s2/make_vectors_s2.py
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
SPREAD = 0.02
COMMISSION = 0.000036
START_NY = "2019-01-14T01:00"
DEFAULT_PARAMS = {
    "sma_fast": 20,
    "sma_slow": 50,
    "price_scale": 1000,
    "window": 20,
    "atr_period": 14,
    "stop_atr_mult": 3,
    "study_start_ny": "2014-01-01T00:00",
}
SMALL = {"sma_fast": 2, "sma_slow": 4}
VERSIONS = ("S2-0", "S2-A", "S2-B")
VECTORS = []


# ---------------------------------------------------------------- helpers

def is_weekend(t: datetime) -> bool:
    """Friday 17:00 to Sunday 17:00 New York."""
    wd, h = t.weekday(), t.hour
    return (wd == 4 and h >= 17) or wd == 5 or (wd == 6 and h < 17)


def times(n: int, start_ny: str = START_NY, hours: int = 4) -> list[str]:
    """n bar open times (UTC) from start_ny, stepping in New York wall-clock hours and skipping weekends."""
    t = datetime.fromisoformat(start_ny).replace(tzinfo=NY)
    out = []
    while len(out) < n:
        if not is_weekend(t):
            out.append(t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        t = (t.replace(tzinfo=None) + timedelta(hours=hours)).replace(tzinfo=NY)
    return out


def ny_time(utc: str) -> str:
    return datetime.fromisoformat(utc.replace("Z", "+00:00")).astimezone(NY).strftime("%Y-%m-%dT%H:%M")


def closes_to_rows(closes, special=None):
    """Bid rows from closes: open = previous close, high = close + 0.10, low = close - 0.10.

    With |close - previous close| <= 0.10 every true range is exactly the bar's
    range, 0.20, so ATR is 0.20 (up to float rounding) on such bars. `special`
    maps a bar index to an explicit (o, h, l, c) row.
    """
    special = special or {}
    rows = []
    for i, c in enumerate(closes):
        if i in special:
            rows.append(special[i])
            continue
        o = closes[i - 1] if i else c
        rows.append((o, round(c + 0.10, 6), round(c - 0.10, 6), c))
    return rows


def make_bars(rows):
    bars = []
    for t, (o, h, l, c) in zip(times(len(rows)), rows):
        assert l <= min(o, c) and h >= max(o, c), (t, o, h, l, c)
        b = [o, h, l, c]
        bars.append({"t": t, "bid": b, "ask": [round(x + SPREAD, 6) for x in b]})
    return bars


def px(bars, i, side, k):
    return bars[i][side]["ohlc".index(k)]


def check_crossovers(bars, params, claimed):
    """Assert the claimed crossovers [(bar, dir, counted), ...] against the integer SMA rule."""
    f, s, scale = params["sma_fast"], params["sma_slow"], params["price_scale"]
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


def true_ranges(bars):
    """TR of bars 1.. on bid bars (bar 0 has no previous close and no TR)."""
    out = [None]
    for i in range(1, len(bars)):
        h, l, pc = px(bars, i, "bid", "h"), px(bars, i, "bid", "l"), px(bars, i - 1, "bid", "c")
        out.append(max(h - l, abs(h - pc), abs(l - pc)))
    return out


def atr_series(bars, p=14):
    """Wilder's ATR as in spec s2-trade-execution: first at bar p (mean of TR 1..p), then (p-1)·prev + TR) / p."""
    tr = true_ranges(bars)
    out = [None] * len(bars)
    if len(bars) > p:
        s = 0.0
        for i in range(1, p + 1):
            s += tr[i]
        out[p] = s / p
        for i in range(p + 1, len(bars)):
            out[i] = ((p - 1) * out[i - 1] + tr[i]) / p
    return out


def ret(direction, entry, exit_, swap=0.0):
    return direction * math.log(exit_ / entry) - COMMISSION + swap


def trade(bars, atr, direction, cross_bar, exit_bar, reason, exit_fill=None):
    """One expected trade. Entry at the open after the crossover; exit fill defaults by reason."""
    entry_bar = cross_bar + 1
    entry_fill = px(bars, entry_bar, "ask" if direction == 1 else "bid", "o")
    stop = entry_fill - direction * 3 * atr[cross_bar]
    if exit_fill is None:
        side = "bid" if direction == 1 else "ask"
        if reason == "crossover":
            exit_fill = px(bars, exit_bar, side, "o")
        elif reason == "end_of_data":
            exit_fill = px(bars, exit_bar, side, "c")
        else:
            raise ValueError("give the stop fill explicitly")
    return {"dir": direction, "cross_bar": cross_bar, "entry_bar": entry_bar, "entry_fill": entry_fill,
            "stop": stop, "exit_bar": exit_bar, "exit_fill": exit_fill, "exit_reason": reason,
            "swap": 0.0, "ret": ret(direction, entry_fill, exit_fill)}


def stop_fill(bars, i, t):
    """Fill of trade t's stop triggered in bar i, asserting the trigger (spec 'Stop trigger and fill')."""
    if t["dir"] == 1:
        assert px(bars, i, "bid", "l") < t["stop"]
        return min(t["stop"], px(bars, i, "bid", "o"))
    assert px(bars, i, "ask", "h") > t["stop"]
    return max(t["stop"], px(bars, i, "ask", "o"))


def no_stop(bars, t, upto):
    """Assert trade t's stop does not trigger from its entry bar to bar upto."""
    for i in range(t["entry_bar"], upto + 1):
        if t["dir"] == 1:
            assert not px(bars, i, "bid", "l") < t["stop"], (t, i)
        else:
            assert not px(bars, i, "ask", "h") > t["stop"], (t, i)


def decision(bar, s2a, s2b):
    return {"bar": bar, "S2-0": True, "S2-A": s2a, "S2-B": s2b}


def vector(name, covers, description, bars, breakouts, crossovers, decisions, trades, params=None, atr=None):
    p = dict(DEFAULT_PARAMS)
    p.update(params or {})
    exp = {"crossovers": crossovers, "decisions": decisions, "trades": {v: trades.get(v, []) for v in VERSIONS}}
    if atr is not None:
        exp["atr"] = atr
    for v in VERSIONS:
        for t in exp["trades"][v]:
            nxt = [c["bar"] for c in crossovers if c["counted"] and c["bar"] > t["cross_bar"]]
            upto = t["exit_bar"] if t["exit_reason"] == "end_of_data" else t["exit_bar"] - 1  # exits at an open skip that bar
            no_stop(bars, t, upto)
            if t["exit_reason"] == "crossover":
                assert t["exit_bar"] == nxt[0] + 1, (name, v, t)
    VECTORS.append({"name": name, "covers": covers, "description": description, "params": p,
                    "bars": bars, "breakouts": [{"bar": b, "dir": d} for b, d in breakouts], "swaps": [],
                    "expected": exp})


# Closes shared by several vectors (SMA 2/4).
# A: flat 100.00 to bar 15 (ties from bar 3), 100.05 on 16-19, 100.00 on 20-24.
#   16: S2 = 200.05, S4 = 400.05 -> 4·200050 = 800200 > 2·400050 = 800100: above; 15 equal -> long crossover.
#   19: all four 100.05 -> equal (a tie is no crossover).
#   20: S2 = 200.05, S4 = 400.15 -> 800200 < 800300: below; 19 equal -> short crossover.
#   23, 24: all four 100.00 -> equal.
CLOSES_A = [100.00] * 16 + [100.05] * 4 + [100.00] * 5
# B: as A to bar 19, then 100.10 on 20-23 and 100.05 on 24-26.
#   20: S2 = 200.15, S4 = 400.25 -> 800600 > 800500: above; 19 equal -> long again = re-cross.
#   23: all 100.10 equal; 24: S2 = 200.15, S4 = 400.35 -> 800600 < 800700: below -> short crossover.
CLOSES_B = [100.00] * 16 + [100.05] * 4 + [100.10] * 4 + [100.05] * 3
# D: flat 100.00 to 29, 100.05 on 30-59, 100.00 on 60-62. Long crossover on 30, short on 60.
CLOSES_D = [100.00] * 30 + [100.05] * 30 + [100.00] * 3


# ---------------------------------------------------------------- vectors

# 1. Exact tie and cross out of a tie; no breakouts.
b = make_bars(closes_to_rows(CLOSES_A))
p = dict(DEFAULT_PARAMS, **SMALL)
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, -1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
s20 = trade(b, atr, -1, 20, 24, "end_of_data")
vector("sma_tie_and_cross", ["sma_tie", "cross_out_of_tie", "s2a_rejects_without_breakout"],
       "Ties on bars 3-15, 19, 23 and 24 are not crossovers; the long on 16 and the short on 20 both cross out of a tie. "
       "No breakouts: S2-A takes nothing, S2-B takes everything.",
       b, [], cx, [decision(16, False, True), decision(20, False, True)],
       {"S2-0": [l16, s20], "S2-B": [l16, s20]}, SMALL)

# 2. Same-direction re-cross while a trade is open.
b = make_bars(closes_to_rows(CLOSES_B))
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, 1, False), (24, -1, True)])
l16 = trade(b, atr, 1, 16, 25, "crossover")
s24 = trade(b, atr, -1, 24, 26, "end_of_data")
vector("recross_while_open", ["recross_open", "rejected_crossover_closes", "s2b_veto"],
       "The averages touch on 19 and SMA20 goes above again on 20: a logged re-cross that leaves the long from 16 open. "
       "Long breakout on 10 only: S2-A and S2-B take the long; the short on 24 is rejected by S2-A (no short breakout) "
       "and vetoed by S2-B (latest breakout long), and the long still closes at the open of 25.",
       b, [(10, 1)], cx, [decision(16, True, True), decision(24, False, False)],
       {"S2-0": [l16, s24], "S2-A": [l16], "S2-B": [l16]}, SMALL)

# 3. Re-cross after a stop-out: no re-entry.
rows = closes_to_rows([100.00] * 16 + [100.05] * 4 + [100.10] * 4 + [100.05] * 3,
                      special={18: (100.05, 100.15, 99.40, 100.05)})
b = make_bars(rows)
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, 1, False), (24, -1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
l16.update(exit_bar=18, exit_reason="stop")
l16["exit_fill"] = stop_fill(b, 18, l16)                        # stop 100.07 - 3·0.20 = 99.47 > bid low 99.40
l16["ret"] = ret(1, l16["entry_fill"], l16["exit_fill"])
s24 = trade(b, atr, -1, 24, 26, "end_of_data")
vector("recross_after_stop", ["recross_after_stop", "stop_from_crossover_bar_atr"],
       "The long from 16 is stopped on 18 by a wick (bid low 99.40 < 99.47). The long re-cross on 20 opens nothing, "
       "even though S2-A's long breakout on 10 is in its window. The short on 24 counts; its stop uses the ATR of bar 24, "
       "which includes the wick's true range of 0.75.",
       b, [(10, 1), (22, -1)], cx, [decision(16, True, True), decision(24, True, True)],
       {v: [l16, s24] for v in VERSIONS}, SMALL)

# 4. Window edges: breakout 19 bars before (inside) and 20 bars before (outside).
b = make_bars(closes_to_rows(CLOSES_D))
atr = atr_series(b)
cx = check_crossovers(b, p, [(30, 1, True), (60, -1, True)])
l30 = trade(b, atr, 1, 30, 61, "crossover")
s60 = trade(b, atr, -1, 60, 62, "end_of_data")
vector("window_lag19_lag20", ["window_lag19_inside", "window_lag20_outside"],
       "Long breakout on 11 = 30 - 19: inside the window of the long crossover on 30, so S2-A accepts it. "
       "Short breakout on 40 = 60 - 20: outside the window of the short crossover on 60 (bars 41-60), so S2-A rejects it "
       "and S2-B, with no breakout in its window, accepts it.",
       b, [(11, 1), (40, -1)], cx, [decision(30, True, True), decision(60, False, True)],
       {"S2-0": [l30, s60], "S2-A": [l30], "S2-B": [l30, s60]}, SMALL)

# 5. Breakout on the crossover bar itself.
b = make_bars(closes_to_rows(CLOSES_A))
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, -1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
s20 = trade(b, atr, -1, 20, 24, "end_of_data")
vector("breakout_on_crossover_bar", ["breakout_on_crossover_bar"],
       "A long breakout and the long crossover are both on bar 16: S2-A accepts. On 20, S2-A has no short breakout and "
       "S2-B's latest breakout (16) is long, so both reject the short; the long closes at the open of 21.",
       b, [(16, 1)], cx, [decision(16, True, True), decision(20, False, False)],
       {"S2-0": [l16, s20], "S2-A": [l16], "S2-B": [l16]}, SMALL)

# 6. S2-B: veto by the latest breakout despite an earlier same-direction one; accept with no breakout.
b = make_bars(closes_to_rows(CLOSES_D))
atr = atr_series(b)
cx = check_crossovers(b, p, [(30, 1, True), (60, -1, True)])
l30 = trade(b, atr, 1, 30, 61, "crossover")
s60 = trade(b, atr, -1, 60, 62, "end_of_data")
vector("s2b_veto_and_accept", ["s2b_veto_latest", "s2b_accept_no_breakout"],
       "Window of the long on 30 (bars 11-30) holds a long breakout on 15 and a short one on 25: S2-A accepts, S2-B "
       "vetoes because the latest (25) is short. Window of the short on 60 (bars 41-60) is empty: S2-A rejects, S2-B accepts.",
       b, [(15, 1), (25, -1)], cx, [decision(30, True, False), decision(60, False, True)],
       {"S2-0": [l30, s60], "S2-A": [l30], "S2-B": [s60]}, SMALL)

# 7. Close and reverse at the same open.
b = make_bars(closes_to_rows(CLOSES_A))
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, -1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
s20 = trade(b, atr, -1, 20, 24, "end_of_data")
vector("close_and_reverse", ["close_and_reverse"],
       "Long breakout on 10, short on 19. Every version takes both crossovers: at the open of 21 the long exits at the "
       "bid open (100.00) first, then the short enters at the same bid open.",
       b, [(10, 1), (19, -1)], cx, [decision(16, True, True), decision(20, True, True)],
       {v: [l16, s20] for v in VERSIONS}, SMALL)

# 8. Rejected crossover still closes the trade.
vector("rejected_crossover_closes", ["rejected_crossover_closes"],
       "Long breakout on bar 0 only: inside the window of the long on 16 (bars -3..16), outside the window of the short "
       "on 20 (bars 1-20). S2-A rejects the short but its long still closes at the open of 21; S2-B, with an empty "
       "window, accepts the short and reverses.",
       b, [(0, 1)], cx, [decision(16, True, True), decision(20, False, True)],
       {"S2-0": [l16, s20], "S2-A": [l16], "S2-B": [l16, s20]}, SMALL)

# 9. Stop and a counted crossover on the same bar.
b = make_bars(closes_to_rows(CLOSES_A, special={20: (100.05, 100.15, 99.40, 100.00)}))
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, -1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
l16.update(exit_bar=20, exit_reason="stop")
l16["exit_fill"] = stop_fill(b, 20, l16)                         # 99.47 (bid open 100.05 is above)
l16["ret"] = ret(1, l16["entry_fill"], l16["exit_fill"])
s20 = trade(b, atr, -1, 20, 24, "end_of_data")
vector("stop_and_crossover_same_bar", ["stop_and_crossover_same_bar"],
       "Bar 20's bid low (99.40) hits the long's stop (99.47) and its close (100.00) makes the short crossover. "
       "The long exits at its stop inside bar 20; the short, accepted by all versions, opens at the bid open of 21.",
       b, [(10, 1), (19, -1)], cx, [decision(16, True, True), decision(20, True, True)],
       {v: [l16, s20] for v in VERSIONS}, SMALL)

# 10. Stop hit on a weekend gap. Bars 24-27 are Friday 01:00-13:00, bar 28 is Sunday 17:00 New York.
rows = closes_to_rows([100.00] * 25 + [100.05] * 3 + [99.45] * 3,
                      special={28: (99.30, 99.50, 99.25, 99.45)})
b = make_bars(rows)
assert ny_time(b[27]["t"]) == "2019-01-18T13:00" and ny_time(b[28]["t"]) == "2019-01-20T17:00"
atr = atr_series(b)
# 25: S2 = 200.05, S4 = 400.05 -> above, 24 equal: long. 28: S2 = 199.50, S4 = 399.60 -> 798000 < 799200: short.
cx = check_crossovers(b, p, [(25, 1, True), (28, -1, True)])
l25 = trade(b, atr, 1, 25, 29, "crossover")
l25.update(exit_bar=28, exit_reason="stop")
l25["exit_fill"] = stop_fill(b, 28, l25)                         # gap: min(99.47, 99.30) = 99.30
assert l25["exit_fill"] == 99.30
l25["ret"] = ret(1, l25["entry_fill"], l25["exit_fill"])
s28 = trade(b, atr, -1, 28, 30, "end_of_data")
vector("stop_gap_weekend", ["stop_gap", "weekend_gap"],
       "The long from 25 has its stop at 99.47; bar 28 opens on Sunday at 99.30 after the weekend, below the stop, so "
       "the stop fills at the open (99.30). Bar 28 also makes a short crossover, which opens at 29.",
       b, [], cx, [decision(25, False, True), decision(28, False, True)],
       {"S2-0": [l25, s28], "S2-B": [l25, s28]}, SMALL)

# 11. A short's stop triggered by the spread.
b = make_bars(closes_to_rows(CLOSES_A, special={22: (100.00, 100.59, 99.90, 100.00)}))
atr = atr_series(b)
cx = check_crossovers(b, p, [(16, 1, True), (20, -1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
s20 = trade(b, atr, -1, 20, 24, "end_of_data")
assert px(b, 22, "bid", "h") < s20["stop"] < px(b, 22, "ask", "h")  # 100.59 < 100.60 < 100.61
s20.update(exit_bar=22, exit_reason="stop")
s20["exit_fill"] = stop_fill(b, 22, s20)                         # max(100.60, ask open 100.02) = 100.60
s20["ret"] = ret(-1, s20["entry_fill"], s20["exit_fill"])
vector("short_stop_spread", ["short_stop_spread"],
       "The short from 20 (bid 100.00, stop 100.60) sees a bid high of 100.59 on bar 22 but an ask high of 100.61: "
       "the stop triggers on the ask and fills at the stop level. Short breakout on 19 only: S2-A takes the short only.",
       b, [(19, -1)], cx, [decision(16, False, True), decision(20, True, True)],
       {"S2-0": [l16, s20], "S2-A": [s20], "S2-B": [l16, s20]}, SMALL)

# 12. ATR seed and Wilder steps (period 14).
rows = [
    (100.00, 100.10, 99.90, 100.00),   # 0: no TR
    (100.00, 100.20, 99.90, 100.10),   # 1: max(0.30, 0.20, 0.10) = 0.30
    (100.10, 100.30, 100.00, 100.20),  # 2: max(0.30, 0.20, 0.10) = 0.30
    (100.20, 100.25, 100.05, 100.10),  # 3: max(0.20, 0.05, 0.15) = 0.20
    (100.10, 100.10, 99.70, 99.80),    # 4: max(0.40, 0.00, 0.40) = 0.40
    (99.80, 100.00, 99.80, 99.95),     # 5: max(0.20, 0.20, 0.00) = 0.20
    (100.40, 100.50, 100.35, 100.45),  # 6: gap up: max(0.15, 0.55, 0.40) = 0.55
    (100.45, 100.55, 100.30, 100.35),  # 7: max(0.25, 0.10, 0.15) = 0.25
    (100.35, 100.45, 100.25, 100.30),  # 8: max(0.20, 0.10, 0.10) = 0.20
    (100.30, 100.40, 100.10, 100.15),  # 9: max(0.30, 0.10, 0.20) = 0.30
    (100.15, 100.20, 100.00, 100.05),  # 10: max(0.20, 0.05, 0.15) = 0.20
    (100.05, 100.30, 100.05, 100.25),  # 11: max(0.25, 0.25, 0.00) = 0.25
    (100.25, 100.35, 100.15, 100.20),  # 12: max(0.20, 0.10, 0.10) = 0.20
    (100.20, 100.20, 99.90, 99.95),    # 13: max(0.30, 0.00, 0.30) = 0.30
    (99.95, 100.05, 99.85, 100.00),    # 14: max(0.20, 0.10, 0.10) = 0.20
    (100.00, 100.60, 100.00, 100.50),  # 15: max(0.60, 0.60, 0.00) = 0.60
    (100.50, 100.55, 100.45, 100.50),  # 16: max(0.10, 0.05, 0.05) = 0.10
]
b = make_bars(rows)
claimed_tr = [0.30, 0.30, 0.20, 0.40, 0.20, 0.55, 0.25, 0.20, 0.30, 0.20, 0.25, 0.20, 0.30, 0.20, 0.60, 0.10]
assert all(abs(x - y) < 1e-9 for x, y in zip(true_ranges(b)[1:], claimed_tr))
atr = atr_series(b)
# ATR(14) = (sum of TR 1..14 = 3.85) / 14 = 0.275; ATR(15) = (13·0.275 + 0.60) / 14 = 4.175 / 14;
# ATR(16) = (13·ATR(15) + 0.10) / 14.
assert abs(atr[14] - 0.275) < 1e-12 and abs(atr[15] - 4.175 / 14) < 1e-12
assert abs(atr[16] - (13 * 4.175 / 14 + 0.10) / 14) < 1e-12
assert atr[13] is None
vector("atr_seed", ["atr_seed", "atr_wilder_step"],
       "True ranges on bid bars from bar 1 (a gap on bar 6 makes TR 0.55 from the previous close). The first ATR is on "
       "bar 14, the plain mean of TR 1-14 (0.275); bars 15 and 16 take Wilder steps. No crossover with the frozen 20/50.",
       b, [], [], [], {}, None, {"13": None, "14": atr[14], "15": atr[15], "16": atr[16]})

# 13. A crossover before the study start sets the alternation but opens nothing.
b = make_bars(closes_to_rows(CLOSES_B))
atr = atr_series(b)
start = ny_time(b[18]["t"])                                      # 2019-01-17T01:00 New York
assert ny_time(b[16]["t"]) < start <= ny_time(b[20]["t"])
cx = check_crossovers(b, p, [(16, 1, True), (20, 1, False), (24, -1, True)])
s24 = trade(b, atr, -1, 24, 26, "end_of_data")
vector("crossover_before_study", ["crossover_before_study", "recross_after_study_start"],
       "Study start is bar 18's open. The long crossover on 16 opens before it, so it opens nothing but still counts "
       "for the alternation; the long on 20 is therefore a re-cross and also opens nothing. The first trade is the short "
       "from 24.",
       b, [], cx, [decision(16, False, True), decision(24, False, True)],
       {"S2-0": [s24], "S2-B": [s24]}, dict(SMALL, study_start_ny=start))

# 14. End of data: an open trade closes at the last close; a crossover on the last bar opens nothing.
b = make_bars(closes_to_rows([100.00] * 16 + [100.05] * 4 + [100.00] * 4 + [100.05]))
atr = atr_series(b)
# 24: S2 = 200.05, S4 = 400.05 -> above; 23 equal -> long crossover on the last bar.
cx = check_crossovers(b, p, [(16, 1, True), (20, -1, True), (24, 1, True)])
l16 = trade(b, atr, 1, 16, 21, "crossover")
s20 = trade(b, atr, -1, 20, 24, "end_of_data")                    # ask close 100.07
vector("end_of_data", ["end_of_data", "crossover_on_last_bar"],
       "The short from 20 is still open when the long crossover comes on the last bar (24). Its exit would fill at the "
       "open of bar 25, which does not exist, so it closes at bar 24's ask close and is flagged; no long opens.",
       b, [], cx, [decision(16, False, True), decision(20, False, True), decision(24, False, True)],
       {"S2-0": [l16, s20], "S2-B": [l16, s20]}, SMALL)

# 15. The frozen 20/50 lengths.
b = make_bars(closes_to_rows([100.00] * 50 + [100.05] * 50 + [100.00] * 3))
atr = atr_series(b)
# 50: S20 = 2000.05, S50 = 5000.05 -> 50·2000050 = 100002500 > 20·5000050 = 100001000: above; 49 equal: long.
# 99: S20 = 20·100.05, S50 = 50·100.05 -> equal. 100: S20 = 2000.95, S50 = 5002.45 -> 100047500 < 100049000: short.
cx = check_crossovers(b, DEFAULT_PARAMS, [(50, 1, True), (100, -1, True)])
l50 = trade(b, atr, 1, 50, 101, "crossover")
s100 = trade(b, atr, -1, 100, 102, "end_of_data")
vector("sma_default_20_50", ["sma_default_lengths"],
       "SMA20 and SMA50 with the frozen lengths: equal until 49, long crossover on 50, equal again on 99, short "
       "crossover on 100. No breakouts.",
       b, [], cx, [decision(50, False, True), decision(100, False, True)],
       {"S2-0": [l50, s100], "S2-B": [l50, s100]})


# ---------------------------------------------------------------- write

def main():
    names = [v["name"] for v in VECTORS]
    assert len(names) == len(set(names))
    for v in VECTORS:
        (OUT / f"{v['name']}.json").write_text(json.dumps(v, indent=1) + "\n")
    print(f"wrote {len(VECTORS)} vectors to {OUT}")


if __name__ == "__main__":
    main()
