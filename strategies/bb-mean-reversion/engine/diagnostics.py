"""Every diagnostic of spec Section 10, per pair, timeframe, run (F and U) and window (IS and OOS).

Each diagnostic is either {"value": ...} or {"empty": "<reason>"}, so a report can show that
nothing was skipped silently. Positions belong to the window of their entry signal bar; bar counts
(time in market, intrabar data) use the bars whose open time is in the window, from the start bar on.

Definitions that the spec leaves to the developer:

- A half's R is its net USD result divided by the position's initial risk U x D x V, so a
  position's R is the sum of its two halves' R.
- Spread cost of a half: U/2 x (spread at entry + spread at exit) / 2 x V at the exit, that is the
  cost against the mid on both fills. The zero-cost R adds it back, with commission and swaps.
- Turnover: traded USD notional (both halves' entries and exits) / mean equity, per year.
- Quantisation drag: 1 - U / q*, with q* the unrounded size (the smaller of the risk and leverage
  sizes).
- Realised risk of a capped position: its initial risk / the equity it was sized from (the starting
  50,000 USD, since sizes do not compound).
- Buy-and-hold: the bid close-to-close change over the window's bars, in percent.
- Cost-to-volatility uses T = 10 bars; cost-to-risk is the round trip 2 c_one_way over
  1.5 ATR / price at the window's median ATR (spec Section 6).

Three diagnostics need more than one run: the cross-pair and cross-timeframe overlaps and the
control p-values (engine.controls, engine.decision). They are passed in when available.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

from engine import core
from engine.bars import HOUR_MS, pip_size
from engine.run import OOS_START, Prepared

YEAR_MS = 365.25 * 24 * HOUR_MS
T_COST = 10                     # bars in the cost-to-volatility ratio
COMMISSION_BP = 0.35            # 0.0035% one way
REASONS = {core.E1: "E1", core.E2: "E2", core.E3: "E3", core.E4: "E4", core.E5: "E5"}


def _v(x):
    if isinstance(x, (np.floating, np.integer)):
        x = x.item()
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def val(x) -> dict:
    if isinstance(x, dict):
        return {"value": {k: (val(v)["value"] if isinstance(v, dict) else _v(v)) for k, v in x.items()}}
    return {"value": _v(x)}


def empty(reason: str) -> dict:
    return {"empty": reason}


def _share(mask) -> float:
    mask = np.asarray(mask, bool)
    return float(mask.mean()) if len(mask) else float("nan")


def _stats(x) -> dict:
    x = np.asarray(x, float)
    if not len(x):
        return {"count": 0}
    return {"count": len(x), "median": float(np.median(x)), "p90": float(np.percentile(x, 90)), "max": float(x.max())}


def bar_window(prep: Prepared, window: str, start: int = 300) -> np.ndarray:
    """Indices of the bars of a window (from the start bar on)."""
    t0 = prep.inputs.t0
    idx = np.arange(start, len(t0))
    return idx[t0[idx] < OOS_START] if window == "IS" else idx[t0[idx] >= OOS_START]


def position_window(prep: Prepared, pos: pd.DataFrame, window: str) -> pd.DataFrame:
    sig_t = prep.inputs.t0[pos["sig"].astype(int)] if len(pos) else np.array([], dtype=np.int64)
    keep = sig_t < OOS_START if window == "IS" else sig_t >= OOS_START
    return pos[keep]


@njit(cache=True)
def _mismatch(h, l, h5, l5, s, e):
    out = np.zeros(len(h), np.bool_)
    for t in range(len(h)):
        if e[t] > s[t]:
            out[t] = h5[s[t]:e[t]].max() != h[t] or l5[s[t]:e[t]].min() != l[t]
    return out


def mismatch_bars(prep: Prepared) -> np.ndarray:
    """Traded bars whose 5-minute bid extremes differ from the bar's own (bars with 5m data only).
    Always False on the 5-minute run, where the traded bar is the 5-minute bar."""
    x = prep.inputs
    return _mismatch(x.h, x.l, x.h5, x.l5, x.m5s, x.m5e)


def spread_cost(pos: pd.DataFrame, hf: pd.DataFrame) -> pd.Series:
    """USD spread cost per half: U/2 x (entry spread + exit spread) / 2 x V at the exit."""
    p = hf["pos"]
    return p.map(pos["U"]) / 2 * (p.map(pos["entry_spread"]) + hf["exit_spread"]) / 2 * hf["v_exit"]


def diagnose_window(prep: Prepared, f: dict, window: str, mismatch: np.ndarray, start: int = 300,
                    controls: dict | None = None, overlap: dict | None = None) -> dict:
    x = prep.inputs
    pos_all, hf_all = f["positions"], f["halves"]
    pos = position_window(prep, pos_all, window)
    hf = hf_all[hf_all["pos"].isin(pos.index)]
    bw = bar_window(prep, window, start)
    B = f["bars"].set_index("bar")
    Bw = B.loc[bw] if len(bw) else B.iloc[:0]
    eq = Bw["equity"].to_numpy()
    years = (x.t0[bw[-1]] + x.bar_ms - x.t0[bw[0]]) / YEAR_MS if len(bw) else float("nan")
    mean_eq = float(np.nanmean(eq)) if len(eq) else float("nan")
    d: dict = {}
    npos = len(pos)
    none = "no positions in this window"
    pip = pip_size(prep.pair)

    # Exit binding rates, per half; and half A at target 1 before the stop.
    if npos:
        eb = {}
        for half, name in ((core.HALF_A, "A"), (core.HALF_B, "B")):
            r = hf.loc[hf["half"] == half, "reason"]
            eb[name] = {REASONS[k]: _share(r == k) for k in REASONS}
        eb["positions"] = npos
        eb["share_A_target1_before_stop"] = _share(pos["a_target_first"] == 1)
        d["exit_binding"] = val(eb)
    else:
        d["exit_binding"] = empty(none)

    # Outcome of each exit reason: mean R and share of halves with R < 0 (user decision, 2026-10-20).
    if npos:
        eo = {}
        for half, name in ((core.HALF_A, "A"), (core.HALF_B, "B")):
            g = hf[hf["half"] == half]
            for k, rn in REASONS.items():
                rr = g.loc[g["reason"] == k, "R"].to_numpy()
                eo[f"{name}_{rn}"] = ({"halves": len(rr), "mean_R": float(rr.mean()), "share_R_below_0": _share(rr < 0)}
                                      if len(rr) else {"halves": 0})
        d["exit_outcome"] = val(eo)
    else:
        d["exit_outcome"] = empty(none)

    # Filter binding: band re-entries while FLAT, share with ADX >= 25 (meaningful in run U).
    raw = (Bw["raw_signal"].fillna(0).to_numpy() != 0) & (Bw["flat_close"].to_numpy() == 1)
    if raw.any():
        ok = Bw["adx_ok"].to_numpy()[raw] == 1
        d["filter_binding"] = val({"reentries_while_flat": int(raw.sum()), "share_adx_ge_25": _share(~ok)})
    else:
        d["filter_binding"] = empty("no band re-entry while FLAT")

    # Same-bar events and bars resolved without 5-minute bars.
    open_bar = Bw["state"].to_numpy() != core.ST_FLAT
    entered = np.zeros(len(bw), bool)
    if npos:
        # A bar is walked with a position when it is the fill bar or a later bar of an open position.
        eb_idx = pos["entry_bar"].astype(int).to_numpy()
        entered = np.isin(bw, eb_idx)
    walked = open_bar | entered
    no5 = x.m5e[bw] <= x.m5s[bw]
    mm = mismatch[bw]
    d["same_bar_events"] = val({"stop_and_target_reachable_5m_bars": int(pos["samebar"].sum()) if npos else 0,
                                "positions_with_one": int((pos["samebar"] > 0).sum()) if npos else 0,
                                "bars_without_5m": int(no5.sum()),
                                "bars_without_5m_position_open": int((no5 & walked).sum()),
                                "bars_5m_extremes_mismatch": int(mm.sum()),
                                "bars_5m_extremes_mismatch_position_open": int((mm & walked).sum()),
                                "bars": len(bw)})

    d["lookahead"] = val("passed: bands, ADX and ATR end at t, the trigger reads t-1 and t, target levels "
                         "inside bar k come from bar k-1, fills after the signal close")

    # Turnover and cost drag.
    if npos and years and mean_eq:
        p = hf["pos"]
        notional_in = p.map(pos["U"]) / 2 * p.map(pos["entry_px"]) * p.map(pos["v_in"])
        notional_out = p.map(pos["U"]) / 2 * hf["exit_px"] * hf["v_exit"]
        sc = spread_cost(pos, hf)
        per_year = lambda v: float(v / mean_eq / years * 100)  # noqa: E731
        swaps_by_dir = {("long" if k == 1 else "short"): float(g["swap"].sum()) for k, g in pos.groupby("dir")}
        d["costs"] = val({"turnover_per_year": float((notional_in.sum() + notional_out.sum()) / mean_eq / years),
                          "spread_pct_equity_per_year": per_year(sc.sum()),
                          "commission_pct_equity_per_year": per_year(pos["comm"].sum()),
                          "swap_pct_equity_per_year": per_year(pos["swap"].sum()),
                          "swap_usd_long": swaps_by_dir.get("long", 0.0),
                          "swap_usd_short": swaps_by_dir.get("short", 0.0),
                          "mean_equity": mean_eq})
    else:
        d["costs"] = empty(none)

    # Spread actually paid at entry.
    if npos:
        half_pips = (pos["entry_spread"] / 2 / pip).to_numpy()
        hours = pd.to_datetime(pos["entry_t"].astype("int64"), unit="ms", utc=True).dt.hour
        d["spread_paid"] = val({"entry_half_spread_pips_median": float(np.median(half_pips)),
                                "entry_half_spread_pips_p90": float(np.percentile(half_pips, 90)),
                                "entries_by_utc_hour": {str(h): int((hours == h).sum()) for h in range(24)}})
    else:
        d["spread_paid"] = empty(none)

    # Zero-cost counterfactual: spread, commission and swaps set to zero.
    if npos:
        sc = spread_cost(pos, hf).groupby(hf["pos"]).sum().reindex(pos.index)
        r0 = ((pos["gross"] + sc) / pos["risk"]).to_numpy()
        d["zero_cost"] = val({"mean_R_net": float(pos["R"].mean()), "mean_R_gross": float((pos["gross"] / pos["risk"]).mean()),
                              "mean_R_zero_cost": float(r0.mean())})
    else:
        d["zero_cost"] = empty(none)

    # Time in market and holding period, per half.
    if npos:
        tm = {"share_of_bars_open": _share(open_bar), "positions": npos}
        for half, name in ((core.HALF_A, "A"), (core.HALF_B, "B")):
            g = hf[hf["half"] == half]
            hours = (g["exit_t"] - g["pos"].map(pos["entry_t"])) / HOUR_MS
            tm[f"{name}_hold_bars"] = _stats(g["hold_bars"])
            tm[f"{name}_hold_hours"] = _stats(hours)
        d["time_in_market"] = val(tm)
    else:
        d["time_in_market"] = empty(none)

    # R distribution.
    if npos:
        r = pos["R"].to_numpy()
        top5 = np.sort(r)[::-1][:5].sum()
        d["r_distribution"] = val({"mean": float(r.mean()), "median": float(np.median(r)), "win_rate": _share(r > 0),
                                   "avg_win": float(r[r > 0].mean()) if (r > 0).any() else None,
                                   "avg_loss": float(r[r <= 0].mean()) if (r <= 0).any() else None,
                                   "share_below_minus_1R": _share(r < -1.0),
                                   "share_of_total_R_top5": float(top5 / r.sum()) if r.sum() != 0 else None})
    else:
        d["r_distribution"] = empty(none)

    # Sizing.
    skips = f["skips"]
    in_w = ((x.t0[skips["bar"].astype(int)] >= OOS_START) == (window == "OOS")) if len(skips) else np.array([], bool)
    sz = {"size_zero_skips": int(in_w.sum())}
    if npos:
        q = np.minimum(pos["q_risk"], pos["q_lev"])
        drag = (1 - pos["U"] / q).to_numpy()
        cap = pos[pos["capped"] == 1]
        sz.update({"capped_positions": len(cap), "capped_share": _share(pos["capped"] == 1),
                   "capped_mean_realised_risk": float((cap["risk"] / cap["sizing_equity"]).mean()) if len(cap) else None,
                   "quantisation_drag_mean": float(drag.mean()), "quantisation_drag_max": float(drag.max())})
    if len(eq):
        sz.update({"equity_min": float(np.nanmin(eq)), "equity_end": float(eq[-1])})
    d["sizing"] = val(sz)

    # Overlaps (OOS entries; need other pairs or timeframes).
    for key, what in (("cross_pair_overlap", "the 12 pairs' runs"), ("cross_timeframe_overlap", "the four timeframes' runs")):
        if window != "OOS":
            d[key] = empty("defined on OOS entries only")
        elif overlap is None or key not in overlap:
            d[key] = empty(f"needs {what}; computed by engine.decision")
        else:
            d[key] = val(overlap[key])

    # Controls.
    d["controls"] = val(controls) if controls is not None else \
        empty("bootstrap and random-entry p-values come from engine.controls after the freeze")

    # Buy-and-hold reference.
    if len(bw):
        d["buy_and_hold"] = val({"bid_close_change_pct": float((x.c[bw[-1]] / x.c[bw[0]] - 1) * 100),
                                 "from": int(x.t0[bw[0]]), "to": int(x.t0[bw[-1]])})
    else:
        d["buy_and_hold"] = empty("no bars in this window")

    # Cost ratios (spec Section 6), re-measured on the window.
    if len(bw) > 2:
        half_bp = np.median((x.oa[bw] - x.o[bw]) / 2 / x.o[bw]) * 1e4
        sigma = np.std(np.diff(np.log(x.c[bw])), ddof=1)
        c1 = (half_bp + COMMISSION_BP) / 1e4
        atr_rel = np.nanmedian(x.atr[bw] / x.c[bw])
        d["cost_ratios"] = val({"half_spread_bp": float(half_bp), "c_one_way_bp": float(c1 * 1e4),
                                "sigma_bar_pct": float(sigma * 100), "cost_to_volatility_T10": float(c1 / (sigma * np.sqrt(T_COST))),
                                "median_atr_bp": float(atr_rel * 1e4), "round_trip_over_1R": float(2 * c1 / (1.5 * atr_rel))})
    else:
        d["cost_ratios"] = empty("too few bars")
    return d


DIAGNOSTICS = ("exit_binding", "exit_outcome", "filter_binding", "same_bar_events", "lookahead", "costs",
               "spread_paid", "zero_cost", "time_in_market", "r_distribution", "sizing", "cross_pair_overlap",
               "cross_timeframe_overlap", "controls", "buy_and_hold", "cost_ratios")


def diagnose(prep: Prepared, f: dict, windows=("IS", "OOS"), controls: dict | None = None,
             overlap: dict | None = None, start: int = 300) -> dict:
    mm = mismatch_bars(prep)
    return {w: diagnose_window(prep, f, w, mm, start, (controls or {}).get(w), overlap if w == "OOS" else None)
            for w in windows}


def write(path: Path, d: dict) -> None:
    Path(path).write_text(json.dumps(d, indent=2, sort_keys=True, default=_v) + "\n")
