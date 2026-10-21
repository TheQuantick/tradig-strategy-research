"""Bars for one pair and one timeframe from the repository's data/raw archive (spec market-data).

What this module builds, per pair and traded timeframe (5m, 15m, 1h or 4h):

- Bid and ask OHLC of the traded bars, joined on exact timestamps. The last row is used only if
  all of its 5-minute bars exist (the last-bar rule). With the 5-minute data ending at
  2026-09-02 02:55 UTC, this keeps the last 5m, 15m and 1h rows and drops the last 4h row.
- 5-minute bid and ask OHLC, and for every traded bar t the row range m5_start[t]:m5_end[t] of
  5-minute bars whose open time lies in [open(t), open(t) + bar length). On the 5-minute run the
  traded bars are the 5-minute bars and the range is [t, t+1): each bar is its own single step.
- V, the USD value of a 1.0 price move per unit of base currency, from the mid (bid + ask) / 2 of
  the conversion pair on the same timeframe: at each close, at each open, and at given instants
  (rollovers).

Timestamps are bar open times in UTC, held as int64 milliseconds. The bars are used on their own
grid and are never resampled here.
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
TIMEFRAMES = ("5m", "15m", "1h", "4h")

MIN_MS = 60_000
HOUR_MS = 60 * MIN_MS
M5_MS = 5 * MIN_MS

# Per timeframe: (label in the file name, date range in the file name, bar length in ms).
FILES = {
    "5m": ("5 Mins", "2014.09.01_2026.09.01", M5_MS),
    "15m": ("15 Mins", "2014.09.01_2026.09.01", 15 * MIN_MS),
    "1h": ("Hourly", "2014.09.01_2026.09.01", HOUR_MS),
    "4h": ("4 Hours", "2014.08.31_2026.09.01", 4 * HOUR_MS),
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


def bar_ms(tf: str) -> int:
    return FILES[tf][2]


def raw_path(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> Path:
    label, span, _ = FILES[tf]
    return Path(raw_dir) / f"{pair}_{label}_{side}_{span}.parquet"


def read_raw(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> pd.DataFrame:
    """One raw file as stored, with an extra int64 column t (open time, UTC ms)."""
    path = raw_path(pair, tf, side, raw_dir)
    if not path.exists():
        raise FileNotFoundError(f"missing bar file for {pair} {tf}: {path}")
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

    def slice(self, a: int, b: int) -> "Bars":
        return Bars(*(getattr(self, k)[a:b] for k in self.__dataclass_fields__))


def m5_ranges(t: np.ndarray, t5: np.ndarray, length_ms: int) -> tuple[np.ndarray, np.ndarray]:
    """For each traded bar, the half-open row range of 5-minute bars opening in [open, open + length)."""
    start = np.searchsorted(t5, t, side="left")
    end = np.searchsorted(t5, t + length_ms, side="left")
    return start.astype("int64"), end.astype("int64")


def last_bar_kept(t_last: int, length_ms: int, t5_last: int) -> bool:
    """The last-bar rule: the last row is used only if all of its 5-minute bars exist,
    that is if its last 5-minute slot opens at or before the last 5-minute bar."""
    return t_last + length_ms - M5_MS <= t5_last


@dataclass(frozen=True)
class PairData:
    pair: str
    tf: str
    bars: Bars           # traded timeframe
    m5: Bars             # intrabar bars (the same object as bars on the 5-minute run)
    m5_start: np.ndarray
    m5_end: np.ndarray


def load_bars(pair: str, tf: str, raw_dir: Path = RAW) -> Bars:
    """Bid/ask bars of one timeframe as stored, joined on exact timestamps (no last-bar rule)."""
    bid, ask = read_raw(pair, tf, "Bid", raw_dir), read_raw(pair, tf, "Ask", raw_dir)
    _join(bid, ask, f"{pair} {tf}")
    return Bars.from_frames(bid, ask)


def load_pair(pair: str, tf: str, raw_dir: Path = RAW) -> PairData:
    if tf not in FILES:
        raise ValueError(f"unknown timeframe {tf!r}")
    # Check every required file first, so a missing one is named before any heavy read.
    for t in sorted({tf, "5m"}):
        for side in ("Bid", "Ask"):
            p = raw_path(pair, t, side, raw_dir)
            if not p.exists():
                raise FileNotFoundError(f"missing bar file for {pair} {t}: {p}")
    m5 = load_bars(pair, "5m", raw_dir)
    bars = m5 if tf == "5m" else load_bars(pair, tf, raw_dir)
    n = len(bars)
    if not last_bar_kept(int(bars.t[-1]), bar_ms(tf), int(m5.t[-1])):
        n -= 1
    if tf == "5m":
        bars = m5 = m5.head(n)
        start = np.arange(n, dtype="int64")
        return PairData(pair, tf, bars, m5, start, start + 1)
    bars = bars.head(n)
    start, end = m5_ranges(bars.t, m5.t, bar_ms(tf))
    return PairData(pair, tf, bars, m5, start, end)


# --- USD conversion -----------------------------------------------------------------------

@dataclass(frozen=True)
class Conversion:
    """V per traded bar of the pair: at the close (mid close) and at the open (mid open)."""

    v_close: np.ndarray
    v_open: np.ndarray
    t: np.ndarray

    def at(self, instants) -> np.ndarray:
        """V at given instants (rollovers): the close mid of the bar that contains the instant,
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


def conversion(pair: str, tf: str, bars: Bars, raw_dir: Path = RAW) -> Conversion:
    """V on the traded pair's grid, from the conversion pair's bars of the same timeframe,
    which must share its timestamps."""
    conv, rule = CONVERSION[pair]
    if conv is None:
        ones = np.ones(len(bars))
        return Conversion(ones, ones.copy(), bars.t)
    cb = bars if conv == pair else load_bars(conv, tf, raw_dir).head(len(bars))
    if not np.array_equal(cb.t, bars.t):
        raise ValueError(f"{pair} {tf}: conversion pair {conv} has different timestamps")
    return Conversion(v_from_mid(rule, (cb.c + cb.ca) / 2), v_from_mid(rule, (cb.o + cb.oa) / 2), bars.t)


def ms(ts: str) -> int:
    """UTC timestamp string to int64 ms."""
    x = pd.Timestamp(ts)
    x = x.tz_localize("UTC") if x.tzinfo is None else x.tz_convert("UTC")
    return int(x.value // 1_000_000)
