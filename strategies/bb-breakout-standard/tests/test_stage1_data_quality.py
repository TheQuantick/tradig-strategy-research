"""Stage 1 acceptance tests (tasks.md section 1). Fixtures are synthetic and
small by design — these exercise the gate's pure building blocks directly
rather than the full 60-combination `quality.run()`, so each stays a fast,
deterministic unit test of the exact scenario specs/data-quality/spec.md
names.
"""

from __future__ import annotations

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from strategy import dataio, quality
from strategy.paths import Paths


def _bars(timestamps: pd.DatetimeIndex, base_price: float = 1.10) -> pd.DataFrame:
    n = len(timestamps)
    close = pd.Series([base_price] * n, dtype="float64")
    return pd.DataFrame(
        {
            "bar_start_ts": timestamps,
            "open": close,
            "high": close + 0.0002,
            "low": close - 0.0002,
            "close": close,
        }
    )


def _clean_checks(df: pd.DataFrame, timeframe: str = "1H") -> tuple[dict, dict]:
    """structural + warmup results for an otherwise-clean fixture."""
    struct = quality.structural_checks(df, timeframe)
    is_start = pd.Timestamp("2000-01-01", tz="UTC")  # before every fixture timestamp
    warmup = quality.warmup_check(df, is_start, warmup_bars=0)
    return struct, warmup


# ---------------------------------------------------------------------------
# Task 18: a synthetic mid-session outage halts the pipeline; a weekend gap
# does not.
# ---------------------------------------------------------------------------


def test_mid_session_outage_is_a_genuine_outage_and_fails_the_row():
    # A normal trading week, hourly, Mon 00:00 through Fri 23:00 (24 bars/day).
    week = pd.date_range("2024-01-01", "2024-01-06", freq="1h", tz="UTC", inclusive="left")
    expected = pd.DatetimeIndex(week)

    # Observed drops four consecutive bars mid-week (a genuine outage: well
    # over the 30-minute thin-liquidity threshold on an hourly grid).
    outage = week[24 + 10 : 24 + 14]
    observed_ts = pd.Series(week.difference(outage))

    gap_result = quality.classify_gaps(expected, observed_ts, "1H", thin_liquidity_max_gap_minutes=30)
    assert gap_result["genuine_outage_bars"] == 4
    assert gap_result["thin_liquidity_bars"] == 0

    df = _bars(pd.DatetimeIndex(observed_ts.sort_values()))
    struct, warmup = _clean_checks(df)
    bidask = {"timestamp_set_mismatch_count": 0, "negative_spread_count": 0}
    dist = {"price_level_plausible": True}

    assert quality.row_passed(struct, bidask, gap_result, warmup, dist) is False


def test_flatten_outage_runs_produces_one_row_per_run_across_every_series():
    """Section 0's own gap-timeline chart (research-notebook spec) needs
    one row per individual outage run, not the per-series bar-count
    `series_df` already carries -- `flatten_outage_runs` is what
    `quality.run()` calls to get there without a second raw-data load."""
    ts = pd.Timestamp
    gap_results = {
        ("EURUSD", "1H", "bid"): {
            "genuine_outage_runs": [(ts("2020-03-16"), ts("2020-03-16T05:00", tz="UTC").tz_localize(None), 5)],
        },
        ("EURUSD", "1H", "ask"): {"genuine_outage_runs": []},
        ("USDJPY", "1H", "bid"): {
            "genuine_outage_runs": [
                (ts("2020-03-16"), ts("2020-03-16T02:00"), 2),
                (ts("2021-01-01"), ts("2021-01-01T01:00"), 1),
            ],
        },
    }
    result = quality.flatten_outage_runs(gap_results)
    assert list(result.columns) == ["instrument", "timeframe", "side", "start_ts", "end_ts", "length_bars"]
    assert len(result) == 3
    assert set(result["instrument"]) == {"EURUSD", "USDJPY"}
    assert result.loc[result["instrument"] == "USDJPY", "length_bars"].tolist() == [2, 1]


def test_flatten_outage_runs_on_no_outages_is_an_empty_frame_with_the_right_columns():
    gap_results = {("EURUSD", "1H", "bid"): {"genuine_outage_runs": []}}
    result = quality.flatten_outage_runs(gap_results)
    assert result.empty
    assert list(result.columns) == ["instrument", "timeframe", "side", "start_ts", "end_ts", "length_bars"]


def test_weekend_gap_is_not_a_genuine_outage_and_does_not_fail_the_row():
    # The union-based expected grid (see quality.py module docstring) is
    # built only from timestamps instruments actually trade at, so a weekend
    # simply never appears in it — this fixture reproduces that directly:
    # both "expected" and "observed" already exclude the weekend.
    week = pd.date_range("2024-01-01", "2024-01-06", freq="1h", tz="UTC", inclusive="left")
    expected = pd.DatetimeIndex(week)
    observed_ts = pd.Series(week)  # no bars missing at all, including no weekend bars

    gap_result = quality.classify_gaps(expected, observed_ts, "1H", thin_liquidity_max_gap_minutes=30)
    assert gap_result["genuine_outage_bars"] == 0

    df = _bars(pd.DatetimeIndex(observed_ts))
    struct, warmup = _clean_checks(df)
    bidask = {"timestamp_set_mismatch_count": 0, "negative_spread_count": 0}
    dist = {"price_level_plausible": True}

    assert quality.row_passed(struct, bidask, gap_result, warmup, dist) is True


# ---------------------------------------------------------------------------
# Task 19: no forward-filled bar is ever inserted — post-quality bar count
# equals observed bar count.
# ---------------------------------------------------------------------------


def test_loader_never_inserts_a_bar_across_a_gap(tmp_path):
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True)

    timestamps = pd.date_range("2024-01-01", periods=10, freq="1h", tz="UTC").delete([4, 5, 6])
    n = len(timestamps)
    table = pa.table(
        {
            "timestamp": pa.array(timestamps.tz_convert("UTC").to_pydatetime()),
            "open": pa.array([1.1] * n),
            "high": pa.array([1.1002] * n),
            "low": pa.array([1.0998] * n),
            "close": pa.array([1.1] * n),
            "volume": pa.array([100.0] * n),
        }
    )
    pq.write_table(table, raw_dir / "EURUSD_Hourly_Bid_2024.01.01_2024.01.02.parquet")

    paths = Paths(
        root=tmp_path,
        config_dir=tmp_path / "config",
        frozen_params=tmp_path / "config" / "frozen_params.yaml",
        data_raw=raw_dir,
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

    loaded = dataio.load_raw(paths, "EURUSD", "1H", "bid")
    assert len(loaded) == n
    # The gap (3 missing hours) is still visible as a jump, not filled.
    gaps = loaded["bar_start_ts"].diff().dropna()
    assert (gaps > pd.Timedelta(hours=1)).sum() == 1
    assert gaps.max() == pd.Timedelta(hours=4)


# ---------------------------------------------------------------------------
# Task 20: a DST-duplicated timestamp is reported and fails the check rather
# than being deduplicated.
# ---------------------------------------------------------------------------


def test_duplicate_timestamp_fails_structural_check_and_is_not_dropped():
    timestamps = pd.DatetimeIndex(
        [
            "2024-11-03 05:00:00",
            "2024-11-03 06:00:00",
            "2024-11-03 06:00:00",  # DST fall-back duplicate
            "2024-11-03 07:00:00",
        ]
    ).tz_localize("UTC")
    df = _bars(timestamps)

    struct = quality.structural_checks(df, "1H")
    assert struct["duplicate_timestamp_count"] == 2
    assert struct["structural_pass"] is False
    # Never silently deduplicated: the row count this check saw is unchanged.
    assert len(df) == 4


# ---------------------------------------------------------------------------
# Task 21: a negative spread is reported by count and timestamp, not clipped.
# ---------------------------------------------------------------------------


def test_negative_spread_is_reported_not_clipped():
    timestamps = pd.date_range("2024-01-01", periods=3, freq="1h", tz="UTC")
    bid_df = _bars(timestamps, base_price=1.1000)
    ask_df = _bars(timestamps, base_price=1.1002)
    # Corrupt one bar so ask < bid: ask_close drops below bid_close by 0.0005.
    ask_df.loc[1, "close"] = 1.0990

    result = quality.bid_ask_check(bid_df, ask_df)

    assert result["negative_spread_count"] == 1
    assert result["negative_spread_timestamps"] == [timestamps[1].isoformat()]
    # The offending value survives unmodified — not clipped to zero.
    merged = bid_df.merge(ask_df, on="bar_start_ts", suffixes=("_bid", "_ask"))
    bad_row = merged.loc[merged["bar_start_ts"] == timestamps[1]].iloc[0]
    assert bad_row["close_ask"] - bad_row["close_bid"] == pytest.approx(1.0990 - 1.1000)


# ---------------------------------------------------------------------------
# Known, accepted negative-spread exceptions
# (docs/raw-data-negative-spread-exceptions.md): whitelisted by exact value,
# same rationale as the OHLC exceptions above.
# ---------------------------------------------------------------------------


def test_known_negative_spread_exception_is_excluded_by_exact_value_match():
    timestamps = pd.date_range("2024-10-10", periods=3, freq="5min", tz="UTC")
    bid_df = _bars(timestamps, base_price=1.1000)
    ask_df = _bars(timestamps, base_price=1.1002)
    ask_df.loc[1, "close"] = 1.09999  # ask now 0.00001 below bid, as a real accepted case looks

    known_exceptions = pd.DataFrame(
        {
            "instrument": ["EURUSD"],
            "timeframe": ["5m"],
            "bar_start_ts": [timestamps[1]],
            "close_bid": [1.1000],
            "close_ask": [1.09999],
        }
    )

    result = quality.bid_ask_check(bid_df, ask_df, known_exceptions)
    assert result["negative_spread_count"] == 0
    assert result["known_negative_spread_excluded_count"] == 1


def test_negative_spread_exception_stops_applying_if_the_value_changes():
    timestamps = pd.date_range("2024-10-10", periods=3, freq="5min", tz="UTC")
    bid_df = _bars(timestamps, base_price=1.1000)
    ask_df = _bars(timestamps, base_price=1.1002)
    ask_df.loc[1, "close"] = 1.0500  # a different, much larger negative spread

    known_exceptions = pd.DataFrame(
        {
            "instrument": ["EURUSD"],
            "timeframe": ["5m"],
            "bar_start_ts": [timestamps[1]],
            "close_bid": [1.1000],
            "close_ask": [1.09999],
        }
    )

    result = quality.bid_ask_check(bid_df, ask_df, known_exceptions)
    assert result["negative_spread_count"] == 1
    assert result["known_negative_spread_excluded_count"] == 0


# ---------------------------------------------------------------------------
# Task 22: a 1D series starting exactly on 2015-01-01 fails the warm-up
# pre-history check.
# ---------------------------------------------------------------------------


def test_series_starting_exactly_on_is_start_fails_warmup():
    timestamps = pd.date_range("2015-01-01", periods=200, freq="1D", tz="UTC")
    df = _bars(timestamps)
    is_start = pd.Timestamp("2015-01-01", tz="UTC")

    warmup = quality.warmup_check(df, is_start, warmup_bars=119)

    assert warmup["warmup_bar_count"] == 0
    assert warmup["warmup_pass"] is False
    assert warmup["first_tradeable_ts"] == timestamps[0]


# ---------------------------------------------------------------------------
# Known, accepted OHLC-coherence exceptions (docs/raw-data-ohlc-defects.md):
# whitelisted by exact value, not just timestamp, so a changed underlying
# file makes the exception stop applying rather than staying silent forever.
# ---------------------------------------------------------------------------


def test_known_exception_is_excluded_by_exact_value_match():
    timestamps = pd.date_range("2024-10-10", periods=3, freq="5min", tz="UTC")
    df = _bars(timestamps)
    # Corrupt bar 1 exactly as a real accepted defect would look.
    df.loc[1, ["open", "high", "low", "close"]] = [1.09418, 1.09417, 1.09399, 1.09407]

    known_exceptions = pd.DataFrame(
        {
            "bar_start_ts": [timestamps[1]],
            "open": [1.09418],
            "high": [1.09417],
            "low": [1.09399],
            "close": [1.09407],
        }
    )

    struct = quality.structural_checks(df, "5m", known_exceptions)
    assert struct["ohlc_defect_count"] == 0
    assert struct["known_ohlc_defect_excluded_count"] == 1
    assert struct["structural_pass"] is True


def test_exception_stops_applying_if_the_underlying_value_changes():
    timestamps = pd.date_range("2024-10-10", periods=3, freq="5min", tz="UTC")
    df = _bars(timestamps)
    # A *different* violation at the same timestamp than what was whitelisted.
    df.loc[1, ["open", "high", "low", "close"]] = [1.20000, 1.19999, 1.19000, 1.19500]

    known_exceptions = pd.DataFrame(
        {
            "bar_start_ts": [timestamps[1]],
            "open": [1.09418],
            "high": [1.09417],
            "low": [1.09399],
            "close": [1.09407],
        }
    )

    struct = quality.structural_checks(df, "5m", known_exceptions)
    assert struct["ohlc_defect_count"] == 1
    assert struct["known_ohlc_defect_excluded_count"] == 0
    assert struct["structural_pass"] is False


def test_series_with_adequate_prehistory_passes_warmup_and_first_tradeable_is_is_start():
    prehistory = pd.date_range("2014-08-01", periods=150, freq="1D", tz="UTC")
    is_period = pd.date_range("2015-01-01", periods=50, freq="1D", tz="UTC")
    timestamps = prehistory.append(is_period)
    df = _bars(timestamps)
    is_start = pd.Timestamp("2015-01-01", tz="UTC")

    warmup = quality.warmup_check(df, is_start, warmup_bars=119)

    assert warmup["warmup_bar_count"] == 150
    assert warmup["warmup_pass"] is True
    assert warmup["first_tradeable_ts"] == is_period[0]
