"""Cross-check the strategy's REGIME lines against the exploration's definitions (TSR-9 task 3.2).

For every REGIME line in a log, recompute from `data/raw/*_Bid_*.parquet`, as
`analysis/regime_exploration.py` does:

* `vol_pct`: rank of Wilder ATR14 / close over the trailing 500 host bars, at the signal bar.
* `trend`: sign of the daily close minus its 50-day SMA, on the last daily bar that
  closed at or before the signal bar's close (Dukascopy NY-close daily bars).

Differences are expected and accepted by design D1/D2 (ATR seed; day boundary; for 4h,
a bar grid offset by one hour in the parquet data), so
the check is agreement within 0.02 on `volPct` and on the trend sign for most signals.

    uv run --no-project --with pandas --with pyarrow python -m analysis.regime_crosscheck <log> <symbol> <timeframe>
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.tester_logs import parse_log

DATA = Path(__file__).resolve().parents[3] / "data" / "raw"
TF = {"1h": ("Hourly", "1h"), "4h": ("4 Hours", "4h")}


def wilder(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(alpha=1 / n, adjust=False).mean()


def exploration_regime(symbol: str, tf: str) -> tuple[pd.Series, pd.Series]:
    """`vol_pct` and the daily trend sign, each indexed by the time it becomes known (bar close).

    The parquet 4h bars start at 01:00/05:00/... GMT, JForex's at 00:00/04:00/..., so
    bars are matched as the exploration matched trades: the latest value known at or
    before the signal bar's close.
    """
    name, freq = TF[tf]
    px = pd.read_parquet(glob.glob(f"{DATA}/{symbol}_{name}_Bid_*.parquet")[0]).set_index("timestamp")
    h, l, c = px.high, px.low, px.close
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    vol_pct = (wilder(tr, 14) / c).rolling(500, min_periods=250).rank(pct=True)
    vol_pct.index = vol_pct.index + pd.Timedelta(freq)  # known at bar close, as in the exploration
    d = pd.read_parquet(glob.glob(f"{DATA}/{symbol}_Daily_Bid_*.parquet")[0]).set_index("timestamp")
    trend = np.sign(d.close - d.close.rolling(50).mean())
    trend.index = trend.index + pd.Timedelta("1D")  # known once the day has closed
    return vol_pct, trend


def _asof(s: pd.Series, when: pd.Timestamp, default=np.nan):
    known = s[s.index <= when]
    return known.iloc[-1] if len(known) else default


def crosscheck(log: Path, symbol: str, tf: str) -> pd.DataFrame:
    vol_pct, trend = exploration_regime(symbol, tf)
    step = pd.Timedelta(TF[tf][1])
    rows = []
    for r in parse_log(log)["regimes"]:
        t = pd.Timestamp(r["t"], tz="UTC")
        dirn = 1 if r["side"] == "LONG" else -1
        ours_sign = int(np.sign(float(r["dailyClose"]) - float(r["dailySma50"])))
        rows.append(dict(t=t, side=r["side"], volPct=float(r["volPct"]),
                         vol_pct_expl=_asof(vol_pct, t + step),
                         trend=ours_sign, trend_expl=int(_asof(trend, t + step, 0)),
                         dir=dirn))
    df = pd.DataFrame(rows)
    df["vol_diff"] = (df.volPct - df.vol_pct_expl).abs()
    df["trend_agree"] = df.trend == df.trend_expl
    return df


if __name__ == "__main__":
    df = crosscheck(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    pd.set_option("display.width", 200)
    print(df.head(10).to_string(index=False))
    print(f"\nsignals: {len(df)}  |volPct diff| <= 0.02: {(df.vol_diff <= 0.02).sum()} "
          f"(median diff {df.vol_diff.median():.4f}, max {df.vol_diff.max():.4f})  "
          f"trend sign agrees: {df.trend_agree.sum()}")
