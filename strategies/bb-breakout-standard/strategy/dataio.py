"""Stage 1: load, parse and normalise raw Dukascopy exports; persist validated Parquet.

Raw files live under `data/raw/`, named
`{INSTRUMENT}_{Dukascopy timeframe label}_{Bid|Ask}_{start}_{end}.parquet` and are
never written to by this module (`data/raw/` is immutable input). This is the only
place that knows the Dukascopy timeframe-label spelling ("5 Mins", "Hourly", ...);
every other module speaks the specification's own `5m/15m/1H/4H/1D` codes.

This module only parses and normalises representation (timezone, dtype, ordering,
indexing). It does not judge content: duplicate timestamps, misaligned bar starts
and OHLC incoherence are `quality.py`'s job, so nothing here deduplicates or drops
a row silently.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from strategy.paths import Paths

TIMEFRAME_RAW_LABELS: dict[str, str] = {
    "5m": "5 Mins",
    "15m": "15 Mins",
    "1H": "Hourly",
    "4H": "4 Hours",
    "1D": "Daily",
}

SIDE_RAW_LABELS: dict[str, str] = {"bid": "Bid", "ask": "Ask"}

RAW_COLUMNS = ["timestamp", "open", "high", "low", "close"]
NORMALISED_COLUMNS = ["bar_start_ts", "open", "high", "low", "close"]


def raw_path(paths: Paths, instrument: str, timeframe: str, side: str) -> Path:
    """Resolve the single raw file for (instrument, timeframe, side).

    Matched by glob rather than an assumed exact filename because the date-range
    suffix Dukascopy stamps into the filename is not itself a specification
    input and is not guaranteed identical across instruments (observed: 1D/4H
    exports start 2014.08.31, the intraday timeframes 2014.09.01).
    """
    tf_label = TIMEFRAME_RAW_LABELS[timeframe]
    side_label = SIDE_RAW_LABELS[side]
    pattern = f"{instrument}_{tf_label}_{side_label}_*.parquet"
    matches = sorted(paths.data_raw.glob(pattern))
    if not matches:
        raise FileNotFoundError(
            f"No raw file for {instrument} {timeframe} {side}: "
            f"pattern {pattern!r} under {paths.data_raw}"
        )
    if len(matches) > 1:
        raise FileNotFoundError(
            f"Ambiguous raw file for {instrument} {timeframe} {side}: "
            f"{[p.name for p in matches]}"
        )
    return matches[0]


def load_raw(paths: Paths, instrument: str, timeframe: str, side: str) -> pd.DataFrame:
    """Load one (instrument, timeframe, side) raw series, normalised.

    UTC-aware timestamps, ascending sort (stable, so ties among any duplicate
    timestamps do not silently reorder), a plain 0-indexed `RangeIndex`, float64
    OHLC. Duplicates are preserved, not dropped: `quality.py`'s structural check
    is what must see and report them.
    """
    path = raw_path(paths, instrument, timeframe, side)
    df = pd.read_parquet(path, columns=RAW_COLUMNS)

    ts = df["timestamp"]
    ts = ts.dt.tz_localize("UTC") if ts.dt.tz is None else ts.dt.tz_convert("UTC")

    out = pd.DataFrame(
        {
            "bar_start_ts": ts,
            "open": df["open"].astype("float64"),
            "high": df["high"].astype("float64"),
            "low": df["low"].astype("float64"),
            "close": df["close"].astype("float64"),
        }
    )
    out = out.sort_values("bar_start_ts", kind="mergesort")
    out.index = pd.RangeIndex(len(out))
    return out


def load_interim(paths: Paths, instrument: str, timeframe: str, side: str) -> pd.DataFrame:
    """Load one (instrument, timeframe, side) series already validated and
    normalised by `quality.run()` from `data/interim/`. Unlike `load_raw`,
    the file is already sorted, UTC-aware and float64, so no further
    normalisation happens here.
    """
    path = paths.data_interim / instrument / timeframe / side / "bars.parquet"
    if not path.exists():
        raise FileNotFoundError(f"No interim file for {instrument} {timeframe} {side} at {path}")
    return pd.read_parquet(path, columns=NORMALISED_COLUMNS)


def write_interim(
    paths: Paths,
    df: pd.DataFrame,
    instrument: str,
    timeframe: str,
    side: str,
    config_hash: str,
) -> Path:
    """Persist a normalised series to `data/interim/`, partitioned instrument/timeframe/side.

    The configuration hash travels in the Parquet file's own key-value metadata,
    per the project-wide convention: an artefact whose hash does not match the
    configuration on disk is stale.
    """
    out_dir = paths.data_interim / instrument / timeframe / side
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "bars.parquet"

    table = pa.Table.from_pandas(df[NORMALISED_COLUMNS], preserve_index=False)
    existing_meta = table.schema.metadata or {}
    table = table.replace_schema_metadata(
        {
            **existing_meta,
            b"config_hash": config_hash.encode("utf-8"),
            b"instrument": instrument.encode("utf-8"),
            b"timeframe": timeframe.encode("utf-8"),
            b"side": side.encode("utf-8"),
        }
    )
    pq.write_table(table, out_path)
    return out_path


def data_file_inventory(paths: Paths) -> pd.DataFrame:
    """Every raw file under `data/raw/`, with its size and a SHA-256 of its
    full content -- Section 0's own "data file inventory with checksums"
    (research-notebook spec). `data/raw/` is immutable input (this
    module's own docstring), so a checksum computed once here is exactly
    the fingerprint of what produced every downstream number."""
    rows = [
        {"file": p.name, "size_bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
        for p in sorted(paths.data_raw.glob("*.parquet"))
    ]
    return pd.DataFrame(rows, columns=["file", "size_bytes", "sha256"])
