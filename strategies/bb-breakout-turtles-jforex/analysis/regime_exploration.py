"""Exploratory regime split of the TSR-3 benchmark trades (provenance of TSR-9's filter).

Tags each trade of the latest run per (symbol, timeframe) with regime features
computed from bid bars that closed at or before its fill time, then prints mean R
per bucket, pooled and split at 2023-09-01. Post hoc: six features were tried,
see openspec/changes/add-regime-filter-holdout/design.md.

    uv run --no-project --with pandas --with pyarrow python analysis/regime_exploration.py
"""
import glob, re
from pathlib import Path
import numpy as np, pandas as pd

ROOT = str(Path(__file__).resolve().parents[3])
TF = {"5m": ("5 Mins", "5min"), "15m": ("15 Mins", "15min"), "1h": ("Hourly", "1h"),
      "4h": ("4 Hours", "4h"), "1d": ("Daily", "1D")}

# canonical: latest run per (symbol, timeframe) with trades
runs = {}
for f in glob.glob(f"{ROOT}/strategies/bb-breakout-benchmark-jforex/outputs/jforex-trades/*.csv"):
    t = pd.read_csv(f)
    t = t[t.status == "CLOSED"]
    if t.empty or "IDX" in f:
        continue
    ts = pd.to_datetime(re.search(r"-(\d{8}_\d{6})", f).group(1), format="%d%m%Y_%H%M%S")
    key = (t.symbol.iloc[0], t.timeframe.iloc[0])
    if key not in runs or ts > runs[key][0]:
        runs[key] = (ts, t)

def wilder(x, n): return x.ewm(alpha=1 / n, adjust=False).mean()

def features(px):
    h, l, c = px.high, px.low, px.close
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = wilder(tr, 14)
    up, dn = h.diff(), -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pdi = 100 * wilder(pd.Series(pdm, px.index), 14) / atr
    mdi = 100 * wilder(pd.Series(mdm, px.index), 14) / atr
    adx = wilder(100 * (pdi - mdi).abs() / (pdi + mdi), 14)
    er = (c - c.shift(20)).abs() / c.diff().abs().rolling(20).sum()
    atr_pct = (atr / c).rolling(500, min_periods=250).rank(pct=True)
    sma200 = c.rolling(200).mean()
    return pd.DataFrame({"adx": adx, "er": er, "vol_pct": atr_pct, "trend": np.sign(c - sma200)})

daily = {}
rows = []
for (sym, tf), (_, t) in runs.items():
    name, freq = TF[tf]
    fs = glob.glob(f"{ROOT}/data/raw/{sym}_{name}_Bid_*.parquet")
    if not fs:
        continue
    px = pd.read_parquet(fs[0]).set_index("timestamp")
    feat = features(px)
    feat.index = feat.index + pd.Timedelta(freq)  # available at bar close
    if sym not in daily:
        d = pd.read_parquet(glob.glob(f"{ROOT}/data/raw/{sym}_Daily_Bid_*.parquet")[0]).set_index("timestamp")
        dt = pd.DataFrame({"htf": np.sign(d.close - d.close.rolling(50).mean())})
        dt.index = dt.index + pd.Timedelta("1D")
        daily[sym] = dt
    t = t.copy()
    t["open_time"] = pd.to_datetime(t.open_time).dt.tz_localize("UTC")
    t = t.sort_values("open_time")
    t = pd.merge_asof(t, feat.sort_index(), left_on="open_time", right_index=True)
    t = pd.merge_asof(t, daily[sym].sort_index(), left_on="open_time", right_index=True)
    rows.append(t)

T = pd.concat(rows, ignore_index=True)
dirn = np.where(T.direction == "LONG", 1, -1)
T["with_trend200"] = np.where(T.trend == dirn, "with", "against")
T["with_daily50"] = np.where(T.htf == dirn, "with", "against")
T["adx_b"] = pd.cut(T.adx, [0, 20, 25, 35, 100], labels=["<20", "20-25", "25-35", ">35"])
T["er_b"] = T.groupby("timeframe").er.transform(lambda s: pd.qcut(s, 3, labels=["low", "mid", "high"]))
T["vol_b"] = pd.cut(T.vol_pct, [0, 1/3, 2/3, 1.0], labels=["low", "mid", "high"])
T["half"] = np.where(T.open_time < pd.Timestamp("2023-09-01", tz="UTC"), "H1 2020-23", "H2 2023-26")
T["year"] = T.open_time.dt.year

def summ(g):
    r = g.r_multiple
    se = r.std(ddof=1) / np.sqrt(len(r)) if len(r) > 1 else np.nan
    return pd.Series({"n": len(r), "meanR": r.mean(), "lo": r.mean() - 1.96 * se, "hi": r.mean() + 1.96 * se})

pd.set_option("display.width", 200); pd.set_option("display.float_format", "{:.3f}".format)
print("runs:", sorted(runs), "\ntrades:", len(T), "missing feat:", T.adx.isna().sum())
print("\nALL by timeframe\n", T.groupby("timeframe").apply(summ))
for col in ["with_trend200", "with_daily50", "adx_b", "er_b", "vol_b", "year"]:
    print(f"\n=== {col} (pooled) ===\n", T.groupby(col, observed=True).apply(summ))
    print(f"--- {col} x half ---\n", T.groupby([col, "half"], observed=True).apply(summ)[["n", "meanR"]].unstack())
print("\n=== with_daily50 x timeframe ===\n", T.groupby(["timeframe", "with_daily50"]).apply(summ))
print("\n=== adx_b x timeframe ===\n", T.groupby(["timeframe", "adx_b"], observed=True).apply(summ)[["n","meanR"]].unstack())

both = T[(T.vol_b == "high") & (T.with_daily50 == "with")]
print("\n=== both filters, all timeframes ===\n", summ(both))
both_14 = both[both.timeframe.isin(["1h", "4h"])]
print("\n=== both filters, 1h + 4h ===\n", summ(both_14), "\nSD(R):", round(both_14.r_multiple.std(), 3))
