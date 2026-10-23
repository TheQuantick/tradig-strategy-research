"""Swap tables as per-leg, per-side pips with cumulative sums and a per-bar rollover index (spec market-data,
design D5).

Each table has one row per rollover at 17:00 America/New_York: time_ms, days, long_pips and short_pips. The
pips already include the day count, so a Wednesday row holds the triple. Positive pips are a credit, negative
pips a charge. The statistic uses the pips directly (spec trade-accounting: p x pips / entry mid open), so no
USD conversion happens here.

A leg filled at t_in and closed at t_out is held through the rollovers R with t_in < R <= t_out. With
idx(x) = searchsorted(t, x, 'right'), the number of rollovers at or before x, its swap pips are
cum[idx(t_out)] - cum[idx(t_in)]. Fills are at bar opens, so `leg_swaps` precomputes idx for every bar of a
pair frame and the event loop only subtracts two array entries.

Tables (read-only): the M/W trend-filter study's tables, and the Donchian study's table for GBPJPY. Each
table must cover the rollovers from the first signal bar to the end of the data (`check_coverage`).

Copied from tag bb-mr-freeze (BB mean-reversion engine) and adapted: legs instead of halves, pips instead of
USD, and the coverage check.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import REPO, ms

MW_SWAPS = REPO / "strategies" / "MW-with-trend_filter" / "data" / "swaps"
DONCHIAN_SWAPS = REPO / "strategies" / "donchian-breakout-turtles" / "data" / "swaps"
DONCHIAN_TABLES = ("GBPJPY",)

TRADED_LEGS = ("AUDUSD", "USDCAD", "NZDUSD", "EURUSD", "GBPUSD", "AUDJPY", "NZDJPY", "EURJPY", "GBPJPY")
LAST_BAR = ms("2026-09-02 02:45")       # the last bar open of the data (15m); every rollover before it is needed
MAX_GAP_MS = 4 * 86_400_000             # a weekend next to a holiday; anything longer is a hole in the table


def table_path(pair: str) -> Path:
    return (DONCHIAN_SWAPS if pair in DONCHIAN_TABLES else MW_SWAPS) / f"{pair}_swaps.parquet"


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _cum(x: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(x)])


class CoverageError(RuntimeError):
    pass


@dataclass(frozen=True)
class Swaps:
    """Rollovers of one instrument, sorted by time, with per-unit pips by side."""

    pair: str
    t: np.ndarray            # rollover instant, UTC ms
    days: np.ndarray
    pips_long: np.ndarray    # pips credited per unit of base held long through the rollover
    pips_short: np.ndarray
    cum_long: np.ndarray     # length n + 1, cum[0] = 0
    cum_short: np.ndarray
    path: str = ""
    sha256: str = ""

    @classmethod
    def from_frame(cls, df: pd.DataFrame, pair: str, path: str = "", digest: str = "") -> "Swaps":
        df = df.sort_values("time_ms", kind="stable")
        t = df["time_ms"].to_numpy(dtype="int64")
        if (np.diff(t) <= 0).any():
            raise ValueError(f"{pair}: duplicate rollover times in the swap table")
        pl, ps = df["long_pips"].to_numpy(float), df["short_pips"].to_numpy(float)
        return cls(pair, t, df["days"].to_numpy(dtype="int64"), pl, ps, _cum(pl), _cum(ps), path, digest)

    def index(self, instants) -> np.ndarray:
        """The number of rollovers at or before each instant."""
        return np.searchsorted(self.t, np.asarray(instants, dtype="int64"), side="right")

    def cum(self, side: int) -> np.ndarray:
        return self.cum_long if side == 1 else self.cum_short

    def pips(self, side: int, t_in, t_out):
        """Swap pips per unit of base held on `side` (+1 long, -1 short) from t_in to t_out."""
        cum = self.cum(side)
        return cum[self.index(t_out)] - cum[self.index(t_in)]


def load(pair: str, path: Path | None = None) -> Swaps:
    path = Path(path) if path is not None else table_path(pair)
    rel = str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)
    return Swaps.from_frame(pd.read_parquet(path), pair, rel, sha256(path))


def check_coverage(sw: Swaps, start: int, end: int = LAST_BAR) -> None:
    """Stop unless the table holds every rollover from `start` (the first signal bar) to `end`: a rollover at
    or before start, one after end, and no hole longer than MAX_GAP_MS in between."""
    if not len(sw.t) or sw.t[0] > start:
        raise CoverageError(f"{sw.pair}: swap table starts after the first signal bar")
    if sw.t[-1] <= end:
        raise CoverageError(f"{sw.pair}: swap table ends before the last bar")
    lo, hi = sw.index(start) - 1, sw.index(end) + 1
    gaps = np.diff(sw.t[lo:hi])
    if (gaps > MAX_GAP_MS).any():
        k = lo + int(np.argmax(gaps > MAX_GAP_MS))
        raise CoverageError(f"{sw.pair}: swap table has a hole after {pd.Timestamp(sw.t[k], unit='ms', tz='UTC')}")


@dataclass(frozen=True)
class LegSwaps:
    """One leg's swaps on a pair frame: cumulative pips by side and the rollover index of every bar open."""

    cum_long: np.ndarray
    cum_short: np.ndarray
    idx: np.ndarray          # idx[i] = rollovers at or before bar i's open

    def pips(self, side: int, e: int, x: int) -> float:
        """Swap pips of a leg filled at the open of bar e and closed at the open of bar x."""
        cum = self.cum_long if side == 1 else self.cum_short
        return float(cum[self.idx[x]] - cum[self.idx[e]])


def leg_swaps(sw: Swaps, t: np.ndarray, start: int) -> LegSwaps:
    """Precompute one leg's arrays for the event loop, after checking the table covers start .. end of data."""
    check_coverage(sw, start)
    return LegSwaps(sw.cum_long, sw.cum_short, sw.index(t).astype("int64"))
