"""Bars for one pair from the repository's data/raw archive (spec market-data).

What this module builds, per pair:

- 4h bid and ask OHLC, joined on exact timestamps. The last row of each file
  (2026-09-02 01:00 UTC) may be incomplete and is dropped.
- Daily bid bars for N, with each bar's close time: the next bar's open time, or
  open + 24 h for the last one.
- 5-minute bid and ask OHLC, and for every 4h bar t the range m5_start[t]:m5_end[t]
  of 5-minute rows whose open time lies in [open(t), open(t) + 4 h).
- V, the USD value of a 1.0 price move per unit of base currency, from the mid
  (bid + ask) / 2 of the conversion pair: at each 4h close, at each 4h open, and at
  given instants (rollovers).

Timestamps are bar open times in UTC, held as int64 milliseconds. The bars are used on
their own grid (the New York close grid) and are never resampled here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "data" / "raw"

PAIRS = ("EURUSD", "USDJPY", "GBPUSD", "EURGBP", "EURJPY", "GBPJPY",
         "AUDUSD", "AUDJPY", "NZDUSD", "NZDJPY", "USDCAD", "USDCHF")

HOUR_MS = 3_600_000
H4_MS = 4 * HOUR_MS
DAY_MS = 24 * HOUR_MS

# File name pieces per timeframe: (label in the file name, date range in the file name).
FILES = {
    "4h": ("4 Hours", "2014.08.31_2026.09.01"),
    "1d": ("Daily", "2013.12.31_2026.09.01"),
    "5m": ("5 Mins", "2014.09.01_2026.09.01"),
}

# Conversion to USD: (conversion pair, how V follows from its mid). "one": V = 1;
# "inv": V = 1 / mid; "mid": V = mid.
CONVERSION = {
    "EURUSD": (None, "one"), "GBPUSD": (None, "one"), "AUDUSD": (None, "one"), "NZDUSD": (None, "one"),
    "USDJPY": ("USDJPY", "inv"), "EURJPY": ("USDJPY", "inv"), "GBPJPY": ("USDJPY", "inv"),
    "AUDJPY": ("USDJPY", "inv"), "NZDJPY": ("USDJPY", "inv"),
    "USDCAD": ("USDCAD", "inv"), "USDCHF": ("USDCHF", "inv"),
    "EURGBP": ("GBPUSD", "mid"),
}


def pip_size(pair: str) -> float:
    return 0.01 if pair.endswith("JPY") else 0.0001


def raw_path(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> Path:
    label, span = FILES[tf]
    return Path(raw_dir) / f"{pair}_{label}_{side}_{span}.parquet"


def read_raw(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> pd.DataFrame:
    """One raw file as stored, with an extra int64 column t (open time, UTC ms)."""
    path = raw_path(pair, tf, side, raw_dir)
    if not path.exists():
        raise FileNotFoundError(f"missing bar file for {pair}: {path}")
    df = pd.read_parquet(path)
    df["t"] = pd.DatetimeIndex(df["timestamp"]).as_unit("ms").asi8
    return df


def _join(bid: pd.DataFrame, ask: pd.DataFrame, what: str) -> None:
    if len(bid) != len(ask) or not np.array_equal(bid["t"].to_numpy(), ask["t"].to_numpy()):
        raise ValueError(f"{what}: bid and ask timestamps differ")


@dataclass(frozen=True)
class Bars:
    """Bid and ask OHLC on one time grid. Bid fields are o, h, l, c; ask fields end in a."""

    t: np.ndarray
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    oa: np.ndarray
    ha: np.ndarray
    la: np.ndarray
    ca: np.ndarray

    def __len__(self) -> int:
        return len(self.t)

    @classmethod
    def from_frames(cls, bid: pd.DataFrame, ask: pd.DataFrame) -> "Bars":
        f = lambda df, col: df[col].to_numpy(dtype=float)  # noqa: E731
        return cls(bid["t"].to_numpy(dtype="int64"),
                   f(bid, "open"), f(bid, "high"), f(bid, "low"), f(bid, "close"),
                   f(ask, "open"), f(ask, "high"), f(ask, "low"), f(ask, "close"))

    def head(self, n: int) -> "Bars":
        return Bars(*(getattr(self, k)[:n] for k in self.__dataclass_fields__))


@dataclass(frozen=True)
class Daily:
    """Daily bid bars: open time, close time (next open, or open + 24 h for the last), H, L, C."""

    t_open: np.ndarray
    t_close: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray

    def __len__(self) -> int:
        return len(self.t_open)


def daily_close_times(t_open: np.ndarray) -> np.ndarray:
    t_open = np.asarray(t_open, dtype="int64")
    return np.append(t_open[1:], t_open[-1] + DAY_MS) if len(t_open) else t_open.copy()


def m5_ranges(t4: np.ndarray, t5: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For each 4h bar, the half-open row range of 5-minute bars opening in [open, open + 4 h)."""
    start = np.searchsorted(t5, t4, side="left")
    end = np.searchsorted(t5, t4 + H4_MS, side="left")
    return start.astype("int64"), end.astype("int64")


@dataclass(frozen=True)
class PairData:
    pair: str
    h4: Bars
    daily: Daily
    m5: Bars
    m5_start: np.ndarray
    m5_end: np.ndarray


def load_4h(pair: str, raw_dir: Path = RAW) -> Bars:
    """4h bid/ask with the last (possibly incomplete) row dropped."""
    bid, ask = read_raw(pair, "4h", "Bid", raw_dir), read_raw(pair, "4h", "Ask", raw_dir)
    _join(bid, ask, f"{pair} 4h")
    return Bars.from_frames(bid, ask).head(len(bid) - 1)


def load_daily(pair: str, raw_dir: Path = RAW) -> Daily:
    d = read_raw(pair, "1d", "Bid", raw_dir)
    t_open = d["t"].to_numpy(dtype="int64")
    return Daily(t_open, daily_close_times(t_open), d["high"].to_numpy(float), d["low"].to_numpy(float),
                 d["close"].to_numpy(float))


def load_5m(pair: str, raw_dir: Path = RAW) -> Bars:
    bid, ask = read_raw(pair, "5m", "Bid", raw_dir), read_raw(pair, "5m", "Ask", raw_dir)
    _join(bid, ask, f"{pair} 5m")
    return Bars.from_frames(bid, ask)


def load_pair(pair: str, raw_dir: Path = RAW) -> PairData:
    # Check every required file first, so a missing one is named before any heavy read.
    for tf, sides in (("4h", ("Bid", "Ask")), ("1d", ("Bid",)), ("5m", ("Bid", "Ask"))):
        for side in sides:
            p = raw_path(pair, tf, side, raw_dir)
            if not p.exists():
                raise FileNotFoundError(f"missing bar file for {pair}: {p}")
    h4 = load_4h(pair, raw_dir)
    m5 = load_5m(pair, raw_dir)
    start, end = m5_ranges(h4.t, m5.t)
    return PairData(pair, h4, load_daily(pair, raw_dir), m5, start, end)


# --- USD conversion -----------------------------------------------------------------------

@dataclass(frozen=True)
class Conversion:
    """V per 4h bar of the traded pair: at the close (mid close) and at the open (mid open)."""

    v_close: np.ndarray
    v_open: np.ndarray
    t: np.ndarray

    def at(self, instants) -> np.ndarray:
        """V at given instants (rollovers): the close mid of the 4h bar that contains the instant,
        that is the last bar opened at or before it. An instant before the first bar uses the first bar."""
        k = np.searchsorted(self.t, np.asarray(instants, dtype="int64"), side="right") - 1
        return self.v_close[np.clip(k, 0, len(self.t) - 1)]


def v_from_mid(rule: str, mid: np.ndarray) -> np.ndarray:
    if rule == "one":
        return np.ones_like(mid)
    if rule == "inv":
        return 1.0 / mid
    if rule == "mid":
        return mid.copy()
    raise ValueError(rule)


def conversion(pair: str, h4: Bars, raw_dir: Path = RAW) -> Conversion:
    """V on the traded pair's 4h grid. The conversion pair's 4h bars must share its timestamps."""
    conv, rule = CONVERSION[pair]
    if conv is None:
        ones = np.ones(len(h4))
        return Conversion(ones, ones.copy(), h4.t)
    cb = h4 if conv == pair else load_4h(conv, raw_dir).head(len(h4))
    if not np.array_equal(cb.t, h4.t):
        raise ValueError(f"{pair}: conversion pair {conv} has different 4h timestamps")
    return Conversion(v_from_mid(rule, (cb.c + cb.ca) / 2), v_from_mid(rule, (cb.o + cb.oa) / 2), h4.t)


def ms(ts: str) -> int:
    """UTC timestamp string to int64 ms."""
    x = pd.Timestamp(ts)
    x = x.tz_localize("UTC") if x.tzinfo is None else x.tz_convert("UTC")
    return int(x.value // 1_000_000)
