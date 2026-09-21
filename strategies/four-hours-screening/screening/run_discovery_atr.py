"""Pass 2 -- the 10-15 pip anchor removed.

Barriers revert to the house ATR convention and the multiple becomes the search
axis: TP = a x ATR14(t), SL = b x ATR14(t), both fixed at the signal bar and acted
on at the open of bar t+1.  The holding cap is no longer a flat 24 h; it scales with
the stop's own first-passage time so the barriers, not the clock, end the trade.

Everything else is unchanged from pass 1: same two instruments, same 180 signal
cells, same Discovery window, same cost model, same conditioned random-entry
control, same Confirmation lock.

Operating principle 2: the trial count does NOT reset.  Every correction here is
computed against the cumulative total, pass 1 included.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import barriers, config as cfg, dataio, evaluate, features as ft, grid
from .run_discovery import _neighbour_median


def trial_id(instrument: str, cell: grid.Cell, a: float, b: float) -> str:
    key = f"{instrument}|{cell.family}|{cell.construction}|{cell.param_str}|atr_tp={a}|atr_sl={b}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def hold_cap_bars(sl_pips_median: float, sigma_bar_pips: float) -> int:
    """Expected first-passage time to a symmetric barrier at +/-b for a driftless
    walk is (b/sigma)^2 bars.  The cap is a calibrated multiple of that, so it is a
    property of the geometry alone -- no signal is consulted, so it cannot bias
    which cells survive."""
    return max(cfg.HOLD_CAP_FLOOR_BARS,
               int(np.ceil(cfg.HOLD_CAP_FACTOR * (sl_pips_median / sigma_bar_pips) ** 2)))


def main(sequential: bool = True) -> None:
    """`sequential` gates to one position at a time.  It is the default because at
    pass 2's holding times the ungated population is neither tradeable nor a valid
    input to the independent Rademacher control."""
    tag = "seq" if sequential else "overlap"
    disc_end = pd.Timestamp(cfg.DISCOVERY_END, tz="UTC") + pd.Timedelta(days=1)
    cells = grid.enumerate_cells()
    geometries = [(a, b) for a in cfg.ATR_TP_MULTIPLES for b in cfg.ATR_SL_MULTIPLES]
    rng = np.random.default_rng(cfg.RANDOM_SEED + 2)
    cost = pd.read_csv(cfg.OUT_DIR / "metrics" / "stage0_cost_model.csv").set_index("instrument")

    rows, pnl_rows, caps = [], [], []
    for inst in cfg.DISCOVERY_INSTRUMENTS:
        pip = cfg.PIP_SIZE[inst]
        b4 = dataio.load_bars(inst, "4H", cfg.SIGNAL_SIDE)
        b5 = dataio.load_bars(inst, "5m", cfg.SIGNAL_SIDE)
        f = ft.build_frame(b4)
        disc = (b4["timestamp"] < disc_end).to_numpy()
        mask = disc & (np.arange(len(b4)) >= cfg.WARMUP_BARS)
        cost_rt = float(cost.loc[inst, "round_trip_cost_pips"])
        atr_pips = (f["atr"] / pip).to_numpy()

        # Barrier scale and holding caps are measured on Discovery bars only.
        atr_med = float(np.nanmedian(atr_pips[disc]))
        sigma_bar = float(cost.loc[inst, "price_level_median"]
                          * np.log(b4["close"][disc]).diff().std(ddof=0) / pip)
        positions = {(c.construction, c.param_str): grid.resolve(c, f) for c in cells}

        for a, b in geometries:
            cap = hold_cap_bars(b * atr_med, sigma_bar)
            caps.append({"instrument": inst, "atr_tp_mult": a, "atr_sl_mult": b,
                         "atr_median_pips": atr_med, "sigma_bar_pips": sigma_bar,
                         "tp_median_pips": a * atr_med, "sl_median_pips": b * atr_med,
                         "hold_cap_bars": cap, "hold_cap_hours": cap * 4})
            bt = barriers.build(inst, b4, b5, tp_pips=a * atr_pips,
                                sl_pips=b * atr_pips, max_hold=cap)
            for cell in cells:
                pos = positions[(cell.construction, cell.param_str)]
                m = evaluate.evaluate(pos, bt, mask, cost_rt, rng,
                                      sequential=sequential)
                rows.append({
                    "trial_id": trial_id(inst, cell, a, b),
                    "logged_at_utc": datetime.now(timezone.utc).isoformat(),
                    "pass": 2, "mode": tag, "instrument": inst,
                    "family": cell.family, "construction": cell.construction,
                    "params": cell.param_str, "novelty": cell.novelty,
                    "hypothesis": cell.hypothesis,
                    "atr_tp_mult": a, "atr_sl_mult": b, "hold_cap_bars": cap,
                    "dataset_split": "discovery", "cost_rt_pips": cost_rt,
                    **m,
                })
                pnl_rows.append(
                    evaluate.pnl_vector(pos, bt, mask, cost_rt)[mask].astype(np.float32))
            print(f"  {inst} TP={a}xATR SL={b}xATR cap={cap}b: {len(cells)} cells", flush=True)

    ledger = pd.DataFrame(rows)
    n_new = len(ledger)
    n_total = cfg.PRIOR_TRIALS + n_new
    ledger["n_trials_pass2"] = n_new
    ledger["n_trials_cumulative"] = n_total

    assert len({len(v) for v in pnl_rows}) == 1
    meff_new = evaluate.effective_tests_li_ji(np.vstack(pnl_rows))
    meff_total = meff_new + json.load(
        open(cfg.OUT_DIR / "metrics" / "stage1_multiplicity.json"))["meff_li_ji"]

    from scipy.stats import norm
    ledger["control_p_parametric"] = norm.sf(ledger["control_z"])
    for src, ptag in (("control_p_value", "emp"), ("control_p_parametric", "param")):
        ledger[f"p_{ptag}_bonferroni"] = np.minimum(1.0, ledger[src] * n_total)
        ledger[f"p_{ptag}_meff"] = np.minimum(1.0, ledger[src] * meff_total)

    sr = ledger["net_mean_pips"] / ledger["net_sd_pips"]
    ledger["per_trade_sharpe"] = sr
    sr_sd = float(sr.std(ddof=1))
    ledger["dsr"] = [evaluate.deflated_sharpe(s, n_total, int(n), sk, ku, sr_sd)
                     for s, n, sk, ku in zip(sr, ledger["events"], ledger["skew_net"],
                                             ledger["kurt_net"])]

    ledger["passes_edge"] = (ledger["net_mean_pips"] > 0) & (ledger["control_p_value"] < 0.05)
    ledger["passes_count"] = ledger["events"] >= cfg.MIN_EVENTS_DISCOVERY
    ledger["tp_pips"], ledger["sl_pips"] = ledger["atr_tp_mult"], ledger["atr_sl_mult"]
    ledger["neighbour_median_net"] = _neighbour_median(ledger)
    ledger = ledger.drop(columns=["tp_pips", "sl_pips"])
    ledger["passes_neighbourhood"] = ledger["neighbour_median_net"] > 0
    ledger["shortlisted"] = (ledger["passes_edge"] & ledger["passes_count"]
                             & ledger["passes_neighbourhood"])

    out = cfg.OUT_DIR
    ledger.to_parquet(out / f"trial_ledger_pass2_{tag}.parquet", index=False)
    ledger.to_csv(out / "metrics" / f"pass2_trial_ledger_{tag}.csv", index=False)
    pd.DataFrame(caps).to_csv(out / "metrics" / "pass2_hold_caps.csv", index=False)
    json.dump({"n_trials_pass2": n_new, "n_trials_prior": cfg.PRIOR_TRIALS,
               "n_trials_cumulative": n_total, "meff_pass2": meff_new,
               "meff_cumulative": meff_total,
               "bonferroni_alpha_cumulative": 0.05 / n_total,
               "meff_alpha_cumulative": 0.05 / meff_total,
               "empirical_p_floor": 1.0 / (cfg.RADEMACHER_B + 1),
               "sr_trials_sd": sr_sd,
               "mode": tag,
               "n_passes_edge": int(ledger.passes_edge.sum()),
               "n_shortlisted": int(ledger.shortlisted.sum())},
              open(out / "metrics" / f"pass2_multiplicity_{tag}.json", "w"), indent=2)

    pd.set_option("display.width", 260, "display.max_columns", 60)
    print(f"\nPass 2: {n_new} trials.  Cumulative N = {n_total} "
          f"(pass 1: {cfg.PRIOR_TRIALS}).")
    print(f"Meff cumulative = {meff_total:.1f};  Bonferroni alpha = {0.05/n_total:.2e};  "
          f"Meff alpha = {0.05/meff_total:.2e};  empirical p floor = {1/(cfg.RADEMACHER_B+1):.2e}")
    print(f"passes edge: {int(ledger.passes_edge.sum())} | "
          f"passes count: {int(ledger.passes_count.sum())} | "
          f"passes neighbourhood: {int(ledger.passes_neighbourhood.sum())} | "
          f"SHORTLISTED: {int(ledger.shortlisted.sum())}")
    cols = ["instrument", "construction", "params", "atr_tp_mult", "atr_sl_mult",
            "tp_pips_mean", "sl_pips_mean", "events", "events_armed",
            "gross_mean_pips", "net_mean_pips",
            "hit_rate", "breakeven_hit_rate", "hold_hours_median", "control_z",
            "control_p_parametric", "sign_stable_subperiods", "shortlisted"]
    print("\n--- top 20 by net expectancy ---")
    print(ledger.sort_values("net_mean_pips", ascending=False).head(20)[cols]
          .round(4).to_string(index=False))
    print("\n--- bottom 5 by net expectancy ---")
    print(ledger.sort_values("net_mean_pips").head(5)[cols].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
