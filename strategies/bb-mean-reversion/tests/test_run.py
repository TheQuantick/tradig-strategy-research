"""The per pair and timeframe runner: provenance, determinism, lookahead and legality on real data (IS only)."""

import json

import numpy as np
import pandas as pd
import pytest

from engine import bars, core, indicators, legality, run

UNTIL = run.OOS_START          # before the freeze, runs stop at the end of IS


@pytest.fixture(scope="module")
def eurusd_1h():
    return run.prepare("EURUSD", "1h", UNTIL)


def test_output_provenance(eurusd_1h, tmp_path):
    run.run_pair("EURUSD", "1h", "F", UNTIL, tmp_path, prep=eurusd_1h)
    m = json.loads((tmp_path / "1h" / "F" / "EURUSD" / "manifest.json").read_text())
    assert m["timeframe"] == "1h" and m["run"] == "F" and m["adx_filter_on"] is True
    assert len(m["commit"]) == 40
    assert m["params"] == core.Params().as_dict()
    assert m["params"]["adx_entry"] == 25.0 and m["params"]["adx_exit"] == 30.0 and m["params"]["lot"] == 2000.0
    assert m["grid"] == "data/raw"                          # grid mode is validation-only
    assert len(m["swap_table"]["sha256"]) == 64
    assert m["bars"]["last_bar"] == "2022-07-31 23:00"


def test_re_run_is_byte_identical(eurusd_1h, tmp_path):
    for k in ("a", "b"):
        run.run_pair("EURUSD", "1h", "F", UNTIL, tmp_path / k, prep=eurusd_1h)
    da, db = tmp_path / "a" / "1h" / "F" / "EURUSD", tmp_path / "b" / "1h" / "F" / "EURUSD"
    names = sorted(p.name for p in da.iterdir())
    assert "positions.csv" in names and "equity.parquet" in names
    for name in names:
        assert (da / name).read_bytes() == (db / name).read_bytes(), name


def test_target_levels_recomputed(eurusd_1h):
    """For 100 random open-position bars, the levels used equal the bands of the previous closed bar."""
    _, f = run.run_pair("EURUSD", "1h", "F", UNTIL, None, prep=eurusd_1h)
    lv = f["levels"]
    x = eurusd_1h.inputs
    rows = lv.sample(100, random_state=20261020)
    for _, r in rows.iterrows():
        k, p = int(r["k"]), f["positions"].iloc[int(r["pos"])]
        assert r["src"] == k - 1
        assert r["target2"] == (x.ub[k - 1] if p["dir"] == 1 else x.lb[k - 1])
        assert np.isnan(r["target1"]) or r["target1"] == x.mid[k - 1]


def test_halves_reconcile_with_positions(eurusd_1h):
    _, f = run.run_pair("EURUSD", "1h", "F", UNTIL, None, prep=eurusd_1h)
    p, h = f["positions"], f["halves"]
    assert len(h) == 2 * len(p)
    by = h.groupby("pos")
    assert np.allclose(by["net"].sum().to_numpy(), p["net"].to_numpy(), atol=1e-9)
    assert np.allclose(by["R"].sum().to_numpy(), p["R"].to_numpy(), atol=1e-12)
    assert (p["entry_bar"] == p["sig"] + 1).all()
    assert (p["sig"] >= 300).all()                          # warm-up


def test_unfiltered_run_has_no_e4(eurusd_1h):
    _, f = run.run_pair("EURUSD", "1h", "U", UNTIL, None, prep=eurusd_1h)
    assert (f["halves"]["reason"] != core.E4).all()
    assert (f["positions"]["adx"] >= 25).any()


def test_lookahead_fixture_runs_stop(eurusd_1h):
    """A run whose log shows a fill on its signal bar, or a target from the current bar, is stopped."""
    _, f = run.run_pair("EURUSD", "1h", "F", UNTIL, None, prep=eurusd_1h)
    bad = dict(f)
    sg = f["signals"].copy()
    sg.loc[sg.index[5], "fill_t"] = eurusd_1h.inputs.t0[int(sg.loc[sg.index[5], "t"])]
    bad["signals"] = sg
    with pytest.raises(indicators.LookaheadError, match="fill comes before"):
        run.check(bad, eurusd_1h.inputs)
    bad = dict(f)
    lv = f["levels"].copy()
    lv.loc[lv.index[7], "src"] = lv.loc[lv.index[7], "k"]
    bad["levels"] = lv
    with pytest.raises(indicators.LookaheadError, match="target level inside bar k"):
        run.check(bad, eurusd_1h.inputs)


def test_illegal_transitions_stop_the_run(eurusd_1h):
    _, f = run.run_pair("EURUSD", "1h", "F", UNTIL, None, prep=eurusd_1h)
    tr = f["transitions"].copy()
    i = tr.index[tr["event"] == core.EV_T1][0]
    tr.loc[i, "half"] = core.HALF_B                          # half B closed by target 1
    with pytest.raises(legality.IllegalTransition):
        legality.check(tr)
    tr = f["transitions"].copy()
    rows = tr.index[(tr["pos"] == 3) & tr["stop"].notna()]
    tr.loc[rows[-1], "stop"] += 0.0001                       # a moved stop
    with pytest.raises(legality.IllegalTransition, match="moved"):
        legality.check(tr)
    tr = f["transitions"].copy()
    i = tr.index[tr["event"] == core.EV_ENTRY][3]
    tr = pd.concat([tr.loc[:i], tr.loc[[i]], tr.loc[i + 1:]]).reset_index(drop=True)   # an entry while open
    with pytest.raises(legality.IllegalTransition):
        legality.check(tr)
