"""Section 4: the simulation core (specs signal-state-machine and trade-accounting)."""

import numpy as np
import pandas as pd
import pytest

from engine import core
from engine import indicators as ind
from engine.swaps import LegSwaps


def toy(z, la=None, beta=0.5, m=2, t_max=100, a_px=None, b_px=None):
    """A synthetic run. alpha = 0, sigma = 1 and x = 0, so the frozen z-score of a position is la_j exactly.
    Entries read z; exits read la."""
    n = len(z)
    z = np.asarray(z, float)
    la = np.zeros(n) if la is None else np.asarray(la, float)
    beta = np.full(n, beta, float) if np.isscalar(beta) else np.asarray(beta, float)
    w = ind.Windows(h=1, m=m, t_max=t_max)
    x = ind.Indicators("kalman", w, la, np.zeros(n), beta, np.zeros(n), np.ones(n), z, np.full(n, np.nan))
    a_px = np.linspace(0.70, 0.71, n) if a_px is None else np.asarray(a_px, float)
    b_px = np.linspace(1.30, 1.29, n) if b_px is None else np.asarray(b_px, float)
    sw = LegSwaps(np.zeros(1), np.zeros(1), np.zeros(n, np.int64))
    return core.Inputs(np.arange(n, dtype=np.int64) * 3_600_000, a_px - 0.00005, a_px + 0.00005,
                       b_px - 0.0001, b_px + 0.0001, x, sw, sw, 0.0001, 0.0001)


def run(inp, **kw):
    kw.setdefault("commission", False)
    kw.setdefault("swaps", False)
    return core.simulate(inp, mode=core.TRACE, **kw)


NAN = np.nan


# --- 4.1 Entry, legs, exits, end of data, re-entry, legality -----------------------------------------

@pytest.mark.parametrize("zt, side", [(2.0, -1), (3.5, None), (-2.0, 1), (-3.5, None), (1.999, None), (3.4999, -1)])
def test_entry_boundaries(zt, side):
    z = [NAN, NAN, zt, 0, 0, 0, 0, 0]
    la = [0, 0, 0, 5 * (side or 1), 0, 0, 0, 0]     # target on the bar after the fill
    tr = run(toy(z, la)).trades
    if side is None:
        assert tr.empty
    else:
        assert len(tr) == 1 and tr.side[0] == side and tr.signal[0] == 2 and tr.entry[0] == 3


def test_no_signal_before_warm_up():
    z = [3.0, -3.0, 2.5, -2.5, 0, 0, 0, 0, 0]          # entry-level z before M = 4
    assert run(toy(z, m=4)).trades.empty
    z[4] = 2.5
    tr = run(toy(z, m=4)).trades
    assert tr.signal.tolist() == [4]


def legs_fills(beta):
    z = [NAN, NAN, -2.5, 0, 0, 0]
    la = [0, 0, 0, -1, 1, 1]                           # long spread; target at the close of bar 4
    inp = toy(z, la, beta=beta)
    tr = run(inp).trades
    assert len(tr) == 1 and tr.side[0] == 1 and (tr.entry[0], tr.exit[0]) == (3, 5)
    return inp, tr.iloc[0]


def test_negative_hedge_ratio():
    # beta < 0, as on AUDUSD/USDCAD: a long spread buys both legs (ask at entry, bid at exit).
    inp, t = legs_fills(-1.3)
    want = np.log(inp.a_ob[5] / inp.a_oa[3]) - (-1.3) * np.log(inp.b_ob[5] / inp.b_oa[3])
    assert t.fills == pytest.approx(want, rel=1e-12)


def test_positive_hedge_ratio():
    # beta > 0: a long spread buys A and sells B (B at the bid at entry, at the ask at exit).
    inp, t = legs_fills(0.8)
    want = np.log(inp.a_ob[5] / inp.a_oa[3]) - 0.8 * np.log(inp.b_oa[5] / inp.b_ob[3])
    assert t.fills == pytest.approx(want, rel=1e-12)


def test_zero_beta_leg_b_not_traded():
    inp, t = legs_fills(0.0)
    assert t.fills == pytest.approx(np.log(inp.a_ob[5] / inp.a_oa[3]), rel=1e-12)


@pytest.mark.parametrize("case, la_j, t_max, reason, exit_signal", [
    ("target", 0.0, 100, "target", 3),          # short: s zf = -0.0 >= 0
    ("stop", 3.5, 100, "stop", 3),              # short: s zf = -3.5 <= -3.5
    ("time", 1.0, 2, "time", 5),                # j - e = 5 - 3 = T_max
    ("not yet", 1.0, 3, "time", 6),             # j - e = T_max - 1 at bar 5: no exit there, time at bar 6
])
def test_exit_boundaries(case, la_j, t_max, reason, exit_signal):
    n = 10
    z = [NAN, NAN, 2.5] + [0.0] * (n - 3)        # short at the close of bar 2, filled at bar 3
    la = [0, 0, 0] + [la_j if case in ("target", "stop") else 1.0] * (n - 3)
    tr = run(toy(z, la, t_max=t_max)).trades
    assert tr.reason[0] == reason and tr.exit_signal[0] == exit_signal and tr.exit[0] == exit_signal + 1


def test_live_indicators_ignored():
    n = 12
    z = [NAN, NAN, -2.5] + [0.0] * (n - 3)
    la = [0, 0, 0, -1, -1, -0.5, -0.2, 0.1, 0, 0, 0, 0]
    base = toy(z, la, beta=0.7)
    t0 = run(base).trades
    x = base.ind
    moved = ind.Indicators(x.hedge, x.w, x.la, x.lb, np.r_[x.beta[:3], np.full(n - 3, 5.0)],
                           np.r_[x.alpha[:3], np.full(n - 3, 9.0)], np.r_[x.sigma[:3], np.full(n - 3, 1e-3)],
                           x.z, x.rho)
    t1 = run(core.Inputs(base.t, base.a_ob, base.a_oa, base.b_ob, base.b_oa, moved, base.swap_a, base.swap_b,
                         base.pip_a, base.pip_b)).trades
    pd.testing.assert_frame_equal(t0, t1)


def test_open_at_the_end_of_data():
    n = 8
    z = [NAN, NAN, 2.5] + [0.0] * (n - 3)
    la = [0, 0, 0] + [1.0] * (n - 3)               # never back to the mean, never at the stop
    res = run(toy(z, la))
    tr = res.trades
    assert len(tr) == 1 and tr.reason[0] == "end" and tr.exit_signal[0] == n - 2 and tr.exit[0] == n - 1
    assert np.isfinite(tr.net[0])


def test_signal_on_the_second_to_last_bar():
    n = 6
    z = [NAN, NAN, 0, 0, 2.5, 0]
    tr = run(toy(z)).trades
    assert len(tr) == 1 and (tr.signal[0], tr.entry[0], tr.exit[0], tr.reason[0]) == (4, 5, 5, "end")


def test_no_signal_on_the_last_bar():
    assert run(toy([NAN, NAN, 0, 0, 0, 2.5])).trades.empty


def test_earliest_re_entry():
    n = 10
    z = [NAN, NAN, 2.5, 0, 0, 2.5, 0, 0, 0, 0]      # z at bar 5 meets the entry condition again
    la = [0, 0, 0, 1, 0.0, 1, 1, 0, 0, 0]          # first trade: target at the close of bar 4, exit fill at 5
    tr = run(toy(z, la)).trades
    assert tr[["signal", "entry", "exit_signal", "exit"]].values.tolist()[:2] == [[2, 3, 4, 5], [5, 6, 7, 8]]


def test_gap_between_positions_on_a_long_series():
    rng = np.random.default_rng(3)
    n = 3000
    z = rng.normal(0, 1.6, n)
    la = rng.normal(0, 1.5, n)
    tr = run(toy(z, la, m=50, t_max=40)).trades
    assert len(tr) > 100
    assert (tr.entry.to_numpy()[1:] >= tr.exit.to_numpy()[:-1] + 1).all()
    assert (tr.entry > tr.signal).all() and (tr.exit > tr.exit_signal).all()
    assert (tr.signal >= 50).all()


def test_transitions_are_legal_and_chained():
    res = run(toy([NAN, NAN, 2.5, 0, 0, -2.5, 0, 0, 0, 0], [0, 0, 0, 1, 0.0, 1, -1, 0.5, 0, 0]))
    core.check_transitions(res.transitions)
    names = [core.STATE_NAMES[s] for s in res.transitions["to"]]
    assert names[:5] == ["FLAT", "PENDING_SHORT", "SHORT", "PENDING_EXIT", "FLAT"]
    ind.check_lookahead(res.lookahead)


def test_illegal_transition():
    # A fixture that forces an entry while LONG: the engine raises.
    with pytest.raises(Exception, match="illegal state transition"):
        core.transition(core.LONG, core.PENDING_SHORT, 5, core.RULE, np.zeros(1, np.int64),
                        np.zeros(1, np.int64), np.zeros(1, np.int64), 0)
    for a, b in [(core.FLAT, core.PENDING_EXIT), (core.LONG, core.SHORT), (core.SHORT, core.PENDING_LONG)]:
        assert not core.is_legal(a, b)
    forged = pd.DataFrame({"bar": [2, 3, 3], "from": [core.WARMUP, core.FLAT, core.PENDING_LONG],
                           "to": [core.FLAT, core.PENDING_LONG, core.SHORT]})
    with pytest.raises(core.IllegalTransition, match="PENDING_LONG -> SHORT"):
        core.check_transitions(forged)


def test_correlation_never_filters():
    rng = np.random.default_rng(5)
    inp = toy(rng.normal(0, 1.6, 500), rng.normal(0, 1.5, 500), m=20, t_max=30)
    x = inp.ind
    other = ind.Indicators(x.hedge, x.w, x.la, x.lb, x.beta, x.alpha, x.sigma, x.z, rng.normal(size=500))
    t0 = run(inp).trades
    t1 = run(core.Inputs(inp.t, inp.a_ob, inp.a_oa, inp.b_ob, inp.b_oa, other, inp.swap_a, inp.swap_b,
                         inp.pip_a, inp.pip_b)).trades
    pd.testing.assert_frame_equal(t0, t1)


# --- 4.2 Costs ---------------------------------------------------------------------------------------

from engine import run as runner  # noqa: E402
from engine import swaps  # noqa: E402


def test_gross_on_mid_opens():
    inp, _ = legs_fills(-1.3)
    layers = [core.simulate(inp, commission=c, swaps=False).trades.iloc[0] for c in (False, True)]
    am = (inp.a_ob + inp.a_oa) / 2
    bm = (inp.b_ob + inp.b_oa) / 2
    want = np.log(am[5] / am[3]) - (-1.3) * np.log(bm[5] / bm[3])
    assert layers[0].gross == pytest.approx(want, rel=1e-12) and layers[1].gross == layers[0].gross


def test_swap_scaled_by_the_entry_price():
    # Leg A earns 1.0 pip of swap on a 0.70000 mid entry price: 0.0001 / 0.70000 = 1.43 bp of its notional.
    n = 8
    inp = toy([NAN, NAN, -2.5, 0, 0, 0, 0, 0], [0, 0, 0, -1, -1, 1, 1, 1], beta=0.0,
              a_px=np.full(n, 0.70), b_px=np.full(n, 1.3))
    one_pip = LegSwaps(np.array([0.0, 1.0]), np.array([0.0, -2.0]), np.array([0, 0, 0, 0, 1, 1, 1, 1], np.int64))
    inp = core.Inputs(inp.t, inp.a_ob, inp.a_oa, inp.b_ob, inp.b_oa, inp.ind, one_pip, one_pip, 0.0001, 0.0001)
    t = core.simulate(inp, commission=False, swaps=True).trades.iloc[0]
    assert (t.side, t.entry, t.exit) == (1, 3, 6)
    assert t.swap_a == pytest.approx(0.0001 / 0.70) and 1e4 * t.swap_a == pytest.approx(1.4286, abs=1e-4)
    assert t.swap_b == 0.0                         # beta = 0: leg B not traded


@pytest.fixture(scope="module")
def dev_1h():
    return runner.prepare("AUDUSD", "USDCAD", "1h")


@pytest.fixture(scope="module")
def layers(dev_1h):
    _, inp = dev_1h
    return [core.simulate(inp, commission=c, swaps=s).trades for c, s in ((False, False), (True, False), (True, True))]


def test_cost_identity(layers):
    tr = layers[2]
    lhs = tr.gross - tr.spread - tr.commission + tr.swap_a + tr.swap_b
    assert np.abs(lhs - tr.net).max() < 1e-12


def test_cost_layers(layers):
    bidask, comm, full = layers
    cols = ["side", "signal", "entry", "exit", "reason", "beta", "gross", "fills", "spread"]
    pd.testing.assert_frame_equal(bidask[cols], comm[cols])
    pd.testing.assert_frame_equal(bidask[cols], full[cols])
    assert (bidask.commission == 0).all() and (bidask.swap_a == 0).all() and (comm.swap_a == 0).all()
    assert np.allclose(comm.net, bidask.net - comm.commission, rtol=0, atol=1e-15)
    assert np.allclose(full.net, comm.net + full.swap_a + full.swap_b, rtol=0, atol=1e-15)
    means = [1e4 * x.net.mean() for x in layers]
    assert means[0] > means[1]                     # commission only ever costs


def test_run_level_identities(dev_1h, layers):
    pf, inp = dev_1h
    tr = layers[2]
    s, b = tr.side.to_numpy(), tr.beta.to_numpy()
    e, x = tr.entry.to_numpy(), tr.exit.to_numpy()
    # Commission: 0.000035 x the sum of fill notionals (leg A 1, leg B |beta|, at entry and at exit).
    notional = (2 * (1 + np.abs(b))).sum()
    assert tr.commission.sum() == pytest.approx(0.000035 * notional, rel=1e-12)
    # Spread: the sum over every fill of the fill's distance from the mid open, in log units of its notional.
    spread = 0.0
    for leg, size, buy in ((pf.a, np.ones_like(b), s > 0), (pf.b, np.abs(b), s * b < 0)):
        mid = leg.mid_open
        for bar, is_buy in ((e, buy), (x, ~buy)):
            fill = np.where(is_buy, leg.oa[bar], leg.ob[bar])
            spread += (size * np.where(is_buy, 1, -1) * (np.log(fill) - np.log(mid[bar]))).sum()
    assert tr.spread.sum() == pytest.approx(spread, rel=1e-9)
    # Swaps: the per-rollover sums of each leg's table, for its side, by direct scan of the rollovers.
    for leg, pair, col, size, buy in ((pf.a, "AUDUSD", "swap_a", np.ones_like(b), s > 0),
                                      (pf.b, "USDCAD", "swap_b", np.abs(b), s * b < 0)):
        sw = swaps.load(pair)
        total = 0.0
        for i in range(len(tr)):
            held = (sw.t > pf.t[e[i]]) & (sw.t <= pf.t[x[i]])
            pips = (sw.pips_long if buy[i] else sw.pips_short)[held].sum()
            total += size[i] * 0.0001 * pips / leg.mid_open[e[i]]
        assert tr[col].sum() == pytest.approx(total, rel=1e-9)


# --- 4.3 Reproduction of the discovery run -----------------------------------------------------------

from research import statarb  # noqa: E402

KH = pd.read_csv(runner.STUDY_DIR / "outputs" / "kalman_horizons.csv")
SPEC_ROWS = {("15m", "kalman"): (489, 10.321324), ("1h", "kalman"): (353, 11.010813), ("4h", "kalman"): (292, 12.042995),
             ("15m", "ols"): (417, -2.593187), ("1h", "ols"): (354, -0.284260), ("4h", "ols"): (297, -5.488206)}


@pytest.mark.parametrize("tf, hedge", list(SPEC_ROWS))
def test_reproduction(tf, hedge):
    _, inp = runner.prepare("AUDUSD", "USDCAD", tf, hedge=hedge)
    mine = core.simulate(inp, commission=False, swaps=False).trades
    d = statarb.load_pair("AUDUSD", "USDCAD", tf)
    p = statarb.params_for(tf, "1M", hedge)
    ref = statarb.trades_frame(statarb.simulate(d, statarb.indicators(d, 1.0, p), p), d.index)
    # Counts and means: the spec's numbers and the csv rows 1M / kalman (run F) and 1M / ols (run S).
    n, net_bp = SPEC_ROWS[(tf, hedge)]
    row = KH[(KH.pair == "AUDUSD/USDCAD") & (KH.tf == tf) & (KH.horizon == "1M") & (KH.hedge == hedge)].iloc[0]
    assert len(mine) == n == row.trades
    assert round(1e4 * mine.net.mean(), 6) == net_bp and 1e4 * mine.net.mean() == pytest.approx(row.net_bp, rel=1e-9)
    # Trade for trade.
    for c in ("side", "signal", "entry", "exit", "reason"):
        assert mine[c].tolist() == ref[c].tolist(), c
    # The exit signal bar agrees except on `end` trades: the discovery code records n-1, the core the last
    # close a decision is made on (n-2). Both fill at the open of n-1.
    ne = (ref.reason != "end").to_numpy()
    assert (mine.exit_signal.to_numpy()[ne] == ref.exit_signal.to_numpy()[ne]).all()
    assert (mine.exit_signal.to_numpy()[~ne] == len(inp.t) - 2).all()
    assert np.array_equal(mine.beta.to_numpy(), ref.beta.to_numpy())
    assert np.array_equal(mine.z_entry.to_numpy(), ref.z_entry.to_numpy())
    assert np.allclose(mine.gross, ref.gross, rtol=1e-9, atol=0)
    assert np.allclose(mine.fills, ref.net, rtol=1e-9, atol=0)
    assert np.array_equal(mine.fills.to_numpy(), mine.net.to_numpy())      # costs off: net is the fills term


A5 = np.array([0.7, 0.702, 0.7005, 0.7, 0.6996, 0.7013, 0.7001, 0.7001, 0.6991])
B5 = np.array([1.3, 1.298, 1.299, 1.2972, 1.2963, 1.2963, 1.2962, 1.2946, 1.2966])


def test_five_bar_toy_replay():
    """Spec test 11: H = 2, M = 4, then five tradable bars (4 .. 8), rolling-regression hedge, half-spread 1 pip.

    The bars, the side and the reason must match the hand computation exactly. The continuous values match it to
    1e-9 relative, the reproduction tolerance: on a 4-bar window, pandas' online rolling covariance (kept for the
    bit-for-bit match with the discovery code, design D3) differs from a direct two-pass sum by about 1e-12.
    """
    w = ind.Windows(h=2, m=4, t_max=8)
    x = ind.compute_windows(A5, B5, w, "ols")
    sw = LegSwaps(np.zeros(1), np.zeros(1), np.zeros(9, np.int64))
    inp = core.Inputs(np.arange(9, dtype=np.int64) * 3_600_000, A5 - 0.0001, A5 + 0.0001, B5 - 0.0001, B5 + 0.0001,
                      x, sw, sw, 1e-4, 1e-4)
    tr = core.simulate(inp, commission=False, swaps=False).trades

    # By hand. y, x: log mid closes (the mid close equals the quoted mid here).
    y, xx = np.log(A5), np.log(B5)
    yw, xw = y[0:4], xx[0:4]                                         # beta_o at bar 4: bars 0..3
    beta4 = (sum((yw - yw.mean()) * (xw - xw.mean())) / 4) / (sum((xw - xw.mean()) ** 2) / 4)
    ys, xs = y[2:4], xx[2:4]                                         # alpha, sigma at bar 4: bars 2..3
    my, mx = (ys[0] + ys[1]) / 2, (xs[0] + xs[1]) / 2
    vy, vx = ((ys - my) ** 2).sum() / 2, ((xs - mx) ** 2).sum() / 2
    cxy = ((ys - my) * (xs - mx)).sum() / 2
    alpha4 = my - beta4 * mx
    sigma4 = np.sqrt(vy + beta4 ** 2 * vx - 2 * beta4 * cxy)
    z4 = (y[4] - beta4 * xx[4] - alpha4) / sigma4
    assert x.beta[4] == pytest.approx(beta4, rel=1e-9) and x.z[4] == pytest.approx(z4, rel=1e-9)
    assert -3.5 < z4 <= -2.0                                         # long the spread at the close of bar 4

    zf5 = (y[5] - alpha4 - beta4 * xx[5]) / sigma4                    # frozen z at the close of bar 5
    assert zf5 >= 0                                                  # target
    assert len(tr) == 1
    t = tr.iloc[0]
    assert (t.side, t.signal, t.entry, t.exit_signal, t.exit, t.reason) == (1, 4, 5, 5, 6, "target")
    assert t.beta == x.beta[4] and t.z_entry == x.z[4]

    # P&L: beta < 0, so a long spread buys both legs at the ask of bar 5 and sells at the bid of bar 6.
    gross = np.log(A5[6] / A5[5]) - beta4 * np.log(B5[6] / B5[5])
    fills = np.log((A5[6] - 1e-4) / (A5[5] + 1e-4)) - beta4 * np.log((B5[6] - 1e-4) / (B5[5] + 1e-4))
    assert t.gross == pytest.approx(gross, rel=1e-9) and t.net == pytest.approx(fills, rel=1e-9)
    assert t.spread == pytest.approx(gross - fills, rel=1e-9)
    # With the engine's own beta the P&L is exact to rounding of the last operation.
    b = t.beta
    assert t.gross == pytest.approx(np.log(A5[6] / A5[5]) - b * np.log(B5[6] / B5[5]), rel=1e-14)


# --- 4.4 Legality over full runs and determinism -----------------------------------------------------

@pytest.mark.parametrize("tf", ["15m", "1h", "4h"])
def test_legality_over_full_runs(tf):
    _, inp = runner.prepare("AUDUSD", "USDCAD", tf)
    res = core.simulate(inp, mode=core.TRACE)
    core.check_transitions(res.transitions)
    ind.check_lookahead(res.lookahead)
    tr = res.trades
    assert len(res.lookahead) == 2 * len(tr)
    # One position at a time, at least one bar between an exit fill and the next entry fill.
    assert (tr.entry.to_numpy()[1:] >= tr.exit.to_numpy()[:-1] + 1).all()
    assert (tr.signal >= inp.ind.w.m).all()
    # TRACE is RULE plus logs: the same trades.
    pd.testing.assert_frame_equal(tr, core.simulate(inp, mode=core.RULE).trades)


def test_determinism(dev_1h):
    _, inp = dev_1h
    a = core.simulate(inp).trades
    b = core.simulate(inp).trades
    pd.testing.assert_frame_equal(a, b, check_exact=True)
    _, inp2 = runner.prepare("AUDUSD", "USDCAD", "1h")
    pd.testing.assert_frame_equal(a, core.simulate(inp2).trades, check_exact=True)


# --- 4.5 Per-run driver ------------------------------------------------------------------------------

def test_rerun_is_byte_identical(tmp_path, dev_1h):
    out = [tmp_path / "a", tmp_path / "b"]
    mans = [runner.run_cell("AUDUSD", "USDCAD", "1h", "F", out_dir=o, prepared=dev_1h)[1] for o in out]
    for f in ("trades.parquet", "manifest.json"):
        assert (out[0] / f).read_bytes() == (out[1] / f).read_bytes(), f
    m = mans[0]
    assert len(m["git"]["commit"]) == 40 and m["run"] == "F" and m["hedge"] == "kalman"
    assert m["params"] == {"h_days": 21, "m_mult": 8, "z_entry": 2.0, "z_stop": 3.5, "H": 504, "M": 4032, "T_max": 2016}
    assert set(m["data"]) == {"AUDUSD Bid", "AUDUSD Ask", "USDCAD Bid", "USDCAD Ask"}
    assert all(len(v["sha256"]) == 64 for v in list(m["data"].values()) + list(m["swap_tables"].values()))
    assert m["rows"]["pair_frame"] == 74825 and m["rows"]["trades"] == 353
    assert m["conversion_fallbacks"] == {"AUDUSD": 0, "USDCAD": 0}
    tr = pd.read_parquet(out[0] / "trades.parquet")
    pd.testing.assert_frame_equal(tr, core.simulate(dev_1h[1]).trades)


def test_run_needs_its_hedge(dev_1h, tmp_path):
    with pytest.raises(ValueError, match="run S needs the ols hedge"):
        runner.run_cell("AUDUSD", "USDCAD", "1h", "S", out_dir=tmp_path, prepared=dev_1h)
