"""Write the shared test vectors (design D2) to tests/vectors/*.json.

Every expected value below is derived by hand from the specs and the
interpretations in README.md, with the reasoning next to the bars. This file is
not an engine: `check_tp` only re-checks the hand arithmetic behind each claimed
turning point (running extreme over the stated search range, no confirmation
before the stated bar, confirmation on it), so a slip in the hand work fails
here instead of becoming a wrong contract.

Run: uv run python tests/vectors/make_vectors.py
"""

from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
SPREAD = 0.02
PIP = 0.01
COMMISSION = 0.000036
DEFAULT_PARAMS = {
    "theta": None,
    "theta_series": None,
    "sigma_window": 100,
    "theta_mult": 5,
    "setup_expiry_bars": 60,
    "time_stop_bars": 60,
    "study_start_ny": "2014-01-01T00:00",
}


# ---------------------------------------------------------------- helpers

def is_weekend(t: datetime) -> bool:
    """Friday 17:00 to Sunday 17:00 New York."""
    wd, h = t.weekday(), t.hour
    return (wd == 4 and h >= 17) or wd == 5 or (wd == 6 and h < 17)


def times(start_ny: str, n: int, hours: int = 4) -> list[str]:
    """n bar open times from start_ny, stepping in New York wall-clock hours and skipping weekends."""
    t = datetime.fromisoformat(start_ny).replace(tzinfo=NY)
    out = []
    while len(out) < n:
        if not is_weekend(t):
            out.append(t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        naive = t.replace(tzinfo=None) + timedelta(hours=hours)
        t = naive.replace(tzinfo=NY)
    return out


def make_bars(rows, start_ny="2019-01-14T01:00", hours=4, spread=SPREAD):
    ts = times(start_ny, len(rows), hours)
    bars = []
    for t, (o, h, l, c) in zip(ts, rows):
        assert l <= min(o, c) and h >= max(o, c), (t, o, h, l, c)
        bid = [o, h, l, c]
        ask = [round(x + spread, 6) for x in bid]
        bars.append({"t": t, "bid": bid, "ask": ask})
    return bars


def bid(bars, i, k):
    return bars[i]["bid"]["ohlc".index(k)]


def ask(bars, i, k):
    return bars[i]["ask"]["ohlc".index(k)]


def ret(direction, entry, exit_, swap=0.0):
    return direction * math.log(exit_ / entry) - COMMISSION + swap


def theta_fn(params):
    if params.get("theta_series") is not None:
        return lambda b: params["theta_series"][b]
    return lambda b: params["theta"]


def check_tp(bars, params, typ, ext, conf, search_from, test_from):
    """Assert the hand derivation of one turning point (see module docstring)."""
    th = theta_fn(params)
    side = "h" if typ == "H" else "l"
    for t in range(test_from, conf + 1):
        window = [bid(bars, i, side) for i in range(search_from, t + 1)]
        best = max(window) if typ == "H" else min(window)
        b = search_from + window.index(best)  # first bar reaching the extreme
        c = bid(bars, t, "c")
        gap = (math.log(best) - math.log(c)) if typ == "H" else (math.log(c) - math.log(best))
        hit = gap >= th(b)
        if t < conf:
            assert not hit, f"{typ} confirmed early at bar {t} (extreme bar {b})"
        else:
            assert hit, f"{typ} not confirmed at bar {conf}"
            assert b == ext, f"{typ} extreme bar {b} != {ext}"
    price = bid(bars, ext, side)
    return {"type": typ, "price": price, "extreme_bar": ext, "confirm_bar": conf}


def check_quiet(bars, params, typ, search_from, test_from, upto):
    """Assert that the running extreme of a search does not confirm on bars test_from..upto."""
    th = theta_fn(params)
    side = "h" if typ == "H" else "l"
    for t in range(test_from, upto + 1):
        window = [bid(bars, i, side) for i in range(search_from, t + 1)]
        best = max(window) if typ == "H" else min(window)
        b = search_from + window.index(best)
        c = bid(bars, t, "c")
        gap = (math.log(best) - math.log(c)) if typ == "H" else (math.log(c) - math.log(best))
        assert gap < th(b), f"{typ} search would confirm at bar {t}"


def within_tol(p4, p2, theta):
    return abs(math.log(p4) - math.log(p2)) <= 0.5 * theta


def trade(bars, setup, direction, signal_bar, entry_bar, stop, exit_bar, exit_fill, reason, swap=0.0):
    entry_fill = ask(bars, entry_bar, "o") if direction == 1 else bid(bars, entry_bar, "o")
    return {
        "setup": setup, "dir": direction, "signal_bar": signal_bar, "entry_bar": entry_bar,
        "entry_fill": entry_fill, "stop": stop, "exit_bar": exit_bar, "exit_fill": exit_fill,
        "exit_reason": reason, "swap": swap, "ret": ret(direction, entry_fill, exit_fill, swap),
    }


def s3_trade(bars, direction, entry_bar, exit_bar, exit_fill, reason):
    entry_fill = ask(bars, entry_bar, "o") if direction == 1 else bid(bars, entry_bar, "o")
    return {
        "dir": direction, "entry_bar": entry_bar, "entry_fill": entry_fill, "exit_bar": exit_bar,
        "exit_fill": exit_fill, "exit_reason": reason, "swap": 0.0, "ret": ret(direction, entry_fill, exit_fill),
    }


def ev(bar, kind, setup, sid, neckline, stop, cause=None):
    e = {"bar": bar, "kind": kind, "setup": setup, "id": sid, "neckline": neckline, "stop": stop}
    if cause:
        e["cause"] = cause
    return e


VECTORS = []


def vector(name, covers, description, bars, expected, params=None, swaps=None):
    p = dict(DEFAULT_PARAMS)
    p.update(params or {})
    VECTORS.append({
        "name": name, "covers": covers, "description": description, "pip": PIP, "params": p,
        "bars": bars, "swaps": swaps or [], "expected": expected,
    })


# ---------------------------------------------------------------- double-bottom base (θ = 0.01)
#
# b0-b3: two-sided search from bar 0; the high 101.00 (b1) is confirmed at b3 (close 99.90 <= 99.995).
# b4-b6: low 99.40 (b4) confirmed at b6 (close 100.50 >= 100.399).
# b7-b9: high 100.70 (b7) confirmed at b9 (close 99.65 <= 99.698).
# b10-b12: low 99.45 (b10) confirmed at b12 (close 100.50 >= 100.449).
# At b12 the last four points H 101.00, L 99.40, H 100.70, L 99.45 are a double bottom:
# 100.70 < 101.00 and |ln 99.45 - ln 99.40| = 0.0005 <= 0.005. Neckline 100.70, stop 99.45.
DB_BASE = [
    (100.00, 100.20, 99.90, 100.10),   # b0
    (100.10, 101.00, 100.00, 100.80),  # b1
    (100.80, 100.85, 100.20, 100.30),  # b2
    (100.30, 100.35, 99.80, 99.90),    # b3
    (99.90, 99.95, 99.40, 99.50),      # b4
    (99.50, 100.00, 99.45, 99.90),     # b5
    (99.90, 100.60, 99.85, 100.50),    # b6
    (100.50, 100.70, 100.30, 100.40),  # b7
    (100.40, 100.45, 99.90, 100.00),   # b8
    (100.00, 100.05, 99.60, 99.65),    # b9
    (99.65, 99.70, 99.45, 99.50),      # b10
    (99.50, 100.10, 99.48, 100.00),    # b11
    (100.00, 100.55, 99.95, 100.50),   # b12
]
THETA = {"theta": 0.01}


def db_base_tps(bars, params=THETA, last_conf_bar=12):
    check_quiet(bars, params, "L", 0, 0, 3)  # the two-sided search's low side stays quiet until the high wins
    tps = [
        check_tp(bars, params, "H", 1, 3, 0, 0),
        check_tp(bars, params, "L", 4, 6, 2, 4),
        check_tp(bars, params, "H", 7, 9, 5, 7),
        check_tp(bars, params, "L", 10, last_conf_bar, 8, 10),
    ]
    assert within_tol(99.45, 99.40, 0.01)
    return tps


# V1 double_bottom_basic -------------------------------------------------------
# b13 closes 100.75 > 100.70: signal (no new turning point: 100.75 > 100.80 x e^-0.01).
# b14 long fills at the ask open 100.78. The high search (from b11) runs to 101.80 (b15),
# confirmed at b17 (100.75 <= 100.787): opposite turning point, exit at the b18 bid open 100.74.
# At b17: no double top (|ln 101.80 - ln 100.70| = 0.0109 > 0.005), no H&S (100.70 < 101.00).
# S3 on the same points: short after b3, long after b6, short after b9, long after b12, short after b17;
# the last short opens and is closed at end of data on b18 (ask close 100.62).
rows = DB_BASE + [
    (100.50, 100.80, 100.45, 100.75),  # b13 signal
    (100.76, 101.30, 100.70, 101.20),  # b14 entry
    (101.20, 101.80, 101.10, 101.70),  # b15 swing high 101.80
    (101.70, 101.75, 101.00, 101.10),  # b16
    (101.10, 101.15, 100.70, 100.75),  # b17 swing high confirmed
    (100.74, 100.80, 100.50, 100.60),  # b18 exit
]
b = make_bars(rows)
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 15, 17, 11, 13)]
vector(
    "double_bottom_basic", ["double_bottom", "opposite_tp_exit", "s3_reversals", "end_of_data"],
    "Double bottom, signal two bars after activation, exit on the next swing high; S3 on the same turning points.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(13, "signal", "DB", 1, 100.70, 99.45)],
        "trades": [trade(b, "DB", 1, 13, 14, 99.45, 18, bid(b, 18, "o"), "opposite_tp")],
        "s3_trades": [
            s3_trade(b, -1, 4, 7, ask(b, 7, "o"), "reversal"),
            s3_trade(b, 1, 7, 10, bid(b, 10, "o"), "reversal"),
            s3_trade(b, -1, 10, 13, ask(b, 13, "o"), "reversal"),
            s3_trade(b, 1, 13, 18, bid(b, 18, "o"), "reversal"),
            s3_trade(b, -1, 18, 18, ask(b, 18, "c"), "end_of_data"),
        ],
    },
    THETA,
)

# V2 signal_on_activation_bar ------------------------------------------------
# b12 confirms P4 (close 100.75 >= 100.449) and closes above the neckline 100.70: signal on the
# activation bar, long at the b13 ask open. No swing high follows (closes stay above 101.10 x e^-0.01),
# so the long is closed at end of data at the b14 bid close.
rows = DB_BASE[:12] + [
    (100.00, 100.80, 99.95, 100.75),   # b12 activation and signal
    (100.76, 101.00, 100.60, 100.90),  # b13 entry
    (100.90, 101.10, 100.80, 101.00),  # b14 last bar
]
b = make_bars(rows)
tps = db_base_tps(b)
check_quiet(b, THETA, "H", 11, 13, 14)
vector(
    "signal_on_activation_bar", ["signal_on_activation_bar", "end_of_data"],
    "The bar that confirms P4 also closes above the neckline; the long is still open at the last bar.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(12, "signal", "DB", 1, 100.70, 99.45)],
        "trades": [trade(b, "DB", 1, 12, 13, 99.45, 14, bid(b, 14, "c"), "end_of_data")],
    },
    THETA,
)

# V3 cancel_stop_close -------------------------------------------------------
# θ = 0.01 up to bar 11 and 0.02 from bar 12. P4 (extreme bar 10) is confirmed at b12 with θ_10 = 0.01.
# The next high search starts at b11; its running high 100.55 is on b12, so it needs a close at or
# below 100.55 x e^-0.02 = 98.559. b13 closes at 99.40 < 99.45: cancelled by the stop close alone.
rows = DB_BASE + [
    (100.50, 100.55, 99.30, 99.40),  # b13 close below P4
    (99.40, 99.60, 99.20, 99.50),    # b14
]
p3 = {"theta": None, "theta_series": [0.01] * 12 + [0.02] * 3}
b = make_bars(rows)
tps = db_base_tps(b, p3)
check_quiet(b, p3, "H", 11, 13, 14)
vector(
    "cancel_stop_close", ["cancel_stop_close"],
    "A close below P4 cancels the double bottom; a per-bar θ keeps that close from confirming a swing high.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(13, "cancel", "DB", 1, 100.70, 99.45, "stop_close")],
        "trades": [],
    },
    p3,
)

# V4 cancel_new_tp (and a double top) ----------------------------------------
# b13 runs the high to 100.68 without closing above 100.70; b14 closes 99.65 <= 100.68 x e^-0.01 = 99.678:
# a swing high confirmed after activation cancels the double bottom (close 99.65 is above the stop 99.45).
# The same point completes a double top: L 99.40, H 100.70, L 99.45, H 100.68, with 99.45 > 99.40 and
# |ln 100.68 - ln 100.70| = 0.0002 <= 0.005. Neckline 99.45, stop 100.68. No H&S (100.70 < 101.00).
# b15 closes 99.40 < 99.45: short signal; b16 short fills at the bid open 99.38; end of data at the
# b17 ask close 99.02.
rows = DB_BASE + [
    (100.50, 100.68, 100.40, 100.60),  # b13
    (100.60, 100.62, 99.60, 99.65),    # b14 swing high confirmed
    (99.65, 99.70, 99.35, 99.40),      # b15 short signal
    (99.38, 99.45, 99.00, 99.10),      # b16 entry
    (99.10, 99.20, 98.90, 99.00),      # b17 last bar
]
b = make_bars(rows)
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 13, 14, 11, 13)]
check_quiet(b, THETA, "L", 14, 15, 17)
assert within_tol(100.68, 100.70, 0.01)
vector(
    "cancel_new_tp", ["cancel_new_tp", "double_top", "end_of_data"],
    "A new swing high cancels the double bottom and completes a double top, which is then traded short.",
    b,
    {
        "turning_points": tps,
        "setup_events": [
            ev(12, "activate", "DB", 1, 100.70, 99.45),
            ev(14, "cancel", "DB", 1, 100.70, 99.45, "new_tp"),
            ev(14, "activate", "DT", 2, 99.45, 100.68),
            ev(15, "signal", "DT", 2, 99.45, 100.68),
        ],
        "trades": [trade(b, "DT", -1, 15, 16, 100.68, 17, ask(b, 17, "c"), "end_of_data")],
    },
    THETA,
)

# V5 cancel_expiry (expiry overridden to 3 bars) ------------------------------
# Activation bar b12 counts as 1, b13 as 2, b14 as 3: cancelled at the close of b14. b15 closes above
# the neckline but the setup is gone.
rows = DB_BASE + [
    (100.50, 100.60, 100.30, 100.40),  # b13
    (100.40, 100.50, 100.20, 100.30),  # b14 expiry
    (100.30, 100.90, 100.25, 100.85),  # b15 close above the neckline, no signal
]
p5 = {"theta": 0.01, "setup_expiry_bars": 3}
b = make_bars(rows)
tps = db_base_tps(b, p5)
check_quiet(b, p5, "H", 11, 13, 15)
vector(
    "cancel_expiry", ["cancel_expiry"],
    "With a 3-bar expiry the setup is cancelled at the close of its third bar; a later breakout gives no signal.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(14, "cancel", "DB", 1, 100.70, 99.45, "expiry")],
        "trades": [],
    },
    p5,
)

# V6 expiry_default_60 --------------------------------------------------------
# Frozen 60-bar expiry with θ fixed at 0.01: b12 is bar 1, b71 bar 60 -> cancelled at b71.
# b72 closes above the neckline: no signal.
flat = (100.30, 100.35, 100.25, 100.30)
rows = DB_BASE + [flat] * 59 + [(100.30, 100.80, 100.25, 100.75)]
b = make_bars(rows)
tps = db_base_tps(b)
check_quiet(b, THETA, "H", 11, 13, 72)
vector(
    "expiry_default_60", ["cancel_expiry", "frozen_60_bars"],
    "Frozen 60-bar expiry: activation at b12, cancelled at the close of b71; the breakout at b72 is ignored.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(71, "cancel", "DB", 1, 100.70, 99.45, "expiry")],
        "trades": [],
    },
    THETA,
)

# V7 time_stop_default_60 -----------------------------------------------------
# Signal on the activation bar b12 (as V2), entry at the b13 ask open. Flat bars keep the high search
# (running high 100.85 from b13) quiet and the stop untouched. Entry bar 13 + 60 = 73: exit at the
# b73 bid open.
flat = (100.80, 100.85, 100.75, 100.80)
rows = DB_BASE[:12] + [(100.00, 100.80, 99.95, 100.75)] + [flat] * 60 + [(100.83, 100.90, 100.80, 100.85), (100.85, 100.90, 100.80, 100.85)]
b = make_bars(rows)
tps = db_base_tps(b)
check_quiet(b, THETA, "H", 11, 13, 74)
vector(
    "time_stop_default_60", ["time_stop", "frozen_60_bars"],
    "Frozen 60-bar time stop: entry at the open of b13, exit at the open of b73.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(12, "signal", "DB", 1, 100.70, 99.45)],
        "trades": [trade(b, "DB", 1, 12, 13, 99.45, 73, bid(b, 73, "o"), "time")],
    },
    THETA,
)

# V8 stop_gap_weekend -----------------------------------------------------------
# As V1 to the entry (b14, Friday 13:00 New York). b15 is the Sunday 17:00 bar and opens at a bid of
# 99.30, below the stop 99.45: stop, filled at the lower of the stop and the bid open = 99.30. The same
# bar confirms the swing high 101.30 (b14; close 99.40 <= 100.29), an opposite turning point; the stop
# takes precedence. At b15: no double top (|ln 101.30 - ln 100.70| = 0.0059 > 0.005), no H&S.
rows = DB_BASE + [
    (100.50, 100.80, 100.45, 100.75),  # b13 signal
    (100.76, 101.30, 100.70, 101.20),  # b14 entry, Friday 13:00
    (99.30, 99.50, 99.20, 99.40),      # b15 Sunday 17:00, gap through the stop
    (99.40, 99.60, 99.30, 99.50),      # b16
]
b = make_bars(rows, start_ny="2019-01-09T05:00")
assert b[14]["t"] == "2019-01-11T18:00:00Z" and b[15]["t"] == "2019-01-13T22:00:00Z"
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 14, 15, 11, 13)]
assert not within_tol(101.30, 100.70, 0.01)
vector(
    "stop_gap_weekend", ["stop_gap", "weekend_gap", "stop_precedence"],
    "The long's stop is gapped over the weekend and fills at the bid open; an opposite swing confirmed on the same bar does not change the exit.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(13, "signal", "DB", 1, 100.70, 99.45)],
        "trades": [trade(b, "DB", 1, 13, 14, 99.45, 15, 99.30, "stop")],
    },
    THETA,
)

# V9 short_stop_spread ----------------------------------------------------------
# As V4 to the short entry (b16 at 99.38, stop 100.68). b17's bid high 100.67 stays below the stop but
# its ask high 100.69 is above it: the stop triggers and fills at the higher of 100.68 and the ask open
# 99.12 = 100.68. The low search (running low 99.00, b16) is not confirmed: close 99.50 < 99.995.
rows = DB_BASE + [
    (100.50, 100.68, 100.40, 100.60),  # b13
    (100.60, 100.62, 99.60, 99.65),    # b14 swing high, DB cancelled, DT active
    (99.65, 99.70, 99.35, 99.40),      # b15 short signal
    (99.38, 99.45, 99.00, 99.10),      # b16 entry
    (99.10, 100.67, 99.05, 99.50),     # b17 stop by the spread
    (99.50, 99.60, 99.40, 99.55),      # b18
]
b = make_bars(rows)
assert bid(b, 17, "h") < 100.68 < ask(b, 17, "h")
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 13, 14, 11, 13)]
check_quiet(b, THETA, "L", 14, 15, 18)
vector(
    "short_stop_spread", ["short_stop_spread"],
    "A short's stop is triggered by the ask high while the bid high stays below the stop level.",
    b,
    {
        "turning_points": tps,
        "setup_events": [
            ev(12, "activate", "DB", 1, 100.70, 99.45),
            ev(14, "cancel", "DB", 1, 100.70, 99.45, "new_tp"),
            ev(14, "activate", "DT", 2, 99.45, 100.68),
            ev(15, "signal", "DT", 2, 99.45, 100.68),
        ],
        "trades": [trade(b, "DT", -1, 15, 16, 100.68, 17, 100.68, "stop")],
    },
    THETA,
)

# V10 multi_day_rollover --------------------------------------------------------
# V1's bars timed so that the long (entry b14, Wednesday 05:00 New York; exit b18, Wednesday 21:00) is
# held across the Wednesday 17:00 rollover, which applies three days of swap: long +1.5 pips.
# ref_bid is the bid close of the bar ending at the rollover (b16, 13:00-17:00): 101.10.
# Tuesday's rollover is before the entry and Thursday's after the exit: not paid.
rows = DB_BASE + [
    (100.50, 100.80, 100.45, 100.75),
    (100.76, 101.30, 100.70, 101.20),
    (101.20, 101.80, 101.10, 101.70),
    (101.70, 101.75, 101.00, 101.10),
    (101.10, 101.15, 100.70, 100.75),
    (100.74, 100.80, 100.50, 100.60),
]
b = make_bars(rows, start_ny="2019-01-13T21:00")
assert b[14]["t"] == "2019-01-16T10:00:00Z" and b[17]["t"] == "2019-01-16T22:00:00Z" and b[18]["t"] == "2019-01-17T02:00:00Z"
swaps = [
    {"t": "2019-01-15T22:00:00Z", "long_pips": 0.5, "short_pips": -1.0, "ref_bid": bid(b, 10, "c")},
    {"t": "2019-01-16T22:00:00Z", "long_pips": 1.5, "short_pips": -3.0, "ref_bid": bid(b, 16, "c")},
    {"t": "2019-01-17T22:00:00Z", "long_pips": 0.5, "short_pips": -1.0, "ref_bid": 100.60},
]
swap = 1.5 * PIP / bid(b, 16, "c")
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 15, 17, 11, 13)]
vector(
    "multi_day_rollover", ["multi_day_rollover", "swaps"],
    "A long held across a Wednesday rollover that applies three days of swap; the rollovers before entry and after exit are not paid.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(13, "signal", "DB", 1, 100.70, 99.45)],
        "trades": [trade(b, "DB", 1, 13, 14, 99.45, 18, bid(b, 18, "o"), "opposite_tp", swap)],
    },
    THETA,
    swaps,
)

# V11 same_bar_reversal ---------------------------------------------------------
# Long as V1 (entry b14 at 100.78, stop 99.45). b14's high 100.90 is the running high. b15's bid low
# 99.30 hits the stop (fill at the stop 99.45, the bid open 100.85 being above it) and its close 99.40
# confirms the swing high 100.90 (99.40 <= 99.896). That point completes a double top
# (L 99.40, H 100.70, L 99.45, H 100.90: 99.45 > 99.40, |ln 100.90 - ln 100.70| = 0.002 <= 0.005),
# neckline 99.45 = the long's stop, activated on a bar where the long's exit triggered, so it is kept;
# b15 also closes below 99.45: signal on the activation bar, short at the b16 bid open 99.38.
# End of data: short closed at the b17 ask close 99.12.
rows = DB_BASE + [
    (100.50, 100.80, 100.45, 100.75),  # b13 signal
    (100.76, 100.90, 100.60, 100.85),  # b14 entry
    (100.85, 100.88, 99.30, 99.40),    # b15 stop + swing high + DT activation and signal
    (99.38, 99.50, 99.10, 99.20),      # b16 short entry
    (99.20, 99.30, 99.00, 99.10),      # b17 last bar
]
b = make_bars(rows)
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 14, 15, 11, 13)]
check_quiet(b, THETA, "L", 15, 16, 17)
assert within_tol(100.90, 100.70, 0.01)
vector(
    "same_bar_reversal", ["same_bar_reversal", "stop_precedence"],
    "The long is stopped inside the bar that completes a double top and closes below its neckline; the short enters at the next open.",
    b,
    {
        "turning_points": tps,
        "setup_events": [
            ev(12, "activate", "DB", 1, 100.70, 99.45),
            ev(13, "signal", "DB", 1, 100.70, 99.45),
            ev(15, "activate", "DT", 2, 99.45, 100.90),
            ev(15, "signal", "DT", 2, 99.45, 100.90),
        ],
        "trades": [
            trade(b, "DB", 1, 13, 14, 99.45, 15, 99.45, "stop"),
            trade(b, "DT", -1, 15, 16, 100.90, 17, ask(b, 17, "c"), "end_of_data"),
        ],
    },
    THETA,
)

# V12 head_and_shoulders_top ----------------------------------------------------
# H 101.00 (b1, conf b3), L 99.40 (b4, conf b6), H 102.00 (b8, conf b10), L 100.10 (b11, conf b13),
# H 101.30 (b14, conf b16). At b13 no double bottom (102.00 > 101.00). At b16: H&S top, 102.00 > 101.00
# and 102.00 > 101.30; neckline P4 = 100.10, stop P5 = 101.30. No double top: |ln 101.30 - ln 102.00| =
# 0.0069 > 0.005. b17 closes 100.05 < 100.10: signal; short at the b18 bid open 100.04. The low search
# from b15 reaches 99.20 (b19), confirmed at b20 (100.25 >= 100.197): exit at the b21 ask open 100.28.
# At b20: no double bottom (|ln 99.20 - ln 100.10| = 0.009 > 0.005), no inverse H&S (100.10 > 99.40).
HS_ROWS = [
    (100.00, 100.20, 99.90, 100.10),   # b0
    (100.10, 101.00, 100.00, 100.80),  # b1
    (100.80, 100.85, 100.20, 100.30),  # b2
    (100.30, 100.35, 99.80, 99.90),    # b3
    (99.90, 99.95, 99.40, 99.50),      # b4
    (99.50, 100.00, 99.45, 99.90),     # b5
    (99.90, 100.60, 99.85, 100.50),    # b6
    (100.50, 101.40, 100.40, 101.30),  # b7
    (101.30, 102.00, 101.20, 101.90),  # b8 head
    (101.90, 101.95, 101.20, 101.30),  # b9
    (101.30, 101.35, 100.80, 100.90),  # b10
    (100.90, 100.95, 100.10, 100.20),  # b11 P4
    (100.20, 100.90, 100.15, 100.80),  # b12
    (100.80, 101.20, 100.75, 101.15),  # b13
    (101.15, 101.30, 101.00, 101.10),  # b14 P5
    (101.10, 101.15, 100.60, 100.70),  # b15
    (100.70, 100.75, 100.20, 100.25),  # b16 activation
    (100.25, 100.30, 100.00, 100.05),  # b17 signal
    (100.04, 100.10, 99.60, 99.70),    # b18 entry
    (99.70, 99.80, 99.20, 99.30),      # b19
    (99.30, 100.30, 99.25, 100.25),    # b20 swing low confirmed
    (100.26, 100.40, 100.10, 100.30),  # b21 exit
]
b = make_bars(HS_ROWS)
check_quiet(b, THETA, "L", 0, 0, 3)
tps = [
    check_tp(b, THETA, "H", 1, 3, 0, 0),
    check_tp(b, THETA, "L", 4, 6, 2, 4),
    check_tp(b, THETA, "H", 8, 10, 5, 7),
    check_tp(b, THETA, "L", 11, 13, 9, 11),
    check_tp(b, THETA, "H", 14, 16, 12, 14),
    check_tp(b, THETA, "L", 19, 20, 15, 17),
]
assert not within_tol(101.30, 102.00, 0.01) and not within_tol(99.20, 100.10, 0.01)
vector(
    "head_and_shoulders_top", ["head_and_shoulders_top", "opposite_tp_exit"],
    "Head-and-shoulders top with a flat P4 neckline, traded short and closed on the next swing low.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(16, "activate", "HS", 1, 100.10, 101.30), ev(17, "signal", "HS", 1, 100.10, 101.30)],
        "trades": [trade(b, "HS", -1, 17, 18, 101.30, 21, ask(b, 21, "o"), "opposite_tp")],
    },
    THETA,
)

# V13 inverse_head_and_shoulders ------------------------------------------------
# V12 mirrored in log price: every bid price p becomes 10000 / p (rounded to 0.001), highs and lows swap,
# and the ask is the mirrored bid + 0.02. Log distances are unchanged, so the turning points mirror
# (H <-> L, same bars), the H&S top becomes an inverse H&S, and the short becomes a long: signal at b17,
# long at the b18 ask open, exit at the b21 bid open on the opposite (high) turning point.
K = 10000.0


def mirror(row):
    o, h, l, c = row
    return (round(K / o, 3), round(K / l, 3), round(K / h, 3), round(K / c, 3))


b = make_bars([mirror(r) for r in HS_ROWS])
check_quiet(b, THETA, "H", 0, 0, 3)
tps = [
    check_tp(b, THETA, "L", 1, 3, 0, 0),
    check_tp(b, THETA, "H", 4, 6, 2, 4),
    check_tp(b, THETA, "L", 8, 10, 5, 7),
    check_tp(b, THETA, "H", 11, 13, 9, 11),
    check_tp(b, THETA, "L", 14, 16, 12, 14),
    check_tp(b, THETA, "H", 19, 20, 15, 17),
]
neck, stop = bid(b, 11, "h"), bid(b, 14, "l")
assert bid(b, 16, "c") <= neck < bid(b, 17, "c")
assert not within_tol(stop, bid(b, 8, "l"), 0.01) and not within_tol(bid(b, 19, "h"), neck, 0.01)
vector(
    "inverse_head_and_shoulders", ["inverse_head_and_shoulders", "opposite_tp_exit"],
    "Inverse head-and-shoulders (head_and_shoulders_top mirrored in log price), traded long.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(16, "activate", "IHS", 1, neck, stop), ev(17, "signal", "IHS", 1, neck, stop)],
        "trades": [trade(b, "IHS", 1, 17, 18, stop, 21, bid(b, 21, "o"), "opposite_tp")],
    },
    THETA,
)

# V14/V15 strict head -------------------------------------------------------------
# Head P3 equal to the left shoulder P1 (101.00): no H&S. P4 = 99.30 keeps the double-top test
# from matching (99.30 < 99.40). With the head at 101.01 the same points give an H&S top.
def strict_head_rows(head):
    return [
        (100.00, 100.20, 99.90, 100.10),   # b0
        (100.10, 101.00, 100.00, 100.80),  # b1 P1
        (100.80, 100.85, 100.20, 100.30),  # b2
        (100.30, 100.35, 99.80, 99.90),    # b3
        (99.90, 99.95, 99.40, 99.50),      # b4 P2
        (99.50, 100.00, 99.45, 99.90),     # b5
        (99.90, 100.60, 99.85, 100.50),    # b6
        (100.50, 100.95, 100.40, 100.90),  # b7
        (100.90, head, 100.80, 100.95),    # b8 P3
        (100.95, 100.98, 100.30, 100.40),  # b9
        (100.40, 100.45, 99.90, 99.98),    # b10
        (99.98, 100.00, 99.30, 99.40),     # b11 P4
        (99.40, 99.90, 99.35, 99.85),      # b12
        (99.85, 100.40, 99.80, 100.35),    # b13
        (100.35, 100.45, 100.25, 100.40),  # b14 P5
        (100.40, 100.42, 99.90, 100.00),   # b15
        (100.00, 100.05, 99.40, 99.42),    # b16
        (99.42, 99.50, 99.30, 99.45),      # b17
    ]


for head, name, events in [
    (101.00, "hs_head_equal_shoulder", []),
    (101.01, "hs_head_just_above", [ev(16, "activate", "HS", 1, 99.30, 100.45)]),
]:
    b = make_bars(strict_head_rows(head))
    check_quiet(b, THETA, "L", 0, 0, 3)
    tps = [
        check_tp(b, THETA, "H", 1, 3, 0, 0),
        check_tp(b, THETA, "L", 4, 6, 2, 4),
        check_tp(b, THETA, "H", 8, 10, 5, 7),
        check_tp(b, THETA, "L", 11, 13, 9, 11),
        check_tp(b, THETA, "H", 14, 16, 12, 14),
    ]
    check_quiet(b, THETA, "L", 15, 17, 17)
    vector(
        name, ["hs_strict_head"],
        f"Candidate H&S top with head {head} and left shoulder 101.00: "
        + ("equal, so no setup." if not events else "head strictly higher, so the setup activates (no signal follows)."),
        b,
        {"turning_points": tps, "setup_events": events, "trades": []},
        THETA,
    )

# V16 equal_highs -------------------------------------------------------------------
# θ = 0.01 except 0.02 at bar 4. b2 and b4 both reach 100.80 (b3 is lower): the extreme stays on b2 and
# θ is read at b2. b5 closes 99.70 <= 100.80 x e^-0.01 = 99.797: confirmed. Reading θ at b4 (0.02) would
# need a close at or below 98.804.
rows = [
    (100.00, 100.10, 99.90, 100.00),   # b0
    (100.00, 100.50, 99.95, 100.40),   # b1
    (100.40, 100.80, 100.30, 100.70),  # b2 first 100.80
    (100.70, 100.75, 100.40, 100.50),  # b3
    (100.50, 100.80, 100.45, 100.60),  # b4 equal high
    (100.60, 100.65, 99.60, 99.70),    # b5 confirmation
    (99.70, 99.80, 99.50, 99.60),      # b6
]
p16 = {"theta": None, "theta_series": [0.01, 0.01, 0.01, 0.01, 0.02, 0.01, 0.01]}
b = make_bars(rows)
check_quiet(b, p16, "L", 0, 0, 5)
tps = [check_tp(b, p16, "H", 2, 5, 0, 0)]
check_quiet(b, p16, "L", 3, 6, 6)
assert math.log(100.80) - math.log(99.70) < 0.02
vector(
    "equal_highs", ["equal_highs"],
    "Two bars reach the same high; the first keeps the extreme, and θ is read on it.",
    b,
    {"turning_points": tps, "setup_events": [], "trades": []},
    p16,
)

# V17 confirm_on_extreme_bar --------------------------------------------------------
# L 99.50 (b1) confirmed at b3. The high search starts at b2; b4 sets the high 101.50 and closes 100.45
# <= 101.50 x e^-0.01 = 100.490: confirmed on its own extreme bar. The low search starts at b5, so b4's
# low 100.40 is not the next extreme: the low is 100.42 (b5), confirmed at b6 (101.45 >= 101.429).
rows = [
    (100.00, 100.10, 99.90, 100.00),   # b0
    (100.00, 100.05, 99.50, 99.60),    # b1
    (99.60, 100.20, 99.55, 100.10),    # b2
    (100.10, 100.60, 100.00, 100.55),  # b3 low confirmed
    (100.55, 101.50, 100.40, 100.45),  # b4 high set and confirmed
    (100.45, 100.60, 100.42, 100.50),  # b5
    (100.50, 101.50, 100.48, 101.45),  # b6 low confirmed
]
b = make_bars(rows)
check_quiet(b, THETA, "H", 0, 0, 3)
tps = [
    check_tp(b, THETA, "L", 1, 3, 0, 0),
    check_tp(b, THETA, "H", 4, 4, 2, 4),
    check_tp(b, THETA, "L", 5, 6, 5, 5),
]
vector(
    "confirm_on_extreme_bar", ["confirm_on_extreme_bar"],
    "A bar sets a swing high and closes θ below it; the next low search starts on the following bar.",
    b,
    {"turning_points": tps, "setup_events": [], "trades": []},
    THETA,
)

# V18 discarded_twin_setup ------------------------------------------------------------
# L 99.50 (b1, conf b3), H 101.00 (b4, conf b6), L 99.00 (b7, conf b9), H 100.60 (b10, conf b12),
# L 99.20 (b13, conf b15). At b15 both a double bottom (H 101.00, L 99.00, H 100.60, L 99.20: 100.60 <
# 101.00, |ln 99.20 - ln 99.00| = 0.002) and an inverse H&S (99.00 < 99.50 and 99.00 < 99.20) activate,
# with the same neckline 100.60 and stop 99.20. b16 closes 100.65 > 100.60: both signal; the double
# bottom (first by the same-bar order) is taken and the inverse H&S is discarded. Long at the b17 ask
# open 100.68, closed at end of data at the b18 bid close.
rows = [
    (100.00, 100.10, 99.90, 100.00),   # b0
    (100.00, 100.05, 99.50, 99.60),    # b1
    (99.60, 100.20, 99.55, 100.10),    # b2
    (100.10, 100.60, 100.00, 100.55),  # b3
    (100.55, 101.00, 100.50, 100.90),  # b4
    (100.90, 100.95, 100.20, 100.30),  # b5
    (100.30, 100.35, 99.90, 99.95),    # b6
    (99.95, 100.00, 99.00, 99.10),     # b7
    (99.10, 99.60, 99.05, 99.50),      # b8
    (99.50, 100.05, 99.45, 100.00),    # b9
    (100.00, 100.60, 99.95, 100.50),   # b10
    (100.50, 100.55, 99.90, 100.00),   # b11
    (100.00, 100.05, 99.55, 99.58),    # b12
    (99.58, 99.60, 99.20, 99.30),      # b13
    (99.30, 99.80, 99.25, 99.75),      # b14
    (99.75, 100.30, 99.70, 100.25),    # b15 twins activate
    (100.25, 100.70, 100.20, 100.65),  # b16 both signal
    (100.66, 100.90, 100.60, 100.85),  # b17 entry
    (100.85, 100.95, 100.50, 100.60),  # b18 last bar
]
b = make_bars(rows)
check_quiet(b, THETA, "H", 0, 0, 3)
tps = [
    check_tp(b, THETA, "L", 1, 3, 0, 0),
    check_tp(b, THETA, "H", 4, 6, 2, 4),
    check_tp(b, THETA, "L", 7, 9, 5, 7),
    check_tp(b, THETA, "H", 10, 12, 8, 10),
    check_tp(b, THETA, "L", 13, 15, 11, 13),
]
check_quiet(b, THETA, "H", 14, 16, 18)
assert within_tol(99.20, 99.00, 0.01)
vector(
    "discarded_twin_setup", ["discarded_setup", "same_bar_setups"],
    "A double bottom and an inverse H&S activate on the same bar with the same levels; the double bottom is taken, the inverse H&S discarded.",
    b,
    {
        "turning_points": tps,
        "setup_events": [
            ev(15, "activate", "DB", 1, 100.60, 99.20),
            ev(15, "activate", "IHS", 2, 100.60, 99.20),
            ev(16, "discard", "IHS", 2, 100.60, 99.20, "not_taken"),
            ev(16, "signal", "DB", 1, 100.60, 99.20),
        ],
        "trades": [trade(b, "DB", 1, 16, 17, 99.20, 18, bid(b, 18, "c"), "end_of_data")],
    },
    THETA,
)

# V19 study_start ---------------------------------------------------------------------
# V1's bars from Friday 2013-12-27 05:00 New York: the double-bottom signal at b13 would fill at b14
# (Tuesday 2013-12-31 13:00, before 2014-01-01 00:00 New York): no trade, the setup is consumed.
# S3: the first turning point confirmed on a bar opening on or after the start is the swing high at
# b17 (2014-01-01 01:00): short at the b18 bid open, closed at end of data at the b18 ask close.
rows = DB_BASE + [
    (100.50, 100.80, 100.45, 100.75),
    (100.76, 101.30, 100.70, 101.20),
    (101.20, 101.80, 101.10, 101.70),
    (101.70, 101.75, 101.00, 101.10),
    (101.10, 101.15, 100.70, 100.75),
    (100.74, 100.80, 100.50, 100.60),
]
b = make_bars(rows, start_ny="2013-12-27T05:00")
assert b[14]["t"] == "2013-12-31T18:00:00Z" and b[16]["t"] == "2014-01-01T02:00:00Z" and b[17]["t"] == "2014-01-01T06:00:00Z"
tps = db_base_tps(b) + [check_tp(b, THETA, "H", 15, 17, 11, 13)]
vector(
    "study_start", ["study_start", "s3_start"],
    "No entry fills before 2014-01-01 00:00 New York; S3 starts at the first turning point confirmed after it.",
    b,
    {
        "turning_points": tps,
        "setup_events": [ev(12, "activate", "DB", 1, 100.70, 99.45), ev(13, "signal", "DB", 1, 100.70, 99.45, "before_study")],
        "trades": [],
        "s3_trades": [s3_trade(b, -1, 18, 18, ask(b, 18, "c"), "end_of_data")],
    },
    THETA,
)

# V20 sigma_theta_warmup ----------------------------------------------------------------
# Frozen σ window 100 and θ = 5σ. Log closes x_t = ln 100 + 0.001·(t mod 2) - 0.03·[t >= 30] + 0.03·[t >= 150]:
# returns alternate ±0.001, except r_30 = -0.031 and r_150 = +0.029. Bars: open = previous close,
# high = max(open, close) + 0.01, low = min(open, close) - 0.01.
# - The 3% drop at b30 confirms nothing: no turning point before σ has 100 returns (bar 100).
# - The search starts at b100. All lows from b100 equal (min(o, c) is always the lower level) -> the
#   extreme stays on b100, and θ_100 includes r_30.
# - The +3% move at b150 confirms the swing low (extreme b100) at b150: ln C - ln L ≈ 0.0302 >= θ_100.
# - θ at bars 100, 129 (r_30 still in the window), 130 (r_30 gone: σ = 0.001·sqrt(100/99)) and 150.
n = 156
x = [math.log(100) + 0.001 * (t % 2) - 0.03 * (t >= 30) + 0.03 * (t >= 150) for t in range(n)]
closes = [math.exp(v) for v in x]
rows = []
for t in range(n):
    o = closes[t - 1] if t else closes[0]
    c = closes[t]
    rows.append((o, max(o, c) + 0.01, min(o, c) - 0.01, c))
b = make_bars(rows, start_ny="2019-01-14T01:00")
rets = [x[t] - x[t - 1] for t in range(1, n)]


def theta_at(t):
    return 5 * statistics.stdev(rets[t - 100:t])  # returns r_{t-99}..r_t


thetas = {str(t): theta_at(t) for t in (100, 129, 130, 150)}
assert abs(thetas["130"] - 5 * 0.001 * math.sqrt(100 / 99)) < 1e-12
p20 = dict(DEFAULT_PARAMS)
p20_series = {"theta": None, "theta_series": [None] * 100 + [theta_at(t) for t in range(100, n)]}
lows_from_100 = [bid(b, i, "l") for i in range(100, 151)]
assert min(lows_from_100) == lows_from_100[0]  # equal lows: b100 keeps the extreme
check_quiet(b, p20_series, "H", 100, 100, 150)
tps = [check_tp(b, p20_series, "L", 100, 150, 100, 100)]
assert math.log(closes[30 - 1]) - math.log(closes[30]) > thetas["100"]  # the b30 drop is bigger than θ
vector(
    "sigma_theta_warmup", ["sigma_theta", "warmup"],
    "σ over 100 returns and θ = 5σ; no turning point before bar 100; equal lows keep the extreme on bar 100, whose θ includes an old 3% return.",
    b,
    {"theta": thetas, "turning_points": tps, "setup_events": [], "trades": []},
    {},
)


# ---------------------------------------------------------------- write

def main():
    names = [v["name"] for v in VECTORS]
    assert len(names) == len(set(names))
    for v in VECTORS:
        (OUT / f"{v['name']}.json").write_text(json.dumps(v, indent=1) + "\n")
    print(f"wrote {len(VECTORS)} vectors to {OUT}")


if __name__ == "__main__":
    main()
