"""Specs signal-state-machine and position-management, on synthetic bars through engine.core."""

import numpy as np
import pytest

from engine import core
from tests import toy

TOY = [(10.0, 10.5, 9.5, 10.0), (10.0, 10.6, 9.8, 10.2), (10.2, 10.4, 9.9, 10.1), (10.2, 11.0, 10.1, 10.9),
       (10.95, 11.2, 10.8, 11.1), (11.0, 11.05, 10.0, 10.05), (10.0, 10.1, 9.9, 10.0)]


def test_toy_replay():
    """Spec test 15: periods 2/2/3, ADX forced true, N = 0.25, no spread, one intrabar step per 4h bar."""
    inp = toy.make(TOY, entry=2, exit_=2, mid=3, fail=55, n_fixed=0.25)
    res = core.run(inp, toy.params(n_fixed=0.25))
    p, u = toy.positions(res), toy.units(res)
    assert len(p) == 2
    long, short = p.iloc[0], p.iloc[1]
    assert (long.sig, long.dir, long.entry_bar, long.entry_px) == (3, 1, 4, 10.95)
    assert u[u.pos == 0].px.tolist() == [10.95, 11.075, 11.2]
    assert u[u.pos == 0].stop.tolist() == [10.45, 10.575, 10.7]
    assert (long.reason, long.exit_bar, long.exit_px, long.units) == (core.E1, 5, 10.7, 3)
    assert long.gross_q == pytest.approx(-1.125 * long.U)
    assert long.R == pytest.approx(-2.25)
    assert long.last_winner == 0
    assert (short.sig, short.dir, short.entry_bar, short.entry_px) == (5, -1, 6, 10.0)
    assert u[u.pos == 1].stop.tolist() == [10.5]


P = toy.params
H4 = 4 * 3_600_000


def run(inp, **kw):
    return core.run(inp, P(**kw))


def pos(res):
    return toy.positions(res)


# --- 4.1 Breakouts, failsafes, exits, sizing ---------------------------------------------------

def test_worked_example_unit_size():
    """EURUSD long, equity 50,000 USD, no drawdown, N = 0.0078: U = 64,000."""
    res = run(toy.script([1.1] * 4, {1: "L"}, n_fixed=0.0078))
    p = pos(res)
    assert p.U[0] == 64_000 and p.es[0] == 50_000 and p.kdd[0] == 0


def test_drawdown_step_boundary():
    assert core._dd_steps(45_000.0, 50_000.0, 0.10) == 1        # exactly 10.00% below the anchor
    assert core._dd_steps(45_005.0, 50_000.0, 0.10) == 0        # 9.99% below
    assert core._dd_steps(51_000.0, 50_000.0, 0.10) == 0        # above the anchor


def test_drawdown_scaling_in_the_loop():
    """A 12% loss gives k = 1, so the next Unit is sized on 50,000 x 0.8 = 40,000, not on 44,000."""
    prices = [10, 10, 10, 9.88, 9.88, 9.88, 9.88]
    res = run(toy.script(prices, {1: "L", 4: "L"}, n_fixed=0.01))
    p = pos(res)
    assert p.U[0] == 50_000 and p.reason[0] == core.E1 and p.exit_px[0] == 9.88   # gapped through 9.98
    assert p.equity[1] == pytest.approx(44_000) and p.kdd[1] == 1 and p.es[1] == pytest.approx(40_000)
    assert p.U[1] == 40_000


@pytest.mark.parametrize("ev,adx", [("EQ20", 30.0), ("EQMID", 30.0), ("L", 20.0)])
def test_equality_is_no_breakout(ev, adx):
    res = run(toy.script([10] * 5, {1: ev}, adx=adx))
    assert len(res.positions) == 0 and len(res.shadows) == 0


def test_run_u_ignores_the_filters():
    """ADX 15 (and a close on MID55) blocks run F, not run U."""
    for ev in ("L", "EQMID"):
        inp = toy.script([10] * 5, {1: ev}, adx=15.0)
        assert len(run(inp).positions) == 0
        assert len(run(inp, filters_on=False).positions) == 1


WINNER = {1: "L", 3: "XL"}                      # long filled at 10.0 (bar 2), E2 fill at 10.1 (bar 4)
W_PRICES = [10, 10, 10, 10.05] + [10.1] * 8


def test_equality_is_no_failsafe():
    """With a shadow open, C = HH55 exactly is no failsafe: the bar is ignored; C > HH55 is entered."""
    res = run(toy.script(W_PRICES, {**WINNER, 5: "L", 7: "EQ55"}))
    assert len(res.positions) == 1 and len(res.shadows) == 1
    assert toy.shadows(res).end[0] == core.SH_DROP_EOD          # still open at the end, dropped there
    res = run(toy.script(W_PRICES, {**WINNER, 5: "L", 7: "FL"}))
    assert len(res.positions) == 2 and pos(res).sig[1] == 7


def test_equality_does_not_exit():
    res = run(toy.script([10] * 6, {1: "L", 3: "EQ10"}))
    p = pos(res)
    assert len(p) == 1 and p.reason[0] == core.E3


def test_no_reversal():
    """A long's exit close that is also a short breakout closes the long and enters nothing."""
    res = run(toy.script([10] * 8, {1: "L", 3: "XL,S"}))
    p = pos(res)
    assert len(p) == 1 and p.reason[0] == core.E2 and p.exit_bar[0] == 4


def test_filter_turns_off_while_open():
    adx = np.full(8, 30.0)
    adx[3:] = 10.0
    res = run(toy.script([10] * 8, {1: "L"}, adx=adx))
    p = pos(res)
    assert len(p) == 1 and p.reason[0] == core.E3 and p.exit_bar[0] == 7


def test_open_at_the_end():
    """E3 closes at the last close: a long at the bid close, a short at the ask close."""
    prices = [10, 10, 10, (10, 10.05, 9.95, 10.02)]
    p = pos(run(toy.script(prices, {1: "L"}, spread=0.01)))
    assert (p.reason[0], p.exit_bar[0], p.exit_px[0]) == (core.E3, 3, 10.02)
    p = pos(run(toy.script(prices, {1: "S"}, spread=0.01)))
    assert (p.reason[0], p.exit_px[0]) == (core.E3, pytest.approx(10.03))


# --- 4.2 Pyramiding, shared stop, intrabar resolution ------------------------------------------

def test_turtle_ladder():
    """From a 1.10000 long with N = 0.0078: adds at 1.10390, 1.10780, 1.11170; stops 1.08440 .. 1.09610."""
    prices = [1.1, 1.1, (1.1, 1.112, 1.1, 1.11), 1.11, 1.11]
    res = run(toy.script(prices, {1: "L"}, n_fixed=0.0078))
    u = toy.units(res)
    assert u.px.tolist() == pytest.approx([1.1, 1.1039, 1.1078, 1.1117], abs=1e-12)
    assert u.stop.tolist() == pytest.approx([1.0844, 1.0883, 1.0922, 1.0961], abs=1e-12)
    assert pos(res).units[0] == 4


def test_add_filled_above_its_level():
    """An add filled at 1.10410 instead of 1.10390 moves the stop to 1.08850 and the next level to 1.10800."""
    m5 = {2: [(1.1, 1.1, 1.1, 1.1), (1.1041, 1.1041, 1.1041, 1.1041), (1.1041, 1.10805, 1.1041, 1.108)]}
    prices = [1.1, 1.1, (1.1, 1.10805, 1.1, 1.108), 1.108, 1.108]
    u = toy.units(run(toy.script(prices, {1: "L"}, n_fixed=0.0078, m5=m5)))
    assert u.px[1] == 1.1041 and u.stop[1] == pytest.approx(1.0885, abs=1e-12)
    assert u.level[2] == pytest.approx(1.108, abs=1e-12) and u.px[2] == pytest.approx(1.108, abs=1e-12)


def test_stop_and_add_on_the_same_bar():
    m5 = {2: [(10, 10, 10, 10), (10, 10.2, 9.4, 10)]}
    p = pos(run(toy.script([10, 10, (10, 10.2, 9.4, 10), 10], {1: "L"}, m5=m5)))
    assert (p.reason[0], p.units[0], p.exit_px[0], p.exit_bar[0]) == (core.E1, 1, 9.5, 2)


def test_bid_low_exactly_at_the_stop():
    m5 = {2: [(10, 10, 10, 10), (10, 10, 9.5, 9.6)]}
    p = pos(run(toy.script([10, 10, (10, 10, 9.5, 9.6), 9.6], {1: "L"}, m5=m5)))
    assert (p.reason[0], p.exit_px[0]) == (core.E1, 9.5)


def test_ask_high_exactly_at_the_add_level():
    m5 = {2: [(10, 10, 10, 10), (10, 10.125, 10, 10.1)]}
    u = toy.units(run(toy.script([10, 10, (10, 10.125, 10, 10.1), 10.1], {1: "L"}, m5=m5)))
    assert u.px.tolist() == [10.0, 10.125]


def test_gap_through_the_stop():
    """The first 5-minute bar after a weekend opens below the stop: all Units close at its bid open."""
    t4 = toy.T0 + H4 * np.array([0, 1, 2, 3 + 12], dtype=np.int64)      # bar 3 is after a 48h gap
    m5 = {3: [(9.3, 9.35, 9.25, 9.3)]}
    p = pos(run(toy.script([10, 10, 10, (9.3, 9.35, 9.25, 9.3)], {1: "L"}, m5=m5, t4=t4)))
    assert (p.reason[0], p.exit_px[0], p.exit_bar[0]) == (core.E1, 9.3, 3)


def test_short_mirrors_stop_and_add():
    """A short adds on the bid reaching fill - N/2 and stops on the ask reaching fill + 2N."""
    m5 = {2: [(10, 10, 10, 10), (10, 10, 9.875, 9.9), (9.9, 10.375, 9.9, 10.3)]}
    res = run(toy.script([10, 10, (10, 10.375, 9.875, 10.3), 10.3], {1: "S"}, m5=m5))
    u, p = toy.units(res), pos(res)
    assert u.px.tolist() == [10.0, 9.875] and u.stop.tolist() == [10.5, 10.375]
    assert (p.reason[0], p.exit_px[0], p.units[0]) == (core.E1, 10.375, 2)


def test_add_rejected_and_re_armed():
    """A cap rejection disarms the level; it is tried again only after price retraces below it and returns."""
    up = (10.13, 10.13, 10.13, 10.13)
    m5 = {2: [(10, 10, 10, 10), up, up, (10.1, 10.1, 10.1, 10.1), up]}
    res = run(toy.script([10, 10, (10, 10.13, 10, 10.13), 10.13], {1: "L"}, m5=m5), leverage_cap=0.5)
    sk = res.skips
    assert (sk[:, core.SK_KIND] == core.SK_LEV_ADD).sum() == 2
    assert pos(res).add_skips[0] == 2 and pos(res).units[0] == 1


def test_fallback_to_the_4h_bar_is_logged():
    res = run(toy.script([10] * 5, {1: "L"}))
    assert pos(res).fallback[0] == 3                                  # bars 2, 3, 4 had no 5-minute bars
    assert np.nansum(res.bars[:, core.B_FALLBACK]) == 3


def test_frozen_n():
    """N on the daily bars changes while a position is open: its stop and add levels keep the entry N."""
    inp = toy.script([10, 10, 10, (10, 10.13, 10, 10.13), 10.13], {1: "L"})
    inp.didx[:] = np.array([200, 200, 300, 300, 300])
    inp.n_daily[300] = 1.0
    u = toy.units(core.run(inp, P()))
    assert u.px.tolist() == [10.0, 10.125] and u.stop.tolist() == [9.5, 9.625]


# --- 4.3 Skip-after-winner, shadows, lastWinner ------------------------------------------------

def test_first_breakout_taken():
    p = pos(run(toy.script([10] * 5, {1: "L"})))
    assert (p.sig[0], p.entry_bar[0], p.kind[0]) == (1, 2, core.K_BREAKOUT)


def test_breakout_after_a_winner_opens_a_shadow():
    res = run(toy.script(W_PRICES, {**WINNER, 5: "L"}))
    assert len(res.positions) == 1 and pos(res).gross[0] > 0
    s = toy.shadows(res)
    assert (s.sig[0], s.dir[0], s.fill_bar[0], s.fill[0], s.stop[0]) == (5, 1, 6, 10.1, pytest.approx(9.6))


def test_skipped_bar_is_also_a_failsafe():
    res = run(toy.script(W_PRICES, {**WINNER, 5: "FL"}))
    p = pos(res)
    assert len(p) == 2 and (p.sig[1], p.kind[1]) == (5, core.K_FAILSAFE_SAME_BAR) and len(res.shadows) == 0


def test_failsafe_while_a_shadow_is_open():
    res = run(toy.script(W_PRICES, {**WINNER, 5: "L", 7: "FS"}))
    p, s = pos(res), toy.shadows(res)
    assert (p.sig[1], p.dir[1], p.kind[1]) == (7, -1, core.K_FAILSAFE_SHADOW)
    assert s.end[0] == core.SH_DROP_FAILSAFE and np.isnan(s.win[0])
    assert toy.lw(res)[:1] == [(4, True, core.LW_REAL)] and all(b != 7 for b, _, _ in toy.lw(res))


def test_sizing_skip():
    inp = toy.script([10] * 5, {1: "L"})
    inp.didx[1] = 300
    inp.n_daily[300] = 1000.0
    res = core.run(inp, P())
    assert len(res.positions) == 0 and len(res.shadows) == 0 and len(res.last_winner) == 0
    assert res.skips[0, core.SK_KIND] == core.SK_SIZE0 and res.skips[0, core.SK_BAR] == 1


def test_leverage_skip_at_entry():
    res = run(toy.script([10] * 5, {1: "L"}), leverage_cap=0.1)
    assert len(res.positions) == 0 and res.skips[0, core.SK_KIND] == core.SK_LEV_ENTRY


def test_shadow_stopped_then_breakout_entered():
    prices = W_PRICES[:7] + [(10.1, 10.1, 9.5, 9.8)] + [9.8] * 3
    res = run(toy.script(prices, {**WINNER, 5: "L", 7: "L"}))
    s, p = toy.shadows(res), pos(res)
    assert (s.end[0], s.end_bar[0], s.win[0]) == (core.SH_STOP, 7, 0)
    assert (7, False, core.LW_SHADOW_STOP) in toy.lw(res)
    assert len(p) == 2 and p.sig[1] == 7


def test_breakout_at_the_shadows_exit_close():
    """The breakout at the exit close is ignored; the shadow fills at the next open; that close uses the result."""
    prices = W_PRICES[:8] + [10.0] * 4                    # shadow filled at 10.1, exit fill at 10.0: a loser
    res = run(toy.script(prices, {**WINNER, 5: "L", 7: "XL,S", 8: "S"}))
    s, p = toy.shadows(res), pos(res)
    assert (s.end[0], s.end_bar[0], s.exit_px[0], s.win[0]) == (core.SH_E2, 8, 10.0, 0)
    assert len(p) == 2 and (p.sig[1], p.dir[1]) == (8, -1)
    assert (8, False, core.LW_SHADOW_E2) in toy.lw(res)
    assert any(r[core.TR_EVENT] == core.EV_BO_IGNORED_SHADOW and r[core.TR_BAR] == 7 for r in res.transitions)


def test_failsafe_at_the_shadows_exit_close():
    res = run(toy.script(W_PRICES, {**WINNER, 5: "L", 7: "XL,FS"}))
    s, p = toy.shadows(res), pos(res)
    assert s.end[0] == core.SH_DROP_FAILSAFE and np.isnan(s.win[0])
    assert (p.sig[1], p.dir[1], p.kind[1]) == (7, -1, core.K_FAILSAFE_SHADOW)
    assert [x for x in toy.lw(res) if x[2] != core.LW_REAL] == []


def test_net_loser_gross_winner_sets_last_winner():
    """Gross +10 USD and swaps -30 USD: lastWinner is true, so the next breakout opens a shadow."""
    prices = [10, 10, 10, 10.005] + [10.005] * 5
    t_roll = toy.T0 + 3 * H4
    res = run(toy.script(prices, {1: "L", 3: "XL", 5: "L"}, sw_t=[t_roll], sw_long=[-0.015], sw_short=[0.0]))
    p = pos(res)
    assert p.gross[0] == pytest.approx(10.0) and p.swap[0] == pytest.approx(30.0) and p.net[0] < 0
    assert (4, True, core.LW_REAL) in toy.lw(res) and len(res.shadows) == 1


SEQ_PRICES = [10, 10, 10, 10.05, 10.1, 10.1, 10.1, 10.1, 10.1, 10.05, 10.0, 10.0, 10.0, (10.0, 10.0, 9.4, 9.8),
              9.8, 9.85, 9.9, 9.9, 9.9, 9.95, 10.0, 10.0, 10.0, 10.0, 9.95, 9.95, 10.0, 10.05, 10.05, 10.05, 10.05,
              10.05, 10.05]
SEQ_EVENTS = {1: "L", 3: "XL",            # (a) first breakout taken; winner
              5: "L",                     # (b) after a winner: shadow
              6: "L",                     # (c) 20-bar breakout during the shadow: ignored
              7: "FS", 9: "XS",           # (d) failsafe during the shadow: entered, shadow dropped; winner
              11: "L", 13: "L",           # (e) shadow stopped on bar 13: lastWinner false, breakout entered
              15: "XL", 17: "FL", 19: "XL",   # (f) skipped breakout that is also a failsafe: entered at once
              21: "L", 23: "XL,L", 24: "L",   # (g) breakout at the shadow's exit close ignored; next close uses it
              26: "XL", 28: "L", 30: "XL,FL"}  # (g) failsafe at the shadow's exit close: entered, shadow dropped


def test_scripted_skip_rule_sequence():
    """Spec test 10, steps (a) to (g)."""
    res = run(toy.script(SEQ_PRICES, SEQ_EVENTS))
    p, s = pos(res), toy.shadows(res)
    assert p.sig.tolist() == [1, 7, 13, 17, 24, 30]
    assert p.dir.tolist() == [1, -1, 1, 1, 1, 1]
    assert p.kind.tolist() == [core.K_BREAKOUT, core.K_FAILSAFE_SHADOW, core.K_BREAKOUT, core.K_FAILSAFE_SAME_BAR,
                               core.K_BREAKOUT, core.K_FAILSAFE_SHADOW]
    assert s.sig.tolist() == [5, 11, 21, 28]
    assert s.end.tolist() == [core.SH_DROP_FAILSAFE, core.SH_STOP, core.SH_E2, core.SH_DROP_FAILSAFE]
    assert s.win.tolist()[1:3] == [0, 0]
    assert toy.lw(res) == [(4, True, core.LW_REAL), (10, True, core.LW_REAL), (13, False, core.LW_SHADOW_STOP),
                           (16, True, core.LW_REAL), (20, True, core.LW_REAL), (24, False, core.LW_SHADOW_E2),
                           (27, True, core.LW_REAL), (32, False, core.LW_REAL)]
    ignored = sorted(int(r[core.TR_BAR]) for r in res.transitions if r[core.TR_EVENT] == core.EV_BO_IGNORED_SHADOW)
    assert ignored == [6, 23]


# --- 4.4 P&L, R, commission and swaps ----------------------------------------------------------

def _costed_run():
    """Two positions with commission, swaps on both sides and conversion rates that move."""
    n = 14
    prices = [10, 10, 10, (10, 10.2, 10, 10.2), 10.2, 10.2, 10.2, 10.2, 10.2, (10.2, 10.2, 9.0, 9.2), 9.2,
              (9.2, 10.5, 9.2, 10.4), 10.4, 10.4]
    roll = toy.T0 + H4 * np.array([2, 4, 5, 8, 10], dtype=np.int64) + 60_000
    inp = toy.script(prices, {1: "L", 4: "XL", 6: "FS"}, spread=0.002, sw_t=roll,
                     sw_long=[-0.001, -0.003, 0.0005, -0.001, -0.002], sw_short=[0.0002, 0.0006, -0.001, 0.0002, 0.001])
    inp.v_close[:] = 0.006 + 0.0001 * np.arange(n)
    inp.v_open[:] = 0.0065 + 0.0001 * np.arange(n)
    return inp, core.run(inp, P(commission=0.000035))


def test_cost_identity_and_total_commission():
    inp, res = _costed_run()
    p, u = pos(res), toy.units(res)
    assert len(p) == 2
    assert np.abs((p.gross - p.net) - (p.comm + p.swap)).max() < 1e-9
    assert u.comm_in.to_numpy() == pytest.approx(0.000035 * u.notional.to_numpy(), rel=1e-15)
    exit_notional = (u.pos.map(p.U) * u.pos.map(p.exit_px) * u.pos.map(p.v_exit)).to_numpy()
    assert u.comm_out.to_numpy() == pytest.approx(0.000035 * exit_notional, rel=1e-15)
    assert p.comm.sum() == pytest.approx(0.000035 * (u.notional.sum() + exit_notional.sum()), rel=1e-12)


def test_conversion_and_r_by_hand():
    """E2 converts with the fill bar's open V, E1 with its close V; R = net / (2N x U x V at the signal close)."""
    inp, res = _costed_run()
    p, u = pos(res), toy.units(res)
    lo, sh = p.iloc[0], p.iloc[1]
    assert lo.reason == core.E2 and lo.v_exit == inp.v_open[int(lo.exit_bar)]
    assert sh.reason == core.E1 and sh.v_exit == inp.v_close[int(sh.exit_bar)]
    for r in (lo, sh):
        uu = u[u.pos == r.name]
        gross_q = r.dir * r.U * (r.exit_px - uu.px).sum()
        assert r.gross == pytest.approx(gross_q * r.v_exit, rel=1e-12)
        assert r.risk == pytest.approx(2 * r.N * r.U * inp.v_close[int(r.sig)], rel=1e-15)
        assert r.R == pytest.approx(r.net / r.risk, rel=1e-15)
    # Swaps: each Unit pays the rollovers R with fill < R <= exit, on its own side.
    roll, cl, cs = inp.sw_t, np.diff(inp.cum_long), np.diff(inp.cum_short)
    for _, x in u.iterrows():
        r = p.iloc[int(x.pos)]
        held = (roll > x.t) & (roll <= r.exit_t)
        credit = (cl if r.dir == 1 else cs)[held].sum()
        assert x.swap == pytest.approx(-r.U * credit, abs=1e-12)
