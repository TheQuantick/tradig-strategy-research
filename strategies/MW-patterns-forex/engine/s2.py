"""S2, trend with pattern filter (directive-s2 v1): spec s2-trade-execution; design D3, D8.

One pair and timeframe, in two passes:

1. Signals (vectorised): bid closes in integer points, the comparison
   slow x (sum of the last `fast` closes) against fast x (sum of the last `slow`
   closes), crossovers, which of them count (opposite to the previous counted
   one) and Wilder's ATR on bid bars.
2. Trades: one trade per counted crossover whose bar opens on or after the study
   start, entered at the next open. It ends at its stop or at the open after the
   next counted crossover, or at the last bar's close. Its entry, stop and exit
   depend only on its own crossover and the next counted one, so S2-0, S2-A,
   S2-B, the random filters and the momentum control are all subsets of these
   trades, picked by a boolean mask over the counted crossovers.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from engine.bars import Bars
from engine.costs import SwapTable, trade_return
from engine.execution import study_start_ms

VERSIONS = ("S2-0", "S2-A", "S2-B")


@dataclass(frozen=True)
class Params:
    sma_fast: int = 20
    sma_slow: int = 50
    price_scale: int = 1000
    window: int = 20
    atr_period: int = 14
    stop_atr_mult: float = 3.0
    study_start_ny: str = "2014-01-01T00:00"


def price_scale(pair: str) -> int:
    """Integer points per price unit: 1,000 for JPY pairs, 100,000 for the others."""
    return 1000 if pair.endswith("JPY") else 100_000


@dataclass
class Signals:
    sign: np.ndarray           # per bar: +1 SMA fast above slow, -1 below, 0 equal; 0 where undefined
    defined: np.ndarray        # per bar: the comparison exists
    cross_bar: np.ndarray      # every crossover, counted or not
    cross_dir: np.ndarray
    counted: np.ndarray
    atr: np.ndarray            # NaN before the first ATR


def sma_sign(close: np.ndarray, p: Params) -> tuple[np.ndarray, np.ndarray]:
    pts = np.rint(close * p.price_scale).astype(np.int64)
    cs = np.concatenate([[0], np.cumsum(pts)])
    n = len(close)
    sign = np.zeros(n, dtype=np.int8)
    defined = np.zeros(n, dtype=bool)
    t = np.arange(p.sma_slow - 1, n)
    if len(t):
        s_fast = cs[t + 1] - cs[t + 1 - p.sma_fast]
        s_slow = cs[t + 1] - cs[t + 1 - p.sma_slow]
        sign[t] = np.sign(p.sma_slow * s_fast - p.sma_fast * s_slow)
        defined[t] = True
    return sign, defined


def crossovers(sign: np.ndarray, defined: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """All crossovers (bar, direction) and whether each counts (opposite to the previous counted one)."""
    a, b = sign[:-1], sign[1:]
    ok = defined[:-1] & defined[1:]
    up = ok & (b > 0) & (a <= 0)
    down = ok & (b < 0) & (a >= 0)
    bars = np.flatnonzero(up | down) + 1
    dirs = np.where(up[bars - 1], 1, -1).astype(np.int8)
    counted = np.zeros(len(bars), dtype=bool)
    last = 0
    for k, d in enumerate(dirs):
        if d != last:
            counted[k] = True
            last = d
    return bars, dirs, counted


def wilder_atr(bid: np.ndarray, period: int) -> np.ndarray:
    """ATR on bid bars: TR from bar 1, first ATR on bar `period` (mean of TR 1..period), then Wilder's step."""
    n = len(bid)
    out = np.full(n, np.nan)
    if n <= period:
        return out
    h, l, c = bid[:, 1], bid[:, 2], bid[:, 3]
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    tr = np.concatenate([[np.nan], tr]).tolist()
    s = 0.0
    for i in range(1, period + 1):
        s += tr[i]
    a = s / period
    out[period] = a
    for i in range(period + 1, n):
        a = ((period - 1) * a + tr[i]) / period
        out[i] = a
    return out


def signals(bars: Bars, p: Params) -> Signals:
    sign, defined = sma_sign(bars.bid[:, 3], p)
    cb, cd, cc = crossovers(sign, defined)
    return Signals(sign, defined, cb, cd, cc, wilder_atr(bars.bid, p.atr_period))


def decide(cross_bar: np.ndarray, cross_dir: np.ndarray, brk: np.ndarray, window: int) -> dict[str, np.ndarray]:
    """Filter decisions of the three versions for the given (counted) crossovers."""
    n = len(cross_bar)
    a = np.zeros(n, dtype=bool)
    b = np.ones(n, dtype=bool)
    for k, (t, d) in enumerate(zip(cross_bar, cross_dir)):
        w = brk[max(0, t - window + 1):t + 1]
        nz = w[w != 0]
        a[k] = bool((nz == d).any())
        b[k] = not (len(nz) and nz[-1] == -d)
    return {"S2-0": np.ones(n, dtype=bool), "S2-A": a, "S2-B": b}


@dataclass
class S2Run:
    signals: Signals
    brk: np.ndarray
    cross: list[dict]                                   # every crossover, with decisions for counted ones
    trades: list[dict]                                  # one per counted crossover that opens a trade
    masks: dict[str, np.ndarray] = field(default_factory=dict)  # per version, over `trades`

    def version_trades(self, version: str) -> list[dict]:
        return [tr for tr, m in zip(self.trades, self.masks[version]) if m]


def run_s2(bars: Bars, brk: np.ndarray, p: Params, swaps: SwapTable | None = None, bar_ms: int = 0) -> S2Run:
    """Run S2-0, S2-A and S2-B on one pair and timeframe. brk: per-bar breakouts (engine.s2_signals)."""
    swaps = swaps or SwapTable.empty()
    sig = signals(bars, p)
    bid, ask, t = bars.bid, bars.ask, bars.t
    n = len(t)
    start = study_start_ms(p.study_start_ny)

    cbar, cdir = sig.cross_bar[sig.counted], sig.cross_dir[sig.counted]
    dec = decide(cbar, cdir, brk, p.window)
    cross = []
    k = 0
    for bar, d, c in zip(sig.cross_bar, sig.cross_dir, sig.counted):
        e = {"ev": "cross", "bar": int(bar), "t": int(t[bar]), "dir": int(d), "counted": bool(c)}
        if c:
            e.update({v: bool(dec[v][k]) for v in VERSIONS})
            k += 1
        cross.append(e)

    trades, keep = [], []
    for k, (tb, d) in enumerate(zip(cbar, cdir)):
        if t[tb] < start or tb + 1 >= n:
            continue
        if np.isnan(sig.atr[tb]):
            raise ValueError(f"no ATR on crossover bar {tb}")
        entry_bar = int(tb + 1)
        entry_fill = float(ask[entry_bar, 0] if d == 1 else bid[entry_bar, 0])
        stop = entry_fill - d * p.stop_atr_mult * float(sig.atr[tb])
        nxt = int(cbar[k + 1]) if k + 1 < len(cbar) else n - 1
        last = nxt if nxt + 1 < n else n - 1             # bars on which the stop is live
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
        swap = swaps.total(int(d), int(t[entry_bar]), exit_t)
        trades.append({"dir": int(d), "cross_bar": int(tb), "entry_bar": entry_bar, "entry_t": int(t[entry_bar]),
                       "entry_fill": entry_fill, "stop": stop, "exit_bar": int(exit_bar), "exit_t": exit_t,
                       "exit_fill": fill, "exit_reason": reason, "gross": int(d) * float(np.log(fill / entry_fill)),
                       "swap": swap, "ret": trade_return(int(d), entry_fill, fill, swap)})
        keep.append(k)
    keep = np.array(keep, dtype=int)
    masks = {v: dec[v][keep] if len(keep) else np.zeros(0, dtype=bool) for v in VERSIONS}
    return S2Run(sig, brk, cross, trades, masks)


def event_log(run: S2Run, t: np.ndarray) -> list[dict]:
    """Breakouts, crossovers and trades in the shared format (tests/vectors/s2/README.md)."""
    from engine.s2_signals import breakout_list
    lines = [(e["bar"], 0, e) for e in breakout_list(run.brk, t)]
    lines += [(e["bar"], 1, e) for e in run.cross]
    for v in VERSIONS:
        for i, tr in enumerate(sorted(run.version_trades(v), key=lambda x: x["exit_t"]), 1):
            lines.append((tr["exit_bar"], 2, {"ev": "trade", "version": v, "id": i, **tr}))
    return [e for _, _, e in sorted(lines, key=lambda x: (x[0], x[1], x[2].get("version", ""), x[2].get("id", 0)))]
