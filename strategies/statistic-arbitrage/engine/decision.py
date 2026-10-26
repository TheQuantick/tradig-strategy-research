"""Holm over the 12 cells, the cell verdicts and labels, H2, the study verdict, and the overlap diagnostics
(spec study-decision).

The trials are the 12 cells: the four confirmation pairs on 15m, 1h and 4h. Per cell, from run F's trades:

1. INSUFFICIENT, with no verdict, if the cell has fewer than 100 closed trades;
2. CONFIRMED if the net mean is above 0 and the one-sided bootstrap p-value is below 0.05 after Holm over 12;
3. FAIL otherwise.

Run R's p-values get their own Holm over 12. A CONFIRMED cell is labelled "CONFIRMED (robust)" if its adjusted
run R p is below 0.05, and "CONFIRMED (timing not confirmed)" otherwise; a cell whose run R calibration did not
converge has no run R p, which Holm counts as 1. The label never changes a verdict.

H2 gets its own Holm over 12; it is supported on a cell if d > 0 and the adjusted p is below 0.05. It does not
decide GO or NO-GO.

The study verdict: GO if at least one cell is CONFIRMED. Otherwise NO-GO, and the count of cells with a positive
run F net mean (an INSUFFICIENT cell counts as not positive) decides the next step: 7 or more fire the
replication trigger (one study on 2004-2014 with the frozen rules), 6 or fewer close TMR-12.

`holm`, `cross_pair_overlap` and `cross_timeframe_overlap` were copied from tag bb-mr-freeze (BB mean-reversion
engine). The overlap functions now take the currencies of each key, so a spread counts both legs' currencies,
and they score all trades (this study has no IS/OOS split).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRIALS = 12
MIN_TRADES = 100
ALPHA = 0.05
REPLICATION_TRIGGER = 7
CONFIRMATION_PAIRS = (("NZDUSD", "USDCAD"), ("EURUSD", "GBPUSD"), ("AUDJPY", "NZDJPY"), ("EURJPY", "GBPJPY"))
TIMEFRAMES = ("15m", "1h", "4h")
CELLS = tuple(f"{a}/{b} {tf}" for a, b in CONFIRMATION_PAIRS for tf in TIMEFRAMES)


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


def verdict(n_trades: int, mean: float, p_adj: float) -> str:
    if n_trades < MIN_TRADES:
        return "INSUFFICIENT"
    if np.isfinite(mean) and mean > 0 and np.isfinite(p_adj) and p_adj < ALPHA:
        return "CONFIRMED"
    return "FAIL"


def label(v: str, p_r_adj) -> str:
    """The robustness label of a CONFIRMED cell; any other verdict is returned unchanged."""
    if v != "CONFIRMED":
        return v
    ok = p_r_adj is not None and np.isfinite(p_r_adj) and p_r_adj < ALPHA
    return "CONFIRMED (robust)" if ok else "CONFIRMED (timing not confirmed)"


def table(cells: dict[str, dict]) -> pd.DataFrame:
    """The verdict table. cells: cell -> {trades, mean (run F net, leg-A units), p_h1, p_r (or None),
    d (H2), p_h2}. Holm over 12 for H1, run R and H2 separately."""
    keys = list(cells)
    adj_h1 = holm({k: cells[k]["p_h1"] for k in keys})
    adj_r = holm({k: cells[k].get("p_r") for k in keys})
    adj_h2 = holm({k: cells[k].get("p_h2") for k in keys})
    rows = []
    for k in keys:
        c = cells[k]
        v = verdict(c["trades"], c["mean"], adj_h1[k])
        d = c.get("d", np.nan)
        rows.append({"cell": k, "trades": c["trades"], "net_bp": 1e4 * c["mean"], "p_h1": c["p_h1"],
                     "p_h1_holm": adj_h1[k], "p_run_r": c.get("p_r"), "p_run_r_holm": adj_r[k],
                     "verdict": v, "label": label(v, adj_r[k]),
                     "positive": v != "INSUFFICIENT" and np.isfinite(c["mean"]) and c["mean"] > 0,
                     "h2_d_bp": 1e4 * d, "p_h2": c.get("p_h2"), "p_h2_holm": adj_h2[k],
                     "h2_supported": bool(np.isfinite(d) and d > 0 and adj_h2[k] < ALPHA)})
    return pd.DataFrame(rows)


def study_verdict(tab: pd.DataFrame) -> dict:
    confirmed = int((tab["verdict"] == "CONFIRMED").sum())
    positive = int(tab["positive"].sum())
    if confirmed:
        v, step = "GO", "Phase 5 (JForex)"
    elif positive >= REPLICATION_TRIGGER:
        v, step = "NO-GO", "replication study on 2004-2014 with the frozen rules; TMR-12 stays open"
    else:
        v, step = "NO-GO", "close TMR-12"
    return {"verdict": v, "next_step": step, "confirmed_cells": confirmed, "positive_cells": positive,
            "cells": len(tab), "replication_trigger": REPLICATION_TRIGGER}


def pooled(trades: dict[str, pd.DataFrame]) -> dict[str, dict]:
    """Descriptive, no verdict: the four pairs' run F trades taken together per timeframe."""
    out = {}
    for tf in TIMEFRAMES:
        nets = [t["net"].to_numpy() for k, t in trades.items() if k.endswith(f" {tf}")]
        x = np.concatenate(nets) if nets else np.zeros(0)
        out[tf] = {"trades": len(x), "net_bp": float(1e4 * x.mean()) if len(x) else None, "cells": len(nets)}
    return out


def currencies(key: str) -> set:
    """The currencies of a pair ('EURUSD') or of a spread ('EURUSD/GBPUSD', optionally followed by a timeframe)."""
    legs = key.split(" ")[0].split("/")
    return {c for leg in legs for c in (leg[:3], leg[3:])}


def cross_pair_overlap(entries: dict[str, pd.DataFrame], bar_ms: int, bars_apart: int = 2) -> dict[str, dict]:
    """Per pair, the share of its entries within 2 bars of a same-direction entry on another pair that
    shares a currency. entries: pair -> frame with entry_t (UTC ms) and dir of its trades."""
    ccy = {p: currencies(p) for p in entries}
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
        out[p] = {"entries": len(e), "share_overlapping": float(near.mean()) if len(e) else None,
                  "pairs_sharing_a_currency": len(others)}
    return out


def cross_timeframe_overlap(holds: dict[str, pd.DataFrame]) -> dict[str, dict]:
    """For one pair: the share of 1h and 4h trades whose holding window overlaps a same-direction trade
    on a faster timeframe. holds: tf -> frame with entry_t, exit_t (UTC ms) and dir of its trades."""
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
        out[tf] = {"trades": len(slow), "share_overlapping_faster": float(hit.mean()) if len(slow) else None}
    return out
