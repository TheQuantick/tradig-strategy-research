"""Specs signal-state-machine and position-management on synthetic bars (the core in mode RULE)."""

import numpy as np
import pytest

from engine import core
from engine.core import (E1, E2, E3, E4, E5, EV_E1, EV_IGNORED, EV_SKIP, HF_EXIT_BAR, HF_EXIT_PX, HF_HALF,
                         HF_REASON, P_DIR, P_ENTRY_BAR, P_ENTRY_PX, P_STOP, P_U)
from tests.toy import TOY_BARS, TOY_PARAMS, make, toy_inputs

MID, UB, LB = 1.1000, 1.1100, 1.0900
N0 = (1.1000, 1.1010, 1.0990, 1.1000)            # neutral bar: close on MID, inside the bands, no signal
LONG = (1.0950, 1.0960, LB, 1.0950)              # low touches LB, close inside and below MID
SHORT = (1.1050, UB, 1.1040, 1.1050)             # high touches UB, close inside and above MID
Q = (1.0950, 1.0960, 1.0940, 1.0950)              # quiet bar after a long fill at 1.0950: no stop, no target
P1 = core.Params(start_bar=1, commission=0.0)


def flat_bands(n):
    return np.full(n, MID), np.full(n, UB), np.full(n, LB)


def run(bars, params=P1, **kw):
    n = len(bars)
    mid, ub, lb = flat_bands(n)
    kw.setdefault("mid", mid)
    kw.setdefault("ub", ub)
    kw.setdefault("lb", lb)
    kw.setdefault("atr", np.full(n, 0.002))
    return core.run(make(bars, **kw), params)


def halves(r, pos=0):
    """{half: (reason, exit bar, exit price)} of one position."""
    hf = r.halves[r.halves[:, core.HF_POS] == pos]
    return {int(x[HF_HALF]): (int(x[HF_REASON]), int(x[HF_EXIT_BAR]), x[HF_EXIT_PX]) for x in hf}


# --- Entry signals --------------------------------------------------------------------------

def test_touch_on_the_signal_bar():
    r = run([N0, N0, LONG, N0, N0])
    assert len(r.positions) == 1
    p = r.positions[0]
    assert p[core.P_SIG] == 2 and p[P_DIR] == 1 and p[P_ENTRY_BAR] == 3


def test_close_on_the_band_is_not_inside():
    r = run([N0, N0, (1.0950, 1.0960, 1.0890, LB), N0, N0])
    assert len(r.positions) == 0


def test_close_on_the_middle_band():
    r = run([N0, N0, (1.0950, UB, LB, MID), N0, N0])     # touches both bands, closes on MID
    assert len(r.positions) == 0 and len(r.signals) == 0


def test_adx_exactly_25():
    r = run([N0, N0, LONG, N0, N0], adx=[10, 10, 25.0, 10, 10])
    assert len(r.positions) == 0
    r = run([N0, N0, LONG, N0, N0], adx=[10, 10, 24.999999, 10, 10])
    assert len(r.positions) == 1


def test_trigger_on_the_previous_bar():
    prev = (1.0920, 1.0930, 1.0880, LB)                 # closes exactly on LB: contact, not inside
    sig = (1.0950, 1.0970, 1.0940, 1.0960)              # low above LB, close inside and below MID
    r = run([N0, prev, sig, N0, N0])
    assert [tuple(p[[core.P_SIG, P_DIR]]) for p in r.positions] == [(2.0, 1.0)]


def test_mirror_of_the_long():
    r = run([N0, N0, SHORT, N0, N0])
    p = r.positions[0]
    assert p[core.P_SIG] == 2 and p[P_DIR] == -1


def test_long_and_short_never_on_the_same_bar():
    """The trigger and confirmation can both hold, but C < MID and C > MID cannot."""
    for bar in (LONG, SHORT, (1.0950, UB, LB, 1.0950), (1.1050, UB, LB, 1.1050)):
        r = run([N0, N0, bar, N0, N0])
        assert len(r.positions) <= 1


def test_warm_up():
    """No order from a signal before the start bar (index 300 in research runs)."""
    r = run([N0, N0, LONG, N0, N0], params=core.Params(start_bar=3, commission=0.0))
    assert len(r.positions) == 0


# --- ADX exit (E4) and run U ------------------------------------------------------------------

def test_adx_exactly_30():
    r = run([N0, N0, LONG, Q, Q, Q], adx=[10, 10, 10, 30.0, 30.0, 30.0])
    assert halves(r) == {0: (E5, 5, 1.0950), 1: (E5, 5, 1.0950)}


def test_adx_between_the_thresholds():
    r = run([N0, N0, LONG, Q, Q, Q], adx=[10, 10, 10, 27, 27, 27])
    assert halves(r)[1][0] == E5


def test_first_e4_check():
    """Fill at the open of t+1 = 3; ADX[3] > 30 closes everything at the open of 4, at the bid."""
    b4 = (1.0970, 1.0980, 1.0960, 1.0970)
    r = run([N0, N0, LONG, (1.0950, 1.0960, 1.0940, 1.0950), b4, N0], adx=[10, 10, 10, 30.5, 10, 10], spread=0.0001)
    assert halves(r) == {0: (E4, 4, 1.0970), 1: (E4, 4, 1.0970)}
    assert r.positions[0][P_ENTRY_PX] == pytest.approx(1.0951)          # bought at the ask open


def test_no_entry_on_the_e4_close():
    """A bar whose close signals E4 evaluates no entry, even when the band conditions hold."""
    r = run([N0, N0, LONG, LONG, N0, N0], adx=[10, 10, 10, 31, 10, 10], atr=np.full(6, 0.01),
            params=core.Params(start_bar=1, commission=0, adx_entry=40))   # wide stop: bar 3 does not stop out
    assert len(r.positions) == 1 and halves(r)[0][0] == E4


def test_unfiltered_entry():
    r = run([N0, N0, LONG, Q, Q, Q], adx=np.full(6, 40.0),
            params=core.Params(start_bar=1, commission=0.0, adx_filter_on=False))
    assert len(r.positions) == 1
    assert {v[0] for v in halves(r).values()} == {E5}


# --- Sizing ---------------------------------------------------------------------------------

def test_worked_example_on_1h():
    """Equity 50,000, close 1.10000, ATR 0.00130, fill at ask 1.10010: U = 256,000, stop 1.09815, loss 499.20."""
    sig = (1.1005, 1.1010, 1.0990, 1.1000)
    fill = (1.1000, 1.1002, 1.0975, 1.0980)              # bid low 1.0975 < stop 1.09815
    n = 4
    r = run([N0, (1.0990, 1.0995, 1.0985, 1.0990), sig, fill], spread=0.0001, atr=np.full(n, 0.0013),
            mid=np.full(n, 1.1010), ub=np.full(n, 1.1100), lb=np.full(n, 1.0990))
    p = r.positions[0]
    assert p[P_U] == 256_000
    assert p[P_ENTRY_PX] == pytest.approx(1.10010)
    assert p[P_STOP] == pytest.approx(1.09815)
    assert halves(r)[0][0] == E1 and halves(r)[1][0] == E1
    assert r.positions[0][core.P_GROSS] == pytest.approx(-499.20)
    assert p[core.P_RISK] == pytest.approx(499.20)


def test_capped_size_on_5m():
    """ATR 0.00030 on 5-minute bars: the leverage cap binds, U = 908,000, risk 408.60 USD."""
    sig = (1.1000, 1.1002, 1.0990, 1.09995)              # mid close (1.09995 + 1.10005) / 2 = 1.1
    n = 4
    r = run([N0, (1.0990, 1.0995, 1.0985, 1.0990), sig, N0], spread=0.0001, atr=np.full(n, 0.0003),
            mid=np.full(n, 1.1010), ub=np.full(n, 1.1100), lb=np.full(n, 1.0990), bar_ms=300_000)
    p = r.positions[0]
    assert p[P_U] == 908_000 and p[core.P_CAPPED] == 1
    assert p[core.P_RISK] == pytest.approx(408.60)


def test_size_zero():
    r = run([N0, N0, LONG, N0, N0], params=core.Params(start_bar=1, commission=0.0, equity0=1.0))
    assert len(r.positions) == 0
    assert len(r.skips) == 1 and r.skips[0, core.SK_BAR] == 2
    assert EV_SKIP in r.transitions[:, core.TR_EVENT]


def test_halves_are_equal_multiples_of_1000():
    r = run([N0, N0, LONG, N0, N0], params=core.Params(start_bar=1, commission=0.0, equity0=50_123.0))
    u = r.positions[0][P_U]
    assert u % 2000 == 0 and (u / 2) % 1000 == 0


def test_frozen_atr():
    """ATR changes while the position is open; its stop and size still use the ATR of the signal bar."""
    atr = np.array([0.002, 0.002, 0.002, 0.0005, 0.0005, 0.0005])
    r = run([N0, N0, LONG, Q, (1.0950, 1.0955, 1.0925, 1.0930), Q], atr=atr)
    p = r.positions[0]
    assert p[core.P_ATR] == 0.002 and p[P_STOP] == pytest.approx(1.0920)
    assert halves(r)[1][0] == E5                                   # 1.0925 is above the frozen stop


# --- Moving targets and intrabar resolution ------------------------------------------------------

def test_bid_high_exactly_at_target_1():
    r = run([N0, N0, LONG, (1.0950, MID, 1.0940, 1.0950), N0])
    assert halves(r)[0] == (E2, 3, MID)


def test_bid_low_exactly_at_the_stop():
    """Fill at 1.0950, D = 0.003, stop 1.0920."""
    r = run([N0, N0, LONG, (1.0950, 1.0960, 1.0920, 1.0930), N0])
    assert halves(r) == {0: (E1, 3, pytest.approx(1.0920)), 1: (E1, 3, pytest.approx(1.0920))}


def test_target_levels_come_from_the_previous_bar():
    """Inside bar k the levels are MID[k-1] and UB[k-1]; a move of the bands at k is used from k+1."""
    n = 6
    mid = np.array([MID, MID, MID, MID, 1.0960, 1.0960])
    r = run([N0, N0, LONG, (1.0950, 1.0965, 1.0940, 1.0950), (1.0950, 1.0965, 1.0940, 1.0950), N0], mid=mid)
    # Bar 3 uses MID[2] = 1.1000 (not reached); bar 4 uses MID[3] = 1.1000 (not reached); bar 5 uses MID[4].
    assert halves(r)[0][:2] == (E2, 5)
    assert (r.levels[:, core.LV_SRC] == r.levels[:, core.LV_K] - 1).all()
    lv = {int(k): v for k, v in r.levels[:, [core.LV_K, core.LV_T1]]}
    assert lv[3] == MID and lv[5] == 1.0960


def test_stop_after_half_a():
    """Half A at target 1 on bar 3; half B stops on bar 4 at the unchanged stop."""
    r = run([N0, N0, LONG, (1.0950, MID, 1.0940, 1.0990), (1.0990, 1.0995, 1.0910, 1.0915), N0])
    h = halves(r)
    assert h[0][:2] == (E2, 3) and h[1][:2] == (E1, 4)
    assert h[1][2] == pytest.approx(r.positions[0][P_STOP]) == pytest.approx(1.0920)
    stops = r.transitions[r.transitions[:, core.TR_POS] == 0][:, core.TR_STOP]
    stops = stops[~np.isnan(stops)]
    assert len(stops) == 2 and np.all(stops == stops[0])


def test_target_2_reached_with_half_a_open():
    """One 5-minute bar reaches both targets: half A closes at target 1 and half B at target 2."""
    m5 = [N0] * 3 + [N0] * 3 + [LONG] * 3 + [(1.0950, 1.0960, 1.0945, 1.0955), (1.0955, 1.1120, 1.0950, 1.1100),
                                             (1.1100, 1.1100, 1.1090, 1.1095)] + [N0] * 3
    r = run([N0, N0, LONG, (1.0950, 1.1120, 1.0945, 1.1095), N0], m5=m5, m5_per_bar=3)
    h = halves(r)
    assert h[0] == (E2, 3, MID) and h[1] == (E3, 3, UB)
    assert r.halves[0, core.HF_EXIT_J] == r.halves[1, core.HF_EXIT_J] == 10


def test_target_2_gap_closes_both_at_the_open():
    m5 = [N0] * 3 + [N0] * 3 + [LONG] * 3 + [(1.1150, 1.1160, 1.1140, 1.1150)] * 3 + [N0] * 3
    r = run([N0, N0, LONG, (1.1150, 1.1160, 1.1140, 1.1150), N0], m5=m5, m5_per_bar=3)
    assert halves(r) == {0: (E2, 3, 1.1150), 1: (E3, 3, 1.1150)}


def test_stop_and_target_1_in_the_same_5_minute_bar():
    m5 = [N0] * 6 + [LONG] * 3 + [(1.0950, 1.1005, 1.0915, 1.0950)] + [N0] * 5
    r = run([N0, N0, LONG, (1.0950, 1.1005, 1.0915, 1.0950), N0], m5=m5, m5_per_bar=3)
    assert halves(r) == {0: (E1, 3, pytest.approx(1.0920)), 1: (E1, 3, pytest.approx(1.0920))}
    assert r.positions[0][core.P_SAMEBAR] == 1 and r.bars[3, core.B_SAMEBAR] == 1


def test_gap_through_the_stop():
    r = run([N0, N0, LONG, Q, (1.0900, 1.0910, 1.0890, 1.0900), N0])
    assert halves(r) == {0: (E1, 4, 1.0900), 1: (E1, 4, 1.0900)}
    assert r.positions[0][core.P_R] < -1.0


def test_middle_band_below_the_stop():
    """A long's MID[k-1] falls below its stop; the next 5-minute bid open is above both: half A at that open, E2."""
    n = 6
    mid = np.array([MID, MID, MID, 1.0910, 1.0910, 1.0910])  # stop is 1.0920
    m5 = [N0] * 6 + [LONG] * 3 + [(1.0950, 1.0955, 1.0930, 1.0935)] * 3 + \
        [(1.0930, 1.0940, 1.0925, 1.0935), (1.0935, 1.0940, 1.0921, 1.0930), (1.0930, 1.0935, 1.0925, 1.0930)] + [N0] * 3
    r = run([N0, N0, LONG, (1.0950, 1.0955, 1.0930, 1.0935), (1.0930, 1.0940, 1.0921, 1.0930), N0],
            mid=mid, m5=m5, m5_per_bar=3)
    h = halves(r)
    assert h[0] == (E2, 4, 1.0930)
    assert r.halves[0, core.HF_EXIT_J] == 12                  # the first 5-minute bar of bar 4
    assert h[0][2] < r.positions[0][P_ENTRY_PX]               # a target exit below the entry


def test_5_minute_run_resolves_on_itself():
    """Without finer bars each traded bar is one step: its open, then its extremes, stop first."""
    r = run([N0, N0, LONG, (1.0950, 1.1005, 1.0915, 1.0950), N0], bar_ms=300_000)
    assert halves(r)[0][0] == E1 and r.positions[0][core.P_SAMEBAR] == 1
    r = run([N0, N0, LONG, (1.1005, 1.1010, 1.0990, 1.1000), N0], bar_ms=300_000)
    assert halves(r)[0] == (E2, 3, 1.1005)


def test_bar_with_no_5_minute_bars():
    """Traded bar 3 has no 5-minute bars: it is resolved on itself and logged."""
    m5 = [N0] * 6 + [LONG] * 3 + [N0] * 3
    x = make([N0, N0, LONG, (1.0950, MID, 1.0940, 1.0990), N0], mid=np.full(5, MID), ub=np.full(5, UB),
             lb=np.full(5, LB), atr=np.full(5, 0.002), m5=m5, m5_per_bar=3)
    # Move the last three 5-minute bars to bar 4: bar 3 is left empty.
    x.t5 = x.t5.copy()
    x.t5[9:] += x.bar_ms
    x.m5s = np.searchsorted(x.t5, x.t0, side="left").astype("int64")
    x.m5e = np.searchsorted(x.t5, x.t0 + x.bar_ms, side="left").astype("int64")
    assert x.m5e[3] == x.m5s[3]
    r = core.run(x, P1)
    assert r.bars[3, core.B_FALLBACK] == 1 and r.positions[0][core.P_FALLBACK] >= 1
    assert halves(r)[0] == (E2, 3, MID)


def test_open_at_the_end():
    r = run([N0, N0, LONG, (1.0950, MID, 1.0940, 1.0990), (1.0990, 1.0995, 1.0985, 1.0992)])
    h = halves(r)
    assert h[0][0] == E2 and h[1] == (E5, 4, 1.0992)


# --- Behaviour after an exit ---------------------------------------------------------------------

def test_re_entry_at_the_close_of_the_stop_bar():
    stop_bar = (1.0950, 1.0960, LB, 1.0950)              # stops (low 1.0900 < 1.0920) and is a new long signal
    r = run([N0, N0, LONG, stop_bar, N0, N0])
    assert len(r.positions) == 2
    assert halves(r, 0)[0][:2] == (E1, 3)
    assert r.positions[1][core.P_SIG] == 3 and r.positions[1][P_DIR] == 1


def test_no_reversal():
    """A long is open; bar 4 is a short signal (high touches UB[4], close between MID[4] and UB[4]).
    Inside bar 4 the long's levels come from bar 3 and are not reached, so the short is ignored."""
    bars = [N0, N0, LONG, Q, Q, N0]
    ub = np.array([UB, UB, UB, UB, 1.0960, UB])
    mid = np.array([MID, MID, MID, MID, 1.0900, 1.0900])
    lb = np.array([LB, LB, LB, LB, 1.0800, 1.0800])
    r = run(bars, ub=ub, mid=mid, lb=lb)
    assert len(r.positions) == 1 and r.positions[0][P_DIR] == 1
    ign = r.transitions[r.transitions[:, core.TR_EVENT] == EV_IGNORED]
    assert len(ign) == 1 and ign[0, core.TR_BAR] == 4 and ign[0, core.TR_HALF] == -1   # the ignored signal: short
    assert ign[0, core.TR_TO] == ign[0, core.TR_FROM] and ign[0, core.TR_TO_DIR] == 1


# --- Accounting ---------------------------------------------------------------------------------

def _costly(v=1.0, v_open=None):
    """Two positions with spread, commission and swaps on a 4-hour grid with daily rollovers."""
    n = 12
    bars = [N0, N0, LONG, N0, (1.1000, 1.1005, 1.0995, 1.1000), N0, SHORT, N0, N0, N0, N0, N0]
    bar_ms = 4 * 3_600_000
    sw_t = np.array([5 * bar_ms + 1, 7 * bar_ms + 1, 9 * bar_ms + 1], dtype="int64")
    cum_long = np.concatenate([[0.0], np.cumsum([-0.00001, -0.00003, 0.00002])])
    cum_short = np.concatenate([[0.0], np.cumsum([0.000005, -0.00002, -0.00001])])
    return make(bars, mid=np.full(n, MID), ub=np.full(n, UB), lb=np.full(n, LB), atr=np.full(n, 0.002),
                spread=0.0001, v=v, v_open=v_open, bar_ms=bar_ms, sw_t=sw_t, cum_long=cum_long, cum_short=cum_short)


def test_cost_identity():
    r = core.run(_costly(), core.Params(start_bar=1))
    assert len(r.positions) >= 2
    for p in r.positions:
        assert abs((p[core.P_GROSS] - p[core.P_NET]) - (p[core.P_COMM] + p[core.P_SWAP])) < 1e-9
    assert (r.positions[:, core.P_COMM] > 0).all() and (r.positions[:, core.P_SWAP] != 0).any()


def test_total_commission():
    r = core.run(_costly(), core.Params(start_bar=1))
    notional = 0.0
    for p in r.positions:
        notional += p[P_U] * p[P_ENTRY_PX] * p[core.P_VIN]
    for h in r.halves:
        p = r.positions[int(h[core.HF_POS])]
        notional += p[P_U] / 2 * h[HF_EXIT_PX] * h[core.HF_VEXIT]
    assert r.positions[:, core.P_COMM].sum() == pytest.approx(notional * 0.000035, rel=1e-12)


def test_size_does_not_compound():
    """Sizes come from the starting 50,000 USD (user decision, 2026-10-20); equity is still marked to market."""
    x = _costly()
    r = core.run(x, core.Params(start_bar=1))
    p0, p1 = r.positions[:2]
    assert p1[core.P_EQ] == pytest.approx(50_000 + p0[core.P_NET], abs=1e-9)
    assert p1[core.P_ESIZE] == 50_000
    assert p1[P_U] == 2000 * np.floor(min(0.01 * 50_000 / p1[core.P_D], 20 * 50_000 / ((SHORT[3] * 2 + 0.0001) / 2))
                                      / 2000)
    rc = core.run(x, core.Params(start_bar=1, compound=True))
    assert rc.positions[1][core.P_ESIZE] == pytest.approx(50_000 + rc.positions[0][core.P_NET], abs=1e-9)


@pytest.mark.parametrize("quote,v_sig,v_exit", [("USD", 1.0, 1.0), ("JPY", 1 / 150.0, 1 / 151.0),
                                                ("CAD", 1 / 1.35, 1 / 1.36), ("CHF", 1 / 0.90, 1 / 0.91),
                                                ("GBP", 1.27, 1.26)])
def test_conversion_per_quote_currency(quote, v_sig, v_exit):
    """USD P&L and initial risk of one position recomputed by hand."""
    n = 6
    bars = [N0, N0, LONG, (1.0950, MID, 1.0940, 1.0990), (1.0990, 1.0995, 1.0985, 1.0992), N0]
    v = np.array([v_sig, v_sig, v_sig, v_exit, v_exit, v_exit])
    x = make(bars, mid=np.full(n, MID), ub=np.full(n, UB), lb=np.full(n, LB), atr=np.full(n, 0.002), v=v)
    r = core.run(x, core.Params(start_bar=1, commission=0.0))
    p = r.positions[0]
    u = p[P_U]
    assert u == 2000 * np.floor(min(0.01 * 50_000 / (0.003 * v_sig), 20 * 50_000 / (LONG[3] * v_sig)) / 2000)
    assert p[core.P_RISK] == pytest.approx(u * 0.003 * v_sig, rel=1e-12)
    gross_a = u / 2 * (MID - 1.0950) * v_exit                 # half A at target 1 on bar 3
    gross_b = u / 2 * (1.1000 - 1.0950) * v_exit              # half B at the bar 5 close (E5)
    h = halves(r)
    assert h[0] == (E2, 3, MID) and h[1][0] == E5
    assert p[core.P_GROSS] == pytest.approx(gross_a + u / 2 * (h[1][2] - 1.0950) * v_exit, rel=1e-12)
    assert p[core.P_R] == pytest.approx(p[core.P_NET] / (u * 0.003 * v_sig), rel=1e-12)


def test_e4_uses_v_at_the_open():
    n = 6
    v = np.full(n, 0.5)
    vo = np.full(n, 0.25)
    x = make([N0, N0, LONG, Q, (1.0960, 1.0970, 1.0950, 1.0960), N0], mid=np.full(n, MID), ub=np.full(n, UB),
             lb=np.full(n, LB), atr=np.full(n, 0.002), adx=[10, 10, 10, 31, 10, 10], v=v, v_open=vo)
    r = core.run(x, core.Params(start_bar=1, commission=0.0))
    assert r.halves[0, core.HF_VEXIT] == 0.25 and r.halves[0, core.HF_REASON] == E4


# --- Toy replay -------------------------------------------------------------------------------------

def test_toy_series():
    x = toy_inputs()
    r = core.run(x, TOY_PARAMS)
    assert len(r.positions) == 1
    p = r.positions[0]
    assert p[core.P_SIG] == 3 and p[P_DIR] == 1 and p[P_ENTRY_PX] == 10.08 and p[P_STOP] == pytest.approx(9.33)
    h = halves(r)
    assert h[0] == (E2, 4, x.mid[3]) and round(x.mid[3], 4) == 10.0933
    assert h[1] == (E3, 5, 10.12) and round(x.ub[4], 4) == 10.1098
    assert core._raw_signal(5, x.c, x.h, x.l, x.mid, x.ub, x.lb) == 0          # close above UB[5]: no short
    assert round(x.ub[5], 4) == 10.2208 and TOY_BARS[5][3] > x.ub[5]
    expected = ((x.mid[3] - 10.08) + (10.12 - 10.08)) * 1 / 1.5
    assert p[core.P_R] == expected and round(p[core.P_R], 4) == 0.0356
