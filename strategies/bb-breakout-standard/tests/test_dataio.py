"""dataio.py: loader normalisation and the interim Parquet writer (tasks.md
section 1, task 9)."""

from __future__ import annotations

import pandas as pd
import pyarrow.parquet as pq
import pytest

from strategy import dataio
from strategy.paths import Paths


@pytest.fixture
def paths(tmp_path):
    return Paths(
        root=tmp_path,
        config_dir=tmp_path / "config",
        frozen_params=tmp_path / "config" / "frozen_params.yaml",
        data_raw=tmp_path / "data" / "raw",
        data_interim=tmp_path / "data" / "interim",
        notebooks=tmp_path / "notebooks",
        docs=tmp_path / "docs",
        specification=tmp_path / "docs" / "spec.md",
        escalation_register=tmp_path / "openspec" / "escalation-register.md",
        known_ohlc_defects=tmp_path / "docs" / "raw-data-ohlc-defects.csv",
        known_negative_spread_exceptions=tmp_path / "docs" / "raw-data-negative-spread-exceptions.csv",
        tests=tmp_path / "tests",
        outputs=tmp_path / "outputs",
        outputs_quality=tmp_path / "outputs" / "quality",
        outputs_trades=tmp_path / "outputs" / "trades",
        outputs_metrics=tmp_path / "outputs" / "metrics",
        outputs_figures=tmp_path / "outputs" / "figures",
        outputs_tearsheets=tmp_path / "outputs" / "tearsheets",
    )


def test_load_raw_missing_file_raises(paths):
    paths.data_raw.mkdir(parents=True)
    with pytest.raises(FileNotFoundError):
        dataio.load_raw(paths, "EURUSD", "1H", "bid")


def test_load_interim_missing_file_raises(paths):
    paths.data_interim.mkdir(parents=True)
    with pytest.raises(FileNotFoundError):
        dataio.load_interim(paths, "EURUSD", "1H", "bid")


def test_load_interim_round_trips_what_write_interim_wrote(paths):
    paths.data_raw.mkdir(parents=True)
    ts = pd.date_range("2024-01-01", periods=5, freq="1h", tz="UTC")
    df = pd.DataFrame(
        {
            "bar_start_ts": ts,
            "open": [1.1, 1.2, 1.3, 1.4, 1.5],
            "high": [1.1002, 1.2002, 1.3002, 1.4002, 1.5002],
            "low": [1.0998, 1.1998, 1.2998, 1.3998, 1.4998],
            "close": [1.1001, 1.2001, 1.3001, 1.4001, 1.5001],
        }
    )
    dataio.write_interim(paths, df, "EURUSD", "1H", "bid", config_hash="deadbeef")

    reloaded = dataio.load_interim(paths, "EURUSD", "1H", "bid")

    assert list(reloaded.columns) == dataio.NORMALISED_COLUMNS
    pd.testing.assert_frame_equal(reloaded, df)


def test_write_interim_round_trip_and_metadata(paths):
    paths.data_raw.mkdir(parents=True)
    ts = pd.date_range("2024-01-01", periods=5, freq="1h", tz="UTC")
    df = pd.DataFrame(
        {
            "bar_start_ts": ts,
            "open": [1.1] * 5,
            "high": [1.1002] * 5,
            "low": [1.0998] * 5,
            "close": [1.1] * 5,
        }
    )

    out_path = dataio.write_interim(paths, df, "EURUSD", "1H", "bid", config_hash="deadbeef")

    assert out_path == paths.data_interim / "EURUSD" / "1H" / "bid" / "bars.parquet"
    table = pq.read_table(out_path)
    assert table.schema.metadata[b"config_hash"] == b"deadbeef"
    assert table.num_rows == 5

    reloaded = table.to_pandas()
    pd.testing.assert_series_equal(
        reloaded["bar_start_ts"].reset_index(drop=True), df["bar_start_ts"], check_names=False
    )


def test_data_file_inventory_lists_raw_files_with_correct_checksums(paths):
    """Section 0's own "data file inventory with checksums" (research-
    notebook spec): every raw file, with a SHA-256 of its actual content
    -- not just its name or size, which a corrupted-but-same-size file
    would not catch."""
    import hashlib

    paths.data_raw.mkdir(parents=True)
    (paths.data_raw / "EURUSD_Hourly_Bid_x.parquet").write_bytes(b"fake-parquet-content-a")
    (paths.data_raw / "USDJPY_Hourly_Bid_x.parquet").write_bytes(b"fake-parquet-content-b")
    (paths.data_raw / "not_a_parquet.txt").write_bytes(b"ignored")

    inventory = dataio.data_file_inventory(paths)

    assert list(inventory["file"]) == ["EURUSD_Hourly_Bid_x.parquet", "USDJPY_Hourly_Bid_x.parquet"]
    assert inventory.loc[0, "size_bytes"] == len(b"fake-parquet-content-a")
    assert inventory.loc[0, "sha256"] == hashlib.sha256(b"fake-parquet-content-a").hexdigest()
    assert inventory["sha256"].nunique() == 2  # different content, different checksum


def test_data_file_inventory_on_an_empty_directory_is_an_empty_frame_not_an_error(paths):
    paths.data_raw.mkdir(parents=True)
    inventory = dataio.data_file_inventory(paths)
    assert inventory.empty
    assert list(inventory.columns) == ["file", "size_bytes", "sha256"]
