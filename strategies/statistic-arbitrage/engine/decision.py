"""Holm and the overlap diagnostics, copied from the BB mean-reversion engine (design D1).

Kept from `bb-mr-freeze:strategies/bb-mean-reversion/engine/decision.py`: `holm`, `cross_pair_overlap`
and `cross_timeframe_overlap`. The trial count is still the BB value of 48; Holm over 12, the verdicts
and the labels of this study are added in task 7.1.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRIALS = 48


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
