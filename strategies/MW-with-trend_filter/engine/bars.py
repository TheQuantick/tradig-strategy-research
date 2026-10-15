"""Price bars and swap tables for the breakout-with-trend-filter study (spec market-data).

Adapted from mw-s1-freeze engine/bars.py (see PROVENANCE.md). 15m bars are JForex's own
candles, stamped with their UTC open time. 1h and 4h bars are built from the valid 15m
candles on UTC boundaries (4h at 00, 04, 08, 12, 16, 20 UTC), which is how the JForex feed
delivers its own 1h and 4h candles; engine/check_aggregation.py verifies this per pair.

The export is one parquet file per pair and timeframe, `data/bars/{PAIR}_{TF}.parquet`,
with columns time_ms (UTC open time) and {bid,ask}_{open,high,low,close,volume}. Every
file must be listed with its sha256 in `data/manifest.json`; any other bar source is
refused.

A bar is valid only if both its bid and its ask volume are > 0. Invalid bars are dropped
before anything else; weekday ones (not between Friday 17:00 and Sunday 17:00 New York)
are reported, so missing data is never silently dropped.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
SIDES = ("bid", "ask")
FIELDS = ("open", "high", "low", "close", "volume")
COLUMNS = ["time_ms"] + [f"{s}_{f}" for s in SIDES for f in FIELDS]
TIMEFRAMES = ("15m", "1h", "4h")
MINUTE_MS = 60_000
BAR_MS = {"15m": 15 * MINUTE_MS, "1h": 60 * MINUTE_MS, "4h": 240 * MINUTE_MS}
PAIRS = ("EURUSD", "USDJPY", "GBPUSD", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURGBP", "EURJPY", "AUDJPY", "NZDJPY")


class BarSourceError(RuntimeError):
    """Bars that do not come from the checksummed export."""


@dataclass(frozen=True)
class Bars:
    """Bars of one pair and timeframe. bid and ask are (n, 4) arrays of open, high, low, close."""

    t: np.ndarray  # int64 UTC open time in ms
    bid: np.ndarray
    ask: np.ndarray

    def __len__(self) -> int:
        return len(self.t)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pip_size(pair: str) -> float:
    return 0.01 if pair.endswith("JPY") else 0.0001


def checked_file(data_dir: Path, rel: str) -> Path:
    """data_dir/rel, after checking it against the manifest's sha256."""
    path = data_dir / rel
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise BarSourceError(f"no manifest at {manifest_path}; source {path} is not a checked export")
    files = json.loads(manifest_path.read_text()).get("files", {})
    if rel not in files:
        raise BarSourceError(f"source {path} is not in {manifest_path}")
    if not path.exists() or sha256(path) != files[rel]["sha256"]:
        raise BarSourceError(f"source {path} does not match its sha256 in {manifest_path}")
    return path


def load_raw(pair: str, timeframe: str, data_dir: Path | str = "data") -> pd.DataFrame:
    """The pair's raw export for one timeframe, after checking it against the manifest."""
    if timeframe not in TIMEFRAMES:
        raise ValueError(f"unknown timeframe {timeframe}")
    path = checked_file(Path(data_dir), f"bars/{pair}_{timeframe}.parquet")
    df = pd.read_parquet(path)
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise BarSourceError(f"bar source {path} lacks columns {sorted(missing)}")
    return df[COLUMNS].sort_values("time_ms", kind="stable").reset_index(drop=True)


def ny_times(time_ms) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(np.asarray(time_ms, dtype="int64"), unit="ms", utc=True)).tz_convert(NY)


def is_weekend(time_ms) -> np.ndarray:
    """Open time between Friday 17:00 and Sunday 17:00 New York."""
    ny = ny_times(time_ms)
    wd, h = ny.dayofweek, ny.hour
    return np.asarray(((wd == 4) & (h >= 17)) | (wd == 5) | ((wd == 6) & (h < 17)))


def valid_bars(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(valid bars, weekday invalid bars). A bar is valid when both its bid and ask volume are > 0."""
    valid = (df["bid_volume"] > 0) & (df["ask_volume"] > 0)
    invalid = df.loc[~valid]
    weekday_invalid = invalid.loc[~is_weekend(invalid["time_ms"])] if len(invalid) else invalid
    return df.loc[valid].reset_index(drop=True), weekday_invalid.reset_index(drop=True)


def aggregate_utc(df15: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """1h or 4h bars from 15m bars on UTC boundaries, each side separately: first open, max high, min low,
    last close, summed volume. Only valid 15m candles (both volumes > 0) are used, and a bar exists only if it
    contains at least one of them."""
    valid, _ = valid_bars(df15)
    if timeframe == "15m":
        return valid
    step = BAR_MS[timeframe]
    key = valid["time_ms"].to_numpy(dtype="int64")
    key = key - key % step
    agg = {}
    for s in SIDES:
        agg.update({f"{s}_open": "first", f"{s}_high": "max", f"{s}_low": "min", f"{s}_close": "last", f"{s}_volume": "sum"})
    out = valid.groupby(key, sort=True).agg(agg)
    out.insert(0, "time_ms", out.index.astype("int64"))
    return out.reset_index(drop=True)[COLUMNS]


def to_bars(df: pd.DataFrame) -> Bars:
    return Bars(
        t=df["time_ms"].to_numpy(dtype="int64"),
        bid=df[[f"bid_{f}" for f in FIELDS[:4]]].to_numpy(dtype=float),
        ask=df[[f"ask_{f}" for f in FIELDS[:4]]].to_numpy(dtype=float),
    )


def aggregation_check(pair: str, timeframe: str, data_dir: Path | str = "data") -> dict | None:
    """The recorded check of an aggregated timeframe against JForex's own candles (None if not recorded)."""
    manifest = json.loads((Path(data_dir) / "manifest.json").read_text())
    return manifest.get("aggregation_checks", {}).get(f"{pair}_{timeframe}")


def load_bars(pair: str, timeframe: str, data_dir: Path | str = "data", log=print) -> Bars:
    """Checked, valid bars of one pair and timeframe; weekday invalid bars are reported through log. An aggregated
    timeframe whose recorded check against JForex's candles failed is refused."""
    if timeframe != "15m":
        check = aggregation_check(pair, timeframe, data_dir)
        if check is not None and check.get("status", "passed" if check["passed"] else "failed") == "failed":
            raise BarSourceError(f"{pair} {timeframe}: aggregation differs from JForex's own candles: {check['examples'][:2]}")
    df, weekday_invalid = valid_bars(load_raw(pair, timeframe, data_dir))
    for t in weekday_invalid["time_ms"]:
        log(f"INVALID_WEEKDAY_BAR pair={pair} tf={timeframe} t={pd.Timestamp(int(t), unit='ms', tz='UTC').isoformat()}")
    return to_bars(df)


def load_swaps(pair: str, data_dir: Path | str = "data"):
    """The pair's reconstructed swap table (copied verbatim from mw-s1-freeze), checked against the manifest."""
    from engine.costs import SwapTable

    path = checked_file(Path(data_dir), f"swaps/{pair}_swaps.parquet")
    return SwapTable.from_frame(pd.read_parquet(path), pip_size(pair))
