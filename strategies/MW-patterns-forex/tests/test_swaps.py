"""Tests for engine/swaps.py (task 3.3, spec market-data)."""

import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine.swaps import build_table, policy_rates, read_probe, rollover_times, session_date

ROOT = Path(__file__).resolve().parents[1]
RATES = ROOT / "data" / "rates" / "WS_CBPOL_csv_flat.zip"
SPIKE = ROOT / "data" / "spike" / "swaps" / "2023-03"
needs_rates = pytest.mark.skipif(not RATES.exists(), reason="BIS file not downloaded")
needs_spike = pytest.mark.skipif(not SPIKE.exists(), reason="swap spike output not present")


def ms(ts, tz):
    return pd.Timestamp(ts, tz=tz).value // 1_000_000


def test_session_date():
    s = session_date([ms("2019-01-15 16:59", "America/New_York"), ms("2019-01-15 17:00", "America/New_York"),
                      ms("2019-01-15 17:01", "America/New_York")])
    assert list(s.strftime("%Y-%m-%d")) == ["2019-01-15", "2019-01-15", "2019-01-16"]


def test_rollover_times_17h_new_york_for_all_pairs():
    sessions = pd.DatetimeIndex(["2019-01-15", "2019-07-16"])
    for pair in ("USDJPY", "NZDUSD", "NZDJPY"):
        r = rollover_times(pair, sessions)
        assert [pd.Timestamp(x, unit="ms").strftime("%H:%M") for x in r] == ["22:00", "21:00"]
        assert list(session_date(r).strftime("%Y-%m-%d")) == ["2019-01-15", "2019-07-16"]


@needs_rates
def test_policy_rates_and_jpy_fill():
    r = policy_rates(RATES)
    assert r.loc["2015-06-10", "JPY"] == 0.05
    assert r.loc["2016-03-01", "JPY"] == -0.10
    assert r.loc["2017-01-10", "JPY"] == -0.10  # BIS from 2016-09-21
    assert r.loc["2014-10-15", "USD"] == 0.125 and r.loc["2023-03-15", "USD"] == 4.625
    assert not r.loc["2013-06-01":"2026-09-30"].isna().any().any()


@needs_spike
def test_markup_and_triple_from_usdjpy_spike(tmp_path):
    (tmp_path / "USDJPY").mkdir()
    for side in ("LONG", "SHORT"):
        shutil.copy(SPIKE / f"USDJPY_{side}_swaps.csv", tmp_path / "USDJPY")
    p = read_probe("USDJPY", tmp_path)
    assert p.triple_weekday == 2  # Wednesday
    assert abs(p.markup_pct - 0.473) < 0.005
    assert p.rollovers == 23


def test_build_table_values():
    # two Tuesday/Wednesday sessions of 15-minute bars around the 17:00 New York rollover
    t = pd.date_range(pd.Timestamp("2019-01-15 16:00", tz="America/New_York"),
                      pd.Timestamp("2019-01-16 17:00", tz="America/New_York"), freq="15min", inclusive="left")
    bars = pd.DataFrame({"time_ms": t.tz_convert("UTC").as_unit("ms").asi8, "bid_close": 100 + np.arange(len(t)) * 0.01})
    rates = pd.DataFrame({"USD": 2.0, "JPY": -0.1}, index=pd.date_range("2019-01-01", "2019-01-31"))

    class Probe:
        markup_pct, triple_weekday = 0.5, 2

    tab = build_table("USDJPY", bars, rates, Probe)
    assert list(tab["session"]) == ["2019-01-15", "2019-01-16"]
    assert list(tab["days"]) == [1, 3]  # the Wednesday session is the triple
    row = tab.iloc[0]
    assert row["ref_bid"] == bars["bid_close"].iloc[3]  # bar 16:45-17:00
    s_long = (2.0 + 0.1 - 0.5) / 100 / 365
    assert row["long_pips"] == pytest.approx(s_long * row["ref_bid"] / 0.01, rel=1e-12)
    assert row["short_pips"] == pytest.approx((-0.1 - 2.0 - 0.5) / 100 / 365 * row["ref_bid"] / 0.01, rel=1e-12)


def test_no_rollover_on_sunday_sessions():
    # Friday afternoon to Monday morning: sessions Friday and Monday only (the Sunday 17:00 bar starts Monday's)
    t = pd.date_range(pd.Timestamp("2019-01-18 12:00", tz="America/New_York"),
                      pd.Timestamp("2019-01-21 12:00", tz="America/New_York"), freq="15min", inclusive="left")
    t = t[~(((t.dayofweek == 4) & (t.hour >= 17)) | (t.dayofweek == 5) | ((t.dayofweek == 6) & (t.hour < 17)))]
    bars = pd.DataFrame({"time_ms": t.tz_convert("UTC").as_unit("ms").asi8, "bid_close": 100.0})
    rates = pd.DataFrame({"USD": 2.0, "JPY": -0.1}, index=pd.date_range("2019-01-01", "2019-01-31"))

    class Probe:
        markup_pct, triple_weekday = 0.5, 2

    tab = build_table("USDJPY", bars, rates, Probe)
    assert list(tab["session"]) == ["2019-01-18", "2019-01-21"]
