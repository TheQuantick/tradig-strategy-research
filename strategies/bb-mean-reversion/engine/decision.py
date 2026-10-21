"""Windows, Holm over the 48 trials, the verdict per pair and timeframe and its robustness label
(spec study-decision).

The verdict uses run F's OOS positions only, in this order:

1. INSUFFICIENT, with no verdict, if there are fewer than 100 closed OOS positions;
2. LEAD if the net mean R is above 0 and the one-sided bootstrap p-value is below 0.05 after Holm over the
   48 trials (12 pairs x 4 timeframes);
3. FAIL otherwise.

A LEAD is labelled "LEAD (robust)" if its random-entry p-value (run R) is also below 0.05 after Holm over the
48 trials, and "LEAD (timing not confirmed)" otherwise. The label never changes a FAIL into a LEAD or a LEAD
into a FAIL. Runs U and R are controls: the table reports run F only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import bars
from engine.run import OOS_START

MIN_POSITIONS = 100
ALPHA = 0.05
TRIALS = 48
# Bar 300 of each timeframe (spec market-data) and the last bar used.
IS_START = {"5m": bars.ms("2014-09-02 04:00"), "15m": bars.ms("2014-09-04 06:00"),
            "1h": bars.ms("2014-09-17 15:00"), "4h": bars.ms("2014-11-10 02:00")}
LAST_BAR = {"5m": bars.ms("2026-09-02 02:55"), "15m": bars.ms("2026-09-02 02:45"),
            "1h": bars.ms("2026-09-02 02:00"), "4h": bars.ms("2026-09-01 21:00")}


def window_of(signal_open_ms, tf: str) -> np.ndarray:
    """IS or OOS by the entry signal bar's open time."""
    t = np.asarray(signal_open_ms, dtype=np.int64)
    if ((t < IS_START[tf]) | (t > LAST_BAR[tf])).any():
        raise ValueError(f"a {tf} signal bar outside {IS_START[tf]} .. {LAST_BAR[tf]}")
    return np.where(t >= OOS_START, "OOS", "IS")


def holm(p: dict, m: int = TRIALS) -> dict:
    """Holm step-down adjusted p-values over m trials. A missing p-value counts as 1."""
    keys = list(p)
    if len(keys) > m:
        raise ValueError("more p-values than trials")
    vals = np.array([1.0 if p[k] is None or not np.isfinite(p[k]) else p[k] for k in keys])
    order = np.argsort(vals, kind="stable")
    adj = np.empty(len(vals))
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * vals[i]))
        adj[i] = running
    return {k: float(adj[i]) for i, k in enumerate(keys)}


def verdict(n_oos: int, mean_r: float, p_boot_adj: float, p_entry_adj: float) -> str:
    if n_oos < MIN_POSITIONS:
        return "INSUFFICIENT"
    if mean_r > 0 and p_boot_adj < ALPHA:
        return "LEAD (robust)" if p_entry_adj < ALPHA else "LEAD (timing not confirmed)"
    return "FAIL"


def table(rows: list[dict]) -> pd.DataFrame:
    """rows: one per pair and timeframe with pair, tf, n_oos, mean_r, p_boot, p_entry (raw), plus any H2 or
    descriptive columns. Adds the Holm-adjusted p-values over the 48 trials and the verdict. Run F only."""
    df = pd.DataFrame(rows)
    key = list(zip(df["pair"], df["tf"]))
    pb = holm(dict(zip(key, df["p_boot"])))
    pe = holm(dict(zip(key, df["p_entry"])))
    df["p_boot_holm"] = [pb[k] for k in key]
    df["p_entry_holm"] = [pe[k] for k in key]
    df["verdict"] = [verdict(int(r.n_oos), float(r.mean_r), float(r.p_boot_holm), float(r.p_entry_holm))
                     for r in df.itertuples()]
    df.insert(0, "run", "F")
    return df


def cross_pair_overlap(entries: dict[str, pd.DataFrame], bar_ms: int, bars_apart: int = 2) -> dict[str, dict]:
    """Per pair, the share of its OOS entries within 2 bars of a same-direction entry on another pair that
    shares a currency. entries: pair -> frame with entry_t (UTC ms) and dir of its OOS positions."""
    ccy = {p: {p[:3], p[3:]} for p in entries}
    out = {}
    for p, e in entries.items():
        others = [q for q in entries if q != p and ccy[p] & ccy[q]]
        near = np.zeros(len(e), bool)
        t, d = e["entry_t"].to_numpy(np.int64), e["dir"].to_numpy()
        for q in others:
            for s in (1, -1):
                tq = np.sort(entries[q].loc[entries[q]["dir"] == s, "entry_t"].to_numpy(np.int64))
                if not len(tq):
                    continue
                i = np.searchsorted(tq, t)
                after = tq[np.clip(i, 0, len(tq) - 1)]                  # nearest entries on either side of t
                before = tq[np.clip(i - 1, 0, len(tq) - 1)]
                gap = np.minimum(np.abs(after - t), np.abs(before - t))
                near |= (d == s) & (gap <= bars_apart * bar_ms)
        out[p] = {"oos_entries": len(e), "share_overlapping": float(near.mean()) if len(e) else None,
                  "pairs_sharing_a_currency": len(others)}
    return out


def cross_timeframe_overlap(holds: dict[str, pd.DataFrame]) -> dict[str, dict]:
    """For one pair: the share of OOS 1h and 4h positions whose holding window overlaps a same-direction position
    on a faster timeframe. holds: tf -> frame with entry_t, exit_t (UTC ms) and dir of its OOS positions."""
    order = ["5m", "15m", "1h", "4h"]
    out = {}
    for tf in ("1h", "4h"):
        if tf not in holds:
            continue
        slow = holds[tf]
        faster = [holds[f] for f in order[:order.index(tf)] if f in holds]
        hit = np.zeros(len(slow), bool)
        for fr in faster:
            for s in (1, -1):
                g = fr[fr["dir"] == s].sort_values("entry_t")
                if not len(g):
                    continue
                gi, ge = g["entry_t"].to_numpy(np.int64), g["exit_t"].to_numpy(np.int64)
                run_max = np.maximum.accumulate(ge)
                m = slow["dir"].to_numpy() == s
                a, b = slow["entry_t"].to_numpy(np.int64), slow["exit_t"].to_numpy(np.int64)
                k = np.searchsorted(gi, b, side="left") - 1            # last faster entry before this exit
                ok = k >= 0
                hit |= m & ok & (run_max[np.clip(k, 0, None)] > a)
        out[tf] = {"oos_positions": len(slow), "share_overlapping_faster": float(hit.mean()) if len(slow) else None}
    return out
