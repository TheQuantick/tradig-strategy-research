"""Every diagnostic of spec Section 10, per pair, per run (F and U) and per window (IS and OOS).

Each diagnostic is either {"value": ...} or {"empty": "<reason>"}, so a report can show that
nothing was skipped silently. Positions belong to the window of their entry signal bar; bar
counts (time in market, intrabar data, drawdown steps) use the 4h bars whose open time is in
the window, from bar 300 on.

Definitions that the spec leaves to the developer:

- Spread cost of a Unit: U x (spread at entry + spread at exit) / 2 x V, that is the cost
  against the mid on both fills.
- Turnover: traded USD notional (entries and exits) / mean equity, per year.
- Shadow R and first-Unit R are gross: s x (exit - fill) / 2N, so a shadow stop is -1R.
- Quantisation drag: 1 - U / q*, with q* = rho x Es / DV the unrounded size.
- Buy-and-hold: the bid close-to-close change over the window's bars, in percent.

Two diagnostics need more than one run: the cross-pair overlap (all 12 pairs) and the control
p-values (engine.controls, engine.decision). They are passed in when available.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import core
from engine.bars import H4_MS, HOUR_MS
from engine.run import OOS_START, Prepared

YEAR_MS = 365.25 * 24 * HOUR_MS
T_COST = 20                     # bars in the cost-to-volatility ratio
COMMISSION_BP = 0.35            # 0.0035% one way


def _v(x):
    if isinstance(x, (np.floating, np.integer)):
        x = x.item()
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def val(x) -> dict:
    if isinstance(x, dict):
        return {"value": {k: _v(v) for k, v in x.items()}}
    return {"value": _v(x)}


def empty(reason: str) -> dict:
    return {"empty": reason}


def _share(mask) -> float:
    mask = np.asarray(mask, bool)
    return float(mask.mean()) if len(mask) else float("nan")


def bar_window(prep: Prepared, window: str) -> np.ndarray:
    """Indices of the 4h bars of a window (from bar 300 on)."""
    t4 = prep.inputs.t4
    idx = np.arange(300, len(t4))
    return idx[t4[idx] < OOS_START] if window == "IS" else idx[t4[idx] >= OOS_START]


def position_window(prep: Prepared, pos: pd.DataFrame, window: str) -> pd.DataFrame:
    sig_t = prep.inputs.t4[pos["sig"].astype(int)] if len(pos) else np.array([], dtype=np.int64)
    keep = sig_t < OOS_START if window == "IS" else sig_t >= OOS_START
    return pos[keep]


def mismatch_bars(prep: Prepared) -> np.ndarray:
    """4h bars whose 5-minute bid extremes differ from the 4h bid extremes (bars with 5m data only)."""
    x, d = prep.inputs, prep.data
    n = len(x.t4)
    out = np.zeros(n, bool)
    for t in range(n):
        a, b = x.m5s[t], x.m5e[t]
        if b > a:
            out[t] = d.m5.h[a:b].max() != x.h[t] or d.m5.l[a:b].min() != x.l[t]
    return out


def diagnose_window(prep: Prepared, f: dict, window: str, mismatch: np.ndarray,
                    controls: dict | None = None, overlap: dict | None = None) -> dict:
    x = prep.inputs
    pos_all, un_all = f["positions"], f["units"]
    pos = position_window(prep, pos_all, window)
    un = un_all[un_all["pos"].isin(pos.index)]
    sh_all = f["shadows"]
    sh = sh_all[(x.t4[sh_all["sig"].astype(int)] < OOS_START) == (window == "IS")] if len(sh_all) else sh_all
    bw = bar_window(prep, window)
    B = f["bars"]
    eq = B["equity"].to_numpy()[bw]
    years = (x.t4[bw[-1]] + H4_MS - x.t4[bw[0]]) / YEAR_MS if len(bw) else float("nan")
    mean_eq = float(np.nanmean(eq)) if len(eq) else float("nan")
    d: dict = {}
    npos = len(pos)
    none = "no positions in this window"

    # Exit binding rates.
    if npos:
        d["exit_binding"] = val({"E1_stop": _share(pos["reason"] == core.E1),
                                 "E2_channel": _share(pos["reason"] == core.E2),
                                 "E3_end_of_data": _share(pos["reason"] == core.E3), "positions": npos})
    else:
        d["exit_binding"] = empty(none)

    # Filter binding: bars where the unfiltered 20-bar trigger fires while FLAT with no shadow.
    st = B["state"].to_numpy()[bw]
    fc = B["flat_close"].to_numpy()[bw] == 1
    c, hh, ll, mid, adx = x.c[bw], x.hh20[bw], x.ll20[bw], x.mid55[bw], x.adx1[bw]
    long_tr, short_tr = c > hh, c < ll
    trig = (long_tr | short_tr) & (st == core.ST_FLAT) & fc
    adx_ok = adx > 20.0
    mid_ok = np.where(long_tr, c > mid, c < mid)
    if trig.any():
        a, m = adx_ok[trig], mid_ok[trig]
        d["filter_binding"] = val({"triggers": int(trig.sum()), "rejected_adx_only": _share(~a & m),
                                   "rejected_mid55_only": _share(a & ~m), "rejected_both": _share(~a & ~m),
                                   "passed": _share(a & m)})
    else:
        d["filter_binding"] = empty("no unfiltered 20-bar trigger while FLAT with no shadow")

    # Skip rule.
    first_r = np.array([])
    if npos:
        u1 = un[un["idx"] == 1].set_index("pos")
        first_r = (pos["dir"] * (pos["exit_px"] - u1.loc[pos.index, "px"]) / (2 * pos["N"])).to_numpy()
    sk = {"breakouts_taken": int((pos["kind"] == core.K_BREAKOUT).sum()) if npos else 0,
          "skipped_shadows": len(sh),
          "failsafe_same_bar": int((pos["kind"] == core.K_FAILSAFE_SAME_BAR).sum()) if npos else 0,
          "failsafe_during_shadow": int((pos["kind"] == core.K_FAILSAFE_SHADOW).sum()) if npos else 0}
    if len(sh):
        ended = sh["end"].isin([core.SH_STOP, core.SH_E2])
        sk.update({"shadow_winners": int(((sh["win"] == 1) & ended).sum()),
                   "shadow_losers": int(((sh["win"] == 0) & ended).sum()),
                   "shadow_dropped": int((~ended).sum()),
                   "shadow_mean_R_gross": float(sh.loc[ended, "R"].mean()) if ended.any() else None})
    sk["taken_first_unit_mean_R_gross"] = float(first_r.mean()) if len(first_r) else None
    d["skip_rule"] = val(sk) if (npos or len(sh)) else empty("no breakouts in this window")

    # Pyramiding.
    if npos:
        by = pos.groupby("units")
        added = un[un["idx"] >= 2]
        add_usd = (added["gross_q"] * added["pos"].map(pos["v_exit"])).to_numpy()
        skips = f["skips"]
        add_skips = skips[(skips["kind"] == core.SK_LEV_ADD)
                          & ((x.t4[skips["bar"].astype(int)] >= OOS_START) == (window == "OOS"))] if len(skips) else skips
        d["pyramiding"] = val({**{f"share_{k}_units": _share(pos["units"] == k) for k in (1, 2, 3, 4)},
                               **{f"pnl_usd_{int(k)}_units": float(g["net"].sum()) for k, g in by},
                               **{f"mean_R_{int(k)}_units": float(g["R"].mean()) for k, g in by},
                               "added_units": len(added), "added_units_gross_usd": float(add_usd.sum()),
                               "added_units_mean_gross_usd": float(add_usd.mean()) if len(add_usd) else None,
                               "skipped_adds_leverage": int(len(add_skips))})
    else:
        d["pyramiding"] = empty(none)

    # Lookahead (asserted by engine.run for every signal).
    d["lookahead"] = val("passed: channels and ADX end at t-1, close from t, daily bars closed by open(t), "
                         "fills after the signal close")

    # Turnover and cost drag.
    if npos:
        notional_exit = (un["pos"].map(pos["U"]) * un["pos"].map(pos["exit_px"]) * un["pos"].map(pos["v_exit"]))
        traded = float(un["notional"].sum() + notional_exit.sum())
        spread_usd = (un["pos"].map(pos["U"]) * (un["spread"] + un["pos"].map(pos["exit_spread"])) / 2
                      * un["pos"].map(pos["v_exit"]))
        per_year = lambda v: float(v / mean_eq / years * 100) if years and mean_eq else None  # noqa: E731
        swaps_by_dir = {("long" if k == 1 else "short"): float(g["swap"].sum()) for k, g in pos.groupby("dir")}
        cost_unit = {f"unit_{int(k)}": float(((g["comm_in"] + g["comm_out"] + g["swap"]).sum()
                                              + spread_usd[g.index].sum()) / len(g)) for k, g in un.groupby("idx")}
        d["costs"] = val({"turnover_per_year": float(traded / mean_eq / years), "spread_pct_equity_per_year":
                          per_year(spread_usd.sum()), "commission_pct_equity_per_year": per_year(pos["comm"].sum()),
                          "swap_pct_equity_per_year": per_year(pos["swap"].sum()),
                          "swap_usd_long": swaps_by_dir.get("long", 0.0), "swap_usd_short": swaps_by_dir.get("short", 0.0),
                          **{f"cost_usd_per_{k}": v for k, v in cost_unit.items()}})
    else:
        d["costs"] = empty(none)

    # Time in market and holding period.
    units_open = B["units"].to_numpy()[bw]
    if npos:
        hb = pos["hold_bars"].to_numpy()
        hours = ((pos["exit_t"] - pos["entry_t"]) / HOUR_MS).to_numpy()
        d["time_in_market"] = val({"share_of_bars_open": _share(units_open > 0), "positions": npos,
                                   "hold_bars_median": float(np.median(hb)), "hold_bars_p90": float(np.percentile(hb, 90)),
                                   "hold_bars_max": float(hb.max()), "hold_hours_median": float(np.median(hours)),
                                   "hold_hours_p90": float(np.percentile(hours, 90)), "hold_hours_max": float(hours.max())})
    else:
        d["time_in_market"] = empty(none)

    # R distribution.
    if npos:
        r = pos["R"].to_numpy()
        top5 = np.sort(r)[::-1][:5].sum()
        d["r_distribution"] = val({"mean": float(r.mean()), "median": float(np.median(r)), "win_rate": _share(r > 0),
                                   "avg_win": float(r[r > 0].mean()) if (r > 0).any() else None,
                                   "avg_loss": float(r[r <= 0].mean()) if (r <= 0).any() else None,
                                   "share_of_total_R_top5": float(top5 / r.sum()) if r.sum() != 0 else None})
    else:
        d["r_distribution"] = empty(none)

    # Sizing.
    skips = f["skips"]
    in_w = (x.t4[skips["bar"].astype(int)] >= OOS_START) == (window == "OOS") if len(skips) else np.array([], bool)
    kdd = B["kdd"].to_numpy()[bw]
    drag = (1 - pos["U"] / pos["qstar"]).to_numpy() if npos else np.array([])
    d["sizing"] = val({"size_zero_skips": int(((skips["kind"] == core.SK_SIZE0) & in_w).sum()) if len(skips) else 0,
                       "leverage_entry_skips": int(((skips["kind"] == core.SK_LEV_ENTRY) & in_w).sum()) if len(skips) else 0,
                       **{f"share_bars_k{k}": _share(kdd == k) for k in range(int(np.nanmax(kdd)) + 1 if len(kdd) else 1)},
                       "k_max": float(np.nanmax(kdd)) if len(kdd) else None,
                       "quantisation_drag_mean": float(drag.mean()) if len(drag) else None,
                       "quantisation_drag_max": float(drag.max()) if len(drag) else None})

    # Intrabar data.
    no5 = x.m5e[bw] <= x.m5s[bw]
    mm = mismatch[bw]
    d["intrabar_data"] = val({"bars_without_5m": int(no5.sum()), "bars_without_5m_position_open": int((no5 & (units_open > 0)).sum()),
                              "bars_5m_extremes_mismatch": int(mm.sum()),
                              "bars_5m_extremes_mismatch_position_open": int((mm & (units_open > 0)).sum()),
                              "bars": len(bw)})

    # Cross-pair overlap (OOS entries; needs every pair).
    if window != "OOS":
        d["cross_pair_overlap"] = empty("defined on OOS entries only")
    elif overlap is None:
        d["cross_pair_overlap"] = empty("needs the 12 pairs' run; computed by engine.decision")
    else:
        d["cross_pair_overlap"] = val(overlap)

    # Controls.
    if controls is None:
        d["controls"] = empty("random-direction and random-entry p-values come from engine.controls after the freeze")
    else:
        d["controls"] = val(controls)

    # Buy-and-hold reference.
    if len(bw):
        d["buy_and_hold"] = val({"bid_close_change_pct": float((x.c[bw[-1]] / x.c[bw[0]] - 1) * 100),
                                 "from": int(x.t4[bw[0]]), "to": int(x.t4[bw[-1]])})
    else:
        d["buy_and_hold"] = empty("no bars in this window")

    # Cost-to-volatility ratio.
    if len(bw) > 2:
        half_bp = np.median((x.oa[bw] - x.o[bw]) / 2 / x.o[bw]) * 1e4
        sigma = np.std(np.diff(np.log(x.c[bw])), ddof=1)
        c1 = (half_bp + COMMISSION_BP) / 1e4
        d["cost_to_volatility"] = val({"half_spread_bp": float(half_bp), "c_one_way_bp": float(c1 * 1e4),
                                       "sigma_bar_pct": float(sigma * 100), "ratio_T20": float(c1 / (sigma * np.sqrt(T_COST)))})
    else:
        d["cost_to_volatility"] = empty("too few bars")
    return d


DIAGNOSTICS = ("exit_binding", "filter_binding", "skip_rule", "pyramiding", "lookahead", "costs", "time_in_market",
               "r_distribution", "sizing", "intrabar_data", "cross_pair_overlap", "controls", "buy_and_hold",
               "cost_to_volatility")


def diagnose(prep: Prepared, f: dict, windows=("IS", "OOS"), controls: dict | None = None,
             overlap: dict | None = None) -> dict:
    mm = mismatch_bars(prep)
    return {w: diagnose_window(prep, f, w, mm, (controls or {}).get(w), overlap if w == "OOS" else None)
            for w in windows}


def write(path: Path, d: dict) -> None:
    Path(path).write_text(json.dumps(d, indent=2, sort_keys=True, default=_v) + "\n")
