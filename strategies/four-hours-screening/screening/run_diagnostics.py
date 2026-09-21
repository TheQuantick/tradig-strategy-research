"""Post-grid diagnostics (Workflow steps 5-6 reporting layer).

Nothing here selects a candidate.  It summarises the ledger, quantifies how far
the best cells fall short of their own break-even hit rate, stress-tests the
conditional gross edge against a serially-blocked version of the control, and
prices the two cost inputs the house model *assumes* rather than measures.
"""

from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

from . import barriers, config as cfg, dataio, evaluate, features as ft, figio, grid

FIG = cfg.OUT_DIR / "figures"
MET = cfg.OUT_DIR / "metrics"


def enrich(led: pd.DataFrame) -> pd.DataFrame:
    led = led.copy()
    led["hit_rate_excess_over_rw"] = led["hit_rate"] - led["rw_hit_rate"]
    led["hit_rate_required_excess"] = led["breakeven_hit_rate"] - led["rw_hit_rate"]
    led["hit_rate_shortfall"] = led["breakeven_hit_rate"] - led["hit_rate"]
    led["edge_coverage"] = led["hit_rate_excess_over_rw"] / led["hit_rate_required_excess"]

    # Parametric control p-value.  At B=2000 the smallest attainable EMPIRICAL p is
    # 1/(B+1) = 5.0e-4, which sits above both corrected thresholds -- so no cell could
    # clear the correction empirically however strong it was.  The z-score is not
    # resolution-limited, so it carries the corrected comparison.
    n = int(led["n_trials_total"].iloc[0])
    meff = json.load(open(MET / "stage1_multiplicity.json"))["meff_li_ji"]
    led["control_p_parametric"] = norm.sf(led["control_z"])
    led["p_param_bonferroni"] = np.minimum(1.0, led["control_p_parametric"] * n)
    led["p_param_meff"] = np.minimum(1.0, led["control_p_parametric"] * meff)
    return led


def cost_tier_sensitivity(led: pd.DataFrame) -> pd.DataFrame:
    """Dukascopy Self Trader commission is tiered by account equity; the house model
    freezes the *most expensive* tier ($35/M).  Slippage is assumed, not measured.
    This prices both -- as a sensitivity, not as a re-scoring: no candidate is
    promoted from this table."""
    cost = pd.read_csv(MET / "stage0_cost_model.csv").set_index("instrument")
    tiers = {"35/M (frozen, <$5k equity)": 35e-6, "16/M ($250k-$500k)": 16e-6,
             "5/M ($3M+)": 5e-6}
    rows = []
    for label, rate in tiers.items():
        for slip in (0.2, 0.0):
            out = []
            for inst, g in led.groupby("instrument"):
                px, pip = cost.loc[inst, "price_level_median"], cfg.PIP_SIZE[inst]
                comm = rate * px / pip
                rt = cost.loc[inst, "spread_pips_median"] + 2 * comm + 2 * slip
                delta = cost.loc[inst, "round_trip_cost_pips"] - rt
                net = g["net_mean_pips"] + delta
                out.append({"instrument": inst, "round_trip_cost_pips": rt,
                            "best_net_pips": float(net.max()),
                            "n_positive_net": int((net > 0).sum())})
            d = pd.DataFrame(out)
            d.insert(0, "slippage_pips_per_side", slip)
            d.insert(0, "commission_tier", label)
            rows.append(d)
    return pd.concat(rows, ignore_index=True)


def block_control(led: pd.DataFrame, top_n: int = 10) -> pd.DataFrame:
    """Independent Rademacher assumes the direction choices are exchangeable across
    events.  They are not -- a regime gate arms in runs.  Re-run the control for the
    strongest cells with the sign held constant over blocks of 30 consecutive events,
    which preserves that serial structure and widens the null."""
    cells = {(c.construction, c.param_str): c for c in grid.enumerate_cells()}
    cost = pd.read_csv(MET / "stage0_cost_model.csv").set_index("instrument")
    disc_end = pd.Timestamp(cfg.DISCOVERY_END, tz="UTC") + pd.Timedelta(days=1)
    rng = np.random.default_rng(cfg.RANDOM_SEED + 1)
    best = led.sort_values("gross_to_cost_ratio", ascending=False).head(top_n)

    rows = []
    for inst, gi in best.groupby("instrument"):
        b4 = dataio.load_bars(inst, "4H", cfg.SIGNAL_SIDE)
        b5 = dataio.load_bars(inst, "5m", cfg.SIGNAL_SIDE)
        f = ft.build_frame(b4)
        mask = (b4["timestamp"] < disc_end).to_numpy() & (np.arange(len(b4)) >= cfg.WARMUP_BARS)
        cost_rt = float(cost.loc[inst, "round_trip_cost_pips"])
        for _, r in gi.iterrows():
            cell = cells[(r["construction"], r["params"])]
            pos = grid.resolve(cell, f)
            bt = barriers.build(inst, b4, b5, tp_pips=r["tp_pips"], sl_pips=r["sl_pips"])
            m = evaluate.evaluate(pos, bt, mask, cost_rt, rng, block=30)
            rows.append({
                "instrument": inst, "construction": r["construction"], "params": r["params"],
                "tp_pips": r["tp_pips"], "sl_pips": r["sl_pips"], "events": r["events"],
                "gross_mean_pips": r["gross_mean_pips"], "net_mean_pips": r["net_mean_pips"],
                "p_independent": r["control_p_value"], "p_blocked": m["control_p_value"],
                "z_independent": r["control_z"], "z_blocked": m["control_z"],
            })
    return pd.DataFrame(rows).sort_values("p_blocked")


def figures(led: pd.DataFrame) -> None:
    plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.grid": True,
                         "grid.alpha": 0.25, "axes.spines.top": False,
                         "axes.spines.right": False})

    # 1. the money chart: realised vs required hit-rate excess
    fig, ax = plt.subplots(figsize=(7, 5))
    for (c, m) in [("A_return_distribution", "o"), ("B_ma_based", "^")]:
        g = led[led.family == c]
        ax.scatter(g.hit_rate_required_excess, g.hit_rate_excess_over_rw, s=8, marker=m,
                   alpha=0.45, label=c.replace("_", " "))
    lo = float(led.hit_rate_required_excess.min()) * 0.92
    hi = float(led.hit_rate_required_excess.max()) * 1.04
    ax.plot([lo, hi], [lo, hi], "k--", lw=1.4, label="break-even (net = 0)")
    ax.set_xlim(lo, hi)
    ax.axhline(0, color="0.4", lw=0.8)
    ax.set_xlabel("hit-rate excess REQUIRED to cover round-trip cost")
    ax.set_ylabel("hit-rate excess REALISED over the random walk")
    ax.set_title(f"All {len(led):,} Discovery trials: every cell sits below the break-even line")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(); figio.save(fig, FIG / "discovery_hit_rate_gap.png"); plt.close(fig)

    # 2. gross edge against the cost floor
    fig, ax = plt.subplots(figsize=(7, 4.4))
    for inst, g in led.groupby("instrument"):
        ax.scatter(g.events, g.gross_mean_pips, s=8, alpha=0.4, label=inst)
        ax.axhline(float(g.cost_rt_pips.iloc[0]), ls=":", lw=1.2,
                   color="C0" if inst == "EURUSD" else "C1")
    ax.set_xscale("log")
    ax.set_xlabel("events in the Discovery window (log)")
    ax.set_ylabel("conditional GROSS edge, pips/trade")
    ax.set_title("Conditional gross edge vs. the round-trip cost floor (dotted)")
    ax.legend(frameon=False)
    fig.tight_layout(); figio.save(fig, FIG / "discovery_gross_vs_cost.png"); plt.close(fig)

    # 3. net expectancy by construction
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    order = led.groupby("construction")["net_mean_pips"].max().sort_values(ascending=False).index
    data = [led.loc[led.construction == c, "net_mean_pips"].to_numpy() for c in order]
    ax.boxplot(data, tick_labels=[c.replace("_", "\n") for c in order],
               flierprops=dict(markersize=2, alpha=0.4), widths=0.6)
    ax.axhline(0, color="crimson", lw=1.2, label="net = 0")
    ax.set_ylabel("net expectancy, pips/trade")
    ax.set_title("Net expectancy by construction — no construction crosses zero")
    ax.legend(frameon=False); ax.tick_params(axis="x", labelsize=6.5)
    fig.tight_layout(); figio.save(fig, FIG / "discovery_net_by_construction.png"); plt.close(fig)

    # 4. holding-period distribution at the reference geometry
    fig, ax = plt.subplots(figsize=(7, 4))
    ref = led[(led.tp_pips == cfg.TAKE_PROFIT_PIPS) & (led.sl_pips == cfg.STOP_LOSS_PIPS)]
    ax.hist(ref.hold_hours_median, bins=30, alpha=0.75, label="median")
    ax.hist(ref.hold_hours_p90, bins=30, alpha=0.55, label="p90")
    ax.axvline(24, color="crimson", ls="--", lw=1.2, label="24 h holding cap")
    ax.set_xlabel("holding time, hours"); ax.set_ylabel("cells")
    ax.set_title("Time in market at the 12/12 reference geometry (360 cells)")
    ax.legend(frameon=False)
    fig.tight_layout(); figio.save(fig, FIG / "discovery_holding_period.png"); plt.close(fig)


def main() -> None:
    led = enrich(pd.read_parquet(cfg.OUT_DIR / "trial_ledger_discovery.parquet"))
    led.to_parquet(cfg.OUT_DIR / "trial_ledger_discovery.parquet", index=False)
    led.to_csv(MET / "stage1_trial_ledger_discovery.csv", index=False)

    summary = (led.groupby(["family", "construction", "novelty"])
               .agg(trials=("trial_id", "size"),
                    events_median=("events", "median"),
                    gross_best=("gross_mean_pips", "max"),
                    gross_median=("gross_mean_pips", "median"),
                    net_best=("net_mean_pips", "max"),
                    net_median=("net_mean_pips", "median"),
                    edge_coverage_best=("edge_coverage", "max"),
                    p_min=("control_p_value", "min"),
                    n_positive_net=("net_mean_pips", lambda s: int((s > 0).sum())))
               .reset_index().sort_values("net_best", ascending=False))
    summary.to_csv(MET / "stage2_family_summary.csv", index=False)

    geo = (led.groupby(["tp_pips", "sl_pips"])
           .agg(trials=("trial_id", "size"), rw=("rw_hit_rate", "first"),
                breakeven=("breakeven_hit_rate", "mean"),
                hit_best=("hit_rate", "max"), net_best=("net_mean_pips", "max"),
                coverage_best=("edge_coverage", "max"),
                n_positive_net=("net_mean_pips", lambda s: int((s > 0).sum())))
           .reset_index().sort_values("net_best", ascending=False))
    geo.to_csv(MET / "stage2_geometry_summary.csv", index=False)

    sens = cost_tier_sensitivity(led)
    sens.to_csv(MET / "stage2_cost_sensitivity.csv", index=False)
    blk = block_control(led)
    blk.to_csv(MET / "stage2_block_control.csv", index=False)
    figures(led)

    mult = json.load(open(MET / "stage1_multiplicity.json"))
    pd.set_option("display.width", 250, "display.max_columns", 40)
    print("=== FAMILY / CONSTRUCTION SUMMARY ===")
    print(summary.round(4).to_string(index=False))
    print("\n=== BARRIER GEOMETRY SUMMARY ===")
    print(geo.round(4).to_string(index=False))
    print("\n=== COST SENSITIVITY (not used for selection) ===")
    print(sens.round(4).to_string(index=False))
    print("\n=== BLOCK-RADEMACHER ROBUSTNESS, top 10 by gross/cost ===")
    print(blk.round(4).to_string(index=False))
    print("\n=== MULTIPLICITY ===")
    print(json.dumps(mult, indent=2))
    print("\n=== HEADLINE ===")
    b = led.loc[led.net_mean_pips.idxmax()]
    print(f"best net expectancy over {len(led):,} trials: {b.net_mean_pips:+.3f} pips/trade "
          f"({b.instrument} {b.construction} {b.params} TP{b.tp_pips:g}/SL{b.sl_pips:g}, "
          f"n={int(b.events)})")
    print(f"  hit rate {b.hit_rate:.4f} vs random walk {b.rw_hit_rate:.4f} "
          f"vs break-even {b.breakeven_hit_rate:.4f}")
    print(f"  realised edge covers {100*b.edge_coverage:.1f}% of the cost requirement")
    print(f"cells with positive net expectancy: {int((led.net_mean_pips>0).sum())} / {len(led):,}")
    print(f"max deflated Sharpe over all trials: {led.dsr.max():.4g}")


if __name__ == "__main__":
    main()
