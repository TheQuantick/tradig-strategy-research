"""Spec market-data on synthetic JForex-format exports (tasks 2.2, 2.3, 2.5, 2.6)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine import build_bars, quality
from engine.bars import PAIRS, TIMEFRAMES, BarSourceError, load_bars, load_raw, valid_bars
from engine.costs import SwapTable
from engine.sizing import jforex_amount, units, usd_per_base

TF_FILE = {"15m": "15 Mins", "1h": "Hourly", "4h": "4 Hours"}
STEP = {"15m": 15, "1h": 60, "4h": 240}


def write_csv(path: Path, t: pd.DatetimeIndex, close: np.ndarray, volume: np.ndarray):
    o = np.concatenate([[close[0]], close[:-1]])
    df = pd.DataFrame({"Time (UTC)": t.strftime("%Y.%m.%d %H:%M:%S"), "Open": o, "High": np.maximum(o, close) + 0.0002,
                       "Low": np.minimum(o, close) - 0.0002, "Close": close, "Volume": volume})
    df.to_csv(path, index=False)


def make_export(folder: Path, pairs=PAIRS, start="2024-01-08 00:00", bars=200, zero_at=()):
    """66 CSVs (or fewer pairs) of a Monday-start week, flat bars with zero volume at the given UTC times."""
    folder.mkdir(parents=True, exist_ok=True)
    for pair in pairs:
        for tf in TIMEFRAMES:
            t = pd.date_range(start, periods=bars, freq=f"{STEP[tf]}min", tz="UTC")
            close = 1.1 + 0.0001 * np.sin(np.arange(bars))
            vol = np.full(bars, 10.0)
            for z in zero_at:
                vol[t == pd.Timestamp(z, tz="UTC")] = 0.0
            for side, shift in (("Bid", 0.0), ("Ask", 0.0001)):
                write_csv(folder / f"{pair}_{TF_FILE[tf]}_{side}_2024.01.08_2024.01.31.csv", t, close + shift, vol)


@pytest.fixture
def data_dir(tmp_path):
    src = tmp_path / "csv"
    # 2024-01-10 is a Wednesday; 2024-01-13 is a Saturday (bars there count as weekend)
    make_export(src, zero_at=("2024-01-10 12:00", "2024-01-13 12:00"))
    out = tmp_path / "data"
    build_bars.main([str(src), "--data", str(out), "--daily-offset", "UTC 00:00"])
    return out


def test_complete_export(data_dir):
    m = json.loads((data_dir / "manifest.json").read_text())
    assert m["jforex_daily_offset"] == "UTC 00:00"
    assert len(m["sources"]) == 66
    for pair in PAIRS:
        for tf in TIMEFRAMES:
            df = load_raw(pair, tf, data_dir)
            assert len(df) == 200
            assert m["files"][f"bars/{pair}_{tf}.parquet"]["rows"] == 200


def test_missing_csv_refused(tmp_path):
    src = tmp_path / "csv"
    make_export(src)
    next(src.glob("EURUSD_Hourly_Ask_*.csv")).unlink()
    with pytest.raises(SystemExit, match="missing source CSVs"):
        build_bars.main([str(src), "--data", str(tmp_path / "data"), "--daily-offset", "x"])


def test_other_bar_sources_rejected(data_dir, tmp_path):
    other = data_dir / "bars" / "EURUSD_1d.parquet"
    shutil.copy(data_dir / "bars" / "EURUSD_1h.parquet", other)
    with pytest.raises(ValueError, match="unknown timeframe"):
        load_raw("EURUSD", "1d", data_dir)
    # a file not in the manifest, or edited after it was listed, is refused
    (data_dir / "bars" / "EURUSD_1h.parquet").write_bytes(b"not the export")
    with pytest.raises(BarSourceError, match="sha256"):
        load_raw("EURUSD", "1h", data_dir)


def test_weekend_flat_bar_dropped_silently_weekday_one_reported(data_dir):
    logged = []
    bars = load_bars("EURUSD", "1h", data_dir, log=logged.append)
    assert len(bars) == 198
    t = set(bars.t.tolist())
    assert pd.Timestamp("2024-01-10 12:00", tz="UTC").value // 1_000_000 not in t
    assert pd.Timestamp("2024-01-13 12:00", tz="UTC").value // 1_000_000 not in t
    assert logged == ["INVALID_WEEKDAY_BAR pair=EURUSD tf=1h t=2024-01-10T12:00:00+00:00"]


def test_one_sided_zero_volume_is_invalid():
    df = pd.DataFrame({"time_ms": [0, 3_600_000], "bid_volume": [1.0, 0.0], "ask_volume": [1.0, 2.0]})
    valid, _ = valid_bars(df)
    assert valid["time_ms"].tolist() == [0]


def test_crossed_quotes_fail_with_pair_timeframe_and_time(data_dir):
    df = load_raw("GBPUSD", "4h", data_dir)
    df.loc[5, "ask_close"] = df.loc[5, "bid_close"] - 0.0003
    rep = quality.check(df, "GBPUSD", "4h")
    assert not rep.passed
    assert any("ask close below bid close" in f and "2024-01-08 20:00 UTC" in f for f in rep.failures)
    path = quality.write(rep, data_dir / "dq")
    assert path.name == "GBPUSD_4h.md" and "FAIL" in path.read_text()


def test_clean_series_passes(data_dir):
    assert quality.check(load_raw("USDJPY", "15m", data_dir), "USDJPY", "15m").passed


def test_midweek_gap_fails(data_dir):
    df = load_raw("EURUSD", "1h", data_dir)
    gap = df[(df.time_ms >= pd.Timestamp("2024-01-10 06:00", tz="UTC").value // 1_000_000)
             & (df.time_ms < pd.Timestamp("2024-01-10 12:00", tz="UTC").value // 1_000_000)].index
    rep = quality.check(df.drop(gap).reset_index(drop=True), "EURUSD", "1h")
    assert any(f.startswith("gap of 6.00 h") for f in rep.failures)


# --- position size (task 2.5)

def test_eur_base_pair_size():
    conv_t = np.array([1_000, 2_000, 3_000], dtype="int64")
    conv_c = np.array([1.0700, 1.0850, 1.0900])
    v = usd_per_base("EURGBP", 2_000, conv_t, conv_c)
    assert v == 1.0850
    assert units(v) == 92_000
    assert jforex_amount(92_000) == 0.092


def test_usd_base_and_missing_conversion_bar():
    assert units(usd_per_base("USDJPY", 0)) == 100_000
    conv_t = np.array([1_000, 3_000], dtype="int64")
    assert usd_per_base("GBPUSD", 2_500, conv_t, np.array([1.25, 1.30])) == 1.25  # last valid close before


def test_size_always_rounds_down():
    assert units(1.2999) == 76_000  # 76,929 units -> floor
    assert units(0.6) == 166_000    # 166,666 units -> floor


# --- rollover on UTC bars (task 2.6)

def table_at(*times_utc):
    t = np.array([pd.Timestamp(x, tz="UTC").value // 1_000_000 for x in times_utc], dtype="int64")
    return SwapTable(t, np.full(len(t), -1e-5), np.full(len(t), 2e-5))


def ms(x):
    return pd.Timestamp(x, tz="UTC").value // 1_000_000


def test_rollover_on_utc_bars():
    # 2024-06-12: New York is on daylight time, so 17:00 New York is 21:00 UTC
    table = table_at("2024-06-11 21:00", "2024-06-12 21:00", "2024-06-13 21:00")
    held, _ = table.held(1, ms("2024-06-12 20:00"), ms("2024-06-12 23:00"))
    assert held.tolist() == [ms("2024-06-12 21:00")]


def test_entry_at_the_rollover_time_does_not_pay_it():
    table = table_at("2024-06-12 21:00", "2024-06-13 21:00")
    assert table.total(1, ms("2024-06-12 21:00"), ms("2024-06-13 20:00")) == 0.0
    assert table.total(1, ms("2024-06-12 21:00"), ms("2024-06-13 21:00")) == pytest.approx(-1e-5)
