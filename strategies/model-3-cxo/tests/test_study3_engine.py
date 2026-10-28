"""Tests for engine/study3.py (tasks 3.1-3.3, 4.1): every study 3 shared vector (tests/vectors/study3)."""

import pandas as pd
import pytest

from engine.study3 import late_h2, outcome_returns, outcomes, period_of, run_study3
from study3_state_machine import simulate
from study3_vectors import study3_params, study3_vectors, vector_bars

BAR_VECTORS = study3_vectors(with_bars=True)
IDS = [v["name"] for v in BAR_VECTORS]
EXACT = ("dir", "cross_bar", "entry_bar", "exit_bar", "exit_reason")
PRICES = ("entry_fill", "stop", "exit_fill")


def run(v):
    return run_study3(vector_bars(v), study3_params(v))


def same_trades(got, want):
    assert [{k: t[k] for k in EXACT} for t in got] == [{k: t[k] for k in EXACT} for t in want]
    for g, w in zip(got, want):
        for k in PRICES:
            assert g[k] == pytest.approx(w[k], abs=1e-12), k
        assert g["swap"] == w["swap"]
        assert g["ret"] == pytest.approx(w["ret"], abs=1e-12)


@pytest.mark.parametrize("v", BAR_VECTORS, ids=IDS)
def test_crossovers(v):
    got = [{k: e[k] for k in ("bar", "dir", "counted")} for e in run(v).s2.cross]
    assert got == v["expected"]["crossovers"]


@pytest.mark.parametrize("v", BAR_VECTORS, ids=IDS)
def test_gaps_and_decisions(v):
    got = run(v).cross
    want = v["expected"]["gaps"]
    assert [(g["bar"], g["dir"], g["take"]) for g in got] == [(w["bar"], w["dir"], w["take"]) for w in want]
    for g, w in zip(got, want):
        for k in ("sma_fast", "sma_slow", "atr", "gap"):
            assert g[k] == pytest.approx(w[k], abs=1e-12), k


@pytest.mark.parametrize("v", BAR_VECTORS, ids=IDS)
def test_trades(v):
    r = run(v)
    same_trades(r.trades, v["expected"]["trades"]["S2-0"])
    same_trades(r.s20g_trades(), v["expected"]["trades"]["S2-0G"])


@pytest.mark.parametrize("v", BAR_VECTORS, ids=IDS)
def test_s20g_is_subset(v):
    r = run(v)
    s20 = {t["cross_bar"]: t for t in r.trades}
    for t in r.s20g_trades():
        assert t == s20[t["cross_bar"]]


@pytest.mark.parametrize("v", BAR_VECTORS, ids=IDS)
def test_state_machine(v):
    r = run(v)
    sm = simulate(vector_bars(v), study3_params(v))
    keys = ("dir", "cross_bar", "entry_bar", "entry_t", "entry_fill", "stop", "exit_bar", "exit_t", "exit_fill",
            "exit_reason", "swap", "ret")
    assert [{k: t[k] for k in keys} for t in sm] == [{k: t[k] for k in keys} for t in r.s20g_trades()]


@pytest.mark.parametrize("v", BAR_VECTORS, ids=IDS)
def test_outcomes(v):
    b, p = vector_bars(v), study3_params(v)
    r = run(v)
    oc = outcomes(b, r.s2, p)
    want = v["expected"]["outcomes"]
    assert [o["cross_bar"] for o in oc] == [w["cross_bar"] for w in want]
    for o, w in zip(oc, want):
        same_trades([o["long"], o["short"]], [w["long"], w["short"]])
    # the outcome in the real trade's own direction is the real trade
    for o, t in zip(oc, r.trades):
        own = o["long"] if t["dir"] == 1 else o["short"]
        assert own == t
    lr, sr = outcome_returns(oc)
    assert len(lr) == len(sr) == len(r.trades)


ENTRIES = study3_vectors(with_bars=False)[0]["expected"]["entries"]


@pytest.mark.parametrize("e", ENTRIES, ids=[f"{e['entry_ny']}{'+exit' if e['exit_t'] else ''}" for e in ENTRIES])
def test_periods(e):
    t = pd.Timestamp(e["entry_t"]).value // 1_000_000
    assert period_of([t])[0] == e["period"]
    assert bool(late_h2([t])[0]) == e["late_h2"]


def test_entry_before_window_rejected():
    with pytest.raises(ValueError):
        period_of([pd.Timestamp("2013-12-31T12:00Z").value // 1_000_000])
