"""Spec market-data: bar loading, quality gate, usable history, conversion and swaps."""

import shutil

import numpy as np
import pandas as pd
import pytest

from engine import bars
from engine.bars import H4_MS, ms


# --- Instruments and bar files ---------------------------------------------------------------

def test_4h_files_are_aligned():
    """The 24 4h files: 18,712 rows each, identical timestamps, 2014-09-01 01:00 to 2026-09-02 01:00 UTC."""
    ref = None
    for pair in bars.PAIRS:
        for side in ("Bid", "Ask"):
            t = bars.read_raw(pair, "4h", side)["t"].to_numpy()
            assert len(t) == 18_712, (pair, side)
            if ref is None:
                ref = t
            assert np.array_equal(t, ref), (pair, side)
    assert ref[0] == ms("2014-09-01 01:00") and ref[-1] == ms("2026-09-02 01:00")


def test_missing_file_names_the_path(tmp_path):
    for tf, side in (("4h", "Bid"), ("4h", "Ask"), ("1d", "Bid"), ("5m", "Bid"), ("5m", "Ask")):
        shutil.copy(bars.raw_path("EURUSD", tf, side), tmp_path)
    gone = bars.raw_path("EURUSD", "5m", "Ask", tmp_path)
    gone.unlink()
    with pytest.raises(FileNotFoundError, match="5 Mins_Ask"):
        bars.load_pair("EURUSD", tmp_path)


# --- Usable history ----------------------------------------------------------------------------

def test_last_bar_used_opens_2026_09_01_21h():
    h4 = bars.load_4h("EURUSD")
    assert len(h4) == 18_711
    assert h4.t[-1] == ms("2026-09-01 21:00")
    assert h4.t[300] == ms("2014-11-10 02:00")


# --- Daily close time and 5-minute membership ------------------------------------------------

def test_friday_daily_bar_closes_at_sunday_open():
    d = bars.load_daily("EURUSD")
    thu = np.where(d.t_open == ms("2024-03-07 22:00"))[0][0]       # Thursday 17:00 New York (EST)
    assert d.t_open[thu + 1] == ms("2024-03-10 21:00")               # Sunday 17:00 New York (EDT)
    assert d.t_close[thu] == ms("2024-03-10 21:00")
    assert d.t_close[-1] == d.t_open[-1] + 24 * 3_600_000


def test_daily_close_times_toy():
    t = np.array([0, 10, 25], dtype="int64")
    assert bars.daily_close_times(t).tolist() == [10, 25, 25 + 86_400_000]


def test_5m_ranges_toy():
    t4 = np.array([0, H4_MS, 3 * H4_MS], dtype="int64")
    t5 = np.array([0, 5, H4_MS - 1, H4_MS, 2 * H4_MS, 3 * H4_MS + 7], dtype="int64")
    start, end = bars.m5_ranges(t4, t5)
    assert start.tolist() == [0, 3, 5] and end.tolist() == [3, 4, 6]  # 2*H4_MS sits in a gap: no 4h bar


def test_every_5m_bar_in_range_belongs_to_its_4h_bar():
    p = bars.load_pair("EURUSD")
    for t in (0, 300, 9_000, len(p.h4) - 1):
        rows = p.m5.t[p.m5_start[t]:p.m5_end[t]]
        assert len(rows) > 0
        assert (rows >= p.h4.t[t]).all() and (rows < p.h4.t[t] + H4_MS).all()


# --- USD conversion ----------------------------------------------------------------------------

def test_jpy_quoted_pair():
    """100,000 JPY gross at a USDJPY mid of 150.0 is 666.67 USD."""
    v = bars.v_from_mid("inv", np.array([150.0]))[0]
    assert round(100_000 * v, 2) == 666.67


@pytest.mark.parametrize("pair,conv,rule", [("USDCAD", "USDCAD", "inv"), ("USDCHF", "USDCHF", "inv"),
                                            ("EURGBP", "GBPUSD", "mid"), ("EURJPY", "USDJPY", "inv"),
                                            ("EURUSD", None, "one")])
def test_conversion_hand_case(pair, conv, rule):
    h4 = bars.load_4h(pair)
    v = bars.conversion(pair, h4)
    t = 10_000
    if conv is None:
        assert v.v_close[t] == 1.0 and v.v_open[t] == 1.0
        return
    cb = bars.load_4h(conv)
    mid_c = (cb.c[t] + cb.ca[t]) / 2
    mid_o = (cb.o[t] + cb.oa[t]) / 2
    exp_c, exp_o = (1 / mid_c, 1 / mid_o) if rule == "inv" else (mid_c, mid_o)
    assert v.v_close[t] == exp_c and v.v_open[t] == exp_o


def test_conversion_at_instants():
    t = np.array([0, H4_MS, 3 * H4_MS], dtype="int64")
    v = bars.Conversion(np.array([1.0, 2.0, 3.0]), np.array([0.0, 0.0, 0.0]), t)
    # Inside bar 1, at bar 1's open, in the gap after bar 1, before the first bar.
    assert v.at([H4_MS + 5, H4_MS, 2 * H4_MS + 1, -10]).tolist() == [2.0, 2.0, 2.0, 1.0]


# --- Data-quality gate -------------------------------------------------------------------------

def _write_fixture(raw_dir, pair="EURUSD", bad_5m_high=False, neg_spread=False):
    """Five tiny, clean raw files for one pair; optionally one 5m bid bar with low above open."""
    from engine.bars import raw_path
    t4 = pd.date_range("2020-01-06 01:00", periods=4, freq="4h", tz="UTC")
    t1 = pd.date_range("2020-01-01 22:00", periods=3, freq="1D", tz="UTC")
    t5 = pd.date_range("2020-01-06 01:00", periods=6, freq="5min", tz="UTC")
    def frame(ts, shift=0.0):
        n = len(ts)
        return pd.DataFrame({"timestamp": ts, "open": 1.1 + shift, "high": np.full(n, 1.2 + shift),
                             "low": np.full(n, 1.0 + shift), "close": np.full(n, 1.15 + shift), "volume": 1.0})
    for tf, ts in (("4h", t4), ("1d", t1), ("5m", t5)):
        for side, shift in (("Bid", 0.0), ("Ask", 0.0001)):
            if tf == "1d" and side == "Ask":
                continue
            df = frame(ts, shift)
            if tf == "5m" and side == "Bid" and bad_5m_high:
                df.loc[2, "low"] = 1.12
            if tf == "5m" and side == "Ask" and neg_spread:
                df.loc[3, "close"] = 1.149
            df.to_parquet(raw_path(pair, tf, side, raw_dir))
    return t5


def test_quality_clean_fixture_passes(tmp_path):
    from engine import quality
    _write_fixture(tmp_path)
    rep = quality.check_pair("EURUSD", tmp_path, exceptions=(set(), set()))
    assert rep.ok and len(rep.files) == 5 and not rep.accepted


def test_known_defect_excused(tmp_path):
    from engine import quality
    t5 = _write_fixture(tmp_path, bad_5m_high=True, neg_spread=True)
    t_bad, t_neg = int(t5[2].value // 1_000_000), int(t5[3].value // 1_000_000)
    ohlc = {("EURUSD", "5m", "bid", t_bad, 1.1, 1.2, 1.12, 1.15)}
    spread = {("EURUSD", "5m", t_neg, 1.15, 1.149)}
    rep = quality.check_pair("EURUSD", tmp_path, exceptions=(ohlc, spread))
    assert rep.ok
    assert [(a["t"], a["check"]) for a in rep.accepted] == [(t_bad, quality.LOW_RULE),
                                                            (t_neg, "ask close < bid close")]


def test_new_defect_stops_the_run(tmp_path, monkeypatch):
    from engine import quality
    _write_fixture(tmp_path, bad_5m_high=True)
    # A listed exception with a different close is not an exact match.
    monkeypatch.setattr(quality, "load_exceptions",
                        lambda: ({("EURUSD", "5m", "bid", 0, 1.1, 1.2, 1.13, 1.15)}, set()))
    with pytest.raises(quality.QualityError, match=r"EURUSD.*5 Mins_Bid.*2020-01-06 01:10:00\+00:00.*low>min"):
        quality.gate("EURUSD", tmp_path)


def test_real_gate_lists_the_five_flat_4h_bars():
    from engine import quality
    ex = quality.load_exceptions()
    flat = {p: len({f["t"] for f in quality.check_pair(p, exceptions=ex).flat}) for p in ("NZDJPY", "NZDUSD", "USDCHF")}
    assert flat == {"NZDJPY": 2, "NZDUSD": 1, "USDCHF": 2}
