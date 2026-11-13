"""Pattern Break (PB) pipeline, long side: ticks in, trade log out.

Spec: strategies/bob-volman-pbp/docs/volman-2014-pb-spec.md (Sections 3.1, 3.2, 3.3).
All prices are bid unless noted; 1 pip = 0.0001. Pattern logic runs on full-pip-rounded bars.
"""

from typing import TypedDict

import numpy as np
import numpy.typing as npt
import pandas as pd

__all__ = ["LOG_COLUMNS", "TradeRow", "build_bars", "run"]

FloatArray = npt.NDArray[np.float64]

PIP = 0.0001
BAR = pd.Timedelta("5min")
ENTRY_SLIPPAGE_PIPS = 0.1
TARGET_PIPS = 20
STOP_PIPS = 10
BARRIER_BARS = 24
EMA_PERIOD = 25

LOG_COLUMNS = [
    "signal_time",
    "trigger_level",
    "fill_time",
    "fill_price",
    "exit_time",
    "exit_price",
    "exit_reason",
    "result_pips",
    "result_r",
]


class TradeRow(TypedDict):
    """One row of the trade log (one long PB trade)."""

    signal_time: pd.Timestamp
    trigger_level: float
    fill_time: pd.Timestamp
    fill_price: float
    exit_time: pd.Timestamp
    exit_price: float
    exit_reason: str
    result_pips: float
    result_r: float


def build_bars(ticks: pd.DataFrame) -> pd.DataFrame:
    """Return 5-minute bid bars, indexed by bar start, with each bar's close time."""
    bid = ticks.groupby(ticks["time_utc"].dt.floor("5min"))["bid"]
    bars = pd.DataFrame(
        {"open": bid.first(), "high": bid.max(), "low": bid.min(), "close": bid.last()}
    )
    bars["close_time"] = bars.index + BAR
    return bars


def _round_to_pips(price: FloatArray) -> FloatArray:
    """Round prices to the nearest full pip; half a pip rounds up (book p. 74)."""
    return np.floor(price / PIP + 0.5)


def _ema(close: FloatArray) -> FloatArray:
    """Return the 25-period EMA of the unrounded close.

    Seed it with the SMA of the first 25 closes.
    """
    alpha = 2 / (EMA_PERIOD + 1)
    ema = np.full(len(close), np.nan)
    ema[EMA_PERIOD - 1] = close[:EMA_PERIOD].mean()
    for i in range(EMA_PERIOD, len(close)):
        ema[i] = alpha * close[i] + (1 - alpha) * ema[i - 1]
    return ema


def _pb_trigger_level(
    high: FloatArray,
    low: FloatArray,
    close: FloatArray,
    ema_pips: FloatArray,
    s: int,
) -> float | None:
    """Return the trigger price if bar s completes a long PB setup (PB1 to PB7), else None."""
    barrier = high[s - BARRIER_BARS : s].max()

    touches = [j for j in range(s - BARRIER_BARS, s + 1) if high[j] >= barrier - 1]
    pb1 = len(touches) >= 3 and touches[-1] - touches[0] >= 5
    pb2 = all(barrier - 2 <= high[k] <= barrier for k in range(s - 3, s + 1))
    pb3 = min(low[s - 1], low[s]) > min(low[s - 3], low[s - 2])
    pb4 = high[s - 3 : s + 1].max() - low[s - 3 : s + 1].min() <= 8
    pb5 = close[s] >= barrier - 2 and high[s] >= barrier - 1
    pb6 = low[s] - 5 <= ema_pips[s] <= high[s]
    pb7 = all(close[k] <= barrier for k in range(s - 3, s + 1))

    if pb1 and pb2 and pb3 and pb4 and pb5 and pb6 and pb7:
        return round((high[s] + 1) * PIP, 5)
    return None


def _trade_from_signal(
    ticks: pd.DataFrame, signal_time: pd.Timestamp, trigger_level: float
) -> TradeRow | None:
    """Fill at the first tick after the signal bar closes whose bid reaches the trigger.

    Exit at the 20-pip target. Return a log row, or None if nothing fills.
    """
    times = ticks["time_utc"].to_numpy()
    bid = ticks["bid"].to_numpy()
    ask = ticks["ask"].to_numpy()

    first = np.searchsorted(times, signal_time.to_datetime64(), side="right")
    hits = np.nonzero(bid[first:] >= trigger_level)[0]
    if len(hits) == 0:
        return None
    fill_idx = first + hits[0]
    fill_price = round(ask[fill_idx] + ENTRY_SLIPPAGE_PIPS * PIP, 6)

    target = fill_price + TARGET_PIPS * PIP
    exits = np.nonzero(bid[fill_idx + 1 :] >= target)[0]
    if len(exits) == 0:
        return None
    exit_idx = fill_idx + 1 + exits[0]
    exit_price = round(target, 6)

    result_pips = (exit_price - fill_price) / PIP
    return {
        "signal_time": signal_time,
        "trigger_level": trigger_level,
        "fill_time": pd.Timestamp(times[fill_idx]),
        "fill_price": fill_price,
        "exit_time": pd.Timestamp(times[exit_idx]),
        "exit_price": exit_price,
        "exit_reason": "target",
        "result_pips": result_pips,
        "result_r": result_pips / STOP_PIPS,
    }


def run(ticks: pd.DataFrame) -> pd.DataFrame:
    """Turn ticks (time_utc, ask, bid) into a trade log, one row per long PB trade."""
    bars = build_bars(ticks)
    high = _round_to_pips(bars["high"].to_numpy())
    low = _round_to_pips(bars["low"].to_numpy())
    close = _round_to_pips(bars["close"].to_numpy())
    ema_pips = _ema(bars["close"].to_numpy()) / PIP

    trades: list[TradeRow] = []
    busy_until: pd.Timestamp | None = None
    for s in range(BARRIER_BARS, len(bars)):
        signal_time = bars["close_time"].iloc[s]
        if busy_until is not None and signal_time <= busy_until:
            continue
        level = _pb_trigger_level(high, low, close, ema_pips, s)
        if level is None:
            continue
        trade = _trade_from_signal(ticks, signal_time, level)
        if trade is not None:
            trades.append(trade)
            busy_until = trade["exit_time"]
    return pd.DataFrame(trades, columns=LOG_COLUMNS)
