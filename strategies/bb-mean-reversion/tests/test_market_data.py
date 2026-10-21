"""Spec market-data: data-quality gate, bar loading, usable history, 5-minute membership, conversion."""

import shutil

import numpy as np
import pandas as pd
import pytest

from engine import bars, quality
from engine.bars import HOUR_MS, ms

# --- Data-quality gate -------------------------------------------------------------------------


def _write_fixture(raw_dir, pair="EURUSD", tf="15m", bad_low=False, neg_spread=False):
    """Two tiny, clean raw files (bid and ask) for one pair and timeframe; optionally one bid bar
    with its low above its open, and one bar with the ask close below the bid close."""
    ts = pd.date_range("2020-01-06 01:00", periods=6, freq="15min", tz="UTC")

    def frame(shift):
        n = len(ts)
        return pd.DataFrame({"timestamp": ts, "open": 1.1 + shift, "high": np.full(n, 1.2 + shift),
                             "low": np.full(n, 1.0 + shift), "close": np.full(n, 1.15 + shift), "volume": 1.0})
    for side, shift in (("Bid", 0.0), ("Ask", 0.0001)):
        df = frame(shift)
        if side == "Bid" and bad_low:
            df.loc[2, "low"] = 1.12
        if side == "Ask" and neg_spread:
            df.loc[3, "close"] = 1.149
        df.to_parquet(bars.raw_path(pair, tf, side, raw_dir))
    return ts


def test_quality_clean_fixture_passes(tmp_path):
    _write_fixture(tmp_path)
    rep = quality.check("EURUSD", "15m", tmp_path, exceptions=(set(), set()))
    assert rep.ok and len(rep.files) == 2 and not rep.accepted


def test_known_defect_excused(tmp_path):
    ts = _write_fixture(tmp_path, bad_low=True, neg_spread=True)
    t_bad, t_neg = int(ts[2].value // 1_000_000), int(ts[3].value // 1_000_000)
    ohlc = {("EURUSD", "15m", "bid", t_bad, 1.1, 1.2, 1.12, 1.15)}
    spread = {("EURUSD", "15m", t_neg, 1.15, 1.149)}
    rep = quality.check("EURUSD", "15m", tmp_path, exceptions=(ohlc, spread))
    assert rep.ok
    assert sorted((a["t"], a["check"]) for a in rep.accepted) == [(t_bad, quality.LOW_RULE),
                                                                  (t_neg, "ask close < bid close")]
    assert "Accepted exceptions (2)" in rep.markdown()


def test_new_defect_stops_the_run(tmp_path, monkeypatch):
    _write_fixture(tmp_path, bad_low=True)
    # A listed exception with a different low is not an exact match.
    monkeypatch.setattr(quality, "load_exceptions",
                        lambda: ({("EURUSD", "15m", "bid", 0, 1.1, 1.2, 1.13, 1.15)}, set()))
    with pytest.raises(quality.QualityError,
                       match=r"EURUSD 15m.*15 Mins_Bid.*2020-01-06 01:30:00\+00:00.*low>min"):
        quality.gate("EURUSD", "15m", tmp_path)


def test_timeframe_labels_match_the_defect_csvs():
    labels = set(pd.read_csv(quality.OHLC_DEFECTS)["timeframe"]) | set(pd.read_csv(quality.SPREAD_DEFECTS)["timeframe"])
    assert {"5m", "15m", "1H", "4H"} <= labels
    assert set(quality.TF_LABEL.values()) == {"5m", "15m", "1H", "4H"}


def test_gate_reports_written_for_every_pair_and_timeframe():
    names = {p.name for p in quality.OUT.glob("*.md")}
    assert names == {f"{p}_{tf}.md" for p in bars.PAIRS for tf in bars.TIMEFRAMES}
    assert all("Result: **PASS**" in (quality.OUT / n).read_text() for n in names)


# --- Instruments and bar files ---------------------------------------------------------------

ROWS = {"5m": 897_900, "15m": 299_300, "1h": 74_825, "4h": 18_712}


@pytest.mark.parametrize("tf", bars.TIMEFRAMES)
def test_files_of_one_timeframe_are_aligned(tf):
    """The 24 files of one timeframe have identical timestamps and the spec's row count."""
    ref = None
    for pair in bars.PAIRS:
        for side in ("Bid", "Ask"):
            t = bars.read_raw(pair, tf, side)["t"].to_numpy()
            assert len(t) == ROWS[tf], (pair, side)
            if ref is None:
                ref = t
            assert np.array_equal(t, ref), (pair, side)


@pytest.mark.parametrize("tf,first", [("5m", "2014-09-01 03:00"), ("15m", "2014-09-01 03:00"),
                                      ("1h", "2014-09-01 03:00"), ("4h", "2014-09-01 01:00")])
def test_start_of_the_files(tf, first):
    assert bars.read_raw("EURUSD", tf, "Bid")["t"].iloc[0] == ms(first)


def test_missing_file_names_the_path(tmp_path):
    for tf in ("1h", "5m"):
        for side in ("Bid", "Ask"):
            shutil.copy(bars.raw_path("EURUSD", tf, side), tmp_path)
    bars.raw_path("EURUSD", "5m", "Ask", tmp_path).unlink()
    with pytest.raises(FileNotFoundError, match="EURUSD 5m.*5 Mins_Ask"):
        bars.load_pair("EURUSD", "1h", tmp_path)


# --- Usable history ----------------------------------------------------------------------------

@pytest.mark.parametrize("tf,n,last,bar300", [
    ("5m", 897_900, "2026-09-02 02:55", "2014-09-02 04:00"),
    ("15m", 299_300, "2026-09-02 02:45", "2014-09-04 06:00"),
    ("1h", 74_825, "2026-09-02 02:00", "2014-09-17 15:00"),
    ("4h", 18_711, "2026-09-01 21:00", "2014-11-10 02:00"),
])
def test_last_bar_and_bar_300(tf, n, last, bar300):
    """Last bar on 4h: the incomplete 2026-09-02 01:00 row is dropped; the others keep their last row."""
    p = bars.load_pair("EURUSD", tf)
    assert len(p.bars) == n
    assert p.bars.t[-1] == ms(last)
    assert p.bars.t[300] == ms(bar300)


def test_last_bar_rule_toy():
    five = bars.M5_MS
    assert bars.last_bar_kept(0, 4 * HOUR_MS, 4 * HOUR_MS - five)
    assert not bars.last_bar_kept(0, 4 * HOUR_MS, 4 * HOUR_MS - 2 * five)


# --- 5-minute membership -------------------------------------------------------------------

def test_5m_ranges_toy():
    t = np.array([0, HOUR_MS, 3 * HOUR_MS], dtype="int64")
    t5 = np.array([0, 5, HOUR_MS - 1, HOUR_MS, 2 * HOUR_MS, 3 * HOUR_MS + 7], dtype="int64")
    start, end = bars.m5_ranges(t, t5, HOUR_MS)
    assert start.tolist() == [0, 3, 5] and end.tolist() == [3, 4, 6]  # 2 h sits in a gap: no traded bar


@pytest.mark.parametrize("tf,count,at", [("15m", 3, "2021-03-10 14:15"), ("1h", 12, "2021-03-10 14:00"),
                                         ("4h", 48, "2021-03-10 14:00")])
def test_intrabar_mapping(tf, count, at):
    """The 5-minute bars of one 15m, 1h and 4h bar are exactly the 3, 12 and 48 whose open falls inside it."""
    p = bars.load_pair("EURUSD", tf)
    k = int(np.searchsorted(p.bars.t, ms(at)))
    assert p.bars.t[k] == ms(at)
    rows = p.m5.t[p.m5_start[k]:p.m5_end[k]]
    assert len(rows) == count
    inside = (p.m5.t >= p.bars.t[k]) & (p.m5.t < p.bars.t[k] + bars.bar_ms(tf))
    assert np.array_equal(rows, p.m5.t[inside])


def test_every_5m_bar_belongs_to_its_traded_bar():
    for tf in ("15m", "1h", "4h"):
        p = bars.load_pair("EURUSD", tf)
        assert p.m5_start[0] == 0 or tf == "4h"
        assert (p.m5_start[1:] == p.m5_end[:-1]).all()                    # contiguous, no 5m bar used twice
        for k in (300, 9_000, len(p.bars) - 1):
            rows = p.m5.t[p.m5_start[k]:p.m5_end[k]]
            assert len(rows) > 0
            assert (rows >= p.bars.t[k]).all() and (rows < p.bars.t[k] + bars.bar_ms(tf)).all()


def test_5m_run_maps_each_bar_to_itself():
    p = bars.load_pair("EURUSD", "5m")
    assert p.m5 is p.bars
    assert np.array_equal(p.m5_start, np.arange(len(p.bars))) and np.array_equal(p.m5_end, p.m5_start + 1)


# --- USD conversion ----------------------------------------------------------------------------

def test_jpy_quoted_pair():
    """An EURJPY half's 100,000 JPY gross at a USDJPY mid of 150.0 is 666.67 USD."""
    v = bars.v_from_mid("inv", np.array([150.0]))[0]
    assert round(100_000 * v, 2) == 666.67


@pytest.mark.parametrize("pair,conv,rule,tf", [("USDCAD", "USDCAD", "inv", "1h"), ("USDCHF", "USDCHF", "inv", "15m"),
                                               ("EURGBP", "GBPUSD", "mid", "4h"), ("EURJPY", "USDJPY", "inv", "5m"),
                                               ("EURUSD", None, "one", "1h")])
def test_conversion_hand_case(pair, conv, rule, tf):
    """V at the close and at the open from the conversion pair's mid on the same timeframe."""
    p = bars.load_bars(pair, tf)
    v = bars.conversion(pair, tf, p)
    t = 10_000
    if conv is None:
        assert v.v_close[t] == 1.0 and v.v_open[t] == 1.0
        return
    cb = bars.load_bars(conv, tf)
    mid_c = (cb.c[t] + cb.ca[t]) / 2
    mid_o = (cb.o[t] + cb.oa[t]) / 2
    exp_c, exp_o = (1 / mid_c, 1 / mid_o) if rule == "inv" else (mid_c, mid_o)
    assert v.v_close[t] == exp_c and v.v_open[t] == exp_o


def test_conversion_hand_values():
    """One worked number per quote currency: a 0.01 move on 100,000 units."""
    gross_quote = 100_000 * 0.01
    assert gross_quote * bars.v_from_mid("inv", np.array([1.25]))[0] == pytest.approx(800.0)        # CAD at USDCAD 1.25
    assert gross_quote * bars.v_from_mid("inv", np.array([0.80]))[0] == pytest.approx(1250.0)       # CHF at USDCHF 0.80
    assert gross_quote * bars.v_from_mid("mid", np.array([1.30]))[0] == pytest.approx(1300.0)       # GBP at GBPUSD 1.30


def test_conversion_at_instants():
    t = np.array([0, HOUR_MS, 3 * HOUR_MS], dtype="int64")
    v = bars.Conversion(np.array([1.0, 2.0, 3.0]), np.array([0.0, 0.0, 0.0]), t)
    # Inside bar 1, at bar 1's open, in the gap after bar 1, before the first bar.
    assert v.at([HOUR_MS + 5, HOUR_MS, 2 * HOUR_MS + 1, -10]).tolist() == [2.0, 2.0, 2.0, 1.0]


def test_conversion_follows_the_last_bar_rule():
    p = bars.load_pair("EURJPY", "4h")
    v = bars.conversion("EURJPY", "4h", p.bars)
    assert len(v.v_close) == len(p.bars) == 18_711
