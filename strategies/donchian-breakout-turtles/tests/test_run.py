"""Per-pair runner: provenance, determinism, state legality, real-data checks (pre-freeze: IS only)."""

import filecmp
import json

import numpy as np
import pandas as pd
import pytest

from engine import bars, core, legality, run

UNTIL = run.OOS_START          # every pre-freeze run stops before the first OOS bar


def test_output_provenance(tmp_path):
    run.run_pair("EURUSD", "F", UNTIL, tmp_path)
    m = json.loads((tmp_path / "F" / "EURUSD" / "manifest.json").read_text())
    assert len(m["commit"]) == 40 and isinstance(m["dirty"], bool)
    assert m["params"] == core.Params().as_dict() and m["filters_on"] is True
    assert m["grid"].startswith("data/raw")
    assert len(m["swap_table"]["sha256"]) == 64 and m["swap_table"]["path"].endswith("EURUSD_swaps.parquet")
    assert m["until"] == "2022-08-01 00:00"


def test_re_run_is_byte_identical(tmp_path):
    for k in ("a", "b"):
        run.run_pair("EURUSD", "F", UNTIL, tmp_path / k)
    a, b = tmp_path / "a" / "F" / "EURUSD", tmp_path / "b" / "F" / "EURUSD"
    names = sorted(p.name for p in a.iterdir())
    assert "positions.csv" in names and "fills.csv" in names
    match, mismatch, errors = filecmp.cmpfiles(a, b, names, shallow=False)
    assert mismatch == [] and errors == []


@pytest.mark.parametrize("pair", bars.PAIRS)
def test_state_legality_run_f_is(pair):
    """Every transition of run F over IS is in the state table (run_pair checks lookahead and costs too)."""
    prep, f = run.run_pair(pair, "F", UNTIL, out=None)
    assert legality.check(f["transitions"]) == len(f["transitions"]) > 0
    p = f["positions"]
    assert (prep.inputs.t4[p["sig"].astype(int)] < run.OOS_START).all()
    assert p["units"].max() <= 4 and (p["sig"] >= 300).all()


def test_legality_catches_a_reversal_and_a_fifth_unit():
    tr = pd.DataFrame([[1, core.EV_ENTRY, core.ST_FLAT, 0, 0, core.ST_OPEN, 1, 1],
                       [2, core.EV_ENTRY, core.ST_OPEN, 1, 1, core.ST_OPEN, -1, 1]], columns=run.TR_COLS)
    with pytest.raises(legality.IllegalTransition):
        legality.check(tr)
    rows = [[1, core.EV_ENTRY, core.ST_FLAT, 0, 0, core.ST_OPEN, 1, 1]]
    rows += [[2, core.EV_ADD, core.ST_OPEN, 1, k, core.ST_OPEN, 1, k + 1] for k in range(1, 5)]
    with pytest.raises(legality.IllegalTransition, match="row 4"):
        legality.check(pd.DataFrame(rows, columns=run.TR_COLS))


def test_warm_up_no_order_before_bar_300():
    prep, f = run.run_pair("USDJPY", "F", UNTIL, out=None)
    assert prep.inputs.t4[300] == bars.ms("2014-11-10 02:00")
    assert f["positions"]["sig"].min() >= 300 and (f["shadows"]["sig"] >= 300).all()
    assert (prep.inputs.didx[300] >= 149)                        # 150 completed daily bars exist by then


@pytest.mark.parametrize("pair", ["EURUSD", "USDJPY", "USDCAD", "USDCHF", "EURGBP"])
def test_conversion_per_quote_currency_by_hand(pair):
    """One position per quote currency (USD, JPY, CAD, CHF, GBP): USD P&L and initial risk by hand."""
    prep, f = run.run_pair(pair, "F", UNTIL, out=None)
    p, u = f["positions"], f["units"]
    r = p.iloc[len(p) // 2]
    k = int(r["exit_bar"])
    conv, rule = bars.CONVERSION[pair]
    cb = prep.data.h4 if conv in (None, pair) else bars.load_4h(conv)
    mid = (cb.o[k] + cb.oa[k]) / 2 if r["reason"] == core.E2 else (cb.c[k] + cb.ca[k]) / 2
    v_exit = 1.0 if rule == "one" else (1 / mid if rule == "inv" else mid)
    s = int(r["sig"])
    mid_sig = (cb.c[s] + cb.ca[s]) / 2
    v_sig = 1.0 if rule == "one" else (1 / mid_sig if rule == "inv" else mid_sig)
    uu = u[u["pos"] == r.name]
    gross = r["dir"] * r["U"] * (r["exit_px"] - uu["px"]).sum() * v_exit
    assert r["gross"] == pytest.approx(gross, rel=1e-12)
    assert r["risk"] == pytest.approx(2 * r["N"] * r["U"] * v_sig, rel=1e-12)


def test_n_window_on_real_data():
    """The daily bars behind a signal at t are the 150 that closed at or before the open of t."""
    prep, f = run.run_pair("EURUSD", "F", UNTIL, out=None)
    d = prep.data.daily
    for _, r in f["positions"].head(20).iterrows():
        t = int(r["sig"])
        k = int(prep.inputs.didx[t])
        assert d.t_close[k] <= prep.inputs.t4[t] < d.t_close[k + 1]
        from engine import indicators as ind
        assert r["N"] == ind.turtle_n(d.h[k - 149:k + 1], d.l[k - 149:k + 1], d.c[k - 149:k + 1], 20)[-1]
