"""Price bars for the S1-modified study (spec market-data).

Reads the 15-minute bid/ask export, drops weekend and zero-volume bars, and
aggregates to 1h, 4h and 1d bars anchored at 17:00 New York.

The export is one parquet file per pair, `data/bars/{PAIR}_15m.parquet`, with
columns time_ms (UTC open time) and {bid,ask}_{open,high,low,close,volume}.
Every file must be listed with its sha256 in `data/manifest.json`; any other
bar source is refused.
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
TIMEFRAMES = ("15m", "1h", "4h", "1d")
MINUTE_MS = 60_000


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


def load_15m(pair: str, data_dir: Path | str = "data") -> pd.DataFrame:
    """The pair's raw 15-minute export, after checking it against the manifest."""
    data_dir = Path(data_dir)
    path = data_dir / "bars" / f"{pair}_15m.parquet"
    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise BarSourceError(f"no manifest at {manifest_path}; bar source {path} is not a checked export")
    manifest = json.loads(manifest_path.read_text())
    key = str(path.relative_to(data_dir))
    if key not in manifest.get("files", {}):
        raise BarSourceError(f"bar source {path} is not in {manifest_path}")
    if sha256(path) != manifest["files"][key]["sha256"]:
        raise BarSourceError(f"bar source {path} does not match its sha256 in {manifest_path}")
    df = pd.read_parquet(path)
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise BarSourceError(f"bar source {path} lacks columns {sorted(missing)}")
    return df[COLUMNS].sort_values("time_ms", kind="stable").reset_index(drop=True)


def ny_times(time_ms: pd.Series | np.ndarray) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.to_datetime(np.asarray(time_ms, dtype="int64"), unit="ms", utc=True)).tz_convert(NY)


def is_weekend(time_ms) -> np.ndarray:
    """Open time between Friday 17:00 and Sunday 17:00 New York."""
    ny = ny_times(time_ms)
    wd, h = ny.dayofweek, ny.hour
    return np.asarray(((wd == 4) & (h >= 17)) | (wd == 5) | ((wd == 6) & (h < 17)))


def filter_15m(df: pd.DataFrame) -> pd.DataFrame:
    """Drop weekend bars and bars with zero volume on either side; a bar is kept only if it survives on both."""
    keep = ~is_weekend(df["time_ms"]) & (df["bid_volume"] > 0) & (df["ask_volume"] > 0)
    return df.loc[keep].reset_index(drop=True)


def bar_start_ms(time_ms, timeframe: str) -> np.ndarray:
    """UTC start (ms) of the timeframe bar that contains each 15-minute open time."""
    t = np.asarray(time_ms, dtype="int64")
    if timeframe == "15m":
        return t
    if timeframe == "1h":
        # New York offsets are whole hours, so New York hours are UTC hours (and the
        # repeated hour of a fall-back night stays two bars).
        return t - t % (60 * MINUTE_MS)
    ny = ny_times(t)
    local = ny.tz_localize(None).floor("h")
    if timeframe == "4h":
        start = local - pd.to_timedelta((local.hour - 17) % 4, unit="h")
    elif timeframe == "1d":
        start = (local - pd.Timedelta(hours=17)).normalize() + pd.Timedelta(hours=17)
    else:
        raise ValueError(f"unknown timeframe {timeframe}")
    # Boundaries are 17, 21, 01, 05, 09, 13 local: never in a skipped hour; a repeated 01:00 is its first occurrence.
    utc = pd.DatetimeIndex(start).tz_localize(NY, ambiguous=np.ones(len(start), dtype=bool)).tz_convert("UTC")
    return utc.as_unit("ms").asi8


def aggregate(df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    """Aggregate filtered 15-minute bars, each side separately: first open, max high, min low, last close, summed volume."""
    if timeframe == "15m":
        return df.reset_index(drop=True)
    key = bar_start_ms(df["time_ms"], timeframe)
    agg = {}
    for s in SIDES:
        agg.update({f"{s}_open": "first", f"{s}_high": "max", f"{s}_low": "min", f"{s}_close": "last", f"{s}_volume": "sum"})
    out = df.groupby(key, sort=True).agg(agg)
    out.insert(0, "time_ms", out.index.astype("int64"))
    return out.reset_index(drop=True)[COLUMNS]


def to_bars(df: pd.DataFrame) -> Bars:
    return Bars(
        t=df["time_ms"].to_numpy(dtype="int64"),
        bid=df[[f"bid_{f}" for f in FIELDS[:4]]].to_numpy(dtype=float),
        ask=df[[f"ask_{f}" for f in FIELDS[:4]]].to_numpy(dtype=float),
    )


def load_bars(pair: str, timeframe: str, data_dir: Path | str = "data") -> Bars:
    """Checked, filtered and aggregated bars of one pair and timeframe."""
    return to_bars(aggregate(filter_15m(load_15m(pair, data_dir)), timeframe))
