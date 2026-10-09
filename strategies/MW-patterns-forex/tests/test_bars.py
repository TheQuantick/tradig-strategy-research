"""Tests for engine/bars.py (task 5.1, spec market-data)."""

import json

import numpy as np
import pandas as pd
import pytest

from engine.bars import (
    COLUMNS, BarSourceError, aggregate, filter_15m, is_weekend, load_15m, sha256,
)

NY = "America/New_York"


def frame(start_ny: str, end_ny: str, volume=1.0) -> pd.DataFrame:
    """Every 15-minute bar in [start, end) New York, with prices rising by 0.01 per bar."""
    idx = pd.date_range(pd.Timestamp(start_ny, tz=NY), pd.Timestamp(end_ny, tz=NY), freq="15min", inclusive="left")
    n = len(idx)
    p = 100 + 0.01 * np.arange(n)
    df = pd.DataFrame({"time_ms": idx.tz_convert("UTC").as_unit("ms").asi8})
    for s, d in (("bid", 0.0), ("ask", 0.02)):
        df[f"{s}_open"] = p + d
        df[f"{s}_high"] = p + d + 0.005
        df[f"{s}_low"] = p + d - 0.005
        df[f"{s}_close"] = p + d + 0.001
        df[f"{s}_volume"] = volume
    return df[COLUMNS]


def ny_starts(df):
    return [t.strftime("%a %H:%M") for t in pd.to_datetime(df["time_ms"], unit="ms", utc=True).dt.tz_convert(NY)]


def test_normal_tuesday_six_4h_bars():
    df = filter_15m(frame("2019-01-14 17:00", "2019-01-15 17:00"))  # the Tuesday trading day
    out = aggregate(df, "4h")
    assert ny_starts(out) == ["Mon 17:00", "Mon 21:00", "Tue 01:00", "Tue 05:00", "Tue 09:00", "Tue 13:00"]
    first = df.iloc[:16]
    assert out.loc[0, "bid_open"] == first.bid_open.iloc[0]
    assert out.loc[0, "bid_high"] == first.bid_high.max()
    assert out.loc[0, "bid_low"] == first.bid_low.min()
    assert out.loc[0, "ask_close"] == first.ask_close.iloc[-1]
    assert out.loc[0, "bid_volume"] == 16


def test_1h_and_1d_boundaries():
    df = filter_15m(frame("2019-01-14 17:00", "2019-01-16 17:00"))
    assert len(aggregate(df, "1h")) == 48
    d = aggregate(df, "1d")
    assert ny_starts(d) == ["Mon 17:00", "Tue 17:00"]
    assert (d["bid_volume"] == 96).all()


def test_sunday_open_no_stub():
    # Friday afternoon, the weekend, and the Sunday 17:00 open
    df = filter_15m(frame("2019-01-18 13:00", "2019-01-20 23:00"))
    out = aggregate(df, "4h")
    assert ny_starts(out) == ["Fri 13:00", "Sun 17:00", "Sun 21:00"]
    sunday = out.iloc[1]
    assert sunday["bid_volume"] == 16  # a full four hours, no short stub bar


def test_weekend_bars_dropped():
    df = frame("2019-01-18 16:00", "2019-01-20 18:00")
    wk = is_weekend(df["time_ms"])
    ny = pd.to_datetime(df["time_ms"], unit="ms", utc=True).dt.tz_convert(NY)
    assert not wk[(ny.dt.dayofweek == 4) & (ny.dt.hour == 16)].any()
    assert wk[(ny.dt.dayofweek == 5) & (ny.dt.hour == 10)].all()  # Saturday 10:00
    assert not wk[(ny.dt.dayofweek == 6) & (ny.dt.hour == 17)].any()
    assert len(filter_15m(df)) == 4 + 4  # Friday 16:00-17:00 and Sunday 17:00-18:00


def test_holiday_flat_bar_dropped():
    df = frame("2019-12-24 17:00", "2019-12-25 17:00")
    ny = pd.to_datetime(df["time_ms"], unit="ms", utc=True).dt.tz_convert(NY)
    flat = (ny.dt.day == 25) & (ny.dt.hour == 10)  # 25 December 10:00-11:00: four flat bars
    df.loc[flat, ["bid_volume", "ask_volume"]] = 0.0
    df.loc[flat, ["bid_high", "ask_high"]] = 999.0  # would show up if the flat bars were aggregated
    f = filter_15m(df)
    assert len(f) == 96 - 4
    out = aggregate(f, "4h")
    bar = out[[s == "Wed 09:00" for s in ny_starts(out)]].iloc[0]
    assert bar["bid_volume"] == 12 and bar["bid_high"] < 999


def test_zero_volume_on_one_side_drops_both():
    df = frame("2019-01-14 17:00", "2019-01-14 18:00")
    df.loc[1, "ask_volume"] = 0.0
    assert len(filter_15m(df)) == 3


def test_dst_change_bar_lengths():
    # New York changes clocks at 02:00 on a Sunday, inside the dropped weekend, so no filtered trading day
    # spans a change. The aggregation is checked on unfiltered bars across both changes.
    spring = aggregate(frame("2019-03-09 21:00", "2019-03-10 09:00"), "4h")  # 02:00 -> 03:00 on 10 March
    assert ny_starts(spring) == ["Sat 21:00", "Sun 01:00", "Sun 05:00"]
    assert list(spring["bid_volume"]) == [16, 12, 16]  # the 01:00 bar is one hour shorter
    fall = aggregate(frame("2019-11-02 21:00", "2019-11-03 09:00"), "4h")  # 02:00 -> 01:00 on 3 November
    assert ny_starts(fall) == ["Sat 21:00", "Sun 01:00", "Sun 05:00"]
    assert list(fall["bid_volume"]) == [16, 20, 16]  # the 01:00 bar is one hour longer
    fall_1h = aggregate(frame("2019-11-03 00:00", "2019-11-03 03:00"), "1h")
    assert len(fall_1h) == 4  # the repeated 01:00 hour gives two 1h bars


def test_week_open_follows_daylight_saving():
    before = aggregate(filter_15m(frame("2019-03-03 17:00", "2019-03-03 21:00")), "4h")
    after = aggregate(filter_15m(frame("2019-03-10 17:00", "2019-03-10 21:00")), "4h")
    hour = lambda d: pd.to_datetime(d["time_ms"].iloc[0], unit="ms", utc=True).hour
    assert (hour(before), hour(after)) == (22, 21)


def test_other_bar_source_rejected(tmp_path):
    (tmp_path / "bars").mkdir()
    path = tmp_path / "bars" / "USDJPY_15m.parquet"
    frame("2019-01-14 17:00", "2019-01-14 18:00").to_parquet(path)
    with pytest.raises(BarSourceError, match="USDJPY_15m.parquet"):
        load_15m("USDJPY", tmp_path)  # no manifest
    (tmp_path / "manifest.json").write_text(json.dumps({"files": {"bars/USDJPY_15m.parquet": {"sha256": "0" * 64}}}))
    with pytest.raises(BarSourceError, match="sha256"):
        load_15m("USDJPY", tmp_path)
    (tmp_path / "manifest.json").write_text(json.dumps({"files": {"bars/USDJPY_15m.parquet": {"sha256": sha256(path)}}}))
    assert len(load_15m("USDJPY", tmp_path)) == 4
