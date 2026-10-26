"""Section 7: decision, USD account and diagnostics (specs study-decision and trade-accounting)."""

import numpy as np
import pandas as pd
import pytest

from engine import decision

CELLS = decision.CELLS


def cells(**over):
    """Twelve FAIL-like cells (negative mean, p = 0.9), with overrides by index: i=dict(...)."""
    out = {c: {"trades": 300, "mean": -2e-4, "p_h1": 0.9, "p_r": 0.5, "d": 0.0, "p_h2": 0.5} for c in CELLS}
    for k, v in over.items():
        out[CELLS[int(k[1:])]].update(v)
    return out


# --- 7.1 Verdicts, Holm, labels, study verdict -------------------------------------------------------

def test_cells_and_trials():
    assert len(CELLS) == 12 == decision.TRIALS
    assert CELLS[0] == "NZDUSD/USDCAD 15m" and CELLS[-1] == "EURJPY/GBPJPY 4h"


def test_too_few_trades():
    tab = decision.table(cells(c0={"trades": 99, "mean": 5e-4, "p_h1": 0.0}))
    assert tab.verdict[0] == "INSUFFICIENT" and not tab.positive[0]
    assert decision.table(cells(c0={"trades": 100, "mean": 5e-4, "p_h1": 0.0})).verdict[0] == "CONFIRMED"


def test_holm_over_12():
    assert decision.holm({"x": 0.004}) == {"x": pytest.approx(0.048)}
    tab = decision.table(cells(c3={"mean": 3e-4, "p_h1": 0.004}))
    assert tab.p_h1_holm[3] == pytest.approx(0.048) and tab.verdict[3] == "CONFIRMED"
    # The same p on a cell with a negative mean is not CONFIRMED.
    assert decision.table(cells(c3={"mean": -3e-4, "p_h1": 0.004})).verdict[3] == "FAIL"
    # Holm steps down: the second smallest p is multiplied by 11.
    tab = decision.table(cells(c0={"mean": 1e-4, "p_h1": 0.001}, c1={"mean": 1e-4, "p_h1": 0.0045}))
    assert tab.p_h1_holm[1] == pytest.approx(0.0495) and (tab.verdict[:2] == "CONFIRMED").all()


def test_labels():
    tab = decision.table(cells(c0={"mean": 3e-4, "p_h1": 0.001, "p_r": 0.001},
                               c1={"mean": 3e-4, "p_h1": 0.001, "p_r": 0.2},
                               c2={"mean": 3e-4, "p_h1": 0.001, "p_r": None}))      # calibration did not converge
    assert tab.label[:3].tolist() == ["CONFIRMED (robust)", "CONFIRMED (timing not confirmed)",
                                      "CONFIRMED (timing not confirmed)"]
    assert (tab.verdict[:3] == "CONFIRMED").all()


def test_label_only():
    # A FAIL cell with a small run R p stays FAIL.
    tab = decision.table(cells(c5={"mean": -1e-4, "p_h1": 0.8, "p_r": 0.0001}))
    assert tab.verdict[5] == "FAIL" and tab.label[5] == "FAIL"


def test_h2_supported_needs_positive_d_and_holm():
    tab = decision.table(cells(c0={"d": 2e-4, "p_h2": 0.001}, c1={"d": -2e-4, "p_h2": 0.001},
                               c2={"d": 2e-4, "p_h2": 0.01}))
    assert tab.h2_supported[:3].tolist() == [True, False, False]          # 0.01 x 11 > 0.05
    # H2 never changes the study verdict.
    assert decision.study_verdict(tab)["verdict"] == "NO-GO"


def test_go_on_one_confirmed_cell():
    v = decision.study_verdict(decision.table(cells(c7={"mean": 4e-4, "p_h1": 0.0001})))
    assert v["verdict"] == "GO" and v["confirmed_cells"] == 1


def test_seven_positive_cells_none_confirmed():
    over = {f"c{i}": {"mean": 1e-4, "p_h1": 0.2} for i in range(7)}
    v = decision.study_verdict(decision.table(cells(**over)))
    assert v == {**v, "verdict": "NO-GO", "positive_cells": 7, "confirmed_cells": 0}
    assert v["next_step"].startswith("replication")


def test_insufficient_does_not_count():
    over = {f"c{i}": {"mean": 1e-4, "p_h1": 0.2} for i in range(7)}
    over["c6"]["trades"] = 99
    v = decision.study_verdict(decision.table(cells(**over)))
    assert v["positive_cells"] == 6 and v["verdict"] == "NO-GO" and v["next_step"] == "close TMR-12"


def test_pooled_per_timeframe():
    tr = {c: pd.DataFrame({"net": [1e-4 * (i + 1)] * 2}) for i, c in enumerate(CELLS)}
    p = decision.pooled(tr)
    assert p["15m"]["trades"] == 8 and p["15m"]["cells"] == 4
    assert p["15m"]["net_bp"] == pytest.approx(np.mean([1, 4, 7, 10]))


def test_currencies_of_a_spread():
    assert decision.currencies("EURUSD/GBPUSD 1h") == {"EUR", "USD", "GBP"}
    assert decision.currencies("AUDJPY") == {"AUD", "JPY"}


# --- 7.2 USD account ---------------------------------------------------------------------------------

from engine import account, bars, core, run  # noqa: E402


def one_trade_frame(a_mid, b_mid, conv_mid, pairs=("EURJPY", "GBPJPY"), n=4):
    t = np.arange(n, dtype=np.int64) * 14_400_000
    legs = [run.Leg(p, np.full(n, m - 0.01), np.full(n, m + 0.01), np.full(n, m - 0.01), np.full(n, m + 0.01))
            for p, m in zip(pairs, (a_mid, b_mid))]
    pf = run.PairFrame("4h", t, *legs)
    conv = bars.Bars(t, *(np.full(n, conv_mid + d) for d in (-0.01, 0, 0, -0.01, 0.01, 0, 0, 0.01)))
    return pf, bars.conversion_on(pairs[0], t, conv), bars.conversion_on(pairs[1], t, conv)


def trade_row(side, beta, signal=0, entry=1, exit_=3):
    return pd.DataFrame([{"side": side, "signal": signal, "entry": entry, "exit": exit_, "beta": beta,
                          "swap_a": 0.0, "swap_b": 0.0}])


def test_worked_example():
    # EURJPY/GBPJPY 4h, short the spread, beta 0.84; mid closes 160.00, 190.00, USDJPY 150.00.
    pf, va, vb = one_trade_frame(160.0, 190.0, 150.0)
    acc = account.build(trade_row(-1, 0.84), pf, va, vb)
    r = acc.trades.iloc[0]
    assert (r.u_a, r.u_b) == (93_000, 66_000) and not r.capped
    # Sold EUR (leg A, short spread), bought GBP (d_B = -(-1) sign(0.84) = +1): a flat market loses the spread.
    assert r.pnl_usd < 0


def test_leg_b_rounds_to_zero():
    pf, va, vb = one_trade_frame(160.0, 190.0, 150.0)
    acc = account.build(trade_row(1, 0.005), pf, va, vb)
    r = acc.trades.iloc[0]
    assert r.u_b == 0 and r.u_a == 93_000 and np.isnan(r.hedge_error)
    assert acc.summary["u_b_zero"] == 1


def test_leverage_cap():
    # |beta| > 19: gross notional (1 + |beta|) N > 20 x equity, so N is scaled to 20 x 100,000 / (1 + |beta|).
    pf, va, vb = one_trade_frame(1.0, 1.0, 1.0, pairs=("EURUSD", "GBPUSD"))
    acc = account.build(trade_row(1, 24.0), pf, va, vb)
    r = acc.trades.iloc[0]
    assert r.capped and r.n_usd == pytest.approx(20 * 100_000 / 25)
    assert r.u_a == 80_000 and r.u_b == 1_920_000
    assert acc.summary["capped"] == 1
    assert not account.build(trade_row(1, 18.0), pf, va, vb).trades.capped[0]


def test_account_on_the_dev_pair():
    pf, inp = run.prepare("AUDUSD", "USDCAD", "4h")
    tr = core.simulate(inp).trades
    va, vb = run.conversions(pf)
    acc = account.build(tr, pf, va, vb)
    s = acc.summary
    assert s["trades"] == len(tr) and s["max_drawdown_usd"] >= 0 and s["turnover_per_year"] > 0
    # u_A within 1,000 units of N / A, the realised hedge within a lot of the plan, commission about 0.7 bp x notional.
    r = acc.trades
    assert (np.abs(r.u_a - 100_000 / pf.a.mid_close[tr.signal]) <= 1000).all()
    assert s["hedge_error_max"] < 0.02
    # The USD account and the bp statistic agree in sign on most trades (the account floors units).
    agree = np.sign(r.net_usd) == np.sign(tr.net)
    assert agree.mean() > 0.95


# --- 7.3 Diagnostics ---------------------------------------------------------------------------------

from engine import controls, diagnostics  # noqa: E402
from engine import indicators as ind  # noqa: E402

PER_CELL = ("exit_binding_rates", "pnl_by_exit_reason", "cost_split", "gross_vs_net", "holding", "pnl_distribution",
            "stop_overshoot", "hedge_ratio", "correlation", "lookahead", "usd_account", "turnover", "run_r", "run_d")
CROSS = ("overlap_with_discovery", "cross_pair_overlap", "cross_timeframe_overlap")


def has_value_or_reason(d):
    return ("value" in d and d["value"] is not None) or ("empty" in d and isinstance(d["empty"], str) and d["empty"])


@pytest.fixture(scope="module")
def dev_diagnostics():
    out, trades = {}, {}
    for tf in ("15m", "1h", "4h"):
        pf = run.pair_frame("AUDUSD", "USDCAD", tf)
        _, inp_f = run.prepare("AUDUSD", "USDCAD", tf, pf=pf)
        _, inp_s = run.prepare("AUDUSD", "USDCAD", tf, hedge="ols", pf=pf)
        va, vb = run.conversions(pf)
        for name, inp in (("F", inp_f), ("S", inp_s)):
            res = core.simulate(inp, mode=core.TRACE)
            acc = account.build(res.trades, pf, va, vb)
            r = controls.run_r(inp, res, replays=200, pilot=200) if name == "F" else None
            dd = controls.run_d(inp, res, replays=200) if name == "F" else None
            out[(tf, name)] = diagnostics.cell(pf, inp_f.ind, inp_s.ind, res.trades, name, acc, res.lookahead, r, dd)
            if name == "F":
                trades[f"AUDUSD/USDCAD {tf}"] = res.trades
    bar_ms = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000}
    return out, diagnostics.cross_cell(trades, None, bar_ms)


@pytest.mark.parametrize("tf", ["15m", "1h", "4h"])
@pytest.mark.parametrize("name", ["F", "S"])
def test_complete_diagnostics_on_the_dev_pair(dev_diagnostics, tf, name):
    per, cross = dev_diagnostics
    d = per[(tf, name)]
    assert set(d) == set(PER_CELL)
    for k, v in d.items():
        assert has_value_or_reason(v), k
    if name == "F":
        assert "value" in d["run_r"] and "value" in d["run_d"] and "value" in d["lookahead"]
        c = cross[f"AUDUSD/USDCAD {tf}"]
        assert set(c) == set(CROSS) and all(has_value_or_reason(v) for v in c.values())
    else:
        assert d["run_r"] == {"empty": "the controls run on run F only"}


def test_diagnostic_values(dev_diagnostics):
    per, cross = dev_diagnostics
    d = per[("4h", "F")]
    rates = d["exit_binding_rates"]["value"]
    assert sum(rates.values()) == pytest.approx(1.0)
    assert 0.5 < rates["stop"] < 0.8                    # the discovery stop share was 63% to 71%
    g = d["gross_vs_net"]["value"]
    assert g["gross_bp"] - g["cost_bp"] == pytest.approx(g["net_bp"])
    cs = d["cost_split"]["value"]["per_trade"]
    assert cs["swap_a_long_bp"] + cs["swap_a_short_bp"] + cs["swap_b_long_bp"] + cs["swap_b_short_bp"] == \
        pytest.approx(cs["swap_bp"])
    assert d["stop_overshoot"]["value"]["median_sigma"] > 0
    assert d["hedge_ratio"]["value"]["return_correlation_sign"] == -1.0      # AUDUSD and USDCAD move inversely
    # The development pair's 1h trades overlap its 15m trades often (same prices, same calendar).
    assert cross["AUDUSD/USDCAD 1h"]["cross_timeframe_overlap"]["value"]["share_overlapping_faster"] > 0.3


def test_cross_cell_on_confirmation_shaped_input():
    # Synthetic trades under confirmation cell names: the overlap with the discovery pair is only for NZDUSD/USDCAD,
    # and EURUSD/GBPUSD shares USD with NZDUSD/USDCAD, so cross-pair overlap is computed for both.
    def tr(t0):
        return pd.DataFrame({"side": [1, -1], "entry_t": [t0, t0 + 10 * 3_600_000],
                             "exit_t": [t0 + 5 * 3_600_000, t0 + 20 * 3_600_000]})
    trades = {"NZDUSD/USDCAD 1h": tr(0), "EURUSD/GBPUSD 1h": tr(3_600_000)}
    out = diagnostics.cross_cell(trades, {"1h": tr(0)}, {"1h": 3_600_000})
    assert out["NZDUSD/USDCAD 1h"]["overlap_with_discovery"]["value"]["share_overlapping"] == 1.0
    assert "empty" in out["EURUSD/GBPUSD 1h"]["overlap_with_discovery"]
    assert out["EURUSD/GBPUSD 1h"]["cross_pair_overlap"]["value"]["share_overlapping"] == 1.0
