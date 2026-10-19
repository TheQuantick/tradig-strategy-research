"""Trade return, commission, swaps and the daily marked-to-market series (spec market-data).

- Trade return: r = dir x ln(exit fill / entry fill) - c + sum(s), c = 2 x 18 / 1e6.
- Swaps: each rollover R with entry time < R <= exit time adds pips x pip / ref_bid
  (long or short column of the swap table; positive is a credit).
- Fill times are bar open times; a stop fill takes the open time of the bar in which
  it triggers (spec trade-execution).
- Daily series: one value per trading session (17:00 to 17:00 New York) with bars.
  A held position earns dir x ln(mark_end / mark_start), marks being the bid close
  (longs) or ask close (shorts) of the session's last 15-minute bar, replaced by the
  entry fill on the entry session and the exit fill on the exit session; half the
  commission on the entry session and half on the exit session; each swap on the
  session its rollover ends. The daily values of a trade sum to its trade return.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine.bars import NY

COMMISSION = 2 * 18 / 1_000_000
HALF_COMMISSION = COMMISSION / 2


@dataclass(frozen=True)
class SwapTable:
    """Rollovers of one pair, sorted by time."""

    t: np.ndarray            # rollover UTC ms
    long: np.ndarray         # return added per rollover held long (pips x pip / ref_bid)
    short: np.ndarray        # same for shorts

    @classmethod
    def from_frame(cls, df: pd.DataFrame, pip: float) -> "SwapTable":
        df = df.sort_values("time_ms")
        return cls(df["time_ms"].to_numpy(dtype="int64"),
                   (df["long_pips"] * pip / df["ref_bid"]).to_numpy(float),
                   (df["short_pips"] * pip / df["ref_bid"]).to_numpy(float))

    @classmethod
    def empty(cls) -> "SwapTable":
        return cls(np.array([], dtype="int64"), np.array([]), np.array([]))

    def held(self, direction: int, entry_t: int, exit_t: int) -> tuple[np.ndarray, np.ndarray]:
        """Times and amounts of the rollovers R with entry_t < R <= exit_t."""
        lo = np.searchsorted(self.t, entry_t, side="right")
        hi = np.searchsorted(self.t, exit_t, side="right")
        amounts = (self.long if direction == 1 else self.short)[lo:hi]
        return self.t[lo:hi], amounts

    def total(self, direction: int, entry_t: int, exit_t: int) -> float:
        return float(self.held(direction, entry_t, exit_t)[1].sum())


def trade_return(direction: int, entry_fill: float, exit_fill: float, swap: float = 0.0) -> float:
    return direction * float(np.log(exit_fill / entry_fill)) - COMMISSION + swap


def bar_session(t_ms) -> np.ndarray:
    """Session date (datetime64[D]) of bar open times: a bar opening at 17:00 New York starts the next session."""
    ny = pd.DatetimeIndex(pd.to_datetime(np.asarray(t_ms, dtype="int64"), unit="ms", utc=True)).tz_convert(NY)
    return (ny + pd.Timedelta(hours=7)).tz_localize(None).normalize().to_numpy().astype("datetime64[D]")


def instant_session(t_ms) -> np.ndarray:
    """Session date of instants such as rollovers: an instant at 17:00 New York ends its session."""
    return bar_session(np.asarray(t_ms, dtype="int64") - 1)


def session_marks(bars15: pd.DataFrame) -> pd.DataFrame:
    """Per trading session: bid and ask close of its last 15-minute bar (the 17:00 New York close)."""
    s = bar_session(bars15["time_ms"])
    last = pd.Series(np.arange(len(bars15))).groupby(s).max()
    out = pd.DataFrame({"bid_close": bars15["bid_close"].to_numpy()[last.to_numpy()],
                        "ask_close": bars15["ask_close"].to_numpy()[last.to_numpy()]},
                       index=pd.DatetimeIndex(last.index.astype("datetime64[ns]")))
    out.index.name = "session"
    return out


def trade_daily(direction: int, entry_t: int, entry_fill: float, exit_t: int, exit_fill: float,
                marks: pd.DataFrame, swaps: SwapTable, exit_at_close: bool = False) -> pd.Series:
    """Daily returns of one trade over the sessions it spans (index: session dates). exit_at_close marks an
    exit filled at a bar's close (end of data): its time ends the bar's session instead of opening the next."""
    d0 = bar_session([entry_t])[0]
    d1 = (instant_session if exit_at_close else bar_session)([exit_t])[0]
    days = marks.index[(marks.index >= pd.Timestamp(d0)) & (marks.index <= pd.Timestamp(d1))]
    if len(days) == 0 or days[0] != pd.Timestamp(d0) or days[-1] != pd.Timestamp(d1):
        raise ValueError("entry or exit session has no bars")
    col = "bid_close" if direction == 1 else "ask_close"
    close = marks.loc[days, col].to_numpy(float)
    start = np.concatenate([[entry_fill], close[:-1]])
    end = close.copy()
    end[-1] = exit_fill
    r = direction * np.log(end / start)
    r[0] -= HALF_COMMISSION
    r[-1] -= HALF_COMMISSION
    rt, amounts = swaps.held(direction, entry_t, exit_t)
    if len(rt):
        pos = days.get_indexer(pd.DatetimeIndex(instant_session(rt).astype("datetime64[ns]")))
        if (pos < 0).any():
            raise ValueError("a rollover falls on a session without bars")
        np.add.at(r, pos, amounts)
    return pd.Series(r, index=days)


def daily_series(trades, marks: pd.DataFrame, swaps: SwapTable) -> pd.Series:
    """Sum of the trades' daily returns on every trading session in marks (0 on sessions with no position).

    trades: iterable of mappings with dir, entry_t, entry_fill, exit_t, exit_fill (and exit_reason).
    """
    out = pd.Series(0.0, index=marks.index)
    for tr in trades:
        d = trade_daily(tr["dir"], tr["entry_t"], tr["entry_fill"], tr["exit_t"], tr["exit_fill"], marks, swaps,
                        exit_at_close=tr.get("exit_reason") == "end_of_data")
        out.loc[d.index] += d.to_numpy()
    return out
