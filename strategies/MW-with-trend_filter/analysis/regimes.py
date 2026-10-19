"""Exploratory, after the study: do losses cluster in market regimes measured at the signal bar?

Post-freeze analysis on data already seen; nothing here is part of the study's decision. Regime
thresholds are tercile cut-offs of the IS trades (entries before 2021-08-25), pooled over pairs per
timeframe; OOS trades are then bucketed with the same cut-offs. Every feature uses bars up to the
signal bar only.

Run: uv run python -m analysis.regimes
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import report as r
from engine.bars import PAIRS, TIMEFRAMES, load_bars
from engine.calibration import SPLIT_MS
from engine.indicators import atr_wilder

ER_N, VOL_N, HTF_N = 50, 500, 50


def features(pair: str, tf: str, tr: pd.DataFrame) -> pd.DataFrame:
    b = load_bars(pair, tf, r.ROOT / "data", log=lambda s: None)
    c = pd.Series(b.bid[:, 3])
    er = (c - c.shift(ER_N)).abs() / c.diff().abs().rolling(ER_N).sum()
    atr = pd.Series(atr_wilder(b.bid))
    vol_pct = atr.rolling(VOL_N).rank(pct=True)
    # daily trend from completed UTC days before each bar: daily close vs its 50-day mean
    t = pd.to_datetime(b.t, unit="ms", utc=True)
    day = t.floor("D")
    dclose = c.groupby(day).last()
    dsma = dclose.rolling(HTF_N).mean()
    dstate = np.sign(dclose - dsma).shift(1)  # yesterday's state: known at any bar of today
    htf = dstate.reindex(day).to_numpy()
    sb = tr["signal_bar"].to_numpy()
    out = tr.copy()
    out["er"] = er.to_numpy()[sb]
    out["vol_pct"] = vol_pct.to_numpy()[sb]
    out["htf_agree"] = np.where(np.isnan(htf[sb]), np.nan, (htf[sb] == out["dir"].to_numpy()).astype(float))
    out["pair"], out["tf"] = pair, tf
    return out


def load(version: str = "gap_off") -> pd.DataFrame:
    parts = [features(p, tf, r.window(r.trades(p, tf, version), "full")) for p in PAIRS for tf in TIMEFRAMES]
    d = pd.concat(parts, ignore_index=True)
    d["oos"] = d["entry_t"] >= SPLIT_MS
    d["net_bp"] = d["ret"] * 1e4
    return d


def tercile_table(d: pd.DataFrame, feat: str) -> pd.DataFrame:
    rows = []
    for tf, g in d.groupby("tf"):
        is_ = g[~g.oos & g[feat].notna()]
        cuts = is_[feat].quantile([1 / 3, 2 / 3]).to_numpy()
        lab = pd.cut(g[feat], [-np.inf, cuts[0], cuts[1], np.inf], labels=["low", "mid", "high"])
        for part, h in (("IS", g[~g.oos]), ("OOS", g[g.oos])):
            for k in ("low", "mid", "high"):
                x = h.loc[lab.loc[h.index] == k, "net_bp"]
                rows.append({"tf": tf, "feature": feat, "bucket": k, "part": part, "n": len(x), "mean_bp": x.mean(),
                             "t": x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan})
    return pd.DataFrame(rows)


def binary_table(d: pd.DataFrame, feat: str) -> pd.DataFrame:
    rows = []
    for tf, g in d.groupby("tf"):
        for part, h in (("IS", g[~g.oos]), ("OOS", g[g.oos])):
            for k, name in ((1.0, "agree"), (0.0, "against")):
                x = h.loc[h[feat] == k, "net_bp"]
                rows.append({"tf": tf, "feature": feat, "bucket": name, "part": part, "n": len(x), "mean_bp": x.mean(),
                             "t": x.mean() / x.std(ddof=1) * np.sqrt(len(x)) if len(x) > 2 else np.nan})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    d = load()
    pd.set_option("display.width", 200)
    tabs = pd.concat([tercile_table(d, f) for f in ("gap", "er", "vol_pct")] + [binary_table(d, "htf_agree")])
    piv = tabs.pivot_table(index=["feature", "tf", "bucket"], columns="part", values=["n", "mean_bp", "t"], sort=False)
    print(piv.round(2).to_string())
    out = r.OUT / "regimes"
    out.mkdir(exist_ok=True)
    tabs.to_csv(out / "regime_tables.csv", index=False)
    d.to_parquet(out / "trades_with_regimes.parquet", index=False)
