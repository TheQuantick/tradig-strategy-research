"""Stage 2 acceptance tests (tasks.md section 2). Fixtures are synthetic and
small by design — these exercise `features.py`'s pure indicator functions
directly rather than the full 60-combination `features.run()`.
"""

from __future__ import annotations

import zlib

import numpy as np
import pandas as pd
import pytest

from strategy import dataio, features
from strategy.config import FrozenParams
from strategy.errors import FeatureIntegrityError
from strategy.paths import Paths


def _config(**indicator_overrides) -> FrozenParams:
    indicators = {
        "middle_band_window": 20,
        "stdev_ddof": 0,
        "band_multiplier": 2.0,
        "bandwidth_window": 100,
        "squeeze_percentile": 0.10,
        "percentile_interpolation": "linear",
        "atr_window": 14,
        "atr_alpha": 1 / 14,
        **indicator_overrides,
    }
    return FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={},
        indicators=indicators,
        execution={"warmup_bars": 119},
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash="test-config-hash",
    )


def _bars(n: int, *, seed: int = 0, base_price: float = 1.10) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = base_price + np.cumsum(rng.normal(0.0, 0.0005, n))
    high = close + rng.uniform(0.0001, 0.0003, n)
    low = close - rng.uniform(0.0001, 0.0003, n)
    open_ = close + rng.normal(0.0, 0.0001, n)
    ts = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    return pd.DataFrame(
        {
            "bar_start_ts": ts,
            "open": open_.astype("float64"),
            "high": high.astype("float64"),
            "low": low.astype("float64"),
            "close": close.astype("float64"),
        }
    )


def _fixture_seed(instrument: str, timeframe: str, side: str) -> int:
    """Deterministic, distinct seed per (instrument, timeframe, side) triple —
    `zlib.crc32` rather than Python's `hash()`, which is randomised per
    process for strings and would make failures non-reproducible.
    """
    return zlib.crc32(f"{instrument}:{timeframe}:{side}".encode("utf-8"))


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
# Task 30: Test (C4, part) — BandWidth algebraic identity
# ---------------------------------------------------------------------------


def test_bandwidth_identity_holds_on_a_full_real_series():
    df = _bars(300)
    config = _config()
    result = features.compute(df, config)  # raises AssertionError if broken

    identity = 4.0 * result["stddev"] / result["middle"]
    valid = result["bandwidth"].notna()
    np.testing.assert_allclose(
        result.loc[valid, "bandwidth"], identity.loc[valid], rtol=1e-9, atol=1e-12
    )


def test_bandwidth_identity_fails_with_a_mismatched_band_multiplier():
    df = _bars(300)
    middle = features.middle_band(df, window=20)
    stddev = features.population_stdev(df, window=20, ddof=0)
    upper = middle + 2.0 * stddev
    lower = middle - 1.9 * stddev  # deliberately mismatched multiplier
    broken_bandwidth = (upper - lower) / middle

    identity = 4.0 * stddev / middle
    valid = broken_bandwidth.notna()
    with pytest.raises(AssertionError):
        np.testing.assert_allclose(
            broken_bandwidth.loc[valid], identity.loc[valid], rtol=1e-9, atol=1e-12
        )


# ---------------------------------------------------------------------------
# Task 31: population vs sample stdev fixture
# ---------------------------------------------------------------------------


def test_population_stdev_matches_and_sample_variant_fails():
    df = _bars(50)
    population = features.population_stdev(df, window=20, ddof=0)
    sample = df["close"].astype("float64").rolling(20).std(ddof=1)

    valid = population.notna() & sample.notna()
    ratio = sample.loc[valid] / population.loc[valid]
    np.testing.assert_allclose(ratio, np.sqrt(20 / 19), rtol=1e-9)

    with pytest.raises(AssertionError):
        np.testing.assert_allclose(sample.loc[valid], population.loc[valid], rtol=1e-9)


# ---------------------------------------------------------------------------
# Task 32: Wilder ATR fixture distinguishes it from a 14-bar simple mean
# ---------------------------------------------------------------------------


def test_wilder_atr_differs_from_a_14_bar_simple_mean_of_true_range():
    n = 60
    rng = np.random.default_rng(1)
    close = 1.10 + np.cumsum(rng.normal(0.0, 0.001, n))
    high = close + rng.uniform(0.0005, 0.0015, n)
    low = close - rng.uniform(0.0005, 0.0015, n)
    df = pd.DataFrame(
        {
            "bar_start_ts": pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC"),
            "open": close,
            "high": high,
            "low": low,
            "close": close,
        }
    )

    tr = features.true_range(df)
    wilder = features.wilder_atr(df, alpha=1 / 14)
    simple_mean = tr.rolling(14).mean()

    valid = wilder.notna() & simple_mean.notna()
    assert not np.allclose(wilder.loc[valid], simple_mean.loc[valid], rtol=1e-6)


# ---------------------------------------------------------------------------
# Task 33: percentile interpolation fixture
# ---------------------------------------------------------------------------


def test_percentile_interpolation_is_linear_between_observations():
    # A 100-value window engineered so the 10th percentile falls strictly
    # between two observations under linear interpolation.
    values = np.arange(1, 101, dtype="float64")
    bw = pd.Series(values)

    thr = bw.rolling(100).quantile(0.10, interpolation="linear")
    expected = np.percentile(values, 10, method="linear")
    assert thr.iloc[-1] == pytest.approx(expected)
    # 1..100 has no value at 10.9; the fixture must land strictly between two
    # observations, otherwise this test would not discriminate interpolation
    # methods from a nearest-rank convention.
    assert expected == pytest.approx(10.9)
    assert expected not in values


def test_squeeze_threshold_actually_uses_the_configured_interpolation():
    # Unlike the fixture above (which only checks pandas/numpy semantics),
    # this drives the production function itself, so it would catch a
    # regression where `interpolation` stops being threaded through from
    # config. See test_squeeze_threshold_actually_uses_the_configured_
    # percentile below for the equivalent check on `percentile`.
    df = _bars(300)
    linear = features.squeeze_threshold(
        df,
        band_window=20,
        ddof=0,
        multiplier=2.0,
        bandwidth_window=100,
        percentile=0.10,
        interpolation="linear",
    )
    lower = features.squeeze_threshold(
        df,
        band_window=20,
        ddof=0,
        multiplier=2.0,
        bandwidth_window=100,
        percentile=0.10,
        interpolation="lower",
    )
    valid = linear.notna() & lower.notna()
    assert valid.any()
    # "linear" and "lower" interpolation only agree when the percentile lands
    # exactly on an observation; with continuous BandWidth data that is never
    # the case, so a real difference here proves `interpolation` reached the
    # underlying `Series.rolling(...).quantile(...)` call.
    assert not np.allclose(linear.loc[valid], lower.loc[valid])


def test_squeeze_threshold_actually_uses_the_configured_percentile():
    # Companion to the interpolation test above: drives squeeze_threshold
    # with two different `percentile` values on the same fixture, so a
    # regression where `percentile` stops being threaded through from config
    # (e.g. a hardcoded 0.10) would fail this rather than go unnoticed.
    df = _bars(300)
    low_percentile = features.squeeze_threshold(
        df,
        band_window=20,
        ddof=0,
        multiplier=2.0,
        bandwidth_window=100,
        percentile=0.10,
        interpolation="linear",
    )
    high_percentile = features.squeeze_threshold(
        df,
        band_window=20,
        ddof=0,
        multiplier=2.0,
        bandwidth_window=100,
        percentile=0.50,
        interpolation="linear",
    )
    valid = low_percentile.notna() & high_percentile.notna()
    assert valid.any()
    assert not np.allclose(low_percentile.loc[valid], high_percentile.loc[valid])


# ---------------------------------------------------------------------------
# Task 34: Test (E14) — Tier 2 cross-check, vacuous here
# ---------------------------------------------------------------------------


def test_tier2_cross_check_is_vacuous_with_no_tier2_indicator():
    tier2 = {name: tier for name, tier in features.IMPLEMENTATION_TIERS.items() if "Tier 2" in tier}
    if not tier2:
        pytest.skip(
            "E14 vacuous: no Tier 2 indicator is recorded in IMPLEMENTATION_TIERS "
            "(design.md: all four indicator families are Tier 1)"
        )
    pytest.fail("A Tier 2 indicator was added without a cross-check test — implement one")


# ---------------------------------------------------------------------------
# Task 35: indicator functions do not mutate their input
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fn, kwargs",
    [
        (features.middle_band, {"window": 20}),
        (features.population_stdev, {"window": 20, "ddof": 0}),
        (features.upper_band, {"window": 20, "ddof": 0, "multiplier": 2.0}),
        (features.lower_band, {"window": 20, "ddof": 0, "multiplier": 2.0}),
        (features.bandwidth, {"window": 20, "ddof": 0, "multiplier": 2.0}),
        (
            features.squeeze_threshold,
            {
                "band_window": 20,
                "ddof": 0,
                "multiplier": 2.0,
                "bandwidth_window": 100,
                "percentile": 0.10,
                "interpolation": "linear",
            },
        ),
        (
            features.squeeze,
            {
                "band_window": 20,
                "ddof": 0,
                "multiplier": 2.0,
                "bandwidth_window": 100,
                "percentile": 0.10,
                "interpolation": "linear",
            },
        ),
        (features.true_range, {}),
        (features.wilder_atr, {"alpha": 1 / 14}),
    ],
)
def test_indicator_functions_do_not_mutate_input(fn, kwargs):
    df = _bars(150)
    before = df.copy(deep=True)
    fn(df, **kwargs)
    pd.testing.assert_frame_equal(df, before)


def test_compute_does_not_mutate_input():
    df = _bars(300)
    before = df.copy(deep=True)
    features.compute(df, _config())
    pd.testing.assert_frame_equal(df, before)


# ---------------------------------------------------------------------------
# `_check_precomputed`: a precomputed series inconsistent with the window
# arguments given alongside it must be rejected, not silently accepted.
# ---------------------------------------------------------------------------


def test_upper_band_rejects_a_precomputed_middle_from_a_different_window():
    df = _bars(300)
    wrong_window_middle = features.middle_band(df, window=10)
    with pytest.raises(ValueError, match="first valid index"):
        features.upper_band(df, window=20, ddof=0, multiplier=2.0, middle=wrong_window_middle)


def test_bandwidth_rejects_a_precomputed_upper_from_a_different_window():
    df = _bars(300)
    wrong_window_upper = features.upper_band(df, window=10, ddof=0, multiplier=2.0)
    with pytest.raises(ValueError, match="first valid index"):
        features.bandwidth(df, window=20, ddof=0, multiplier=2.0, upper=wrong_window_upper)


def test_squeeze_threshold_rejects_a_precomputed_bandwidth_from_a_different_band_window():
    df = _bars(300)
    wrong_band_window_bw = features.bandwidth(df, window=10, ddof=0, multiplier=2.0)
    with pytest.raises(ValueError, match="first valid index"):
        features.squeeze_threshold(
            df,
            band_window=20,
            ddof=0,
            multiplier=2.0,
            bandwidth_window=100,
            percentile=0.10,
            interpolation="linear",
            bandwidth_series=wrong_band_window_bw,
        )


def test_check_precomputed_rejects_a_series_misaligned_with_df():
    df = _bars(300)
    truncated = features.middle_band(df, window=20).iloc[:200]
    with pytest.raises(ValueError, match="does not align with df"):
        features.upper_band(df, window=20, ddof=0, multiplier=2.0, middle=truncated)


# ---------------------------------------------------------------------------
# Additional coverage: float32 upcast, warm-up NaN preservation, persistence
# ---------------------------------------------------------------------------


def test_float32_close_is_upcast_before_rolling_stdev():
    df = _bars(50)
    df32 = df.copy()
    df32["close"] = df32["close"].astype("float32")

    result = features.population_stdev(df32, window=20, ddof=0)
    assert result.dtype == np.float64

    # The function must upcast to float64 *before* the rolling computation —
    # verified by matching a rolling stdev computed directly on an explicitly
    # upcast series, not one left in float32 (Section: float32 loses
    # meaningful precision for a rolling stdev that subtracts nearly-equal
    # large-magnitude numbers).
    expected = df32["close"].astype("float64").rolling(20).std(ddof=0)
    pd.testing.assert_series_equal(result, expected)


def test_warmup_nans_are_not_filled_and_first_tradeable_index_published():
    df = _bars(300)
    config = _config()
    result = features.compute(df, config)

    assert result["sq_threshold"].iloc[:118].isna().all()
    assert result["sq_threshold"].iloc[118:].notna().all()
    assert result.attrs["first_tradeable_index"] == 119


def test_write_features_round_trip(tmp_path):
    paths = _paths(tmp_path)

    df = _bars(150)
    result = features.compute(df, _config())
    out_path = features.write_features(paths, result, "EURUSD", "1H", "deadbeef")

    assert out_path == paths.data_interim / "EURUSD" / "1H" / "features" / "features.parquet"

    import pyarrow.parquet as pq

    table = pq.read_table(out_path)
    assert table.schema.metadata[b"config_hash"] == b"deadbeef"
    assert table.num_rows == len(df)


# ---------------------------------------------------------------------------
# Task 30-35 support: orchestration coverage and integrity-guard behaviour
# ---------------------------------------------------------------------------


def test_run_loads_interim_bid_and_writes_one_feature_table_per_combination(tmp_path):
    paths = _paths(tmp_path)
    paths.data_raw.mkdir(parents=True)

    # Every (instrument, timeframe, side) fixture gets its own seed, derived
    # deterministically from the triple itself, so all eight fixtures are
    # pairwise distinct. A shared seed across sides could only catch `run()`
    # reading the wrong side (bid vs ask); a shared seed across instruments
    # or timeframes could equally hide `run()` reading the wrong instrument
    # or timeframe — both must be individually distinguishable for the
    # content assertion below to mean anything.
    bid_fixtures: dict[tuple[str, str], pd.DataFrame] = {}
    for instrument in ("EURUSD", "GBPUSD"):
        for timeframe in ("1H", "4H"):
            bid = _bars(150, seed=_fixture_seed(instrument, timeframe, "bid"))
            ask = _bars(150, seed=_fixture_seed(instrument, timeframe, "ask"))
            bid_fixtures[(instrument, timeframe)] = bid
            dataio.write_interim(paths, bid, instrument, timeframe, "bid", config_hash="cfg-hash")
            dataio.write_interim(paths, ask, instrument, timeframe, "ask", config_hash="cfg-hash")

    config = _config()
    config = FrozenParams(
        meta=config.meta,
        calendar=config.calendar,
        universe={"instruments": ["EURUSD", "GBPUSD"], "timeframes": ["1H", "4H"]},
        indicators=config.indicators,
        execution=config.execution,
        portfolio=config.portfolio,
        costs=config.costs,
        data_quality=config.data_quality,
        metrics=config.metrics,
        config_hash="cfg-hash",
    )

    written = features.run(paths, config)

    assert set(written) == {
        ("EURUSD", "1H"),
        ("EURUSD", "4H"),
        ("GBPUSD", "1H"),
        ("GBPUSD", "4H"),
    }
    for (instrument, timeframe), out_path in written.items():
        assert out_path == paths.data_interim / instrument / timeframe / "features" / "features.parquet"
        assert out_path.exists()

        import pyarrow.parquet as pq

        table = pq.read_table(out_path)
        assert table.schema.metadata[b"config_hash"] == b"cfg-hash"
        assert table.schema.metadata[b"instrument"] == instrument.encode("utf-8")
        assert table.num_rows == 150

        written_close = pd.read_parquet(out_path, columns=["close"])["close"].reset_index(drop=True)
        bid_close = bid_fixtures[(instrument, timeframe)]["close"].reset_index(drop=True)
        pd.testing.assert_series_equal(written_close, bid_close, check_names=False)


def test_run_propagates_missing_interim_file_as_file_not_found_error(tmp_path):
    paths = _paths(tmp_path)
    paths.data_raw.mkdir(parents=True)
    # No interim files written: `run()` must not swallow the missing-input
    # signal from `dataio.load_interim`.
    config = FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={"instruments": ["EURUSD"], "timeframes": ["1H"]},
        indicators=_config().indicators,
        execution={"warmup_bars": 119},
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash="cfg-hash",
    )
    with pytest.raises(FileNotFoundError):
        features.run(paths, config)


def test_assert_bandwidth_identity_raises_feature_integrity_error_not_assertion_error():
    # A bare `assert` is compiled out under `python -O`/PYTHONOPTIMIZE=1,
    # which would silently disable this guard; it must raise an ordinary
    # exception instead so the check cannot be optimised away.
    broken = pd.DataFrame(
        {
            "middle": [1.0, 1.0],
            "stddev": [0.1, 0.1],
            "bandwidth": [0.5, 0.5],  # inconsistent with 4*stddev/middle == 0.4
        }
    )
    with pytest.raises(FeatureIntegrityError, match="Eq. \\(11\\) identity"):
        features._assert_bandwidth_identity(broken)


def test_assert_warmup_indices_raises_feature_integrity_error_not_assertion_error():
    df = _bars(300)
    result = features.compute(df, _config())
    corrupted = result.copy()
    corrupted.loc[0, "tr"] = 0.0  # first valid index shifts from 1 to 0

    with pytest.raises(FeatureIntegrityError, match="first non-NaN index"):
        features._assert_warmup_indices(corrupted, band_window=20, bandwidth_window=100)
