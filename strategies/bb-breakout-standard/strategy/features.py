"""Stage 2: indicators as pure, vectorised, stateless functions of the bid series.

Every function here has signature `f(df: DataFrame, **params) -> Series`, holds no
hidden state, never mutates its input, and upcasts to float64 before any rolling
statistic is computed (a rolling population stdev on a high-numeric-level
instrument subtracts nearly equal large numbers; float32 loses meaningful
precision there). Nothing in this stage knows about positions — `compute()` only
adds indicator columns to the bid feature table; gating on those columns is
Stage 3's job.

Every parameter is read from `FrozenParams.indicators`; no strategy constant
(20, 2.0, 100, 0.10, 14) is a literal in this module. All four indicator
families are expressible as `rolling`/`ewm` operations, so every entry in
`IMPLEMENTATION_TIERS` is Tier 1 (numpy/pandas) — see design.md's backtesting
layer discussion.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from strategy import dataio
from strategy.config import FrozenParams
from strategy.errors import FeatureIntegrityError
from strategy.paths import Paths

# Tolerance for the Eq. (11) algebraic identity check. This is a floating-point
# comparison epsilon, not a strategy parameter, so it is not a "numeric literal"
# in the sense the specification means by that phrase (Section 3's named
# constants 20, 2.0, 100, 0.10, 14).
_BANDWIDTH_IDENTITY_RTOL = 1e-9
_BANDWIDTH_IDENTITY_ATOL = 1e-12

FEATURE_COLUMNS = [
    "bar_start_ts",
    "open",
    "high",
    "low",
    "close",
    "middle",
    "stddev",
    "upper",
    "lower",
    "bandwidth",
    "sq_threshold",
    "squeeze",
    "tr",
    "atr",
]

IMPLEMENTATION_TIERS: dict[str, str] = {
    "middle": "Tier 1 (pandas rolling)",
    "stddev": "Tier 1 (pandas rolling)",
    "upper": "Tier 1 (pandas rolling)",
    "lower": "Tier 1 (pandas rolling)",
    "bandwidth": "Tier 1 (pandas rolling)",
    "sq_threshold": "Tier 1 (pandas rolling)",
    "squeeze": "Tier 1 (pandas rolling)",
    "tr": "Tier 1 (numpy/pandas)",
    "atr": "Tier 1 (pandas ewm)",
}


# ---------------------------------------------------------------------------
# Indicator functions — one per indicator, pure, never mutating `df`
# ---------------------------------------------------------------------------


def _check_precomputed(
    series: pd.Series, df: pd.DataFrame, *, name: str, expected_first_valid: int
) -> None:
    """Cheap consistency check for a caller-supplied precomputed series (the
    memoization path `compute()` uses to avoid recomputing shared indicators).

    Does not recompute `series` — that would defeat the point of memoizing it
    — but a rolling-window indicator's warm-up boundary is a fingerprint of
    the window it was built with, so comparing `first_valid_index()` against
    what the window arguments given *here* imply catches the common misuse of
    passing in a series built with a different window, at O(1) extra cost.
    """
    if len(series) != len(df) or not series.index.equals(df.index):
        raise ValueError(
            f"precomputed {name!r} does not align with df "
            f"({len(series)} rows vs df's {len(df)}, or a mismatched index)"
        )
    actual_first_valid = series.first_valid_index()
    if actual_first_valid is not None and actual_first_valid != expected_first_valid:
        raise ValueError(
            f"precomputed {name!r} has first valid index {actual_first_valid}, "
            f"expected {expected_first_valid} from the window arguments given here — "
            "it looks like it was computed with different parameters"
        )


def middle_band(df: pd.DataFrame, *, window: int) -> pd.Series:
    """Eq. (7): SMA(window) of Close."""
    close = df["close"].astype("float64")
    return close.rolling(window).mean()


def population_stdev(df: pd.DataFrame, *, window: int, ddof: int) -> pd.Series:
    """Eq. (8): population standard deviation of Close (ddof=0), not sample."""
    close = df["close"].astype("float64")
    return close.rolling(window).std(ddof=ddof)


def upper_band(
    df: pd.DataFrame,
    *,
    window: int,
    ddof: int,
    multiplier: float,
    middle: pd.Series | None = None,
    stddev: pd.Series | None = None,
) -> pd.Series:
    """Eq. (9): middle + multiplier * population stdev.

    `middle`/`stddev` may be passed in already computed (as `compute()` does)
    to avoid recomputing them; omitted, each is computed from `df` as usual.
    A passed-in series is checked for consistency with `window` (see
    `_check_precomputed`) rather than trusted blindly.
    """
    if middle is None:
        middle = middle_band(df, window=window)
    else:
        _check_precomputed(middle, df, name="middle", expected_first_valid=window - 1)
    if stddev is None:
        stddev = population_stdev(df, window=window, ddof=ddof)
    else:
        _check_precomputed(stddev, df, name="stddev", expected_first_valid=window - 1)
    return middle + multiplier * stddev


def lower_band(
    df: pd.DataFrame,
    *,
    window: int,
    ddof: int,
    multiplier: float,
    middle: pd.Series | None = None,
    stddev: pd.Series | None = None,
) -> pd.Series:
    """Eq. (10): middle - multiplier * population stdev.

    `middle`/`stddev` may be passed in already computed (as `compute()` does)
    to avoid recomputing them; omitted, each is computed from `df` as usual.
    A passed-in series is checked for consistency with `window` (see
    `_check_precomputed`) rather than trusted blindly.
    """
    if middle is None:
        middle = middle_band(df, window=window)
    else:
        _check_precomputed(middle, df, name="middle", expected_first_valid=window - 1)
    if stddev is None:
        stddev = population_stdev(df, window=window, ddof=ddof)
    else:
        _check_precomputed(stddev, df, name="stddev", expected_first_valid=window - 1)
    return middle - multiplier * stddev


def bandwidth(
    df: pd.DataFrame,
    *,
    window: int,
    ddof: int,
    multiplier: float,
    middle: pd.Series | None = None,
    upper: pd.Series | None = None,
    lower: pd.Series | None = None,
) -> pd.Series:
    """Eq. (11): (upper - lower) / middle.

    `middle`/`upper`/`lower` may be passed in already computed (as `compute()`
    does) to avoid recomputing them. This deliberately still divides the
    (possibly reused) `upper - lower` by `middle` rather than taking a
    algebraic shortcut through `stddev` directly: `_assert_bandwidth_identity`
    depends on this function using the *same* upper/lower construction as the
    rest of the pipeline to be able to catch a mismatched-multiplier defect.
    A passed-in series is checked for consistency with `window` (see
    `_check_precomputed`) rather than trusted blindly.
    """
    if middle is None:
        middle = middle_band(df, window=window)
    else:
        _check_precomputed(middle, df, name="middle", expected_first_valid=window - 1)
    if upper is None:
        upper = upper_band(df, window=window, ddof=ddof, multiplier=multiplier, middle=middle)
    else:
        _check_precomputed(upper, df, name="upper", expected_first_valid=window - 1)
    if lower is None:
        lower = lower_band(df, window=window, ddof=ddof, multiplier=multiplier, middle=middle)
    else:
        _check_precomputed(lower, df, name="lower", expected_first_valid=window - 1)
    return (upper - lower) / middle


def squeeze_threshold(
    df: pd.DataFrame,
    *,
    band_window: int,
    ddof: int,
    multiplier: float,
    bandwidth_window: int,
    percentile: float,
    interpolation: str,
    bandwidth_series: pd.Series | None = None,
) -> pd.Series:
    """Eq. (12): rolling `percentile`-th percentile of BandWidth over
    `bandwidth_window` values inclusive of the current bar, linear
    interpolation pinned explicitly (a pandas default that has changed across
    versions).

    `bandwidth_series` may be passed in already computed (as `compute()`
    does) to avoid recomputing it; omitted, it is computed from `df` as usual.
    A passed-in series is checked for consistency with `band_window` (see
    `_check_precomputed`) rather than trusted blindly.
    """
    bw = bandwidth_series
    if bw is None:
        bw = bandwidth(df, window=band_window, ddof=ddof, multiplier=multiplier)
    else:
        _check_precomputed(bw, df, name="bandwidth_series", expected_first_valid=band_window - 1)
    return bw.rolling(bandwidth_window).quantile(percentile, interpolation=interpolation)


def squeeze(
    df: pd.DataFrame,
    *,
    band_window: int,
    ddof: int,
    multiplier: float,
    bandwidth_window: int,
    percentile: float,
    interpolation: str,
    bandwidth_series: pd.Series | None = None,
    threshold_series: pd.Series | None = None,
) -> pd.Series:
    """Eq. (13): Sq_t = 1[BW_t <= Q_t], unshifted. The Sq_{t-1} read used by
    the entry predicates (Eqs. 16-17) is Stage 3's responsibility, not this
    module's — see specs/signal-generation/spec.md.

    Returned as the nullable pandas "boolean" dtype: a plain `bw <= thr`
    comparison evaluates `NaN <= NaN` as `False`, not `NaN`, which would
    silently turn every warm-up row into a real (and wrong) "not squeezed"
    reading instead of leaving it unfilled.

    `bandwidth_series`/`threshold_series` may be passed in already computed
    (as `compute()` does) to avoid recomputing them; omitted, each is
    computed from `df` as usual. A passed-in series is checked for
    consistency with `band_window`/`bandwidth_window` (see
    `_check_precomputed`) rather than trusted blindly.
    """
    bw = bandwidth_series
    if bw is None:
        bw = bandwidth(df, window=band_window, ddof=ddof, multiplier=multiplier)
    else:
        _check_precomputed(bw, df, name="bandwidth_series", expected_first_valid=band_window - 1)
    thr = threshold_series
    if thr is None:
        thr = squeeze_threshold(
            df,
            band_window=band_window,
            ddof=ddof,
            multiplier=multiplier,
            bandwidth_window=bandwidth_window,
            percentile=percentile,
            interpolation=interpolation,
            bandwidth_series=bw,
        )
    else:
        _check_precomputed(
            thr,
            df,
            name="threshold_series",
            expected_first_valid=band_window - 1 + bandwidth_window - 1,
        )
    result = (bw <= thr).astype("boolean")
    result[bw.isna() | thr.isna()] = pd.NA
    return result


def true_range(df: pd.DataFrame) -> pd.Series:
    """Eq. (14): max(H-L, |H - C_{t-1}|, |L - C_{t-1}|). `skipna=False` on the
    row-wise max so a missing prior close (row 0) propagates to NaN rather
    than silently falling back to the two terms that do not need it."""
    high = df["high"].astype("float64")
    low = df["low"].astype("float64")
    close = df["close"].astype("float64")
    prev_close = close.shift(1)
    candidates = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    )
    return candidates.max(axis=1, skipna=False)


def wilder_atr(
    df: pd.DataFrame, *, alpha: float, true_range_series: pd.Series | None = None
) -> pd.Series:
    """Eq. (15): Wilder's smoothing, exactly `ewm(alpha=1/14, adjust=False)` on
    True Range — not a 14-bar simple mean. `alpha` is read from config as
    `1/atr_window` precomputed, so this module contains no bare `1/14`.

    `true_range_series` may be passed in already computed (as `compute()`
    does) to avoid recomputing it; omitted, it is computed from `df` as usual.
    Checked for alignment with `df` (see `_check_precomputed`) — True Range's
    warm-up boundary is fixed at row 1 regardless of `alpha`, so unlike the
    other indicators there is no window mismatch to fingerprint here, only a
    misaligned/wrong-source series.
    """
    if true_range_series is None:
        tr = true_range(df)
    else:
        _check_precomputed(true_range_series, df, name="true_range_series", expected_first_valid=1)
        tr = true_range_series
    return tr.ewm(alpha=alpha, adjust=False).mean()


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


def _assert_bandwidth_identity(features: pd.DataFrame) -> None:
    """Eq. (11)'s right-hand identity: BW_t == 4*s_t/BB0_t. A cheap check that
    catches a broken band construction (e.g. a mismatched multiplier between
    the upper and lower band) before it silently reaches Stage 3.

    Raises `FeatureIntegrityError` rather than using a bare `assert`: `assert`
    is compiled out entirely under `python -O`/`PYTHONOPTIMIZE=1`, which would
    silently disable this guard instead of skipping only the check's cost.
    """
    identity = 4.0 * features["stddev"] / features["middle"]
    valid = features["bandwidth"].notna() & identity.notna()
    if not np.allclose(
        features.loc[valid, "bandwidth"],
        identity.loc[valid],
        rtol=_BANDWIDTH_IDENTITY_RTOL,
        atol=_BANDWIDTH_IDENTITY_ATOL,
    ):
        raise FeatureIntegrityError("BandWidth fails the Eq. (11) identity BW_t == 4*s_t/BB0_t")


def _assert_warmup_indices(
    features: pd.DataFrame, *, band_window: int, bandwidth_window: int
) -> None:
    """Check the first non-NaN index of every indicator matches the warm-up
    arithmetic the specification implies: a `rolling(N)` indicator's first
    valid row is `N - 1` (0-indexed); a rolling indicator built on top of
    another rolling indicator's output compounds the two warm-ups. True Range
    (and therefore Wilder's ATR, seeded from it via `ewm`) needs exactly one
    prior close, so both are first valid at row 1 regardless of the
    specification's nominal "14 bars" table entry, which describes how many
    TR observations feed the *classic* Wilder seed, not this pandas `ewm`
    formulation the specification itself pins as equivalent (Eq. 15 note).

    Raises `FeatureIntegrityError` rather than using a bare `assert`, for the
    same reason as `_assert_bandwidth_identity` above.
    """
    band_first_valid = band_window - 1
    threshold_first_valid = band_first_valid + bandwidth_window - 1
    tr_first_valid = 1

    expected = {
        "middle": band_first_valid,
        "stddev": band_first_valid,
        "upper": band_first_valid,
        "lower": band_first_valid,
        "bandwidth": band_first_valid,
        "sq_threshold": threshold_first_valid,
        "squeeze": threshold_first_valid,
        "tr": tr_first_valid,
        "atr": tr_first_valid,
    }
    for column, expected_index in expected.items():
        actual_index = features[column].first_valid_index()
        if actual_index != expected_index:
            raise FeatureIntegrityError(
                f"{column} first non-NaN index is {actual_index}, "
                f"expected {expected_index} from warm-up arithmetic"
            )


def compute(df: pd.DataFrame, config: FrozenParams) -> pd.DataFrame:
    """Add every Stage 2 indicator column to a copy of `df` (never mutating
    the input), asserting the Eq. (11) identity and every warm-up boundary
    before returning. `df` must be the bid series — signals are computed on
    bid consistently across all 60 combinations (Section 7).

    Each indicator function is called exactly once here and its result is
    threaded into the functions built on top of it (`upper`/`lower` reuse
    `middle`/`stddev`, `bandwidth` reuses `upper`/`lower`, and so on), rather
    than letting every function recompute its dependencies from `df` — the
    same functions remain independently callable (and are exercised that way
    by the indicator-level tests) with their dependencies recomputed from
    `df` when called standalone.
    """
    ind = config.indicators
    band_window = int(ind["middle_band_window"])
    ddof = int(ind["stdev_ddof"])
    multiplier = float(ind["band_multiplier"])
    bandwidth_window = int(ind["bandwidth_window"])
    percentile = float(ind["squeeze_percentile"])
    interpolation = str(ind["percentile_interpolation"])
    atr_alpha = float(ind["atr_alpha"])

    middle = middle_band(df, window=band_window)
    stddev = population_stdev(df, window=band_window, ddof=ddof)
    upper = upper_band(
        df, window=band_window, ddof=ddof, multiplier=multiplier, middle=middle, stddev=stddev
    )
    lower = lower_band(
        df, window=band_window, ddof=ddof, multiplier=multiplier, middle=middle, stddev=stddev
    )
    bw = bandwidth(
        df,
        window=band_window,
        ddof=ddof,
        multiplier=multiplier,
        middle=middle,
        upper=upper,
        lower=lower,
    )
    threshold = squeeze_threshold(
        df,
        band_window=band_window,
        ddof=ddof,
        multiplier=multiplier,
        bandwidth_window=bandwidth_window,
        percentile=percentile,
        interpolation=interpolation,
        bandwidth_series=bw,
    )
    sq = squeeze(
        df,
        band_window=band_window,
        ddof=ddof,
        multiplier=multiplier,
        bandwidth_window=bandwidth_window,
        percentile=percentile,
        interpolation=interpolation,
        bandwidth_series=bw,
        threshold_series=threshold,
    )
    tr = true_range(df)
    atr = wilder_atr(df, alpha=atr_alpha, true_range_series=tr)

    result = df.copy()
    result["middle"] = middle
    result["stddev"] = stddev
    result["upper"] = upper
    result["lower"] = lower
    result["bandwidth"] = bw
    result["sq_threshold"] = threshold
    result["squeeze"] = sq
    result["tr"] = tr
    result["atr"] = atr

    _assert_bandwidth_identity(result)
    _assert_warmup_indices(result, band_window=band_window, bandwidth_window=bandwidth_window)

    result.attrs["config_hash"] = config.config_hash
    result.attrs["first_tradeable_index"] = int(config.execution["warmup_bars"])
    result.attrs["implementation_tiers"] = dict(IMPLEMENTATION_TIERS)
    return result


def write_features(
    paths: Paths, features: pd.DataFrame, instrument: str, timeframe: str, config_hash: str
) -> Path:
    """Persist a feature table to `data/interim/{instrument}/{timeframe}/features/`,
    config hash in the Parquet metadata — same convention as `dataio.write_interim`."""
    out_dir = paths.data_interim / instrument / timeframe / "features"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "features.parquet"

    table = pa.Table.from_pandas(features[FEATURE_COLUMNS], preserve_index=False)
    existing_meta = table.schema.metadata or {}
    table = table.replace_schema_metadata(
        {
            **existing_meta,
            b"config_hash": config_hash.encode("utf-8"),
            b"instrument": instrument.encode("utf-8"),
            b"timeframe": timeframe.encode("utf-8"),
        }
    )
    pq.write_table(table, out_path)
    return out_path


def load_features(paths: Paths, instrument: str, timeframe: str) -> pd.DataFrame:
    """Load one (instrument, timeframe) feature table already computed and
    persisted by `run()`/`write_features` — the read side of that pair, used
    by Stage 3 onward instead of recomputing indicators from bid bars."""
    path = paths.data_interim / instrument / timeframe / "features" / "features.parquet"
    if not path.exists():
        raise FileNotFoundError(f"No feature table for {instrument} {timeframe} at {path}")
    return pd.read_parquet(path, columns=FEATURE_COLUMNS)


def run(paths: Paths, config: FrozenParams) -> dict[tuple[str, str], Path]:
    """Compute and persist the feature table for every (instrument, timeframe)
    in the universe, reading the Stage 1-validated bid series."""
    instruments = list(config.universe["instruments"])
    timeframes = list(config.universe["timeframes"])

    written: dict[tuple[str, str], Path] = {}
    for instrument in instruments:
        for timeframe in timeframes:
            bid_df = dataio.load_interim(paths, instrument, timeframe, "bid")
            feature_table = compute(bid_df, config)
            written[(instrument, timeframe)] = write_features(
                paths, feature_table, instrument, timeframe, config.config_hash
            )
    return written
