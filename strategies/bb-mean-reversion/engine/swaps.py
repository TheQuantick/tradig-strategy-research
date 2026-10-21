"""Swap tables as per-rollover USD amounts with cumulative sums (spec market-data, design D4).

Each table has one row per rollover at 17:00 America/New_York: time_ms, days, long_pips and
short_pips. The pips already include the day count, so a Wednesday row holds the triple.
Positive pips are a credit, negative pips a charge.

Per unit of base currency, a rollover is worth pips x pip size x V, where V is the USD value
of a 1.0 price move at the traded bar containing the rollover (engine.bars.Conversion.at).

Each half of a position is charged separately. A half of size U/2, filled at t_in and closed at
its own t_out, is held through the rollovers R with t_in < R <= t_out. With
j = searchsorted(t, x, 'right'), that is rows j(t_in) .. j(t_out) - 1, so its credit is
(U/2) x (cum[j(t_out)] - cum[j(t_in)]).

Tables (read-only): the M/W trend-filter study's tables for 11 pairs, and the Donchian study's
table for GBPJPY.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import REPO, Conversion, pip_size

MW_SWAPS = REPO / "strategies" / "MW-with-trend_filter" / "data" / "swaps"
DONCHIAN_SWAPS = REPO / "strategies" / "donchian-breakout-turtles" / "data" / "swaps"
DONCHIAN_TABLES = ("GBPJPY",)


def table_path(pair: str) -> Path:
    return (DONCHIAN_SWAPS if pair in DONCHIAN_TABLES else MW_SWAPS) / f"{pair}_swaps.parquet"


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _cum(x: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(x)])


@dataclass(frozen=True)
class Swaps:
    """Rollovers of one pair, sorted by time, with per-unit pips and USD credits by side."""

    t: np.ndarray            # rollover instant, UTC ms
    days: np.ndarray
    pips_long: np.ndarray
    pips_short: np.ndarray
    usd_long: np.ndarray     # USD credit per unit of base held long through the rollover
    usd_short: np.ndarray
    cum_long: np.ndarray     # length n + 1, cum[0] = 0
    cum_short: np.ndarray
    path: str = ""
    sha256: str = ""

    @classmethod
    def from_frame(cls, df: pd.DataFrame, pair: str, conv: Conversion, path: str = "", digest: str = "") -> "Swaps":
        df = df.sort_values("time_ms", kind="stable")
        t = df["time_ms"].to_numpy(dtype="int64")
        pl, ps = df["long_pips"].to_numpy(float), df["short_pips"].to_numpy(float)
        v = conv.at(t) * pip_size(pair)
        ul, us = pl * v, ps * v
        return cls(t, df["days"].to_numpy(dtype="int64"), pl, ps, ul, us, _cum(ul), _cum(us), path, digest)

    def index(self, instants) -> np.ndarray:
        return np.searchsorted(self.t, np.asarray(instants, dtype="int64"), side="right")

    def credit(self, direction: int, t_in, t_out):
        """USD credit per unit of base held from t_in to t_out (rollovers t_in < R <= t_out)."""
        cum = self.cum_long if direction == 1 else self.cum_short
        return cum[self.index(t_out)] - cum[self.index(t_in)]

    def half_credits(self, direction: int, half_size: float, t_in: int, t_out_a: int, t_out_b: int) -> tuple[float, float]:
        """USD credit of half A and half B: same fill, each with its own exit time."""
        return (half_size * float(self.credit(direction, t_in, t_out_a)),
                half_size * float(self.credit(direction, t_in, t_out_b)))

    def pips(self, direction: int, t_in: int, t_out: int) -> float:
        lo, hi = self.index([t_in, t_out])
        return float((self.pips_long if direction == 1 else self.pips_short)[lo:hi].sum())


def load(pair: str, conv: Conversion, path: Path | None = None) -> Swaps:
    path = Path(path) if path is not None else table_path(pair)
    return Swaps.from_frame(pd.read_parquet(path), pair, conv, str(path.relative_to(REPO)) if path.is_relative_to(REPO)
                            else str(path), sha256(path))
