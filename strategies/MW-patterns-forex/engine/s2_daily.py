"""Per-trade daily returns for S2 and pooled daily series for any selection of trades (design D4).

Each trade's daily marked-to-market returns come from the frozen
`engine.costs.trade_daily` and are stored once as (trade, day, value) triples.
The daily series of any subset of the trades (a version, a random filter, the
momentum control) is then a single `np.bincount`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.costs import SwapTable, trade_daily


@dataclass(frozen=True)
class DailyTriples:
    days: pd.DatetimeIndex     # the sessions of the series
    trade: np.ndarray          # trade index of each triple
    day: np.ndarray            # position in `days` of each triple
    value: np.ndarray

    @classmethod
    def build(cls, trades: list[dict], marks: pd.DataFrame, swaps: SwapTable) -> "DailyTriples":
        ti, di, vals = [], [], []
        for k, tr in enumerate(trades):
            d = trade_daily(tr["dir"], tr["entry_t"], tr["entry_fill"], tr["exit_t"], tr["exit_fill"], marks, swaps,
                            exit_at_close=tr["exit_reason"] == "end_of_data")
            pos = marks.index.get_indexer(d.index)
            if (pos < 0).any():
                raise ValueError(f"trade {k} spans a session outside the series")
            ti.append(np.full(len(pos), k))
            di.append(pos)
            vals.append(d.to_numpy(float))
        cat = (lambda xs, dt: np.concatenate(xs).astype(dt) if xs else np.zeros(0, dt))
        return cls(marks.index, cat(ti, np.int64), cat(di, np.int64), cat(vals, float))

    @property
    def n_trades(self) -> int:
        return int(self.trade.max()) + 1 if len(self.trade) else 0

    def series(self, mask: np.ndarray | None = None) -> np.ndarray:
        """Daily series (one value per session in `days`) of the trades selected by a boolean mask."""
        if mask is None:
            return np.bincount(self.day, self.value, minlength=len(self.days))
        keep = np.asarray(mask, bool)[self.trade]
        return np.bincount(self.day[keep], self.value[keep], minlength=len(self.days))

    def per_trade_sum(self) -> np.ndarray:
        return np.bincount(self.trade, self.value, minlength=self.n_trades)
