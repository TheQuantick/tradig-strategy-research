"""Random-filter and matched momentum controls for S2 (spec s2-go-decision; design D3, D4, D5).

The candidates are S2-0's trades: one per counted crossover that opens a trade.
A trade's entry, stop and exit depend only on its own crossover, so every filter
(S2-A, S2-B, a random draw, the momentum control) is a boolean mask over the
candidates, and its pooled daily series is a bincount over per-trade daily triples.

- Random filter: per pair, draw without replacement as many long and as many
  short candidates as the version took. p_rf = (1 + #{Sharpe >= the version's}) / (1 + n).
- Matched momentum control: per pair, the highest-scoring long and short
  candidates, in the version's numbers; on equal scores the earlier crossover
  ranks first. Score of a crossover on bar t, from log bid closes over bars
  t-19..t and the 100-bar sigma at t: (ln C_t - min ln C) / sigma for a long,
  (max ln C - ln C_t) / sigma for a short.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from analysis.bootstrap import sharpe
from engine.s2_daily import DailyTriples

WINDOW = 20


def annualisation(days: pd.DatetimeIndex) -> float:
    """sqrt(average trading days per year in the window), as in the S1 bootstrap."""
    years = (days[-1] - days[0]).days / 365.25
    return float(np.sqrt(len(days) / years)) if years > 0 else float(np.sqrt(260.0))


def momentum_scores(close: np.ndarray, sigma: np.ndarray, cross_bar: np.ndarray, dirs: np.ndarray,
                    window: int = WINDOW) -> np.ndarray:
    lc = np.log(np.asarray(close, float))
    out = np.empty(len(cross_bar))
    for k, (t, d) in enumerate(zip(cross_bar, dirs)):
        w = lc[max(0, t - window + 1):t + 1]
        out[k] = ((lc[t] - w.min()) if d == 1 else (w.max() - lc[t])) / sigma[t]
    return out


@dataclass
class Pool:
    """S2-0's trades on one or more pairs, with per-trade daily triples on a common day index."""
    days: pd.DatetimeIndex
    pair: np.ndarray          # pair index of each candidate
    pairs: list[str]
    dirs: np.ndarray
    cross_bar: np.ndarray
    ret: np.ndarray
    score: np.ndarray
    masks: dict[str, np.ndarray]
    trade: np.ndarray         # triples: candidate index, day position, value
    day: np.ndarray
    value: np.ndarray
    ann: float = field(init=False)

    def __post_init__(self):
        self.ann = annualisation(self.days)

    @classmethod
    def build(cls, items: list[dict]) -> "Pool":
        """items: per pair {"pair", "trades" (S2-0's), "masks" (per version, over those trades),
        "triples" (DailyTriples of those trades), "score" (momentum score per trade)}."""
        days = items[0]["triples"].days
        for it in items[1:]:
            days = days.union(it["triples"].days)
        cols = {k: [] for k in ("pair", "dirs", "cross_bar", "ret", "score", "trade", "day", "value")}
        masks = {v: [] for v in items[0]["masks"]}
        offset = 0
        for p, it in enumerate(items):
            tri: DailyTriples = it["triples"]
            n = len(it["trades"])
            cols["pair"].append(np.full(n, p))
            cols["dirs"].append(np.array([t["dir"] for t in it["trades"]], dtype=int))
            cols["cross_bar"].append(np.array([t["cross_bar"] for t in it["trades"]], dtype=int))
            cols["ret"].append(np.array([t["ret"] for t in it["trades"]], dtype=float))
            cols["score"].append(np.asarray(it["score"], float))
            for v in masks:
                masks[v].append(np.asarray(it["masks"][v], bool))
            cols["trade"].append(tri.trade + offset)
            cols["day"].append(days.get_indexer(tri.days)[tri.day])
            cols["value"].append(tri.value)
            offset += n
        cat = {k: np.concatenate(v) if v else np.zeros(0) for k, v in cols.items()}
        return cls(days, cat["pair"].astype(int), [it["pair"] for it in items], cat["dirs"].astype(int),
                   cat["cross_bar"].astype(int), cat["ret"], cat["score"], {v: np.concatenate(m) for v, m in masks.items()},
                   cat["trade"].astype(np.int64), cat["day"].astype(np.int64), cat["value"])

    def series(self, mask: np.ndarray) -> np.ndarray:
        keep = np.asarray(mask, bool)[self.trade]
        return np.bincount(self.day[keep], self.value[keep], minlength=len(self.days))

    def sharpe(self, mask: np.ndarray) -> float:
        return float(sharpe(self.series(mask), self.ann))

    def groups(self, version: str) -> list[tuple[np.ndarray, int]]:
        """Per pair and direction: the candidates and how many of them the version took."""
        out = []
        target = self.masks[version]
        for p in range(len(self.pairs)):
            for d in (1, -1):
                idx = np.flatnonzero((self.pair == p) & (self.dirs == d))
                out.append((idx, int(target[idx].sum())))
        return out


def random_masks(pool: Pool, version: str, n: int, rng: np.random.Generator):
    """Yield n random-filter masks with the version's long and short counts on every pair."""
    groups = pool.groups(version)
    for _ in range(n):
        m = np.zeros(len(pool.dirs), dtype=bool)
        for idx, k in groups:
            if k:
                m[rng.choice(idx, k, replace=False)] = True
        yield m


def random_filter(pool: Pool, version: str = "S2-A", n_rep: int = 10_000, seed: int = 0) -> dict:
    observed = pool.sharpe(pool.masks[version])
    rng = np.random.default_rng(seed)
    stats = np.array([pool.sharpe(m) for m in random_masks(pool, version, n_rep, rng)])
    return {"p_rf": float((1 + np.sum(stats >= observed)) / (1 + n_rep)), "observed_sharpe": observed,
            "null_mean": float(np.nanmean(stats)), "null_sd": float(np.nanstd(stats, ddof=1)), "n_rep": n_rep}


def momentum_mask(pool: Pool, version: str = "S2-A") -> np.ndarray:
    """The highest-scoring candidates per pair and direction, in the version's numbers; earlier crossover first on ties."""
    m = np.zeros(len(pool.dirs), dtype=bool)
    for idx, k in pool.groups(version):
        if k:
            order = np.lexsort((pool.cross_bar[idx], -pool.score[idx]))
            m[idx[order[:k]]] = True
    return m


def momentum_control(pool: Pool, version: str = "S2-A") -> dict:
    m = momentum_mask(pool, version)
    target = pool.masks[version]
    return {"sharpe": pool.sharpe(m), "mean": float(pool.ret[m].mean()) if m.any() else float("nan"),
            "n": int(m.sum()), "version_sharpe": pool.sharpe(target),
            "version_mean": float(pool.ret[target].mean()) if target.any() else float("nan"),
            "common": int((m & target).sum()), "common_share": float((m & target).sum() / max(1, target.sum())),
            "mask": m}
