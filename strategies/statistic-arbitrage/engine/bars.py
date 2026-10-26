"""USD conversion, pip sizes and raw-file access, copied from the BB mean-reversion engine (design D1).

Kept from `bb-mr-freeze:strategies/bb-mean-reversion/engine/bars.py`: the file layout and raw reads that
the quality gate and the conversion need, pip sizes, the bid/ask join, and the USD conversion. The 5-minute
ranges, the last-bar rule and `load_pair` are dropped: this study has no intrabar step. The pair frame of
two legs is built in `engine.run`, and the conversion works on its rows.

Timestamps are bar open times in UTC, held as int64 milliseconds.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "data" / "raw"

# The 10 instruments of the study: the legs of the development pair and the four confirmation pairs,
# plus USDJPY for conversion (spec market-data).
PAIRS = ("AUDUSD", "USDCAD", "NZDUSD", "EURUSD", "GBPUSD", "AUDJPY", "NZDJPY", "EURJPY", "GBPJPY", "USDJPY")
TIMEFRAMES = ("15m", "1h", "4h")

MIN_MS = 60_000
HOUR_MS = 60 * MIN_MS

# Per timeframe: (label in the file name, date range in the file name, bar length in ms).
FILES = {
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
    "USDCAD": ("USDCAD", "inv"),
}


def pip_size(pair: str) -> float:
    return 0.01 if pair.endswith("JPY") else 0.0001


def bar_ms(tf: str) -> int:
    return FILES[tf][2]


def raw_name(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> Path:
    """The file name the archive uses for one pair, timeframe and side (for writing fixtures)."""
    label, span, _ = FILES[tf]
    return Path(raw_dir) / f"{pair}_{label}_{side}_{span}.parquet"


def raw_path(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> Path:
    """The one file matching <PAIR>_<TF>_<side>_<start>_2026.09.01.parquet. Zero or several matches stop."""
    label = FILES[tf][0]
    files = sorted(Path(raw_dir).glob(f"{pair}_{label}_{side}_*_2026.09.01.parquet"))
    if len(files) != 1:
        raise FileNotFoundError(f"expected one bar file for {pair} {tf} {side}, found {len(files)}")
    return files[0]


def read_raw(pair: str, tf: str, side: str, raw_dir: Path = RAW) -> pd.DataFrame:
    """One raw file as stored, with an extra int64 column t (open time, UTC ms)."""
    df = pd.read_parquet(raw_path(pair, tf, side, raw_dir))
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


def load_bars(pair: str, tf: str, raw_dir: Path = RAW) -> Bars:
    """Bid/ask bars of one timeframe as stored, joined on exact timestamps (no last-bar rule)."""
    bid, ask = read_raw(pair, tf, "Bid", raw_dir), read_raw(pair, tf, "Ask", raw_dir)
    _join(bid, ask, f"{pair} {tf}")
    return Bars.from_frames(bid, ask)


# --- USD conversion (spec market-data, design D11) --------------------------------------------

@dataclass(frozen=True)
class Conversion:
    """V on a pair frame's rows for one leg: the USD value of a 1.0 price move per unit of base currency.

    v_close feeds the sizing at the signal bar, v_open the conversion of the P&L at the exit fill bar.
    fallback marks the rows where the conversion pair had no bar at that timestamp, so V comes from the last
    earlier bar instead (design D11). It feeds only the USD account, never the bp statistic.
    """

    v_close: np.ndarray
    v_open: np.ndarray
    fallback: np.ndarray

    @property
    def n_fallback(self) -> int:
        return int(self.fallback.sum())


def v_from_mid(rule: str, mid: np.ndarray) -> np.ndarray:
    if rule == "one":
        return np.ones_like(mid)
    if rule == "inv":
        return 1.0 / mid
    if rule == "mid":
        return mid.copy()
    raise ValueError(rule)


def conversion_on(pair: str, t: np.ndarray, conv: Bars | None) -> Conversion:
    """V for leg `pair` on the rows t, from the conversion pair's bars `conv` of the same timeframe.

    Where conv has a bar at t, V uses that bar's mid close and mid open. Where it has none, both use the mid
    close of the last conv bar opened before t, the latest price known at that point, and the row is
    counted as a fallback. A row before conv's first bar stops with an error.
    """
    conv_pair, rule = CONVERSION[pair]
    t = np.asarray(t, dtype="int64")
    if conv_pair is None:
        return Conversion(np.ones(len(t)), np.ones(len(t)), np.zeros(len(t), bool))
    if conv is None:
        raise ValueError(f"{pair}: conversion needs the {conv_pair} bars")
    k = np.searchsorted(conv.t, t, side="right") - 1
    if (k < 0).any():
        raise ValueError(f"{pair}: a row opens before the first {conv_pair} bar")
    exact = conv.t[k] == t
    mid_c, mid_o = (conv.c[k] + conv.ca[k]) / 2, (conv.o[k] + conv.oa[k]) / 2
    return Conversion(v_from_mid(rule, mid_c), v_from_mid(rule, np.where(exact, mid_o, mid_c)), ~exact)


def ms(ts: str) -> int:
    """UTC timestamp string to int64 ms."""
    x = pd.Timestamp(ts)
    x = x.tz_localize("UTC") if x.tzinfo is None else x.tz_convert("UTC")
    return int(x.value // 1_000_000)
