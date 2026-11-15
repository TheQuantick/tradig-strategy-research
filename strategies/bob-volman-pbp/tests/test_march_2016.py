import os
from pathlib import Path

import pandas as pd
import pytest
from engine.pipeline import run

TICKS_2016 = Path(
    os.environ.get(
        "EURUSD_TICKS_2016",
        "/run/media/mchiuminatto/sdisk/data/dukascopy/EURUSD/tick/EURUSD_Ticks_2016.parquet",
    )
)
REQUIRED_COLUMNS = [
    "signal_time",
    "trigger_level",
    "fill_time",
    "fill_price",
    "exit_time",
    "exit_price",
    "exit_reason",
    "result_pips",
    "result_r",
]


@pytest.fixture(scope="module")
def march_ticks():
    if not TICKS_2016.exists():
        pytest.skip(f"March 2016 ticks not found: {TICKS_2016} (set EURUSD_TICKS_2016)")
    return pd.read_parquet(
        TICKS_2016,
        filters=[
            ("time_utc", ">=", pd.Timestamp("2016-03-01")),
            ("time_utc", "<", pd.Timestamp("2016-04-01")),
        ],
    )


@pytest.fixture(scope="module")
def march_log(march_ticks):
    return run(march_ticks)


def test_march_2016_running_twice_gives_byte_identical_logs(march_ticks):
    first = run(march_ticks)
    second = run(march_ticks)

    assert not first.empty
    assert first.to_csv().encode() == second.to_csv().encode()


def test_march_2016_log_has_a_value_in_every_required_column(march_log):
    assert not march_log.empty
    assert not march_log[REQUIRED_COLUMNS].isna().any().any()


def test_march_2016_every_fill_time_is_after_its_signal_bar_close(march_log):
    assert (march_log["fill_time"] > march_log["signal_time"]).all()
