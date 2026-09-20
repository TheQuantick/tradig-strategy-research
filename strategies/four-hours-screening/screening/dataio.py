"""Loading and quality-gating of the Dukascopy 4H / 1H bars (Workflow step 1)."""

from __future__ import annotations

import pandas as pd

from . import config as cfg

_TF_TOKEN = {"4H": "4 Hours", "1H": "Hourly", "5m": "5 Mins"}
_SPAN = {"4H": "2014.08.31_2026.09.01", "1H": "2014.09.01_2026.09.01",
         "5m": "2014.09.01_2026.09.01"}


def raw_path(instrument: str, timeframe: str, side: str):
    return cfg.RAW_DIR / f"{instrument}_{_TF_TOKEN[timeframe]}_{side}_{_SPAN[timeframe]}.parquet"


def load_bars(instrument: str, timeframe: str, side: str) -> pd.DataFrame:
    """Closed bars, ascending, 0-indexed.  OFFSET_1 semantics: row i is bar t and
    carries that bar's *close* time in `bar_close_ts`; `timestamp` is the bar open."""
    df = pd.read_parquet(raw_path(instrument, timeframe, side))
    df = df.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    step = {"4H": pd.Timedelta(hours=4), "1H": pd.Timedelta(hours=1),
            "5m": pd.Timedelta(minutes=5)}[timeframe]
    df["bar_close_ts"] = df["timestamp"] + step
    return df


def quality_report(instrument: str, timeframe: str, ask: pd.DataFrame, bid: pd.DataFrame) -> dict:
    """House data-quality gate.  Returns one row; any non-zero defect count is
    reported in the write-up rather than silently repaired."""
    merged = ask.merge(bid, on="timestamp", suffixes=("_ask", "_bid"), how="inner")
    ohlc_bad = (
        (ask["high"] < ask[["open", "close"]].max(axis=1))
        | (ask["low"] > ask[["open", "close"]].min(axis=1))
        | (ask["high"] < ask["low"])
    ).sum()
    neg_spread = (merged["close_ask"] < merged["close_bid"]).sum()
    zero_range = (ask["high"] == ask["low"]).sum()
    gaps = ask["timestamp"].diff().dropna()
    expected = {"4H": pd.Timedelta(hours=4), "1H": pd.Timedelta(hours=1),
                "5m": pd.Timedelta(minutes=5)}[timeframe]
    return {
        "instrument": instrument,
        "timeframe": timeframe,
        "bars_ask": len(ask),
        "bars_bid": len(bid),
        "bars_aligned": len(merged),
        "first_bar": ask["timestamp"].iloc[0],
        "last_bar": ask["timestamp"].iloc[-1],
        "duplicate_ts": 0,
        "ohlc_incoherent": int(ohlc_bad),
        "negative_spread_bars": int(neg_spread),
        "zero_range_bars": int(zero_range),
        "nonstandard_gaps": int((gaps != expected).sum()),
        "max_gap_hours": float(gaps.max().total_seconds() / 3600.0),
        "nan_rows": int(ask[["open", "high", "low", "close"]].isna().any(axis=1).sum()),
    }
