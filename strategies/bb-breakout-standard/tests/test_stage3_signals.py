"""Stage 3 acceptance tests (tasks.md section 3). Fixtures are synthetic and
small by design, exercising `signals.py`'s pure predicate functions directly
against feature-shaped DataFrames rather than the full 60-combination
`signals.run()`.
"""

from __future__ import annotations

import zlib

import numpy as np
import pandas as pd
import pytest

from strategy import features, signals
from strategy.config import FrozenParams
from strategy.errors import SignalIntegrityError
from strategy.paths import Paths


def _fixture_seed(instrument: str, timeframe: str) -> int:
    """Deterministic, distinct seed per (instrument, timeframe) pair —
    `zlib.crc32` rather than Python's `hash()`, which is randomised per
    process for strings and would make failures non-reproducible."""
    return zlib.crc32(f"{instrument}:{timeframe}".encode("utf-8"))


def _feature_df(
    *,
    close: list[float],
    upper: list[float],
    lower: list[float],
    middle: list[float],
    squeeze: list[bool | None],
) -> pd.DataFrame:
    n = len(close)
    return pd.DataFrame(
        {
            "close": pd.Series(close, dtype="float64"),
            "upper": pd.Series(upper, dtype="float64"),
            "lower": pd.Series(lower, dtype="float64"),
            "middle": pd.Series(middle, dtype="float64"),
            "squeeze": pd.array(squeeze, dtype="boolean"),
        },
        index=pd.RangeIndex(n),
    )


def _config() -> FrozenParams:
    return FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={"instruments": ["EURUSD"], "timeframes": ["1H"]},
        indicators={
            "middle_band_window": 20,
            "stdev_ddof": 0,
            "band_multiplier": 2.0,
            "bandwidth_window": 100,
            "squeeze_percentile": 0.10,
            "percentile_interpolation": "linear",
            "atr_window": 14,
            "atr_alpha": 1 / 14,
        },
        execution={"warmup_bars": 119},
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash="test-config-hash",
    )


def _paths(tmp_path) -> Paths:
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


# ---------------------------------------------------------------------------
# Task 37: Sq_{t-1}, never Sq_t
# ---------------------------------------------------------------------------


def test_squeeze_prev_reads_the_prior_bar():
    df = _feature_df(
        close=[1.0, 1.0, 1.0],
        upper=[1.1, 1.1, 1.1],
        lower=[0.9, 0.9, 0.9],
        middle=[1.0, 1.0, 1.0],
        squeeze=[False, True, False],
    )
    result = signals.squeeze_prev(df)
    assert pd.isna(result.iloc[0])
    assert result.iloc[1] == False  # noqa: E712 - explicit pandas boolean compare
    assert result.iloc[2] == True  # noqa: E712


# ---------------------------------------------------------------------------
# A misaligned `squeeze_prev_series` must be rejected, not silently
# realigned by pandas index matching (mirrors features._check_precomputed's
# guard for every threaded indicator series in Stage 2).
# ---------------------------------------------------------------------------


def test_long_entry_predicate_rejects_a_misaligned_squeeze_prev_series():
    df = _feature_df(
        close=[1.0999, 1.1001, 1.0500],
        upper=[1.1000, 1.1000, 1.1000],
        lower=[0.9000, 0.9000, 0.9000],
        middle=[1.0500, 1.0500, 1.0500],
        squeeze=[True, False, False],
    )
    wrong_length = pd.array([True, False], dtype="boolean")
    with pytest.raises(ValueError, match="does not align with df"):
        signals.long_entry_predicate(df, squeeze_prev_series=pd.Series(wrong_length))


def test_short_entry_predicate_rejects_a_misaligned_squeeze_prev_series():
    df = _feature_df(
        close=[1.0999, 1.1001, 1.0500],
        upper=[1.1000, 1.1000, 1.1000],
        lower=[0.9000, 0.9000, 0.9000],
        middle=[1.0500, 1.0500, 1.0500],
        squeeze=[True, False, False],
    )
    wrong_index = pd.Series(
        pd.array([True, False, True], dtype="boolean"), index=[10, 11, 12]
    )
    with pytest.raises(ValueError, match="does not align with df"):
        signals.short_entry_predicate(df, squeeze_prev_series=wrong_index)


# ---------------------------------------------------------------------------
# Task 46: Sq_t = 1 with Sq_{t-1} = 0 does not fire (spec scenario: "A
# same-bar squeeze does not qualify")
# ---------------------------------------------------------------------------


def test_same_bar_squeeze_does_not_qualify_only_prior_bar_squeeze_does():
    # Row 1: crosses above upper, but squeeze is only true *at* row 1
    # (Sq_t=1), not at row 0 (Sq_{t-1}=0) -> must not fire.
    df = _feature_df(
        close=[1.0999, 1.1001],
        upper=[1.1000, 1.1000],
        lower=[0.9000, 0.9000],
        middle=[1.0500, 1.0500],
        squeeze=[False, True],
    )
    long_pred = signals.long_entry_predicate(df)
    assert bool(long_pred.iloc[1]) is False


def test_prior_bar_squeeze_qualifies():
    # Row 1: crosses above upper, and squeeze was true at row 0 (Sq_{t-1}=1)
    # even though it has since turned off at row 1 itself -> fires.
    df = _feature_df(
        close=[1.0999, 1.1001],
        upper=[1.1000, 1.1000],
        lower=[0.9000, 0.9000],
        middle=[1.0500, 1.0500],
        squeeze=[True, False],
    )
    long_pred = signals.long_entry_predicate(df)
    assert bool(long_pred.iloc[1]) is True


# ---------------------------------------------------------------------------
# Task 42: Test (C4, part) — boundary operators exactly as written
# ---------------------------------------------------------------------------


def test_close_exactly_equal_to_upper_band_is_not_a_breakout():
    df = _feature_df(
        close=[1.0990, 1.1000],  # exact equality at row 1
        upper=[1.1000, 1.1000],
        lower=[0.9000, 0.9000],
        middle=[1.0500, 1.0500],
        squeeze=[True, False],
    )
    long_pred = signals.long_entry_predicate(df)
    assert bool(long_pred.iloc[1]) is False


def test_close_exactly_equal_to_lower_band_is_not_a_breakout():
    df = _feature_df(
        close=[0.9010, 0.9000],  # exact equality at row 1
        upper=[1.1000, 1.1000],
        lower=[0.9000, 0.9000],
        middle=[1.0500, 1.0500],
        squeeze=[True, False],
    )
    short_pred = signals.short_entry_predicate(df)
    assert bool(short_pred.iloc[1]) is False


def test_bandwidth_exactly_equal_to_threshold_is_a_squeeze():
    # Eq. (13) uses non-strict <=: BW_t == Q_t counts as a squeeze. Drives
    # `features.squeeze` itself (not a reimplementation of the comparison)
    # with a constant-BandWidth fixture, so its own rolling 10th percentile
    # lands exactly on the current value — the boundary this pins down,
    # alongside the breakout-boundary tests above (Acceptance Test #4).
    n = 130
    band_window = 20
    bandwidth_window = 100
    bandwidth_series = pd.Series(
        [np.nan] * (band_window - 1) + [0.05] * (n - band_window + 1)
    )
    df = pd.DataFrame({"close": np.zeros(n)}, index=pd.RangeIndex(n))

    result = features.squeeze(
        df,
        band_window=band_window,
        ddof=0,
        multiplier=2.0,
        bandwidth_window=bandwidth_window,
        percentile=0.10,
        interpolation="linear",
        bandwidth_series=bandwidth_series,
    )
    assert bool(result.iloc[-1]) is True


# ---------------------------------------------------------------------------
# Task 43: Test (C6a) — the 5-bar toy replay
# ---------------------------------------------------------------------------


def test_toy_replay_fires_long_entry_at_bar_3_and_exit_at_bar_5():
    upper = 1.1000
    middle = 1.0950
    closes = [
        upper - 0.0002,  # bar 1
        upper - 0.0001,  # bar 2
        upper + 0.0001,  # bar 3 - long entry
        upper + 0.0003,  # bar 4 - sustained, no re-fire
        middle - 0.0001,  # bar 5 - long exit
    ]
    df = _feature_df(
        close=closes,
        upper=[upper] * 5,
        lower=[0.9000] * 5,
        middle=[middle] * 5,
        squeeze=[True] * 5,
    )
    long_pred = signals.long_entry_predicate(df)
    exit_pred = signals.long_exit_predicate(df)

    assert long_pred.tolist() == [False, False, True, False, False]
    assert exit_pred.tolist() == [False, False, False, False, True]


# ---------------------------------------------------------------------------
# Task 44: Test — direction legs are mutually exclusive
# ---------------------------------------------------------------------------


def test_corrupted_fixture_with_upper_below_lower_raises():
    # Both legs' band conditions are satisfiable simultaneously only if the
    # band construction is broken (upper < lower).
    df = _feature_df(
        close=[0.9995, 1.0000],
        upper=[1.0100, 0.9500],  # upper collapses below lower at row 1
        lower=[0.9900, 1.0500],
        middle=[1.0000, 1.0000],
        squeeze=[True, False],
    )
    with pytest.raises(SignalIntegrityError, match="both fired"):
        signals.signal_event(df)


def test_legitimate_fixture_does_not_raise():
    df = _feature_df(
        close=[1.0999, 1.1001, 1.0500],
        upper=[1.1000, 1.1000, 1.1000],
        lower=[0.9000, 0.9000, 0.9000],
        middle=[1.0500, 1.0500, 1.0500],
        squeeze=[True, False, False],
    )
    signals.signal_event(df)  # must not raise


# ---------------------------------------------------------------------------
# Task 45: Test — a sustained four-bar excursion fires exactly one event
# ---------------------------------------------------------------------------


def test_sustained_four_bar_excursion_produces_exactly_one_event():
    upper = 1.1000
    closes = [
        upper - 0.0001,  # below, prior state
        upper + 0.0001,  # crosses - fires
        upper + 0.0002,  # still above - no re-fire
        upper + 0.0003,  # still above - no re-fire
        upper + 0.0004,  # still above - no re-fire
    ]
    df = _feature_df(
        close=closes,
        upper=[upper] * 5,
        lower=[0.9000] * 5,
        middle=[1.0500] * 5,
        squeeze=[True] * 5,
    )
    long_pred = signals.long_entry_predicate(df)
    assert long_pred.sum() == 1
    assert bool(long_pred.iloc[1]) is True


# ---------------------------------------------------------------------------
# Task 41: sparse event index via flatnonzero
# ---------------------------------------------------------------------------


def test_event_index_matches_flatnonzero_positions():
    signal = pd.Series([False, True, False, True, True])
    idx = signals.event_index(signal)
    np.testing.assert_array_equal(idx, np.array([1, 3, 4], dtype=np.int64))
    assert idx.dtype == np.int64


# ---------------------------------------------------------------------------
# Task 47: Test (E16, part) — a zero-event combination reports zero here
# ---------------------------------------------------------------------------


def test_zero_event_combination_yields_empty_event_index_not_an_exception():
    n = 200
    # Flat, non-crossing series: close pinned inside the band, squeeze never
    # true, so nothing should ever fire.
    df = _feature_df(
        close=[1.0] * n,
        upper=[1.1] * n,
        lower=[0.9] * n,
        middle=[1.0] * n,
        squeeze=[False] * n,
    )
    result = signals.compute(df)
    assert len(result.event_idx) == 0
    assert len(result.direction) == 0

    table = signals.event_count_table({("EURUSD", "1H"): result})
    row = table.iloc[0]
    assert row["events_fired"] == 0
    assert row["long_events"] == 0
    assert row["short_events"] == 0


# ---------------------------------------------------------------------------
# Task 36: compute() orchestration — ungated S(t)/D(t) and exit predicates
# ---------------------------------------------------------------------------


def test_compute_returns_direction_aligned_with_event_idx():
    df = _feature_df(
        close=[1.0999, 1.1001, 1.0500, 0.8999, 0.8990],
        upper=[1.1000, 1.1000, 1.1000, 1.1000, 1.1000],
        lower=[0.9000, 0.9000, 0.9000, 0.9000, 0.9000],
        middle=[1.0500, 1.0500, 1.0500, 1.0500, 1.0500],
        squeeze=[True, False, True, True, False],
    )
    result = signals.compute(df)

    np.testing.assert_array_equal(result.event_idx, np.array([1, 3], dtype=np.int64))
    np.testing.assert_array_equal(result.direction, np.array([1, -1], dtype=np.int8))
    assert result.exit_pred_long.dtype == bool
    assert result.exit_pred_short.dtype == bool
    assert len(result.exit_pred_long) == len(df)


def test_compute_returns_read_only_arrays():
    # SignalSet is a frozen dataclass, but frozen=True only blocks attribute
    # reassignment, not in-place mutation of the arrays it holds -- these
    # must be independently marked non-writeable so a future consumer (e.g.
    # Stage 7, which reads SignalSets across combinations processed in
    # parallel per design.md) cannot silently corrupt a shared array.
    df = _feature_df(
        close=[1.0999, 1.1001, 1.0500, 0.8999, 0.8990],
        upper=[1.1000, 1.1000, 1.1000, 1.1000, 1.1000],
        lower=[0.9000, 0.9000, 0.9000, 0.9000, 0.9000],
        middle=[1.0500, 1.0500, 1.0500, 1.0500, 1.0500],
        squeeze=[True, False, True, True, False],
    )
    result = signals.compute(df)

    assert result.event_idx.flags.writeable is False
    assert result.direction.flags.writeable is False
    assert result.exit_pred_long.flags.writeable is False
    assert result.exit_pred_short.flags.writeable is False

    with pytest.raises(ValueError, match="read-only"):
        result.event_idx[0] = 999


def test_compute_does_not_mutate_input():
    df = _feature_df(
        close=[1.0999, 1.1001, 1.0500],
        upper=[1.1000, 1.1000, 1.1000],
        lower=[0.9000, 0.9000, 0.9000],
        middle=[1.0500, 1.0500, 1.0500],
        squeeze=[True, False, False],
    )
    before = df.copy(deep=True)
    signals.compute(df)
    pd.testing.assert_frame_equal(df, before)


# ---------------------------------------------------------------------------
# run(): loads Stage 2 features per combination and computes Stage 3 signals
# ---------------------------------------------------------------------------


def test_run_loads_features_and_computes_one_signal_set_per_combination(tmp_path):
    paths = _paths(tmp_path)
    config = _config()
    config = FrozenParams(
        meta=config.meta,
        calendar=config.calendar,
        universe={"instruments": ["EURUSD", "GBPUSD"], "timeframes": ["1H"]},
        indicators=config.indicators,
        execution=config.execution,
        portfolio=config.portfolio,
        costs=config.costs,
        data_quality=config.data_quality,
        metrics=config.metrics,
        config_hash="cfg-hash",
    )

    n = 300
    # Each instrument gets its own seed, derived deterministically from the
    # (instrument, timeframe) pair, so the two fixtures are pairwise
    # distinct -- a shared/sequential seed could hide `run()` reading the
    # wrong instrument's feature file, since both fixtures would look
    # equally plausible regardless of which one `run()` actually loaded.
    feature_tables: dict[tuple[str, str], pd.DataFrame] = {}
    for instrument in ("EURUSD", "GBPUSD"):
        rng = np.random.default_rng(_fixture_seed(instrument, "1H"))
        close = 1.10 + np.cumsum(rng.normal(0.0, 0.0005, n))
        high = close + rng.uniform(0.0001, 0.0003, n)
        low = close - rng.uniform(0.0001, 0.0003, n)
        bid_df = pd.DataFrame(
            {
                "bar_start_ts": pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC"),
                "open": close,
                "high": high,
                "low": low,
                "close": close,
            }
        )
        feature_table = features.compute(bid_df, config)
        feature_tables[(instrument, "1H")] = feature_table
        features.write_features(paths, feature_table, instrument, "1H", config.config_hash)

    signal_sets = signals.run(paths, config)

    assert set(signal_sets) == {("EURUSD", "1H"), ("GBPUSD", "1H")}

    # The two combinations must actually differ -- otherwise the per-key
    # comparison below couldn't discriminate a cross-load bug in the first
    # place (both keys would trivially "match" a swapped assignment too).
    eur, gbp = signal_sets[("EURUSD", "1H")], signal_sets[("GBPUSD", "1H")]
    assert not np.array_equal(eur.exit_pred_long, gbp.exit_pred_long)

    for key, signal_set in signal_sets.items():
        assert isinstance(signal_set, signals.SignalSet)
        assert len(signal_set.exit_pred_long) == n

        # `run()`'s SignalSet for this key must match an independent
        # `compute()` over *that same key's* own feature table -- not
        # another combination's -- which is exactly what a cross-load
        # regression in `run()` (e.g. a transposed loop variable) would
        # break.
        expected = signals.compute(feature_tables[key])
        np.testing.assert_array_equal(signal_set.event_idx, expected.event_idx)
        np.testing.assert_array_equal(signal_set.direction, expected.direction)
        np.testing.assert_array_equal(signal_set.exit_pred_long, expected.exit_pred_long)
        np.testing.assert_array_equal(signal_set.exit_pred_short, expected.exit_pred_short)
