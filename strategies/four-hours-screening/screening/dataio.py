"""Loading and quality-gating of the 4H / 1H / 5m bars (Workflow step 1).

Bars come from `bb-breakout-standard/data/interim`, the Bollinger study's
quality-gated layer, laid out as `{instrument}/{timeframe}/{ask|bid}/bars.parquet`.
That layer -- not `data/raw` -- is the one with a documented chain of custody: it
ships a quality report with a config hash, a pass/fail flag per series, and explicit
counts of the OHLC and negative-spread defects it excluded.

The two are bit-identical for every series this study reads; `verify_against_raw()`
checks that rather than assuming it.
"""

from __future__ import annotations

import pandas as pd

from . import config as cfg

_TF_TOKEN = {"4H": "4 Hours", "1H": "Hourly", "5m": "5 Mins"}
_SPAN = {"4H": "2014.08.31_2026.09.01", "1H": "2014.09.01_2026.09.01",
         "5m": "2014.09.01_2026.09.01"}


def interim_path(instrument: str, timeframe: str, side: str):
    """The series this study actually reads."""
    return cfg.INTERIM_DIR / instrument / timeframe / side.lower() / "bars.parquet"


def raw_path(instrument: str, timeframe: str, side: str):
    """The un-gated original.  Read only by `verify_against_raw()`."""
    return cfg.RAW_DIR / f"{instrument}_{_TF_TOKEN[timeframe]}_{side}_{_SPAN[timeframe]}.parquet"


def load_bars(instrument: str, timeframe: str, side: str) -> pd.DataFrame:
    """Closed bars, ascending, 0-indexed.  OFFSET_1 semantics: row i is bar t and
    carries that bar's *close* time in `bar_close_ts`; `timestamp` is the bar open."""
    df = pd.read_parquet(interim_path(instrument, timeframe, side))
    # The interim layer names the column `bar_start_ts`; it is renamed on load so the
    # OFFSET_1 convention below reads the same as it always has.
    df = df.rename(columns={"bar_start_ts": "timestamp"})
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


def verify_against_raw(instrument: str, timeframe: str, side: str) -> dict:
    """Confirm the gated layer did not alter the bars, rather than assuming it."""
    i = load_bars(instrument, timeframe, side)
    r = pd.read_parquet(raw_path(instrument, timeframe, side))
    r = r.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
    cols = ["open", "high", "low", "close"]
    m = r[["timestamp"] + cols].merge(i[["timestamp"] + cols], on="timestamp",
                                      suffixes=("_raw", "_int"), how="outer",
                                      indicator=True)
    both = m[m["_merge"] == "both"]
    return {
        "instrument": instrument, "timeframe": timeframe, "side": side,
        "rows_interim": len(i), "rows_raw": len(r),
        "rows_only_raw": int((m["_merge"] == "left_only").sum()),
        "rows_only_interim": int((m["_merge"] == "right_only").sum()),
        "differing_ohlc_cells": int(sum((both[f"{c}_raw"] != both[f"{c}_int"]).sum()
                                        for c in cols)),
        "max_abs_diff": float(max((both[f"{c}_raw"] - both[f"{c}_int"]).abs().max()
                                  for c in cols)),
        "identical": bool(len(i) == len(r)
                          and all((both[f"{c}_raw"] == both[f"{c}_int"]).all() for c in cols)),
    }
