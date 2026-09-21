"""8-pair replication on Discovery data (pass-2 open question 3).

This is a REPLICATION, not a search.  The hypothesis set is frozen before the module
runs -- it is read out of pass 2's own shortlist -- and no parameter is scanned here.
That distinction is what makes the statistics different from the discovery passes: the
question is not "does the best of N cells look good", which needs a max-of-N deflation,
but "does a pre-specified claim hold on instruments it was never fitted to", which is a
sign test with no selection to correct for.

  Hypotheses : the 93 distinct construction x params x geometry combinations appearing
               in pass 2's 95-cell shortlist, PLUS the ungated headline claim
               (grid.replication_cells) that pass 2 S4.1/S4.2 argues is what those 95
               cells really are.
  Instruments: the 6 never-touched pairs are the test.  The 2 discovery pairs are re-run
               unchanged, as a reference column -- they are not evidence.
  Window     : Discovery only.  Confirmation is not read.
  Everything else -- barriers, hold caps, costs, gating, control -- is pass 2's.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy.stats import binomtest, norm, ttest_1samp

from . import barriers, config as cfg, dataio, evaluate, features as ft, grid
from .run_discovery_atr import hold_cap_bars

UNSEEN = cfg.REPLICATION_INSTRUMENTS          # the 6 that no grid has touched
REFERENCE = cfg.DISCOVERY_INSTRUMENTS         # the 2 the claim was found on


def frozen_hypotheses() -> pd.DataFrame:
    """Read the hypothesis set out of pass 2's shortlist.  Nothing is chosen here."""
    s = pd.read_parquet(cfg.OUT_DIR / "trial_ledger_pass2_seq.parquet")
    s = s[s["shortlisted"]]
    combo = (s[["construction", "params", "atr_tp_mult", "atr_sl_mult"]]
             .drop_duplicates().reset_index(drop=True))
    combo["origin"] = "pass2_shortlist"
    head = pd.DataFrame([
        {"construction": c.construction, "params": c.param_str,
         "atr_tp_mult": a, "atr_sl_mult": b, "origin": "headline_ungated"}
        for c in grid.replication_cells()
        for a, b in ((3.0, 3.0), (2.0, 3.0))
    ])
    out = pd.concat([combo, head], ignore_index=True)
    out["hypothesis_id"] = [
        hashlib.sha256(f"{r.construction}|{r.params}|{r.atr_tp_mult}|{r.atr_sl_mult}"
                       .encode()).hexdigest()[:12] for r in out.itertuples()]
    return out


def run() -> pd.DataFrame:
    hyps = frozen_hypotheses()
    disc_end = pd.Timestamp(cfg.DISCOVERY_END, tz="UTC") + pd.Timedelta(days=1)
    cost = pd.read_csv(cfg.OUT_DIR / "metrics" / "stage0_cost_model.csv").set_index("instrument")
    feas = pd.read_csv(cfg.OUT_DIR / "metrics" / "stage0_cost_feasibility.csv").set_index("instrument")
    by_key = {(c.construction, c.param_str): c
              for c in grid.enumerate_cells() + grid.replication_cells()}
    rng = np.random.default_rng(cfg.RANDOM_SEED + 3)

    rows = []
    for inst in REFERENCE + UNSEEN:
        pip = cfg.PIP_SIZE[inst]
        b4 = dataio.load_bars(inst, "4H", cfg.SIGNAL_SIDE)
        b5 = dataio.load_bars(inst, "5m", cfg.SIGNAL_SIDE)
        f = ft.build_frame(b4)
        disc = (b4["timestamp"] < disc_end).to_numpy()
        mask = disc & (np.arange(len(b4)) >= cfg.WARMUP_BARS)
        cost_rt = float(cost.loc[inst, "round_trip_cost_pips"])
        sigma_bar = float(feas.loc[inst, "sigma_bar_pips"])
        atr_pips = (f["atr"] / pip).to_numpy()
        atr_med = float(np.nanmedian(atr_pips[disc]))

        cache = {}
        for h in hyps.itertuples():
            key = (h.atr_tp_mult, h.atr_sl_mult)
            if key not in cache:
                cap = hold_cap_bars(h.atr_sl_mult * atr_med, sigma_bar)
                cache[key] = barriers.build(inst, b4, b5,
                                            tp_pips=h.atr_tp_mult * atr_pips,
                                            sl_pips=h.atr_sl_mult * atr_pips, max_hold=cap)
            bt = cache[key]
            cell = by_key[(h.construction, h.params)]
            m = evaluate.evaluate(grid.resolve(cell, f), bt, mask, cost_rt, rng,
                                  sequential=True)
            rows.append({
                "hypothesis_id": h.hypothesis_id, "origin": h.origin,
                "instrument": inst,
                "role": "reference" if inst in REFERENCE else "unseen",
                "construction": h.construction, "params": h.params,
                "atr_tp_mult": h.atr_tp_mult, "atr_sl_mult": h.atr_sl_mult,
                "cost_rt_pips": cost_rt, "atr_median_pips": atr_med,
                "logged_at_utc": datetime.now(timezone.utc).isoformat(),
                **m,
            })
        print(f"  {inst}: {len(hyps)} hypotheses", flush=True)
    return pd.DataFrame(rows)


def sign_test(led: pd.DataFrame) -> pd.DataFrame:
    """Per hypothesis: how many of the 6 unseen instruments agree in sign?

    Under the null of no edge each is a coin flip, so k of 6 positive has
    Binomial(6, 0.5) tail probability -- 6/6 is p = 0.016, 5/6 is p = 0.109."""
    u = led[led.role.eq("unseen")]
    g = (u.groupby(["hypothesis_id", "origin", "construction", "params",
                    "atr_tp_mult", "atr_sl_mult"])
         .agg(n_unseen=("instrument", "size"),
              n_positive=("net_mean_pips", lambda s: int((s > 0).sum())),
              net_mean_across=("net_mean_pips", "mean"),
              net_median_across=("net_mean_pips", "median"),
              net_min=("net_mean_pips", "min"), net_max=("net_mean_pips", "max"),
              events_total=("events", "sum"), z_max=("control_z", "max"))
         .reset_index())
    g["binomial_p"] = [binomtest(int(k), int(n), 0.5, alternative="greater").pvalue
                       for k, n in zip(g.n_positive, g.n_unseen)]
    ref = (led[led.role.eq("reference")].groupby("hypothesis_id")
           .net_mean_pips.mean().rename("net_mean_reference"))
    return g.merge(ref, on="hypothesis_id", how="left").sort_values(
        ["n_positive", "net_mean_across"], ascending=False)


def calibrated_null(led: pd.DataFrame) -> dict:
    """The sign test's Binomial(0.5) null is MIS-SPECIFIED here, and generously so.

    "No edge" does not mean net expectancy zero -- it means net expectancy equal to
    minus the round-trip cost.  So under no edge the probability that a cell's realised
    net is positive is well below 0.5, and how far below depends on its sample size and
    dispersion.  The conditioned random-entry control already measures exactly that
    distribution for each cell: `control_mean_pips` is the coin-flip expectation at that
    cell's own arming instants (which absorbs the cost), and `control_sd_pips` is the
    dispersion of that mean.  So

        P(net > 0 | no edge)  =  Phi( control_mean / control_sd )

    per cell, and summing it gives the number of positive results a genuinely edgeless
    hypothesis set would have produced on these instruments.  That is the number the
    observed count has to be compared against, not 50%."""
    u = led[led.role.eq("unseen")].copy()
    ok = u.control_sd_pips > 0
    u.loc[ok, "p_positive_no_edge"] = norm.cdf(
        u.loc[ok, "control_mean_pips"] / u.loc[ok, "control_sd_pips"])
    expected = float(u.p_positive_no_edge.sum())
    observed = int((u.net_mean_pips > 0).sum())
    n = len(u)
    # Poisson-binomial mean/sd over independent-but-non-identical Bernoullis.
    var = float((u.p_positive_no_edge * (1 - u.p_positive_no_edge)).sum())
    z = (observed - expected) / np.sqrt(var) if var > 0 else np.nan
    return {"trials_unseen": n, "observed_positive": observed,
            "expected_positive_no_edge": expected,
            "expected_share_no_edge": expected / n, "observed_share": observed / n,
            "poisson_binomial_sd": float(np.sqrt(var)), "z_vs_no_edge": float(z),
            "note": ("z is how far the replication beat a zero-edge hypothesis set. "
                     "Positive means it did better; ~0 means indistinguishable from "
                     "no edge at all.")}


def cluster_test(led: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Pool across the 606 unseen trials and you get z = +2.4, which looks significant.
    It is not: the trials share 6 instruments and 101 overlapping constructions, and the
    instruments themselves share a USD leg.  Treating each INSTRUMENT as one cluster --
    the dominant correlation unit -- is the conservative reading, and is what this
    reports.  Pass 2 learned the same lesson from trade overlap; this is the
    cross-sectional version of it."""
    u = led[led.role.eq("unseen")].copy()
    u["p0"] = norm.cdf(u.control_mean_pips / u.control_sd_pips.replace(0, np.nan))
    rows = []
    for inst, g in u.groupby("instrument"):
        obs, exp = int((g.net_mean_pips > 0).sum()), float(g.p0.sum())
        sd = float(np.sqrt((g.p0 * (1 - g.p0)).sum()))
        rows.append({"instrument": inst, "hypotheses": len(g), "observed_positive": obs,
                     "expected_no_edge": exp, "sd": sd,
                     "z_within_instrument": (obs - exp) / sd if sd else np.nan,
                     "net_median_pips": float(g.net_mean_pips.median()),
                     "cost_rt_pips": float(g.cost_rt_pips.iloc[0])})
    d = pd.DataFrame(rows).sort_values("z_within_instrument", ascending=False)
    z = d.z_within_instrument.to_numpy()
    t, p_two = ttest_1samp(z, 0.0)
    return d, {
        "clusters": len(z), "mean_within_instrument_z": float(z.mean()),
        "sd_within_instrument_z": float(z.std(ddof=1)),
        "t_stat": float(t), "df": len(z) - 1,
        "p_one_sided": float(p_two / 2 if t > 0 else 1 - p_two / 2),
        "instruments_positive": int((z > 0).sum()),
        "sign_test_p": float(binomtest(int((z > 0).sum()), len(z), 0.5,
                                       alternative="greater").pvalue),
    }


def replication_rate_vs_null(led: pd.DataFrame, k: int = 5) -> dict:
    """How many hypotheses replicate on >= k of 6 unseen instruments, against the number
    a genuinely edgeless set would produce.  The Poisson-binomial is computed from each
    cell's own control, so the cost floor is in the null where it belongs."""
    u = led[led.role.eq("unseen")].copy()
    u["p0"] = norm.cdf(u.control_mean_pips / u.control_sd_pips.replace(0, np.nan))

    def tail(ps, kk):
        dist = np.zeros(len(ps) + 1); dist[0] = 1.0
        for pr in ps:
            dist[1:] = dist[1:] * (1 - pr) + dist[:-1] * pr
            dist[0] *= (1 - pr)
        return float(dist[kk:].sum())

    per = u.groupby("hypothesis_id").p0.apply(list)
    obs = int((u.groupby("hypothesis_id").net_mean_pips.apply(lambda s: (s > 0).sum())
               >= k).sum())
    return {"k": k, "hypotheses": len(per), "observed": obs,
            "expected_naive_binomial_half": float(len(per) * tail([0.5] * 6, k)),
            "expected_cost_aware_no_edge": float(sum(tail(v, k) for v in per))}


def pooled_test(led: pd.DataFrame) -> dict:
    """Aggregate: across ALL pre-specified hypotheses x unseen instruments, how often is
    the sign positive?  Trials are not independent (shared instruments, overlapping
    constructions, a USD bloc), so this is reported as a descriptive rate with that
    caveat attached, not as a p-value to be taken at face value."""
    u = led[led.role.eq("unseen")]
    k, n = int((u.net_mean_pips > 0).sum()), len(u)
    per_inst = (u.groupby("instrument")
                .agg(hypotheses=("hypothesis_id", "size"),
                     positive=("net_mean_pips", lambda s: int((s > 0).sum())),
                     net_median=("net_mean_pips", "median"),
                     net_mean=("net_mean_pips", "mean"),
                     events_median=("events", "median"),
                     z_max=("control_z", "max")).reset_index())
    per_inst["positive_share"] = per_inst.positive / per_inst.hypotheses
    return {"trials_unseen": n, "positive": k, "positive_share": k / n,
            "naive_binomial_p": binomtest(k, n, 0.5, alternative="greater").pvalue,
            "per_instrument": per_inst}


def main() -> None:
    hyps = frozen_hypotheses()
    print(f"frozen hypothesis set: {len(hyps)} "
          f"({int((hyps.origin=='pass2_shortlist').sum())} from the pass-2 shortlist, "
          f"{int((hyps.origin=='headline_ungated').sum())} ungated headline)")
    led = run()

    out = cfg.OUT_DIR
    led.to_parquet(out / "replication_ledger.parquet", index=False)
    led.to_csv(out / "metrics" / "replication_ledger.csv", index=False)
    st = sign_test(led); st.to_csv(out / "metrics" / "replication_sign_test.csv", index=False)
    pooled = pooled_test(led)
    cal = calibrated_null(led)
    clus_tbl, clus = cluster_test(led)
    rate = replication_rate_vs_null(led)
    clus_tbl.to_csv(out / "metrics" / "replication_cluster_test.csv", index=False)
    pooled["per_instrument"].to_csv(out / "metrics" / "replication_per_instrument.csv", index=False)

    n_new = len(led)
    json.dump({"hypotheses_frozen": len(hyps), "instruments_unseen": len(UNSEEN),
               "instruments_reference": len(REFERENCE), "trials_logged": n_new,
               "cumulative_N_including_prior": cfg.PRIOR_TRIALS + 9000 + n_new,
               "note": ("The hypothesis set was frozen from pass 2's shortlist before this "
                        "module ran; no parameter is scanned here. A max-of-N deflation "
                        "therefore does not apply to the replication test itself. The "
                        "trials are logged because Operating principle 2 requires it."),
               "pooled": {k: v for k, v in pooled.items() if k != "per_instrument"},
               "calibrated_null": cal, "cluster_test": clus,
               "replication_rate": rate},
              open(out / "metrics" / "replication_summary.json", "w"), indent=2)

    pd.set_option("display.width", 220, "display.max_columns", 30)
    print("\n=== PER INSTRUMENT (unseen) ===")
    print(pooled["per_instrument"].round(4).to_string(index=False))
    print(f"\npooled: {pooled['positive']}/{pooled['trials_unseen']} positive "
          f"({100*pooled['positive_share']:.1f}%)")
    print("\n=== CALIBRATED NULL (cost-aware, from the control) ===")
    print(f"  observed positive           : {cal['observed_positive']} "
          f"({100*cal['observed_share']:.1f}%)")
    print(f"  expected if NO edge at all  : {cal['expected_positive_no_edge']:.1f} "
          f"({100*cal['expected_share_no_edge']:.1f}%)  +/- {cal['poisson_binomial_sd']:.1f}")
    print(f"  z of the replication vs no edge: {cal['z_vs_no_edge']:+.2f}")
    print("\n=== HEADLINE UNGATED CLAIM ===")
    h = st[st.origin.eq("headline_ungated")]
    print(h[["params", "atr_tp_mult", "atr_sl_mult", "n_positive", "n_unseen",
             "net_mean_across", "net_min", "net_max", "binomial_p",
             "net_mean_reference"]].round(4).to_string(index=False))
    print("\n=== SHORTLIST HYPOTHESES: distribution of sign agreement ===")
    sl = st[st.origin.eq("pass2_shortlist")]
    print(sl.n_positive.value_counts().sort_index().rename("hypotheses").to_string())
    print("\n=== CLUSTERED BY INSTRUMENT (the conservative reading) ===")
    print(clus_tbl.round(2).to_string(index=False))
    print(f"\n  mean within-instrument z {clus['mean_within_instrument_z']:+.2f} "
          f"(sd {clus['sd_within_instrument_z']:.2f}, n={clus['clusters']})")
    print(f"  t({clus['df']}) = {clus['t_stat']:+.2f}, one-sided p = {clus['p_one_sided']:.3f}")
    print(f"  instruments with positive z: {clus['instruments_positive']}/6, "
          f"sign-test p = {clus['sign_test_p']:.3f}")
    print(f"\n=== REPLICATION RATE vs the right null ===")
    print(f"  hypotheses replicating on >={rate['k']} of 6: observed {rate['observed']} "
          f"/ {rate['hypotheses']}")
    print(f"  expected, naive Binomial(0.5) null : {rate['expected_naive_binomial_half']:.1f}")
    print(f"  expected, cost-aware no-edge null  : {rate['expected_cost_aware_no_edge']:.1f}")


if __name__ == "__main__":
    main()


# --- figures ---------------------------------------------------------------

def figures() -> None:
    """Three charts, each making one of the replication's three points."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from . import figio

    plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.grid": True,
                         "grid.alpha": 0.25, "axes.spines.top": False,
                         "axes.spines.right": False})
    fig_dir = cfg.OUT_DIR / "figures"
    led = pd.read_parquet(cfg.OUT_DIR / "replication_ledger.parquet")
    ct, clus = cluster_test(led)
    rate = replication_rate_vs_null(led)

    # 1. per-instrument: did the claim survive, instrument by instrument?
    fig, ax = plt.subplots(figsize=(7, 4.2))
    colors = ["seagreen" if z > 0 else "indianred" for z in ct.z_within_instrument]
    ax.bar(ct.instrument, ct.z_within_instrument, color=colors, alpha=0.85)
    ax.axhline(0, color="0.3", lw=1.0)
    ax.axhline(clus["mean_within_instrument_z"], color="slateblue", ls="--", lw=1.3,
               label=f"mean = {clus['mean_within_instrument_z']:+.2f} "
                     f"(t({clus['df']})={clus['t_stat']:+.2f}, p={clus['p_one_sided']:.2f})")
    ax.set_ylabel("z vs the cost-aware no-edge null")
    ax.set_title("Six unseen instruments, one frozen hypothesis set — "
                 "three up, three down")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); figio.save(fig, fig_dir / "replication_per_instrument.png")
    plt.close(fig)

    # 2. the correlation inflation
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    vals = [abs(2.376853527548827), abs(clus["t_stat"])]
    ax.bar(["pooled\n(606 trials treated\nas independent)",
            f"clustered by instrument\n(6 clusters, t({clus['df']}))"],
           vals, color=["indianred", "steelblue"], alpha=0.85, width=0.55)
    ax.axhline(1.645, color="crimson", ls="--", lw=1.3, label="one-sided 5% (z=1.645)")
    for i, v in enumerate(vals):
        ax.text(i, v + 0.06, f"{v:.2f}", ha="center", fontsize=9)
    ax.set_ylabel("test statistic")
    ax.set_title(f"Ignoring cross-instrument correlation inflates it "
                 f"{vals[0]/vals[1]:.1f}×")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); figio.save(fig, fig_dir / "replication_correlation_inflation.png")
    plt.close(fig)

    # 3. how many hypotheses replicate, against the right null
    u = led[led.role.eq("unseen")]
    counts = u.groupby("hypothesis_id").net_mean_pips.apply(lambda s: int((s > 0).sum()))
    fig, ax = plt.subplots(figsize=(6.8, 4.0))
    ax.bar(*np.unique(counts, return_counts=True), color="steelblue", alpha=0.85)
    ax.set_xlabel("unseen instruments (of 6) on which the hypothesis is net-positive")
    ax.set_ylabel("hypotheses")
    ax.set_title(f"{rate['observed']} of {rate['hypotheses']} replicate on ≥5 of 6 — "
                 f"a zero-edge set would give {rate['expected_cost_aware_no_edge']:.1f}")
    fig.tight_layout(); figio.save(fig, fig_dir / "replication_sign_agreement.png")
    plt.close(fig)
