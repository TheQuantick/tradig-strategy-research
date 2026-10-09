"""Tests for engine/quality.py (task 3.2, spec market-data)."""

from engine.quality import check
from test_bars import frame


def test_clean_week_passes():
    df = frame("2019-01-14 17:00", "2019-01-21 17:00")
    rep = check(df, "TEST")
    assert rep.passed, rep.failures


def test_weekend_gap_passes():
    df = frame("2019-01-18 13:00", "2019-01-20 20:00")
    from engine.bars import is_weekend
    rep = check(df[~is_weekend(df["time_ms"])].reset_index(drop=True), "TEST")
    assert rep.passed, rep.failures


def test_crossed_quotes_fail():
    df = frame("2019-01-14 17:00", "2019-01-15 17:00")
    df.loc[10, "ask_close"] = df.loc[10, "bid_close"] - 0.001
    df.loc[10, "ask_low"] = df.loc[10, "ask_close"]
    rep = check(df, "TEST")
    assert rep.failures == [f for f in rep.failures if "ask close below bid close at 1 bars" in f] and rep.failures


def test_midweek_gap_fails():
    df = frame("2019-01-15 17:00", "2019-01-17 17:00")  # Tuesday 17:00 to Thursday 17:00
    import pandas as pd
    ny = pd.to_datetime(df["time_ms"], unit="ms", utc=True).dt.tz_convert("America/New_York")
    gap = (ny.dt.day == 16) & (ny.dt.hour >= 6) & (ny.dt.hour < 12)  # six hours on Wednesday
    rep = check(df[~gap].reset_index(drop=True), "TEST")
    assert not rep.passed and "gap of 6.00 h" in rep.failures[0]


def test_christmas_closure_passes():
    df = frame("2019-12-24 13:00", "2019-12-26 17:00")
    import pandas as pd
    ny = pd.to_datetime(df["time_ms"], unit="ms", utc=True).dt.tz_convert("America/New_York")
    closed = (ny.dt.day == 25) & (ny.dt.hour >= 3) & (ny.dt.hour < 17)
    rep = check(df[~closed].reset_index(drop=True), "TEST")
    assert rep.passed, rep.failures


def test_ohlc_consistency_fails():
    df = frame("2019-01-14 17:00", "2019-01-14 19:00")
    df.loc[2, "bid_high"] = df.loc[2, "bid_close"] - 0.01
    rep = check(df, "TEST")
    assert any("bid high below" in f for f in rep.failures)


def test_listed_exception_accepted_only_for_its_bar_and_check():
    import pandas as pd
    df = frame("2019-01-14 17:00", "2019-01-15 17:00")
    for i in (10, 20):
        df.loc[i, "ask_close"] = df.loc[i, "bid_close"] - 0.001
        df.loc[i, "ask_low"] = df.loc[i, "ask_close"]
    t10 = pd.Timestamp(int(df.loc[10, "time_ms"]), unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M UTC")
    rep = check(df, "TEST", frozenset({("TEST", t10, "ask close below bid close")}))
    assert len(rep.accepted) == 1 and not rep.passed and "at 1 bars" in rep.failures[0]
