"""Study 3 (directive-s3 v1): S2-0, the gap filter S2-0G, opposite-direction outcomes and periods (design D2, D3, D6).

- S2-0 comes from the frozen `engine.s2.run_s2`, called with an all-zero breakout array. S2-0 takes every counted
  crossover and never reads breakouts, so its trades don't depend on them.
- The MA gap of a counted crossover on bar t is |SMA_fast - SMA_slow| / ATR(14), all at the close of t. The
  averages are plain means of the bid closes in price units, as doubles (not S2's integer sums, which only give
  the sign). ATR is the same Wilder ATR that sets S2-0's stop.
- S2-0G is a mask over S2-0's trades: gap >= 0.042. Its trades are S2-0's trades under the mask.
- Opposite-direction outcomes: for each S2-0 trade, the trade in the other direction on the same crossover, by
  the same rules. Since an S2-0 trade never outlives the next counted crossover, each crossover has exactly a
  long and a short outcome, and one of them is the real trade (spec study3-tests, "Random-direction test").
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.bars import Bars
from engine.costs import SwapTable, trade_return
from engine.execution import study_start_ms
from engine.s2 import Params, S2Run, run_s2

GAP_CUTOFF = 0.042
NY = "America/New_York"
PERIODS = (("P1", "2014-01-01T00:00"), ("P2", "2018-04-01T00:00"), ("P3", "2022-07-01T00:00"))
LATE_H2_START_NY = "2021-03-01T00:00"
TRADE_KEYS = ("dir", "cross_bar", "entry_bar", "entry_t", "entry_fill", "stop", "exit_bar", "exit_t", "exit_fill",
              "exit_reason", "gross", "swap", "ret")


def ny_ms(ny: str) -> int:
    return pd.Timestamp(ny, tz=NY).value // 1_000_000


def ma_gap(close: np.ndarray, atr: np.ndarray, bars: np.ndarray, fast: int = 20, slow: int = 50):
    """SMA_fast, SMA_slow and the MA gap at the given bars (doubles, price units)."""
    close = np.asarray(close, float)
    f = np.array([close[t - fast + 1:t + 1].mean() for t in bars], dtype=float)
    s = np.array([close[t - slow + 1:t + 1].mean() for t in bars], dtype=float)
    return f, s, np.abs(f - s) / np.asarray(atr, float)[bars]


@dataclass
class Study3Run:
    s2: S2Run
    trades: list[dict]          # S2-0's trades, one per counted crossover in the window
    sma_fast: np.ndarray        # per trade, at its crossover bar
    sma_slow: np.ndarray
    atr: np.ndarray
    gap: np.ndarray
    mask: np.ndarray            # S2-0G, over `trades`
    cross: list[dict]           # every counted crossover with its gap and decision (also before the window)

    def s20g_trades(self) -> list[dict]:
        return [t for t, m in zip(self.trades, self.mask) if m]


def run_study3(bars: Bars, p: Params, swaps: SwapTable | None = None, bar_ms: int = 0,
               cutoff: float = GAP_CUTOFF) -> Study3Run:
    run = run_s2(bars, np.zeros(len(bars.t), dtype=np.int8), p, swaps, bar_ms)
    sig = run.signals
    close = bars.bid[:, 3]
    cbar, cdir = sig.cross_bar[sig.counted], sig.cross_dir[sig.counted]
    ok = ~np.isnan(sig.atr[cbar]) & (cbar >= p.sma_slow - 1)
    cross = []
    if ok.any():
        f, s, g = ma_gap(close, sig.atr, cbar[ok], p.sma_fast, p.sma_slow)
        for (b, d), fv, sv, gv in zip(zip(cbar[ok], cdir[ok]), f, s, g):
            cross.append({"bar": int(b), "t": int(bars.t[b]), "dir": int(d), "sma_fast": float(fv),
                          "sma_slow": float(sv), "atr": float(sig.atr[b]), "gap": float(gv), "take": bool(gv >= cutoff)})
    tb = np.array([t["cross_bar"] for t in run.trades], dtype=int)
    if len(tb):
        f, s, g = ma_gap(close, sig.atr, tb, p.sma_fast, p.sma_slow)
    else:
        f = s = g = np.zeros(0)
    return Study3Run(run, run.trades, f, s, sig.atr[tb].astype(float), g, g >= cutoff, cross)


def outcomes(bars: Bars, run: S2Run, p: Params, swaps: SwapTable | None = None, bar_ms: int = 0) -> list[dict]:
    """Long and short outcome of every S2-0 trade's crossover (design D3).

    The loop follows run_s2's trade loop line by line with the direction as a parameter, so the outcome in the
    trade's own direction must equal the real trade."""
    swaps = swaps or SwapTable.empty()
    sig = run.signals
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)
    start = study_start_ms(p.study_start_ny)
    cbar = sig.cross_bar[sig.counted]

    def one(k: int, tb: int, d: int) -> dict:
        entry_bar = int(tb + 1)
        entry_fill = float(ask[entry_bar, 0] if d == 1 else bid[entry_bar, 0])
        stop = entry_fill - d * p.stop_atr_mult * float(sig.atr[tb])
        nxt = int(cbar[k + 1]) if k + 1 < len(cbar) else n - 1
        last = nxt if nxt + 1 < n else n - 1
        if d == 1:
            hit = np.flatnonzero(bid[entry_bar:last + 1, 2] < stop)
        else:
            hit = np.flatnonzero(ask[entry_bar:last + 1, 1] > stop)
        if len(hit):
            i = entry_bar + int(hit[0])
            fill = float(min(stop, bid[i, 0]) if d == 1 else max(stop, ask[i, 0]))
            exit_bar, exit_t, reason = i, int(t[i]), "stop"
        elif nxt + 1 < n and k + 1 < len(cbar):
            exit_bar = nxt + 1
            fill = float(bid[exit_bar, 0] if d == 1 else ask[exit_bar, 0])
            exit_t, reason = int(t[exit_bar]), "crossover"
        else:
            exit_bar = n - 1
            fill = float(bid[exit_bar, 3] if d == 1 else ask[exit_bar, 3])
            exit_t, reason = int(t[exit_bar]) + bar_ms, "end_of_data"
        swap = swaps.total(d, int(t[entry_bar]), exit_t)
        return {"dir": d, "cross_bar": int(tb), "entry_bar": entry_bar, "entry_t": int(t[entry_bar]),
                "entry_fill": entry_fill, "stop": stop, "exit_bar": int(exit_bar), "exit_t": exit_t, "exit_fill": fill,
                "exit_reason": reason, "gross": d * float(np.log(fill / entry_fill)), "swap": swap,
                "ret": trade_return(d, entry_fill, fill, swap)}

    k_of = {int(b): k for k, b in enumerate(cbar)}
    out = []
    for tr in run.trades:
        tb = tr["cross_bar"]
        k = k_of[tb]
        assert t[tb] >= start and tb + 1 < n
        out.append({"cross_bar": tb, "long": one(k, tb, 1), "short": one(k, tb, -1)})
    return out


def outcome_returns(oc: list[dict]) -> tuple[np.ndarray, np.ndarray]:
    return (np.array([o["long"]["ret"] for o in oc], dtype=float), np.array([o["short"]["ret"] for o in oc], dtype=float))


def period_of(entry_t) -> np.ndarray:
    """Stability period (P1, P2, P3) of each entry time (UTC ms), from the entry bar's open in New York."""
    t = np.asarray(entry_t, dtype=np.int64)
    edges = np.array([ny_ms(s) for _, s in PERIODS], dtype=np.int64)
    idx = np.searchsorted(edges, t, side="right") - 1
    if (idx < 0).any():
        raise ValueError("entry before the study window")
    return np.array([PERIODS[i][0] for i in idx])


def late_h2(entry_t) -> np.ndarray:
    """Entry bar opens on or after 2021-03-01 00:00 New York (extra H2 result)."""
    return np.asarray(entry_t, dtype=np.int64) >= ny_ms(LATE_H2_START_NY)
