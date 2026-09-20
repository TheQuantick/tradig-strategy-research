"""Pass-2 diagnostics: the overlap artefact, the Step-6 verdict, and the figures.

Nothing here selects a candidate.  It quantifies (a) how much of pass 2's apparent
edge was trade overlap rather than signal, (b) whether the best cell in a
12,240-trial cumulative search beats what pure noise produces for free, and (c)
whether the regime gates carry any information at all.
"""

from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import norm

from . import config as cfg, figio

FIG, MET = cfg.OUT_DIR / "figures", cfg.OUT_DIR / "metrics"
KEY = ["instrument", "construction", "params", "atr_tp_mult", "atr_sl_mult"]


def load():
    seq = pd.read_parquet(cfg.OUT_DIR / "trial_ledger_pass2_seq.parquet")
    ovl = pd.read_parquet(cfg.OUT_DIR / "trial_ledger_pass2_overlap.parquet")
    p1 = pd.read_parquet(cfg.OUT_DIR / "trial_ledger_discovery.parquet")
    mult = json.load(open(MET / "pass2_multiplicity_seq.json"))
    return seq, ovl, p1, mult


def overlap_table(seq: pd.DataFrame, ovl: pd.DataFrame) -> pd.DataFrame:
    m = ovl[KEY + ["events", "net_mean_pips", "control_z"]].merge(
        seq[KEY + ["events", "net_mean_pips", "control_z", "shortlisted"]],
        on=KEY, suffixes=("_overlap", "_seq"))
    m["coverage"] = m["events_overlap"] / m["events_seq"]
    m["z_shrinkage"] = m["control_z_seq"] / m["control_z_overlap"].replace(0, np.nan)
    return m


def gate_inertness(seq: pd.DataFrame) -> pd.DataFrame:
    """A gate that carries information makes the high and low tercile differ in a
    CONSISTENT direction across instruments.  One that does not makes them differ
    randomly.  This table is the difference, per statistic, per instrument."""
    a = seq[seq.family.eq("A_return_distribution")].copy()
    a["stat"] = a.params.str.extract(r"stat=(\w+)")[0]
    a["side"] = a.params.str.extract(r"side=(\w+)")[0]
    a["direction"] = a.params.str.extract(r"direction=(\w+)")[0]
    piv = a.pivot_table(index=["direction", "stat", "instrument"], columns="side",
                        values="net_mean_pips", aggfunc="mean").reset_index()
    piv["high_minus_low"] = piv["high"] - piv["low"]
    wide = piv.pivot_table(index=["direction", "stat"], columns="instrument",
                           values="high_minus_low")
    wide["same_sign"] = np.sign(wide.iloc[:, 0]) == np.sign(wide.iloc[:, 1])
    return wide.reset_index()


def figures(seq, ovl, p1, mult):
    plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.grid": True,
                         "grid.alpha": 0.25, "axes.spines.top": False,
                         "axes.spines.right": False})
    meff, N = mult["meff_cumulative"], mult["n_trials_cumulative"]

    # 1. the overlap artefact
    m = overlap_table(seq, ovl)
    fig, ax = plt.subplots(figsize=(7, 5))
    sc = ax.scatter(m.control_z_overlap, m.control_z_seq, s=7, alpha=0.35,
                    c=np.log10(m.coverage.clip(1)), cmap="viridis")
    lim = [m.control_z_overlap.min(), m.control_z_overlap.max()]
    ax.plot(lim, lim, "k--", lw=1.1, label="no overlap inflation")
    for lvl, lab, col in [(-norm.ppf(0.05 / N), "Bonferroni", "crimson"),
                          (-norm.ppf(0.05 / meff), "Meff", "darkorange"),
                          (np.sqrt(2 * np.log(meff)), "E[max z] of pure noise", "purple")]:
        ax.axhline(lvl, color=col, ls=":", lw=1.3, label=f"{lab} (z={lvl:.2f})")
    ax.set_xlabel("control z with OVERLAPPING trades (invalid)")
    ax.set_ylabel("control z after one-position-at-a-time gating")
    ax.set_title("Pass 2: most of the apparent significance was trade overlap")
    fig.colorbar(sc, ax=ax, label="log$_{10}$ trades overlapping")
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    fig.tight_layout(); figio.save(fig, FIG / "pass2_overlap_artifact.png"); plt.close(fig)

    # 2. best of the search vs best of noise
    fig, ax = plt.subplots(figsize=(7, 4.4))
    ax.hist(seq.control_z, bins=80, alpha=0.8, color="steelblue", label="pass 2 trials (n=9,000)")
    for lvl, lab, col in [(np.sqrt(2 * np.log(meff)), "E[max z] of pure noise", "purple"),
                          (-norm.ppf(0.05 / meff), "Meff threshold", "darkorange"),
                          (-norm.ppf(0.05 / N), "Bonferroni threshold", "crimson")]:
        ax.axvline(lvl, color=col, ls="--", lw=1.4, label=f"{lab} = {lvl:.2f}")
    ax.axvline(seq.control_z.max(), color="black", lw=1.8,
               label=f"best observed = {seq.control_z.max():.2f}")
    ax.set_xlabel("conditioned random-entry control, z"); ax.set_ylabel("trials")
    ax.set_title("The best cell of 12,240 is weaker than noise's expected best")
    ax.legend(frameon=False, fontsize=7.5)
    fig.tight_layout(); figio.save(fig, FIG / "pass2_best_vs_noise.png"); plt.close(fig)

    # 3. what removing the pip anchor bought, and what it cost
    fig, ax = plt.subplots(figsize=(7, 4.4))
    g = seq.groupby("atr_sl_mult").agg(net=("net_mean_pips", "max"),
                                       hold=("hold_hours_median", "median"),
                                       sl=("sl_pips_mean", "median")).reset_index()
    ax.plot(g.sl, g.net, "o-", color="seagreen", label="best net expectancy (pips/trade)")
    ax.axhline(0, color="0.4", lw=0.8)
    ax.axhline(float(p1.net_mean_pips.max()), color="crimson", ls="--", lw=1.2,
               label=f"pass 1 best (10-15 pip anchor) = {p1.net_mean_pips.max():.2f}")
    ax.set_xlabel("stop distance, pips (median across bars)")
    ax.set_ylabel("best net expectancy, pips/trade", color="seagreen")
    ax2 = ax.twinx(); ax2.grid(False)
    ax2.plot(g.sl, g.hold, "s--", color="slateblue", label="median holding time")
    ax2.set_ylabel("median holding time, hours", color="slateblue")
    ax.set_title("Removing the pip anchor buys expectancy — and pays in time in market")
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, fontsize=7.5, loc="upper left")
    fig.tight_layout(); figio.save(fig, FIG / "pass2_anchor_tradeoff.png"); plt.close(fig)

    # 4. gate inertness
    w = gate_inertness(seq)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    x = np.arange(len(w))
    ax.bar(x - 0.2, w["EURUSD"], 0.4, label="EURUSD", alpha=0.85)
    ax.bar(x + 0.2, w["USDJPY"], 0.4, label="USDJPY", alpha=0.85)
    ax.axhline(0, color="0.3", lw=0.9)
    ax.set_xticks(x); ax.set_xticklabels([f"{d[:3]}\n{s}" for d, s in
                                          zip(w.direction, w.stat)], fontsize=6.5)
    ax.set_ylabel("net expectancy: high tercile − low tercile (pips)")
    ax.set_title(f"Gate contribution disagrees across instruments in "
                 f"{int((~w.same_sign).sum())} of {len(w)} cases — the gates are inert")
    ax.legend(frameon=False)
    fig.tight_layout(); figio.save(fig, FIG / "pass2_gate_inertness.png"); plt.close(fig)


def main():
    seq, ovl, p1, mult = load()
    meff, N = mult["meff_cumulative"], mult["n_trials_cumulative"]
    m = overlap_table(seq, ovl); m.to_csv(MET / "pass2_overlap_comparison.csv", index=False)
    w = gate_inertness(seq); w.to_csv(MET / "pass2_gate_inertness.csv", index=False)

    geo = (seq.groupby(["atr_tp_mult", "atr_sl_mult"])
           .agg(trials=("trial_id", "size"), tp_pips=("tp_pips_mean", "median"),
                sl_pips=("sl_pips_mean", "median"), hold_h=("hold_hours_median", "median"),
                events_med=("events", "median"), gated=("gated_share", "median"),
                net_best=("net_mean_pips", "max"), z_best=("control_z", "max"),
                n_shortlisted=("shortlisted", "sum")).reset_index())
    geo.to_csv(MET / "pass2_geometry_summary.csv", index=False)

    short = seq[seq.shortlisted].sort_values("control_z", ascending=False)
    short.to_csv(MET / "pass2_shortlist.csv", index=False)
    figures(seq, ovl, p1, mult)

    pd.set_option("display.width", 240, "display.max_columns", 40)
    e_max = np.sqrt(2 * np.log(meff))
    print("=== GEOMETRY SUMMARY (sequential) ===")
    print(geo.round(3).to_string(index=False))
    print("\n=== OVERLAP ARTEFACT ===")
    print(f"median trades overlapping: {m.coverage.median():.2f} (max {m.coverage.max():.1f})")
    print(f"median z shrinkage once gated: {m.z_shrinkage.median():.2f}x")
    print(f"max z overlapping {m.control_z_overlap.max():.2f} -> gated {m.control_z_seq.max():.2f}")
    print("\n=== STEP 6 VERDICT ===")
    print(f"cumulative N = {N}, Meff = {meff:.0f}")
    print(f"  Bonferroni needs z >= {-norm.ppf(0.05/N):.2f};  Meff needs z >= {-norm.ppf(0.05/meff):.2f}")
    print(f"  E[max z] of {meff:.0f} pure nulls = {e_max:.2f};  best observed = {seq.control_z.max():.2f}")
    print(f"  cells surviving correction: {int((seq.p_param_meff < 0.05).sum())}")
    print(f"  max deflated Sharpe: {seq.dsr.max():.4g}")
    print("\n=== GATE INERTNESS ===")
    print(w.round(2).to_string(index=False))
    print(f"\ngate effect disagrees in sign across the two instruments in "
          f"{int((~w.same_sign).sum())} of {len(w)} statistic/direction pairs")


if __name__ == "__main__":
    main()
