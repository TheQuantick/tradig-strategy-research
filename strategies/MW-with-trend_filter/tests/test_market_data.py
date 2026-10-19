"""Spec market-data on synthetic JForex-format exports (tasks 2.2, 2.3, 2.5, 2.6)."""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from engine import build_bars, quality
from engine.bars import PAIRS, TIMEFRAMES, BarSourceError, aggregate_utc, load_bars, load_raw, valid_bars
from engine.costs import SwapTable
from engine.sizing import jforex_amount, units, usd_per_base

def write_csv(path: Path, t: pd.DatetimeIndex, close: np.ndarray, volume: np.ndarray):
    o = np.concatenate([[close[0]], close[:-1]])
    df = pd.DataFrame({"Time (UTC)": t.strftime("%Y.%m.%d %H:%M:%S"), "Open": o, "High": np.maximum(o, close) + 0.0002,
                       "Low": np.minimum(o, close) - 0.0002, "Close": close, "Volume": volume})
    df.to_csv(path, index=False)


def make_export(folder: Path, pairs=PAIRS, start="2024-01-08 00:00", bars=800, zero_at=()):
    """22 15m CSVs (or fewer pairs) from a Monday, with zero volume on the 15m candles opening at the given UTC times.
    A 1m file is added to check that other files in the folder are ignored."""
    folder.mkdir(parents=True, exist_ok=True)
    for pair in pairs:
        t = pd.date_range(start, periods=bars, freq="15min", tz="UTC")
        close = 1.1 + 0.0001 * np.sin(np.arange(bars))
        vol = np.full(bars, 10.0)
        for z in zero_at:
            vol[t == pd.Timestamp(z, tz="UTC")] = 0.0
        for side, shift in (("Bid", 0.0), ("Ask", 0.0001)):
            write_csv(folder / f"{pair}_15 Mins_{side}_2024.01.08_2024.01.31.csv", t, close + shift, vol)
    (folder / "EURUSD_1 Min_Bid_2024.01.08_2024.01.31.csv").write_text("ignored\n")


WEDNESDAY_HOUR = ("2024-01-10 12:00", "2024-01-10 12:15", "2024-01-10 12:30", "2024-01-10 12:45")


@pytest.fixture
def data_dir(tmp_path):
    src = tmp_path / "csv"
    # 2024-01-10 is a Wednesday (a whole hour without ticks); 2024-01-13 is a Saturday
    make_export(src, zero_at=WEDNESDAY_HOUR + ("2024-01-13 12:00",))
    out = tmp_path / "data"
    build_bars.main([str(src), "--data", str(out)])
    return out


def test_complete_conversion(data_dir):
    m = json.loads((data_dir / "manifest.json").read_text())
    assert "UTC boundaries" in m["aggregation"]
    assert len(m["sources"]) == 22
    for pair in PAIRS:
        assert len(load_raw(pair, "15m", data_dir)) == 800
        for tf in TIMEFRAMES:
            df = load_raw(pair, tf, data_dir)
            assert m["files"][f"bars/{pair}_{tf}.parquet"]["rows"] == len(df)


def test_missing_csv_refused(tmp_path):
    src = tmp_path / "csv"
    make_export(src)
    next(src.glob("EURUSD_15 Mins_Ask_*.csv")).unlink()
    with pytest.raises(SystemExit, match="missing source CSVs"):
        build_bars.main([str(src), "--data", str(tmp_path / "data")])


def test_other_bar_sources_rejected(data_dir):
    shutil.copy(data_dir / "bars" / "EURUSD_1h.parquet", data_dir / "bars" / "EURUSD_1d.parquet")
    with pytest.raises(ValueError, match="unknown timeframe"):
        load_raw("EURUSD", "1d", data_dir)
    (data_dir / "bars" / "EURUSD_1h.parquet").write_bytes(b"not the export")
    with pytest.raises(BarSourceError, match="sha256"):
        load_raw("EURUSD", "1h", data_dir)


def test_weekend_flat_bar_dropped_silently_weekday_one_reported(data_dir):
    logged = []
    bars = load_bars("EURUSD", "15m", data_dir, log=logged.append)
    assert len(bars) == 795
    assert ms("2024-01-13 12:00") not in set(bars.t.tolist())
    assert logged == [f"INVALID_WEEKDAY_BAR pair=EURUSD tf=15m t={pd.Timestamp(z, tz='UTC').isoformat()}" for z in WEDNESDAY_HOUR]


def test_hour_with_no_ticks_has_no_1h_bar(data_dir):
    t = set(load_bars("EURUSD", "1h", data_dir).t.tolist())
    assert ms("2024-01-10 12:00") not in t
    assert ms("2024-01-10 11:00") in t and ms("2024-01-10 13:00") in t


def test_4h_boundaries():
    t = pd.to_datetime(["2024-03-11 03:45", "2024-03-11 04:00", "2024-03-11 04:15", "2024-03-11 04:30"], utc=True)
    df = pd.DataFrame({"time_ms": t.as_unit("ms").asi8})
    for s, base in (("bid", 1.0), ("ask", 1.0001)):
        df[f"{s}_open"] = base + np.array([0.0, 0.1, 0.2, 0.3])
        df[f"{s}_high"] = df[f"{s}_open"] + 0.05
        df[f"{s}_low"] = df[f"{s}_open"] - 0.05
        df[f"{s}_close"] = df[f"{s}_open"] + 0.01
        df[f"{s}_volume"] = 1.0
    out = aggregate_utc(df, "4h")
    assert out["time_ms"].tolist() == [ms("2024-03-11 00:00"), ms("2024-03-11 04:00")]
    assert out["bid_open"].tolist() == pytest.approx([1.0, 1.1])
    assert out["bid_close"].tolist() == pytest.approx([1.01, 1.31])
    assert out["bid_high"].tolist() == pytest.approx([1.05, 1.35])
    assert out["bid_low"].tolist() == pytest.approx([0.95, 1.05])
    assert out["ask_volume"].tolist() == [1.0, 3.0]


def test_aggregation_skips_invalid_15m_inside_a_bar():
    t = pd.to_datetime(["2024-03-11 08:00", "2024-03-11 08:15", "2024-03-11 08:30"], utc=True)
    df = pd.DataFrame({"time_ms": t.as_unit("ms").asi8})
    for s in ("bid", "ask"):
        df[f"{s}_open"] = [1.0, 9.0, 1.2]
        df[f"{s}_high"] = [1.1, 9.0, 1.3]
        df[f"{s}_low"] = [0.9, 9.0, 1.1]
        df[f"{s}_close"] = [1.05, 9.0, 1.25]
        df[f"{s}_volume"] = [1.0, 0.0, 1.0]  # a flat filler candle carrying a stale price
    out = aggregate_utc(df, "1h")
    assert out.loc[0, "bid_high"] == 1.3 and out.loc[0, "bid_close"] == 1.25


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
    assert any(f.startswith("gap of 7.00 h") for f in rep.failures)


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


def test_failed_aggregation_check_blocks_the_pair(data_dir):
    m = json.loads((data_dir / "manifest.json").read_text())
    m["aggregation_checks"] = {"EURUSD_1h": {"passed": False, "examples": ["bid_high at 2024-01-08T03:00:00+00:00"]},
                               "EURUSD_4h": {"passed": True, "examples": []}}
    (data_dir / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(BarSourceError, match="aggregation differs"):
        load_bars("EURUSD", "1h", data_dir)
    load_bars("EURUSD", "4h", data_dir)
    load_bars("EURUSD", "15m", data_dir)


def test_check_aggregation_compare():
    from engine.check_aggregation import compare
    t = pd.to_datetime(["2024-03-11 00:00", "2024-03-11 01:00"], utc=True).as_unit("ms").asi8
    df = pd.DataFrame({"time_ms": t})
    for c in ("open", "high", "low", "close"):
        for s in ("bid", "ask"):
            df[f"{s}_{c}"] = [1.0, 2.0]
    df["bid_volume"] = df["ask_volume"] = 1.0
    ok = compare(df, df.copy(), int(t[0]), int(t[1]) + 1)
    assert ok["passed"] and ok["jforex_valid"] == 2
    other = df.copy()
    other.loc[1, "ask_low"] = 1.9999
    bad = compare(df, other, int(t[0]), int(t[1]) + 1)
    assert not bad["passed"] and bad["price_mismatches"] == 1
    assert not compare(df, df.iloc[:1], int(t[0]), int(t[1]) + 1)["passed"]  # a bar on one side only


def test_not_checked_pair_is_allowed(data_dir):
    m = json.loads((data_dir / "manifest.json").read_text())
    m["aggregation_checks"] = {"EURUSD_1h": {"passed": False, "status": "not_checked", "examples": [], "reason": "throttled"}}
    (data_dir / "manifest.json").write_text(json.dumps(m))
    assert len(load_bars("EURUSD", "1h", data_dir)) > 0


def test_accepted_data_hole_passes_only_inside_its_window(data_dir):
    df = load_raw("EURUSD", "1h", data_dir)
    hole = df[(df.time_ms >= ms("2024-01-10 06:00")) & (df.time_ms < ms("2024-01-10 12:00"))].index
    df = df.drop(hole).reset_index(drop=True)
    assert not quality.check(df, "EURUSD", "1h").passed
    ok = quality.check(df, "EURUSD", "1h", accepted_gaps=[("EURUSD", ms("2024-01-10 00:00"), ms("2024-01-11 00:00"))])
    assert ok.passed and any("accepted data hole" in n for n in ok.notes)
    assert not quality.check(df, "EURUSD", "1h", accepted_gaps=[("GBPUSD", ms("2024-01-10 00:00"), ms("2024-01-11 00:00"))]).passed
