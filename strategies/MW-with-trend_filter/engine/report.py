"""Report tables from the stored outputs (task 9.1; spec decision, "Diagnostics").

Everything here reads outputs/decision.json, outputs/oos/<pair>/<tf>/*.parquet, outputs/min_gap.json and
data/manifest.json. No trade is recomputed; the only other input is the bar files, for bar counts (time in
market) and the bid/ask spread at the trades' entry and exit bars (spread cost).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import PAIRS, TIMEFRAMES, load_raw, valid_bars
from engine.calibration import SPLIT_MS

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
YEAR_MS = 365.25 * 86_400_000
START_MS = pd.Timestamp("2014-01-01T00:00Z").value // 1_000_000
END_MS = pd.Timestamp("2026-10-01T00:00Z").value // 1_000_000
VERSIONS = {"off": "gap_off", "on": "gap_on"}
EXITS = ("stop", "opposite_tp", "time", "end_of_data")


def decision(out: Path = OUT) -> dict:
    return json.loads((out / "decision.json").read_text())


def trades(pair: str, tf: str, name: str, out: Path = OUT) -> pd.DataFrame:
    return pd.read_parquet(out / "oos" / pair / tf / f"trades_{name}.parquet")


def breakouts(pair: str, tf: str, name: str, out: Path = OUT) -> pd.DataFrame:
    return pd.read_parquet(out / "oos" / pair / tf / f"breakouts_{name}.parquet")


def window(df: pd.DataFrame, which: str, col: str = "entry_t") -> pd.DataFrame:
    """'oos': entries from the split; 'full': entries from 2014-01-01 (the whole study window)."""
    t = df[col] if len(df) else pd.Series(dtype="int64")
    return df[t >= SPLIT_MS] if which == "oos" else df[t >= START_MS]


def members_table(dec: dict) -> pd.DataFrame:
    rows = []
    for pair, ms in dec["pairs"].items():
        for key, m in ms.items():
            tf, version = key.split("_")
            rows.append({"pair": pair, "tf": tf, "gap filter": version, "OOS trades": m["n"],
                         "net mean %": None if m["net_mean"] is None else 100 * m["net_mean"],
                         "p_rd": m["p_rd"], "p_rf": m["p_rf"], "p": m["p"], "Holm pass": m["holm_pass"],
                         "label": m["label"], "outside pool": m["outside_pool"], "note": m.get("reason")})
    return pd.DataFrame(rows)


def holm_steps(dec: dict, pair: str) -> pd.DataFrame:
    """The pair's six p-values in Holm order with their cut-offs, recomputed from the stored p-values."""
    ms = dec["pairs"][pair]
    order = sorted(ms, key=lambda k: (ms[k]["p"] is None, ms[k]["p"] if ms[k]["p"] is not None else 0.0, k))
    m = len(order)
    return pd.DataFrame([{"step": k, "member": name, "p": ms[name]["p"], "cut-off": 0.05 / (m - k + 1),
                          "Holm pass": ms[name]["holm_pass"]} for k, name in enumerate(order, start=1)])


def bar_count(pair: str, tf: str, lo: int, hi: int) -> int:
    df, _ = valid_bars(load_raw(pair, tf, ROOT / "data"))
    t = df["time_ms"].to_numpy()
    return int(((t >= lo) & (t < hi)).sum())


def spread_cost(pair: str, tf: str, tr: pd.DataFrame) -> np.ndarray:
    """Return-units spread paid per trade: half the relative spread at the entry and at the exit bar opens."""
    df = load_raw(pair, tf, ROOT / "data").set_index("time_ms")
    def half(t):
        r = df.reindex(t)
        return ((r["ask_open"] - r["bid_open"]) / r["bid_open"] / 2).to_numpy()
    return half(tr["entry_t"].to_numpy()) + half(tr["exit_t"].clip(upper=df.index.max()).to_numpy())


def diagnostics(pair: str, tf: str, name: str, which: str = "oos") -> dict:
    """Exit and filter binding rates, activity, holding period and costs for one version and window."""
    tr = window(trades(pair, tf, name), which)
    br = window(breakouts(pair, tf, name), which, col="t")
    lo = SPLIT_MS if which == "oos" else START_MS
    years = (END_MS - lo) / YEAR_MS
    out = {"pair": pair, "tf": tf, "version": name, "window": which, "trades": len(tr)}
    for r in EXITS:
        out[f"exit {r} %"] = 100 * float((tr["exit_reason"] == r).mean()) if len(tr) else None
    decided = br[br["outcome"].isin(["taken", "rejected_trend", "rejected_gap"])]
    for o in ("rejected_trend", "rejected_gap"):
        out[f"{o} %"] = 100 * float((decided["outcome"] == o).mean()) if len(decided) else None
    hold = (tr["exit_bar"] - tr["entry_bar"]).to_numpy()
    out["trades / year"] = len(tr) / years
    out["time in market %"] = 100 * float(hold.sum()) / max(bar_count(pair, tf, lo, END_MS), 1)
    out["hold median"] = float(np.median(hold)) if len(hold) else None
    out["hold p90"] = float(np.percentile(hold, 90)) if len(hold) else None
    out["hold max"] = int(hold.max()) if len(hold) else None
    out["commission %/yr"] = 100 * 0.000036 * len(tr) / years
    out["swaps %/yr"] = -100 * float(tr["swap"].sum()) / years
    out["spread %/yr"] = 100 * float(np.nansum(spread_cost(pair, tf, tr))) / years if len(tr) else 0.0
    out["net mean %"] = 100 * float(tr["ret"].mean()) if len(tr) else None
    return out


def benchmarks(pair: str, tf: str) -> dict:
    """OOS net mean per trade of the unfiltered breakout rule and of always-in swing following."""
    u = window(trades(pair, tf, "unfiltered"), "oos")
    s = window(trades(pair, tf, "swing_following"), "oos")
    return {"pair": pair, "tf": tf, "unfiltered trades": len(u), "unfiltered net mean %": 100 * u["ret"].mean() if len(u) else None,
            "swing following trades": len(s), "swing following net mean %": 100 * s["ret"].mean() if len(s) else None}


def full_window_gap_off() -> pd.DataFrame:
    """Extra result (no pass/fail): the gap-off version on all trades entered from 2014-01-01."""
    rows = []
    for pair in PAIRS:
        for tf in TIMEFRAMES:
            tr = window(trades(pair, tf, "gap_off"), "full")
            rows.append({"pair": pair, "tf": tf, "trades": len(tr), "net mean %": 100 * tr["ret"].mean() if len(tr) else None,
                         "win rate %": 100 * (tr["ret"] > 0).mean() if len(tr) else None})
    return pd.DataFrame(rows)


def aggregation_status() -> pd.DataFrame:
    m = json.loads((ROOT / "data" / "manifest.json").read_text())
    return pd.DataFrame([{"series": k, "status": v.get("status"), "window": v.get("window_utc"), "reason": v.get("reason")}
                         for k, v in sorted(m.get("aggregation_checks", {}).items())])


def calibration_table(out: Path = OUT) -> pd.DataFrame:
    d = json.loads((out / "min_gap.json").read_text())
    return pd.DataFrame([{"pair": p, "tf": tf, "min_gap": c["min_gap"], "IS trades": c["n"], "warning": c["warning"]}
                         for p, tfs in d["values"].items() for tf, c in tfs.items()])
