"""Stage 1: the data-quality gate.

Purpose: establish that the price series can support the test before any
strategy logic touches it. An undetected gap does not produce an error, it
produces a plausible-looking number. `run()` is pure computation over
already-loaded DataFrames plus the filesystem read in `dataio.load_raw`; it
raises `DataQualityError` and halts the caller before any feature is computed
when a genuine outage, a structural defect, insufficient warm-up, excess
conversion-fallback usage, a 5-minute proxy gap or an implausible price level
is found in any series required by the run.

Expected-grid construction, explained because it is the least obvious part and
is not what a first reading of "classify against the CME_FX calendar" would
suggest. `pandas_market_calendars`'s `CME_FX` calendar models CME's *FX
futures* trading hours: a ~1-hour daily settlement break between weekday
sessions, and a holiday list built from US exchange holidays (Good Friday,
Presidents' Day, and similar). Verified empirically against every raw file:
Dukascopy's spot-FX export trades continuously through the daily break, and
through most of those named holidays (Good Friday in particular — real
interbank FX does not close for it). Building the expected grid from the
calendar's intraday and holiday structure literally would therefore create a
blind spot exactly where the gate matters most: a genuine outage during a
session the calendar mislabels as closed would never appear in "expected" and
could never be flagged. Confirmed against this dataset directly: a
calendar-literal grid produced 94 false "genuine outage" bars for EURUSD/1H
alone, while every one of the 12 instruments and both price sides in fact
share byte-identical timestamp coverage per timeframe — there are no real
gaps in this archive at all.

The gate instead uses the **union of every instrument's own observed
timestamps**, per (timeframe, side), as the expected grid: a bar is "expected"
if any instrument in the universe was actually trading then. This is immune
to the calendar/reality mismatch (a session the calendar calls a holiday but
the market actually trades still shows up, because other instruments have
bars there), catches a genuine per-instrument outage exactly when peers do
have data at that timestamp, and correctly treats a true market-wide closure
(weekends; the rare full-market holiday) as expected-absent for everyone
simultaneously. Its one blind spot — a simultaneous provider-side outage
across the *entire* 12-instrument universe at the same timestamps — has no
external ground truth to check against once the named calendar is shown to
be unreliable at FX intraday resolution, and is left as a known limitation
rather than papered over with a calendar that actively hides more common,
real defects. `pandas_market_calendars` is still used, but only for the
piece the specification's own reasoning is actually about (the FX week
boundary, whose UTC offset shifts with US DST) and to label a closure as
`scheduled` or `holiday` for the report — informational only, never gating.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal

from strategy import dataio
from strategy.config import FrozenParams
from strategy.errors import DataQualityError
from strategy.paths import Paths

TIMEFRAME_MINUTES: dict[str, int] = {"5m": 5, "15m": 15, "1H": 60, "4H": 240, "1D": 1440}

FX_TRADING_MINUTES_PER_YEAR = 60 * 24 * 5 * 52.1775  # ~24h x 5 weekdays x 52.1775 weeks


# ---------------------------------------------------------------------------
# Calendar-derived closure labels (informational only — see module docstring)
# ---------------------------------------------------------------------------


def _active_blocks(
    calendar_name: str,
    window_start: pd.Timestamp,
    window_end: pd.Timestamp,
    merge_gap_hours: float,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Continuous trading-session blocks, and the real closures between them.

    Adjacent per-day sessions from the calendar separated by a gap no larger
    than `merge_gap_hours` are joined into one block (closing the daily
    settlement-break artifact described in the module docstring); a wider gap
    is a real closure, classified as `holiday` if any calendar holiday date
    falls within it, else `scheduled` (an ordinary weekend).
    """
    cal = mcal.get_calendar(calendar_name)
    sched = cal.schedule(
        start_date=(window_start - pd.Timedelta(days=3)).date(),
        end_date=(window_end + pd.Timedelta(days=3)).date(),
    )
    opens = pd.DatetimeIndex(sched["market_open"]).tz_convert("UTC")
    closes = pd.DatetimeIndex(sched["market_close"]).tz_convert("UTC")
    merge_gap = pd.Timedelta(hours=merge_gap_hours)

    block_starts = [opens[0]]
    block_ends = [closes[0]]
    closure_starts: list[pd.Timestamp] = []
    closure_ends: list[pd.Timestamp] = []
    for o, c in zip(opens[1:], closes[1:]):
        gap = o - block_ends[-1]
        if gap <= merge_gap:
            block_ends[-1] = c
        else:
            closure_starts.append(block_ends[-1])
            closure_ends.append(o)
            block_starts.append(o)
            block_ends.append(c)

    blocks = pd.DataFrame({"block_start": block_starts, "block_end": block_ends})

    holiday_dates = set(pd.DatetimeIndex(cal.holidays().holidays).date)

    def _classify(start: pd.Timestamp, end: pd.Timestamp) -> str:
        days = pd.date_range(start.normalize(), end.normalize(), freq="D")
        return "holiday" if any(d.date() in holiday_dates for d in days) else "scheduled"

    closures = pd.DataFrame({"closure_start": closure_starts, "closure_end": closure_ends})
    if len(closures):
        closures["class"] = [
            _classify(s, e) for s, e in zip(closures["closure_start"], closures["closure_end"])
        ]
    else:
        closures["class"] = pd.Series(dtype="object")
    return blocks, closures


def summarise_closures(closures: pd.DataFrame) -> dict:
    """Informational scheduled/holiday closure counts for the report — see
    module docstring for why these never gate a PASS/FAIL verdict."""
    if len(closures) == 0:
        return {"scheduled_closure_count": 0, "holiday_closure_count": 0}
    counts = closures["class"].value_counts()
    return {
        "scheduled_closure_count": int(counts.get("scheduled", 0)),
        "holiday_closure_count": int(counts.get("holiday", 0)),
    }


def union_expected_grid(
    observed_by_instrument: dict[str, pd.Series],
) -> pd.DatetimeIndex:
    """The empirical expected grid for one (timeframe, side): every timestamp
    at which *any* instrument in the universe actually has a bar. See the
    module docstring for why this replaces a calendar-synthesised grid."""
    all_ts = np.concatenate([s.to_numpy() for s in observed_by_instrument.values()])
    return pd.DatetimeIndex(np.unique(all_ts))


# ---------------------------------------------------------------------------
# Per-series checks
# ---------------------------------------------------------------------------


def classify_gaps(
    expected: pd.DatetimeIndex,
    observed_ts: pd.Series,
    timeframe: str,
    thin_liquidity_max_gap_minutes: float,
) -> dict:
    """Set-difference expected against observed; classify each missing run.

    A run is contiguous by *position in the expected grid*, which by
    construction only contains active-session timestamps, so a run can never
    silently span a weekend or holiday closure — see the module docstring.
    """
    tf_min = TIMEFRAME_MINUTES[timeframe]
    is_missing = ~expected.isin(observed_ts)
    missing_positions = np.flatnonzero(is_missing)

    if missing_positions.size == 0:
        return {"thin_liquidity_bars": 0, "genuine_outage_bars": 0, "genuine_outage_runs": []}

    breaks = np.flatnonzero(np.diff(missing_positions) > 1)
    run_starts = np.concatenate(([0], breaks + 1))
    run_ends = np.concatenate((breaks, [len(missing_positions) - 1]))

    thin_bars = 0
    outage_bars = 0
    outage_runs: list[tuple[pd.Timestamp, pd.Timestamp, int]] = []
    for rs, re in zip(run_starts, run_ends):
        idx_start = missing_positions[rs]
        idx_end = missing_positions[re]
        length = int(idx_end - idx_start + 1)
        duration_minutes = length * tf_min
        if duration_minutes <= thin_liquidity_max_gap_minutes:
            thin_bars += length
        else:
            outage_bars += length
            outage_runs.append((expected[idx_start], expected[idx_end], length))

    return {
        "thin_liquidity_bars": thin_bars,
        "genuine_outage_bars": outage_bars,
        "genuine_outage_runs": outage_runs,
    }


def flatten_outage_runs(gap_results: dict[tuple[str, str, str], dict]) -> pd.DataFrame:
    """Every genuine-outage run `classify_gaps()` found, individually, one
    row per run -- the per-series counts `run()` puts in `series_df`
    collapse each run to a bar count, which is enough to pass/fail a row
    but not enough to draw the Section 1 gap timeline the research-notebook
    spec names ("defect-class gaps in a distinct colour"). Takes the
    already-computed `gap_results` mapping rather than raw data, since
    `classify_gaps()` already produced this list once per series and
    recomputing it a second time would mean loading every raw file again."""
    outage_rows = [
        {
            "instrument": instrument, "timeframe": timeframe, "side": side,
            "start_ts": start_ts, "end_ts": end_ts, "length_bars": length,
        }
        for (instrument, timeframe, side), gap_result in gap_results.items()
        for start_ts, end_ts, length in gap_result["genuine_outage_runs"]
    ]
    return pd.DataFrame(outage_rows, columns=["instrument", "timeframe", "side", "start_ts", "end_ts", "length_bars"])


def load_known_ohlc_exceptions(paths: Paths) -> pd.DataFrame:
    """The accepted, individually-enumerated OHLC-coherence exceptions at
    `paths.known_ohlc_defects` (see `docs/raw-data-ohlc-defects.md`): specific
    raw-export defects investigated and accepted rather than re-sourced.
    Matched by *exact value*, not just timestamp — see `structural_checks`.
    """
    if not paths.known_ohlc_defects.exists():
        return pd.DataFrame(columns=["instrument", "timeframe", "side", "bar_start_ts", "open", "high", "low", "close"])
    df = pd.read_csv(paths.known_ohlc_defects, parse_dates=["bar_start_ts"])
    df["bar_start_ts"] = pd.to_datetime(df["bar_start_ts"], utc=True)
    return df


def structural_checks(
    df: pd.DataFrame, timeframe: str, known_exceptions: pd.DataFrame | None = None
) -> dict:
    ts = df["bar_start_ts"]
    tf_min = TIMEFRAME_MINUTES[timeframe]

    strictly_increasing = bool((ts.diff().dropna() > pd.Timedelta(0)).all())
    duplicate_timestamp_count = int(ts.duplicated(keep=False).sum())

    aligned = (ts.dt.second == 0) & (ts.dt.microsecond == 0)
    aligned &= (ts.dt.minute == 0) if tf_min >= 60 else (ts.dt.minute % tf_min == 0)
    misaligned_bar_count = int((~aligned).sum())

    o, h, l, c = df["open"], df["high"], df["low"], df["close"]
    finite_ok = np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c)
    positive_ok = (o > 0) & (h > 0) & (l > 0) & (c > 0)
    coherence_ok = (l <= np.minimum(o, c)) & (np.maximum(o, c) <= h)
    ohlc_bad = ~(finite_ok & positive_ok & coherence_ok)

    if known_exceptions is not None and len(known_exceptions):
        # Exact (timestamp, O, H, L, C) match: if the raw file ever changes,
        # the accepted exception silently stops applying and the check fails
        # loudly on whatever is there now, rather than staying quiet forever.
        known_keys = set(
            known_exceptions[["bar_start_ts", "open", "high", "low", "close"]].itertuples(
                index=False, name=None
            )
        )
        row_keys = list(zip(ts, o, h, l, c))
        is_known = pd.Series([k in known_keys for k in row_keys], index=df.index)
    else:
        is_known = pd.Series(False, index=df.index)

    known_ohlc_defect_excluded_count = int((ohlc_bad & is_known).sum())
    ohlc_defect_count = int((ohlc_bad & ~is_known).sum())

    return {
        "strictly_increasing": strictly_increasing,
        "duplicate_timestamp_count": duplicate_timestamp_count,
        "misaligned_bar_count": misaligned_bar_count,
        "ohlc_defect_count": ohlc_defect_count,
        "known_ohlc_defect_excluded_count": known_ohlc_defect_excluded_count,
        "structural_pass": (
            strictly_increasing
            and duplicate_timestamp_count == 0
            and misaligned_bar_count == 0
            and ohlc_defect_count == 0
        ),
    }


def load_known_negative_spread_exceptions(paths: Paths) -> pd.DataFrame:
    """The accepted, individually-enumerated negative-spread exceptions at
    `paths.known_negative_spread_exceptions` (see
    `docs/raw-data-negative-spread-exceptions.md`). Matched by exact value,
    same rationale as `load_known_ohlc_exceptions`."""
    if not paths.known_negative_spread_exceptions.exists():
        return pd.DataFrame(columns=["instrument", "timeframe", "bar_start_ts", "close_bid", "close_ask"])
    df = pd.read_csv(paths.known_negative_spread_exceptions)
    df["bar_start_ts"] = pd.to_datetime(df["bar_start_ts"], utc=True)
    return df


def bid_ask_check(
    bid_df: pd.DataFrame, ask_df: pd.DataFrame, known_exceptions: pd.DataFrame | None = None
) -> dict:
    bid_ts = set(bid_df["bar_start_ts"].to_numpy())
    ask_ts = set(ask_df["bar_start_ts"].to_numpy())
    mismatch_count = len(bid_ts.symmetric_difference(ask_ts))

    merged = bid_df.merge(ask_df, on="bar_start_ts", suffixes=("_bid", "_ask"), how="inner")
    spread = merged["close_ask"] - merged["close_bid"]
    negative_mask = spread < 0

    if known_exceptions is not None and len(known_exceptions):
        known_keys = set(
            known_exceptions[["bar_start_ts", "close_bid", "close_ask"]].itertuples(
                index=False, name=None
            )
        )
        row_keys = list(zip(merged["bar_start_ts"], merged["close_bid"], merged["close_ask"]))
        is_known = pd.Series([k in known_keys for k in row_keys], index=merged.index)
    else:
        is_known = pd.Series(False, index=merged.index)

    known_negative_spread_excluded_count = int((negative_mask & is_known).sum())
    negative_mask = negative_mask & ~is_known
    negative_count = int(negative_mask.sum())

    return {
        "timestamp_set_mismatch_count": mismatch_count,
        "negative_spread_count": negative_count,
        "known_negative_spread_excluded_count": known_negative_spread_excluded_count,
        "negative_spread_timestamps": [
            t.isoformat() for t in merged.loc[negative_mask, "bar_start_ts"].head(50)
        ],
        "spread_median": float(spread.median()) if len(spread) else float("nan"),
        "spread_p90": float(spread.quantile(0.90)) if len(spread) else float("nan"),
        "spread_p99": float(spread.quantile(0.99)) if len(spread) else float("nan"),
    }


def warmup_check(df: pd.DataFrame, is_start: pd.Timestamp, warmup_bars: int) -> dict:
    ts = df["bar_start_ts"]
    warmup_bar_count = int((ts < is_start).sum())
    tradeable = ts[ts >= is_start]
    first_tradeable_ts = tradeable.iloc[0] if len(tradeable) else None
    return {
        "warmup_bar_count": warmup_bar_count,
        "warmup_pass": warmup_bar_count >= warmup_bars,
        "first_tradeable_ts": first_tradeable_ts,
    }


def distributional_sanity(
    df: pd.DataFrame,
    instrument: str,
    timeframe: str,
    price_level_bounds: dict,
    sigma_threshold: float,
) -> dict:
    close = df["close"]
    returns = close.pct_change().dropna()

    if len(returns) >= 2 and returns.std(ddof=0) > 0:
        std = returns.std(ddof=0)
        bars_per_year = FX_TRADING_MINUTES_PER_YEAR / TIMEFRAME_MINUTES[timeframe]
        annualised_vol = float(std * np.sqrt(bars_per_year))
        kurtosis = float(returns.kurtosis())
        z = (returns - returns.mean()) / std
        extreme_mask = z.abs() > sigma_threshold
        extreme_return_count = int(extreme_mask.sum())
        extreme_return_timestamps = [
            t.isoformat() for t in df.loc[returns.index[extreme_mask], "bar_start_ts"].head(50)
        ]
    else:
        annualised_vol = float("nan")
        kurtosis = float("nan")
        extreme_return_count = 0
        extreme_return_timestamps = []

    lo, hi = price_level_bounds[instrument]
    fraction_within = float(((close >= lo) & (close <= hi)).mean()) if len(close) else 0.0

    return {
        "annualised_vol": annualised_vol,
        "kurtosis": kurtosis,
        "extreme_return_count": extreme_return_count,
        "extreme_return_timestamps": extreme_return_timestamps,
        "price_min": float(close.min()) if len(close) else float("nan"),
        "price_median": float(close.median()) if len(close) else float("nan"),
        "price_max": float(close.max()) if len(close) else float("nan"),
        "price_level_plausible": fraction_within >= 0.99,
    }


def conversion_coverage_check(
    traded_bid: pd.DataFrame,
    conversion_bid: pd.DataFrame,
    tradeable_mask: pd.Series,
    max_fallback_fraction: float,
) -> dict:
    candidates = traded_bid.loc[tradeable_mask, "bar_start_ts"].reset_index(drop=True)
    total = len(candidates)
    if total == 0:
        return {
            "total_candidates": 0,
            "exact_match_count": 0,
            "fallback_match_count": 0,
            "uncovered_count": 0,
            "fallback_fraction": 0.0,
            "pass": False,
        }

    conv_ts = conversion_bid["bar_start_ts"].sort_values().reset_index(drop=True)
    exact_mask = candidates.isin(set(conv_ts.to_numpy()))
    exact_count = int(exact_mask.sum())

    need_fallback = candidates[~exact_mask].sort_values()
    left = pd.DataFrame({"bar_start_ts": need_fallback})
    right = pd.DataFrame({"bar_start_ts": conv_ts, "_matched_ts": conv_ts})
    merged = pd.merge_asof(left, right, on="bar_start_ts", direction="backward")
    fallback_found = merged["_matched_ts"].notna()
    fallback_count = int(fallback_found.sum())
    uncovered_count = int((~fallback_found).sum())

    non_exact_fraction = (fallback_count + uncovered_count) / total
    return {
        "total_candidates": total,
        "exact_match_count": exact_count,
        "fallback_match_count": fallback_count,
        "uncovered_count": uncovered_count,
        "fallback_fraction": non_exact_fraction,
        "pass": non_exact_fraction <= max_fallback_fraction,
    }


def row_passed(struct: dict, bidask: dict, gap_result: dict, warmup: dict, dist: dict) -> bool:
    """The per-(instrument, timeframe, side) PASS/FAIL verdict. `run()` raises
    `DataQualityError` — halting before any feature is computed — the moment
    any row this feeds is `False`."""
    return (
        struct["structural_pass"]
        and bidask["timestamp_set_mismatch_count"] == 0
        and bidask["negative_spread_count"] == 0
        and gap_result["genuine_outage_bars"] == 0
        and warmup["warmup_pass"]
        and dist["price_level_plausible"]
    )


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class QualityReport:
    generated_at: str
    config_hash: str
    series: pd.DataFrame
    conversion_coverage: pd.DataFrame
    proxy_coverage: pd.DataFrame
    outage_runs: pd.DataFrame
    passed: bool


def _summarise_failures(
    series: pd.DataFrame, conversion: pd.DataFrame, proxy: pd.DataFrame
) -> str:
    lines: list[str] = []
    failing_series = series.loc[~series["passed"], ["instrument", "timeframe", "side"]]
    if len(failing_series):
        lines.append(f"{len(failing_series)} (instrument, timeframe, side) combinations failed:")
        for _, row in failing_series.head(20).iterrows():
            lines.append(f"  - {row['instrument']} {row['timeframe']} {row['side']}")
    if len(conversion) and not conversion["pass"].all():
        failing_conv = conversion.loc[~conversion["pass"], ["instrument", "timeframe", "conversion_instrument"]]
        lines.append(f"{len(failing_conv)} conversion-coverage checks failed:")
        for _, row in failing_conv.head(20).iterrows():
            lines.append(
                f"  - {row['instrument']} {row['timeframe']} via {row['conversion_instrument']}"
            )
    if len(proxy) and not proxy["passed"].all():
        failing_proxy = proxy.loc[~proxy["passed"], "instrument"]
        lines.append(f"5-minute intrabar proxy coverage failed for: {list(failing_proxy)}")
    return "\n".join(lines)


def run(paths: Paths, config: FrozenParams, *, raise_on_fail: bool = True) -> QualityReport:
    instruments = list(config.universe["instruments"])
    timeframes = list(config.universe["timeframes"])
    is_start = pd.Timestamp(config.meta["is_start"]).tz_localize("UTC")
    warmup_bars = int(config.execution["warmup_bars"])

    dq = config.data_quality
    thin_liquidity_max_gap_minutes = float(dq["thin_liquidity_max_gap_minutes"])
    merge_gap_hours = float(dq["intraday_session_merge_gap_hours"])
    fallback_max_fraction = float(dq["conversion_fallback_max_fraction"])
    sigma_threshold = float(dq["extreme_return_sigma_threshold"])
    price_level_bounds = {k: tuple(v) for k, v in dq["price_level_bounds"].items()}

    known_exceptions = load_known_ohlc_exceptions(paths)
    known_spread_exceptions = load_known_negative_spread_exceptions(paths)

    raw: dict[tuple[str, str, str], pd.DataFrame] = {}
    for instrument in instruments:
        for timeframe in timeframes:
            for side in ("bid", "ask"):
                raw[(instrument, timeframe, side)] = dataio.load_raw(paths, instrument, timeframe, side)

    expected_by_tf_side: dict[tuple[str, str], pd.DatetimeIndex] = {}
    closure_summary_by_tf: dict[str, dict] = {}
    for timeframe in timeframes:
        for side in ("bid", "ask"):
            expected_by_tf_side[(timeframe, side)] = union_expected_grid(
                {i: raw[(i, timeframe, side)]["bar_start_ts"] for i in instruments}
            )
        all_ts = pd.concat(
            [raw[(i, timeframe, s)]["bar_start_ts"] for i in instruments for s in ("bid", "ask")]
        )
        w_start, w_end = all_ts.min(), all_ts.max() + pd.Timedelta(minutes=TIMEFRAME_MINUTES[timeframe])
        _blocks, closures = _active_blocks(config.calendar, w_start, w_end, merge_gap_hours)
        closure_summary_by_tf[timeframe] = summarise_closures(closures)

    series_rows = []
    gap_results: dict[tuple[str, str, str], dict] = {}
    warmup_results: dict[tuple[str, str, str], dict] = {}

    for instrument in instruments:
        for timeframe in timeframes:
            bid_df = raw[(instrument, timeframe, "bid")]
            ask_df = raw[(instrument, timeframe, "ask")]
            pair_exceptions = known_spread_exceptions[
                (known_spread_exceptions["instrument"] == instrument)
                & (known_spread_exceptions["timeframe"] == timeframe)
            ]
            bidask = bid_ask_check(bid_df, ask_df, pair_exceptions)
            closure_summary = closure_summary_by_tf[timeframe]

            for side, df in (("bid", bid_df), ("ask", ask_df)):
                expected_full = expected_by_tf_side[(timeframe, side)]
                series_exceptions = known_exceptions[
                    (known_exceptions["instrument"] == instrument)
                    & (known_exceptions["timeframe"] == timeframe)
                    & (known_exceptions["side"] == side)
                ]
                struct = structural_checks(df, timeframe, series_exceptions)
                series_min, series_max = df["bar_start_ts"].min(), df["bar_start_ts"].max()
                expected_series = expected_full[
                    (expected_full >= series_min) & (expected_full <= series_max)
                ]
                gap_result = classify_gaps(
                    expected_series, df["bar_start_ts"], timeframe, thin_liquidity_max_gap_minutes
                )
                gap_results[(instrument, timeframe, side)] = gap_result

                warmup = warmup_check(df, is_start, warmup_bars)
                warmup_results[(instrument, timeframe, side)] = warmup

                dist = distributional_sanity(
                    df, instrument, timeframe, price_level_bounds, sigma_threshold
                )

                observed = len(df)
                expected_count = len(expected_series)
                coverage_pct = 100.0 * observed / expected_count if expected_count else float("nan")

                defect_count = (
                    struct["duplicate_timestamp_count"]
                    + struct["misaligned_bar_count"]
                    + struct["ohlc_defect_count"]
                    + gap_result["genuine_outage_bars"]
                    + bidask["timestamp_set_mismatch_count"]
                    + bidask["negative_spread_count"]
                )
                passed = row_passed(struct, bidask, gap_result, warmup, dist)
                if passed:
                    # "data/interim/" holds normalised, *validated* Parquet
                    # (PROJECT LAYOUT in the implementation brief): only a
                    # series that individually cleared every row-level check
                    # is written. `run()` still raises below if any other
                    # combination in the universe fails, halting before Stage
                    # 2 regardless of how many individual files landed here.
                    dataio.write_interim(paths, df, instrument, timeframe, side, config.config_hash)

                series_rows.append(
                    {
                        "instrument": instrument,
                        "timeframe": timeframe,
                        "side": side,
                        "observed_bar_count": observed,
                        "expected_bar_count": expected_count,
                        "coverage_pct": coverage_pct,
                        "scheduled_closure_count": closure_summary["scheduled_closure_count"],
                        "holiday_closure_count": closure_summary["holiday_closure_count"],
                        "gaps_thin_liquidity_bars": gap_result["thin_liquidity_bars"],
                        "gaps_genuine_outage_bars": gap_result["genuine_outage_bars"],
                        "duplicate_timestamp_count": struct["duplicate_timestamp_count"],
                        "misaligned_bar_count": struct["misaligned_bar_count"],
                        "ohlc_defect_count": struct["ohlc_defect_count"],
                        "known_ohlc_defect_excluded_count": struct["known_ohlc_defect_excluded_count"],
                        "bidask_timestamp_mismatch_count": bidask["timestamp_set_mismatch_count"],
                        "negative_spread_count": bidask["negative_spread_count"],
                        "known_negative_spread_excluded_count": bidask["known_negative_spread_excluded_count"],
                        "spread_median": bidask["spread_median"],
                        "spread_p90": bidask["spread_p90"],
                        "spread_p99": bidask["spread_p99"],
                        "warmup_bar_count": warmup["warmup_bar_count"],
                        "warmup_pass": warmup["warmup_pass"],
                        "first_tradeable_ts": (
                            warmup["first_tradeable_ts"].isoformat()
                            if warmup["first_tradeable_ts"] is not None
                            else None
                        ),
                        "annualised_vol": dist["annualised_vol"],
                        "kurtosis": dist["kurtosis"],
                        "extreme_return_count": dist["extreme_return_count"],
                        "price_min": dist["price_min"],
                        "price_median": dist["price_median"],
                        "price_max": dist["price_max"],
                        "price_level_plausible": dist["price_level_plausible"],
                        "defect_count": defect_count,
                        "passed": passed,
                    }
                )

    series_df = pd.DataFrame(series_rows)
    outage_runs_df = flatten_outage_runs(gap_results)

    conversion_rows = []
    fx_conversion = config.universe["fx_conversion"]
    for instrument in instruments:
        rule = fx_conversion[instrument]
        if rule["rule"] == "identity":
            continue
        conversion_instrument = rule["conversion_instrument"]
        for timeframe in timeframes:
            traded_bid = raw[(instrument, timeframe, "bid")]
            conversion_bid = raw[(conversion_instrument, timeframe, "bid")]
            first_tradeable_ts = warmup_results[(instrument, timeframe, "bid")]["first_tradeable_ts"]
            if first_tradeable_ts is None:
                conversion_rows.append(
                    {
                        "instrument": instrument,
                        "timeframe": timeframe,
                        "conversion_instrument": conversion_instrument,
                        "total_candidates": 0,
                        "exact_match_count": 0,
                        "fallback_match_count": 0,
                        "uncovered_count": 0,
                        "fallback_fraction": 1.0,
                        "pass": False,
                    }
                )
                continue
            tradeable_mask = traded_bid["bar_start_ts"] >= first_tradeable_ts
            result = conversion_coverage_check(
                traded_bid, conversion_bid, tradeable_mask, fallback_max_fraction
            )
            conversion_rows.append(
                {
                    "instrument": instrument,
                    "timeframe": timeframe,
                    "conversion_instrument": conversion_instrument,
                    **result,
                }
            )
    conversion_df = pd.DataFrame(conversion_rows)

    proxy_rows = []
    for instrument in instruments:
        first_tradeable_5m = warmup_results[(instrument, "5m", "bid")]["first_tradeable_ts"]
        if first_tradeable_5m is None:
            proxy_rows.append(
                {"instrument": instrument, "first_tradeable_ts": None, "overlapping_outage_run_count": None, "passed": False}
            )
            continue
        overlapping = sum(
            1
            for r in gap_results[(instrument, "5m", "bid")]["genuine_outage_runs"]
            if r[1] >= first_tradeable_5m
        ) + sum(
            1
            for r in gap_results[(instrument, "5m", "ask")]["genuine_outage_runs"]
            if r[1] >= first_tradeable_5m
        )
        proxy_rows.append(
            {
                "instrument": instrument,
                "first_tradeable_ts": first_tradeable_5m.isoformat(),
                "overlapping_outage_run_count": overlapping,
                "passed": overlapping == 0,
            }
        )
    proxy_df = pd.DataFrame(proxy_rows)

    overall_passed = (
        bool(series_df["passed"].all())
        and bool(conversion_df["pass"].all() if len(conversion_df) else True)
        and bool(proxy_df["passed"].all())
    )

    generated_at = datetime.now(timezone.utc).isoformat()
    paths.outputs_quality.mkdir(parents=True, exist_ok=True)
    series_df.to_csv(paths.outputs_quality / "series_quality.csv", index=False)
    conversion_df.to_csv(paths.outputs_quality / "conversion_coverage.csv", index=False)
    proxy_df.to_csv(paths.outputs_quality / "proxy_coverage.csv", index=False)
    outage_runs_df.to_csv(paths.outputs_quality / "outage_runs.csv", index=False)
    (paths.outputs_quality / "quality_report.json").write_text(
        json.dumps(
            {
                "generated_at": generated_at,
                "config_hash": config.config_hash,
                "overall_passed": overall_passed,
                "series": series_df.to_dict(orient="records"),
                "conversion_coverage": conversion_df.to_dict(orient="records"),
                "proxy_coverage": proxy_df.to_dict(orient="records"),
            },
            indent=2,
            default=str,
        )
    )

    report = QualityReport(
        generated_at=generated_at,
        config_hash=config.config_hash,
        series=series_df,
        conversion_coverage=conversion_df,
        proxy_coverage=proxy_df,
        outage_runs=outage_runs_df,
        passed=overall_passed,
    )

    if raise_on_fail and not overall_passed:
        raise DataQualityError(_summarise_failures(series_df, conversion_df, proxy_df))

    return report
