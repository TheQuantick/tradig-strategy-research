"""Workflow steps 3-6: run the full grid on Discovery data, log every cell, cut the
shortlist, apply the multiplicity correction.

Confirmation data is never read by this script.

Trial = instrument x signal cell x barrier geometry.  The geometry is part of the
declared search space (the brief fixes the target at 10-15 pips and the risk side
at "low", not at one number), so all nine (TP, SL) pairs are logged and all nine
count towards N.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import barriers, config as cfg, dataio, evaluate, features as ft, grid


def trial_id(instrument: str, cell: grid.Cell, tp: float, sl: float) -> str:
    key = f"{instrument}|{cell.family}|{cell.construction}|{cell.param_str}|tp={tp}|sl={sl}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _neighbour_median(ledger: pd.DataFrame) -> np.ndarray:
    """Median net expectancy of a cell's parameter neighbourhood: same instrument,
    same geometry, same construction, same non-scanned parameters, adjacent value
    on the scanned axis.  A lone spiking cell surrounded by failures fails this."""
    scan_axis = {"mean_tercile": "window", "vol_tercile": "window", "skew_tercile": "window",
                 "kurt_tercile": "window", "acf1_tercile": "window", "acf4_tercile": "window",
                 "ma_distance_reversion": "k", "ma_distance_continuation": "k",
                 "ma_gap_momentum": "k", "trend_alignment": "slow"}
    parsed = ledger["params"].map(lambda s: dict(kv.split("=") for kv in s.split(",")))
    axis = ledger["construction"].map(scan_axis)
    axis_val = [float(p[a]) for p, a in zip(parsed, axis)]
    rest = [",".join(f"{k}={v}" for k, v in sorted(p.items()) if k != a)
            for p, a in zip(parsed, axis)]
    key = list(zip(ledger["instrument"], ledger["tp_pips"], ledger["sl_pips"],
                   ledger["construction"], rest))

    out = np.full(len(ledger), np.nan)
    df = pd.DataFrame({"key": key, "axis_val": axis_val,
                       "net": ledger["net_mean_pips"].to_numpy()})
    for k, g in df.groupby("key", sort=False):
        g = g.sort_values("axis_val")
        vals = g["net"].to_numpy()
        pos = g.index.to_numpy()
        for i in range(len(pos)):
            nb = [vals[j] for j in (i - 1, i + 1) if 0 <= j < len(pos)]
            out[pos[i]] = float(np.median(nb)) if nb else np.nan
    return out


def main() -> None:
    disc_end = pd.Timestamp(cfg.DISCOVERY_END, tz="UTC") + pd.Timedelta(days=1)
    cells = grid.enumerate_cells()
    geometries = [(tp, sl) for tp in cfg.TP_GRID_PIPS for sl in cfg.SL_GRID_PIPS]
    rng = np.random.default_rng(cfg.RANDOM_SEED)
    cost = pd.read_csv(cfg.OUT_DIR / "metrics" / "stage0_cost_model.csv").set_index("instrument")

    rows, pnl_rows = [], []
    for inst in cfg.DISCOVERY_INSTRUMENTS:
        b4 = dataio.load_bars(inst, "4H", cfg.SIGNAL_SIDE)
        b5 = dataio.load_bars(inst, "5m", cfg.SIGNAL_SIDE)
        f = ft.build_frame(b4)
        mask = (b4["timestamp"] < disc_end).to_numpy() & (np.arange(len(b4)) >= cfg.WARMUP_BARS)
        cost_rt = float(cost.loc[inst, "round_trip_cost_pips"])
        positions = {(c.construction, c.param_str): grid.resolve(c, f) for c in cells}

        for tp, sl in geometries:
            bt = barriers.build(inst, b4, b5, tp_pips=tp, sl_pips=sl)
            for cell in cells:
                pos = positions[(cell.construction, cell.param_str)]
                m = evaluate.evaluate(pos, bt, mask, cost_rt, rng)
                rows.append({
                    "trial_id": trial_id(inst, cell, tp, sl),
                    "logged_at_utc": datetime.now(timezone.utc).isoformat(),
                    "instrument": inst,
                    "family": cell.family,
                    "construction": cell.construction,
                    "params": cell.param_str,
                    "tp_pips": tp, "sl_pips": sl,
                    "rw_hit_rate": sl / (tp + sl),
                    "breakeven_hit_rate": (sl + cost_rt) / (tp + sl),
                    "novelty": cell.novelty,
                    "hypothesis": cell.hypothesis,
                    "dataset_split": "discovery",
                    "cost_rt_pips": cost_rt,
                    **m,
                })
                pnl_rows.append(
                    evaluate.pnl_vector(pos, bt, mask, cost_rt)[mask].astype(np.float32))
            print(f"  {inst} TP={tp:g}/SL={sl:g}: {len(cells)} cells", flush=True)

    ledger = pd.DataFrame(rows)
    N = len(ledger)
    ledger["n_trials_total"] = N

    # --- Step 6: multiplicity --------------------------------------------
    assert len({len(v) for v in pnl_rows}) == 1
    meff = evaluate.effective_tests_li_ji(np.vstack(pnl_rows))
    ledger["p_bonferroni"] = np.minimum(1.0, ledger["control_p_value"] * N)
    ledger["p_meff"] = np.minimum(1.0, ledger["control_p_value"] * meff)

    per_trade_sr = ledger["net_mean_pips"] / ledger["net_sd_pips"]
    ledger["per_trade_sharpe"] = per_trade_sr
    sr_sd = float(per_trade_sr.std(ddof=1))
    ledger["dsr"] = [
        evaluate.deflated_sharpe(sr, N, int(n), sk, ku, sr_sd)
        for sr, n, sk, ku in zip(per_trade_sr, ledger["events"],
                                 ledger["skew_net"], ledger["kurt_net"])]

    # --- Step 5: shortlist ------------------------------------------------
    ledger["passes_edge"] = (ledger["net_mean_pips"] > 0) & (ledger["control_p_value"] < 0.05)
    ledger["passes_count"] = ledger["events"] >= cfg.MIN_EVENTS_DISCOVERY
    ledger["neighbour_median_net"] = _neighbour_median(ledger)
    ledger["passes_neighbourhood"] = ledger["neighbour_median_net"] > 0
    ledger["shortlisted"] = (ledger["passes_edge"] & ledger["passes_count"]
                             & ledger["passes_neighbourhood"])

    out = cfg.OUT_DIR
    ledger.to_parquet(out / "trial_ledger_discovery.parquet", index=False)
    ledger.to_csv(out / "metrics" / "stage1_trial_ledger_discovery.csv", index=False)
    json.dump({"n_trials": N, "n_signal_cells": len(cells), "n_geometries": len(geometries),
               "meff_li_ji": meff, "bonferroni_alpha": 0.05 / N, "meff_alpha": 0.05 / meff,
               "sr_trials_sd": sr_sd,
               "n_passes_edge": int(ledger.passes_edge.sum()),
               "n_shortlisted": int(ledger.shortlisted.sum())},
              open(out / "metrics" / "stage1_multiplicity.json", "w"), indent=2)

    pd.set_option("display.width", 260, "display.max_columns", 60)
    print(f"\nN = {N} trials;  Meff (Li & Ji) = {meff:.1f};  "
          f"Bonferroni alpha = {0.05/N:.2e};  Meff alpha = {0.05/meff:.2e}")
    print(f"passes edge: {int(ledger.passes_edge.sum())} | "
          f"passes count: {int(ledger.passes_count.sum())} | "
          f"passes neighbourhood: {int(ledger.passes_neighbourhood.sum())} | "
          f"SHORTLISTED: {int(ledger.shortlisted.sum())}")
    cols = ["instrument", "construction", "params", "tp_pips", "sl_pips", "events",
            "gross_mean_pips", "net_mean_pips", "hit_rate", "breakeven_hit_rate",
            "hold_hours_median", "control_p_value", "p_bonferroni", "shortlisted"]
    print("\n--- top 20 by net expectancy ---")
    print(ledger.sort_values("net_mean_pips", ascending=False).head(20)[cols]
          .round(4).to_string(index=False))
    print("\n--- top 10 by gross edge / cost ---")
    print(ledger.sort_values("gross_to_cost_ratio", ascending=False).head(10)[
        cols + ["gross_to_cost_ratio"]].round(4).to_string(index=False))
    print("\n--- bottom 5 by net expectancy ---")
    print(ledger.sort_values("net_mean_pips").head(5)[cols].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
