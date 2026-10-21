"""Spec jforex-validation: log parsing, parity checks and the 4h JForex-grid rebuild."""

import numpy as np
import pandas as pd
import pytest

from engine import bars, jforex_grid, validate

LOG = """some tester noise
RUN_HEADER,strategy=BbMeanReversionAdx,instrument=EUR/USD,period=Hourly,adxFilterOn=true
BAR,t=1000,o=1.1,h=1.2,l=1.0,c=1.15,state=FLAT
BAR,t=1000,o=1.1,h=1.2,l=1.0,c=1.15,state=FLAT
SIGNAL,t=1000,dir=-1,adx=17.5
SKIP,t=1000,kind=SIZE_ZERO,dir=-1,u=0.0
HALF_CLOSED,t=5000,pos=1,half=A,reason=E2_TARGET1,price=1.14,by_tp=true
RUN_SUMMARY,strategy=BbMeanReversionAdx,bars=1
BAR,t=9999,o=1,h=1,l=1,c=1
"""


def test_parse_log(tmp_path):
    p = tmp_path / "x.log"
    p.write_text(LOG)
    jf = validate.parse_log(p)
    assert len(jf["BAR"]) == 1                                   # duplicate line dropped, lines after the summary ignored
    assert jf["SIGNAL"]["dir"].iloc[0] == -1 and jf["SIGNAL"]["adx"].iloc[0] == 17.5
    assert jf["HALF_CLOSED"]["half"].iloc[0] == "A" and bool(jf["HALF_CLOSED"]["by_tp"].iloc[0])
    assert bool(jf["RUN_HEADER"]["adxFilterOn"].iloc[0])
    sig = validate.jforex_signals(jf)
    assert sig.values.tolist() == [[1000, "SKIP", -1]]


def test_missing_summary(tmp_path):
    p = tmp_path / "x.log"
    p.write_text(LOG.split("RUN_SUMMARY")[0])
    with pytest.raises(validate.IncompleteRun):
        validate.parse_log(p)


def test_signal_divergence_is_reported():
    a = pd.DataFrame({"t": [1, 2, 3], "decision": ["ENTER"] * 3, "dir": [1, -1, 1]})
    b = pd.DataFrame({"t": [1, 2, 4], "decision": ["ENTER"] * 3, "dir": [1, -1, 1]})
    ck = validate.check_signals(a, b)
    assert not ck.passed and ck.summary["same_before_divergence"] == 2
    assert ck.summary["first_divergence"]["jforex"] == (3, "ENTER", 1)
    assert validate.check_signals(a, a.copy()).passed


def test_bars_check_lists_mismatches():
    t = np.array([0, 10, 20], dtype="int64")
    py = {"o": np.array([1.0, 1.0, 1.0]), "h": np.array([2.0, 2.0, 2.0]), "l": np.array([0.5] * 3),
          "c": np.array([1.5] * 3)}
    jf = pd.DataFrame({"t": [0, 10, 20], "o": [1.0, 1.0, 1.0], "h": [2.0, 2.0, 2.1], "l": [0.5] * 3, "c": [1.5] * 3})
    ck = validate.check_bars(jf, t, py)
    assert ck.summary["matching"] == 2 and not ck.passed
    assert ck.details[0]["t"] == 20 and ck.details[0]["problem"] == "prices differ"


def test_4h_rebuild_on_utc_boundaries():
    """JForex-grid mode: 4h bars open on 00:00, 04:00, ..., 20:00 UTC and aggregate their 48 5-minute bars."""
    b, m5 = jforex_grid.traded_bars("EURUSD", "4h")
    hours = pd.to_datetime(b.t, unit="ms", utc=True).hour
    assert set(hours) <= {0, 4, 8, 12, 16, 20}
    k = int(np.searchsorted(b.t, bars.ms("2020-03-11 08:00")))
    rows = (m5.t >= b.t[k]) & (m5.t < b.t[k] + 4 * 3_600_000)
    assert rows.sum() == 48
    assert b.o[k] == m5.o[rows][0] and b.c[k] == m5.c[rows][-1]
    assert b.h[k] == m5.h[rows].max() and b.la[k] == m5.la[rows].min()


def test_validation_grid_is_data_raw_below_4h():
    for tf in ("5m", "15m", "1h"):
        b, _ = jforex_grid.traded_bars("EURUSD", tf)
        assert np.array_equal(b.t, bars.load_bars("EURUSD", tf).t)


def test_patch_follows_jforex():
    b, _ = jforex_grid.traded_bars("EURUSD", "1h")
    t = int(b.t[1000])
    pb = jforex_grid.patch_bars(b, {t: (1, 2, 0.5, 1.5, 1.1, 2.1, 0.6, 1.6)})
    assert pb.o[1000] == 1 and pb.ca[1000] == 1.6 and pb.o[999] == b.o[999]


def test_validation_run_starts_fresh_at_the_window():
    prep, start_bar = jforex_grid.prepare("EURUSD", "1h", "2019-01-01 00:00", "2019-03-31 23:59")
    assert prep.inputs.t0[start_bar] >= bars.ms("2019-01-01 00:00") > prep.inputs.t0[start_bar - 1]
    assert prep.inputs.t0[-1] <= bars.ms("2019-03-31 23:59")
    assert jforex_grid.params(start_bar).equity0 == 50_000.0
