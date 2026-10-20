"""Windows, Holm over the 12 pairs, the verdict per pair and its robustness label (spec study-decision).

The verdict uses run F's OOS positions only, in this order:

1. INSUFFICIENT, with no verdict, if there are fewer than 30 closed OOS positions;
2. LEAD if the net mean R is above 0 and the random-direction p-value is below 0.05 after Holm
   over the 12 pairs;
3. FAIL otherwise.

A LEAD is labelled "LEAD (robust)" if its random-entry p-value (run R) is also below 0.05
after Holm over the 12 pairs, and "LEAD (timing not confirmed)" otherwise. The label never
changes a FAIL into a LEAD or a LEAD into a FAIL. Runs U and R are controls: the table reports
run F only, and the trial count is 12.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import bars
from engine.run import IS_START, OOS_START

MIN_POSITIONS = 30
ALPHA = 0.05
TRIALS = 12
OOS_END = bars.ms("2026-09-01 21:00")


def window_of(signal_open_ms) -> np.ndarray:
    """IS or OOS by the entry signal bar's open time."""
    t = np.asarray(signal_open_ms, dtype=np.int64)
    if ((t < IS_START) | (t > OOS_END)).any():
        raise ValueError("a signal bar outside 2014-11-10 02:00 .. 2026-09-01 21:00 UTC")
    return np.where(t >= OOS_START, "OOS", "IS")


def holm(p: dict[str, float], m: int = TRIALS) -> dict[str, float]:
    """Holm step-down adjusted p-values over m trials. A missing p-value counts as 1."""
    keys = list(p)
    if len(keys) > m:
        raise ValueError("more p-values than trials")
    vals = np.array([1.0 if not np.isfinite(p[k]) else p[k] for k in keys])
    order = np.argsort(vals, kind="stable")
    adj = np.empty(len(vals))
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * vals[i]))
        adj[i] = running
    return {k: float(adj[i]) for i, k in enumerate(keys)}


def verdict(n_oos: int, mean_r: float, p_dir_adj: float, p_entry_adj: float) -> str:
    if n_oos < MIN_POSITIONS:
        return "INSUFFICIENT"
    if mean_r > 0 and p_dir_adj < ALPHA:
        return "LEAD (robust)" if p_entry_adj < ALPHA else "LEAD (timing not confirmed)"
    return "FAIL"


def table(rows: list[dict]) -> pd.DataFrame:
    """rows: one per pair with pair, n_oos, mean_r, p_dir, p_entry (raw), plus any H2 or descriptive columns.
    Adds the Holm-adjusted p-values over the 12 pairs and the verdict. Run F only."""
    df = pd.DataFrame(rows).set_index("pair")
    df["p_dir_holm"] = pd.Series(holm(df["p_dir"].to_dict()))
    df["p_entry_holm"] = pd.Series(holm(df["p_entry"].to_dict()))
    df["verdict"] = [verdict(int(r.n_oos), float(r.mean_r), float(r.p_dir_holm), float(r.p_entry_holm))
                     for r in df.itertuples()]
    df.insert(0, "run", "F")
    return df


def cross_pair_overlap(entries: dict[str, pd.DataFrame], hours: float = 24.0) -> dict[str, dict]:
    """Per pair, the share of its OOS entries within 24 h of a same-direction entry on another pair that shares
    a currency. entries: pair -> frame with entry_t (UTC ms) and dir of its OOS positions."""
    ccy = {p: {p[:3], p[3:]} for p in entries}
    out = {}
    for p, e in entries.items():
        others = [q for q in entries if q != p and ccy[p] & ccy[q]]
        hit = 0
        for t, d in zip(e["entry_t"].to_numpy(), e["dir"].to_numpy()):
            for q in others:
                x = entries[q]
                if ((x["dir"].to_numpy() == d) & (np.abs(x["entry_t"].to_numpy() - t) <= hours * 3_600_000)).any():
                    hit += 1
                    break
        out[p] = {"oos_entries": len(e), "share_overlapping": hit / len(e) if len(e) else None,
                  "pairs_sharing_a_currency": len(others)}
    return out
