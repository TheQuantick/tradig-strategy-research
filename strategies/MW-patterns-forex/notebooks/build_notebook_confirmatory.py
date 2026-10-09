"""Builds `confirmatory_analysis.ipynb` via nbformat: the S1-modified GO/NO-GO study, with figures.

A companion to `report.ipynb` (design D10) in the layout of the Turtles holdout notebook:
provenance, validation, the test, power, descriptive secondaries, a per-instrument breakdown,
deviations and findings. It reads
only the outputs of the confirmatory run from the freeze (`outputs/confirmatory`), the development
pair (`outputs/usdjpy`) and the validation (`outputs/validation`); nothing is re-estimated. Figures
come from `notebooks/plots.py` and go to `outputs/figures/confirmatory/`, tables to
`outputs/metrics/confirmatory/`.

Regenerate and execute (from the strategy root, `strategies/MW-patterns-forex`):

    uv run python notebooks/build_notebook_confirmatory.py
    uv run python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=600 notebooks/confirmatory_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("confirmatory_analysis.ipynb")
FINDINGS = Path(__file__).resolve().parents[1] / "docs" / "findings.md"

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# M/W patterns, S1-modified: the confirmatory GO/NO-GO test, 2014-01 → 2026-09

**Hypothesis** (OpenSpec change `s1-modified-go-nogo`, TSR-11). The reference note reports a
+1.50% net mean per trade for the S1 neckline breakout on daily USDJPY. "S1, modified (directive v1)"
keeps the breakout but uses the directive's stop at P4/P5, a flat P4 neckline for head-and-shoulders,
strict ties and cancellation at the stop level. It is a different rule set, not a replication.

**Test** (spec `go-decision`, fixed before the freeze):
* **Unit:** net log return per trade, after Dukascopy spread (inside the fills), commission
  (18 USD per million per side) and swaps rebuilt from policy rates.
* **Sample:** ten pairs pooled (EURUSD, GBPUSD, EURGBP, EURJPY, AUDUSD, NZDUSD, AUDJPY, NZDJPY,
  USDCAD, USDCHF), entries 2014-01-01 → 2026-09-30, on 15m, 1h, 4h and 1d. USDJPY was the
  development pair and is reported on its own.
* **Per timeframe**, three one-sided tests, 10,000 draws each:
  * **p_rd**: random direction at the same entries, with the same exits (method B). Does the
    pattern pick the direction better than a coin flip?
  * **p_S3mean** and **p_S3sharpe**: paired stationary bootstrap against S3, plain
    swing-following. Does the pattern do better than following swings?
  * **p_TF** = max of the three. All three must reject (intersection-union test).
* **Holm** step-down over the four timeframes at α = 0.05. **GO** only if a timeframe passes Holm
  **and** its net mean per trade is > 0.

**Run once**, from tag `mw-s1-freeze` (036d25a). Every output carries that hash.

**Accept results only from _Restart Kernel and Run All_.**
""")

md("## 0. Provenance")
code("""
import sys, json, hashlib, pathlib, datetime, platform
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display, Image, Markdown

ROOT = pathlib.Path.cwd().parent if pathlib.Path.cwd().name == "notebooks" else pathlib.Path.cwd()
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "notebooks"))
import plots as pl
from analysis.decision import go_decision, TIMEFRAMES

OUT = ROOT / "outputs"
CONF = OUT / "confirmatory"
FIG = OUT / "figures" / "confirmatory"; FIG.mkdir(parents=True, exist_ok=True)
MET = OUT / "metrics" / "confirmatory"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

decision = json.loads((CONF / "decision.json").read_text())
tests = {tf: pl.load_tests(CONF, tf) for tf in TIMEFRAMES}
s1 = {tf: pl.load_trades(CONF, tf, "s1") for tf in TIMEFRAMES}
s3 = {tf: pl.load_trades(CONF, tf, "s3") for tf in TIMEFRAMES}
daily = {tf: pl.load_daily(CONF, tf) for tf in TIMEFRAMES}
S1 = pd.concat(s1.values(), ignore_index=True)
CFG = decision["freeze_hash"]

files = sorted(p for p in CONF.rglob("*") if p.is_file())
digest = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()[:16]
stamped = all(t["freeze_hash"] == CFG for t in tests.values()) and all(
    (pd.read_csv(CONF / tf / f, usecols=["freeze"])["freeze"] == CFG).all()
    for tf in TIMEFRAMES for f in ("s1_trades.csv", "s3_trades.csv", "daily.csv"))
print(f"run at        {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"freeze        {decision['freeze_tag']} {CFG}; run from HEAD {decision['head']} (same: {decision['head'] == CFG})")
print(f"window        entries {decision['study_start_ny']} → {decision['end_ny']} New York")
print(f"pairs         {', '.join(decision['pairs'])}")
print(f"draws         {decision['n_replications']:,} replications / resamples, base seed {decision['base_seed']}")
print(f"outputs       {len(files)} files, sha256 {digest}; every row stamped with the freeze hash: {stamped}")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
""")

md("""
## 1. Validation (tasks 7.1-7.3)

Before any pooled result, the Python engine was checked against an independent Java reference on
USDJPY 2015-2020 (design D8): the same 1h, 4h and 1d bars over the whole window, and the same
trades in BARS mode on 15m, 1h and 4h. The full record is in `outputs/validation/README.md`.
In TICKS mode, the Java reference sent real orders to the JForex tester. That run does not enter
the decision; it measures how far a bars-only fill model is from tick fills:
""")
code("""
from analysis.validation import ticks_report
rep = {tf: ticks_report(OUT / "validation" / f"ticks_USDJPY_{tf}_2015_2020.jsonl") for tf in ("4h", "1h")}
ticks = save_table(pd.DataFrame({tf: {k: r[k] for k in ("trades", "gap_mean", "gap_sd", "gap_min", "gap_max", "gap_zero",
                                                       "stops_bars", "stops_ticks")} for tf, r in rep.items()}).T, "ticks_gap")
bars_match = {"15m": 922, "1h": 229, "4h": 62}
print("BARS-mode trade match, USDJPY 2015-2020:", ", ".join(f"{tf} {n} trades identical" for tf, n in bars_match.items()))
ticks
""")

md("""
## 2. The test

### a. GO/NO-GO per timeframe
""")
code("""
rows = []
for tf in TIMEFRAMES:
    t, d = tests[tf], decision["decision"][tf]
    rows.append({"timeframe": tf, "S1 trades": t["n_s1"], "S1 net mean %": 100 * t["mean_s1"],
                 "S3 trades": t["n_s3"], "S3 net mean %": 100 * t["mean_s3"],
                 "p_rd": t["p_rd"], "p_S3mean": t["p_S3mean"], "p_S3sharpe": t["p_S3sharpe"], "p_TF": t["p_TF"],
                 "Holm rank": d["rank"], "Holm threshold": d["threshold"], "passed Holm": d["passed"],
                 "result": "GO" if d["go"] else "NO-GO"})
go_table = save_table(pd.DataFrame(rows).set_index("timeframe"), "go_table")

check = go_decision({tf: tests[tf]["p_TF"] for tf in TIMEFRAMES}, {tf: tests[tf]["mean_s1"] for tf in TIMEFRAMES})
assert all(check[tf]["go"] == decision["decision"][tf]["go"] for tf in TIMEFRAMES)
assert all(len(s1[tf]) == tests[tf]["n_s1"] and np.isclose(s1[tf]["ret"].mean(), tests[tf]["mean_s1"]) for tf in TIMEFRAMES)
print("GO/NO-GO recomputed with analysis/decision.py matches decision.json; trade files match tests.json")
save_fig(pl.decision_overview(s1, s3, decision, CFG), "decision")
go_table.style.format(precision=5)
""")

md("""
Each timeframe's dot is p_TF; GO needs it below that timeframe's Holm threshold, the grey bar.
Here every dot sits far to the right of its bar. The left panel shows why: the net mean per trade is
below zero on every timeframe, so the second GO condition fails as well.

### b. Where each p_TF comes from

p_TF is the largest of the three p-values, so the weakest test decides. `rd_null_mean` is the mean
of the coin-flip replications: the return the same entries and exits make with a random direction.
""")
code("""
parts = save_table(pd.DataFrame({tf: {"S1 mean %": 100 * tests[tf]["mean_s1"], "random-direction null mean %": 100 * tests[tf]["rd_null_mean"],
                                      "p_rd": tests[tf]["p_rd"], "S1 - S3 mean %": 100 * tests[tf]["mean_diff"], "p_S3mean": tests[tf]["p_S3mean"],
                                      "Sharpe S1 - S3 (ann.)": tests[tf]["sharpe_diff"], "p_S3sharpe": tests[tf]["p_S3sharpe"],
                                      "bootstrap block, days": tests[tf]["mean_block_days"], "deciding test":
                                      max(("p_rd", "p_S3mean", "p_S3sharpe"), key=lambda k: tests[tf][k])}
                                 for tf in TIMEFRAMES}).T, "p_components")
parts
""")

md("""
### c. Cross-check: sign flip (method A, reported only)

Method A flips the sign of each trade's gross return at random, keeping the exits. If A rejected
where B did not, any edge would come from the exit rules rather than from the patterns.
""")
code("""
pd.DataFrame({tf: {"p_A": tests[tf]["p_A"], "p_rd": tests[tf]["p_rd"],
                   "A rejects, B does not": decision["sign_flip_rejects_but_random_direction_does_not"][tf]}
              for tf in TIMEFRAMES}).T
""")

md("""
## 3. Power

A NO-GO means something only if the test could have seen an edge. The minimum detectable net mean
per trade at 80% power is (z(1 − α_k) + z(0.80)) · SD / √n, at each timeframe's Holm threshold
and at the strictest one (0.0125). The reference is the note's +1.50% per trade.
""")
code("""
pw = save_table(pd.DataFrame({tf: {"n": p["n"], "SD %": 100 * p["sd"], "MDE at its threshold %": 100 * p["mde_at_threshold"],
                                   "MDE at 0.0125 %": 100 * p["mde_at_strictest"], "observed mean %": 100 * tests[tf]["mean_s1"],
                                   "note / MDE": 1.5 / (100 * p["mde_at_threshold"])}
                              for tf, p in decision["power"].items()}).T, "power")
save_fig(pl.power_chart(decision, {tf: tests[tf]["mean_s1"] for tf in TIMEFRAMES}, CFG), "power")
pw.style.format(precision=4)
""")

md("""
## 4. Secondaries (descriptive, not part of the GO rule)

The intervals below are plain trade-level 95% intervals. They ignore the correlation across pairs
and over time, so they are narrower than the bootstrap's, and they decide nothing.

### a. Pooled cumulative net return, S1-modified vs S3
""")
code("""
save_fig(pl.cumulative(daily, CFG), "cumulative")
""")

md("""
### b. By pair (random-direction p, Holm across the ten pairs)

Spec `go-decision` reports per-pair results without letting them decide. The best pair must be below
0.05 / 10 = 0.005.
""")
code("""
frames = []
for tf in TIMEFRAMES:
    pp = pd.DataFrame(tests[tf]["per_pair"]).T
    pp.insert(0, "timeframe", tf)
    frames.append(pp)
per_pair = pd.concat(frames).rename_axis("pair").reset_index()
per_pair["mean %"] = 100 * per_pair["mean"].astype(float)
per_pair["S3 mean %"] = 100 * per_pair["mean_s3"].astype(float)
per_pair = save_table(per_pair[["timeframe", "pair", "n", "mean %", "S3 mean %", "p_rd", "holm_threshold", "holm_passed"]], "per_pair")
save_fig(pl.pair_heatmap(S1, CFG), "pairs")
best = per_pair.loc[per_pair.groupby("timeframe")["p_rd"].idxmin()].set_index("timeframe").loc[list(TIMEFRAMES)]
print("pairs passing Holm on any timeframe:", int(per_pair["holm_passed"].sum()))
best[["pair", "n", "mean %", "p_rd", "holm_threshold"]]
""")

md("""
### c. By entry year
""")
code("""
yr = save_table(pl.summary(S1, ["tf", "year"]), "by_year")
save_fig(pl.by_year(S1, CFG), "by_year")
yr["sum %"].unstack("tf")[list(TIMEFRAMES)].round(2)
""")

md("""
### d. Long and short, and by setup

HS and IHS are head-and-shoulders and inverse head-and-shoulders; DT and DB are the double top (M)
and double bottom (W).
""")
code("""
display(save_table(pl.summary(S1, ["tf", "side"]), "by_side").style.format(precision=4))
save_table(pl.summary(S1, ["tf", "setup"]), "by_setup").style.format(precision=4)
""")

md("""
### e. Exits
""")
code("""
save_fig(pl.exits(S1, CFG), "exits")
save_table(pl.summary(S1, ["tf", "exit_reason"]), "by_exit").style.format(precision=4)
""")

md("""
### f. Costs: gross, swap, commission

Fills are at each side's own price, so the spread is already inside `gross`. Commission is a fixed
0.0036% per trade. The comparison with S3 shows how much of each strategy's loss is cost.
""")
code("""
cost = save_table(pd.concat({(tf, name): pl.cost_split(d[tf]) for tf in TIMEFRAMES
                             for name, d in (("S1", s1), ("S3", s3))}, axis=1).T, "costs")
save_fig(pl.costs(s1, s3, CFG), "costs")
cost.style.format(precision=4)
""")

md("""
### g. Distribution of net return per trade
""")
code("""
save_fig(pl.distribution(S1, CFG), "distribution")
save_table(S1.groupby("tf")["ret"].describe(percentiles=[0.05, 0.25, 0.5, 0.75, 0.95]).loc[list(TIMEFRAMES)] * 100, "distribution") \\
    .drop(columns="count").style.format(precision=4)
""")

md("""
## 5. Per instrument (descriptive)

The test pools the ten pairs, so a pair-level view can only describe, not decide. Each pair's
random-direction p is Holm-adjusted across the ten pairs (best pair below 0.005), as in 4b.
USDJPY, the development pair, is added as an eleventh row from its own run (`outputs/usdjpy`) and
marked; its p_rd comes from that run and has no Holm adjustment. With about 20-30 trades per pair
on 1d, the 1d pair figures are mostly noise.

### a. Summary per pair and timeframe
""")
code("""
dev_s1 = {tf: pl.load_trades(OUT / "usdjpy", tf, "s1") for tf in TIMEFRAMES}
dev_s3 = {tf: pl.load_trades(OUT / "usdjpy", tf, "s3") for tf in TIMEFRAMES}
ALL1 = pd.concat([S1, *dev_s1.values()], ignore_index=True)
ALL3 = pd.concat([*s3.values(), *dev_s3.values()], ignore_index=True)
dev = {tf: json.loads((OUT / "usdjpy" / tf / "tests.json").read_text()) for tf in TIMEFRAMES}
pp_p = {tf: tests[tf]["per_pair"] | {"USDJPY": {"p_rd": dev[tf]["p_rd"]}} for tf in TIMEFRAMES}
by_pair = save_table(pl.pair_table(ALL1, ALL3, pp_p), "by_pair")
save_fig(pl.pair_forest(ALL1, ALL3, CFG), "pair_forest")
print("net mean per trade, %  (USDJPY = development pair)")
display(by_pair["mean %"].unstack("tf").round(4))
print("random-direction p per pair (pooled pairs: Holm threshold 0.005 for the best)")
display(by_pair["p_rd"].unstack("tf").astype(float).round(4))
by_pair.style.format(precision=4)
""")

md("""
### b. Cumulative net return per pair

One panel per pair, one line per timeframe, by exit time. Each panel has its own scale.
""")
code("""
save_fig(pl.pair_curves(ALL1, CFG), "pair_curves")
""")

md("""
### c. Per pair and entry year
""")
code("""
save_fig(pl.pair_year_heatmap(ALL1, CFG), "pair_years")
yp = by_pair["years positive"].unstack("tf")
print("share of entry years with a positive sum, per pair")
yp.round(2)
""")

md("""
### d. Long and short per pair
""")
code("""
side = save_table(pd.concat({"long": by_pair["long mean %"].unstack("tf"), "short": by_pair["short mean %"].unstack("tf")}, axis=1), "by_pair_side")
side.style.format(precision=4).background_gradient(cmap=pl.PNL_CMAP, vmin=-0.3, vmax=0.3)
""")

md("""
### e. Costs per pair

Gross is on the fills, so each pair's spread is already inside it. Swap is split by side, because
carry pays one side and charges the other (the JPY crosses most of all).
""")
code("""
pc = save_table(pl.pair_costs(ALL1), "by_pair_costs")
save_fig(pl.pair_gross_net(pc, CFG), "pair_gross_net")
pc.style.format(precision=4)
""")

md("""
### f. Is a pair's result consistent across timeframes?

If some pairs suited the patterns, they would rank well on several timeframes. Below: the number of
timeframes on which each pair is positive, and the Spearman rank correlation of the ten pooled
pairs' means between timeframes.
""")
code("""
means = by_pair["mean %"].unstack("tf")[list(TIMEFRAMES)]
consistency = pd.DataFrame({"timeframes > 0": (means > 0).sum(axis=1),
                            "positive on": (means > 0).apply(lambda r: ", ".join(tf for tf in TIMEFRAMES if r[tf]) or "-", axis=1)})
display(save_table(consistency, "pair_consistency"))
rank_corr = save_table(means.drop(index="USDJPY").astype(float).corr(method="spearman"), "pair_rank_corr")
rank_corr.round(2)
""")

md("""
### What the per-pair view shows

* **No pair carries an edge.** None passes Holm on any timeframe. The lowest per-pair p-values
  (AUDJPY 15m 0.030, USDCHF 1h 0.031) are six times the 0.005 bar, and AUDJPY 15m still has a
  negative mean.
* **On the intraday timeframes the loss is broad, not driven by one pair:** 0 of 10 pairs are
  positive on 15m, 2 on 1h and 1 on 4h. Pair-years are positive in 26 of 130 cases on 15m, 42 on
  1h and 56 on 4h.
* **1d splits 5 positive and 5 negative.** The intervals span about ±1% per trade on 20-30 trades
  per pair, so this is the noise the pooled test already averages. Most of 1d's positive years sit
  in 2020.
* **No pair is good across timeframes.** Every pooled pair is positive on at most one timeframe.
  The rank correlations of pair means between timeframes range from −0.31 to +0.45, with no
  consistent sign. A pair's result on one timeframe says nothing about the next.
* **Costs differ little by pair.** The intraday loss is mostly in gross, so the patterns lose
  before costs. Swap matters only on 1d, where carry pays the long side of the JPY crosses and
  USDCHF and charges the short side.
""")

md("""
## 6. USDJPY, the development pair (reported on its own)

USDJPY was used to build and debug the engine, so it is not part of the pooled test. The same
tests, for reference:
""")
code("""
save_table(pd.DataFrame({tf: {"S1 trades": d["n_s1"], "S1 mean %": 100 * d["mean_s1"], "S3 mean %": 100 * d["mean_s3"],
                              "p_rd": d["p_rd"], "p_A": d["p_A"], "p_S3mean": d["p_S3mean"], "p_S3sharpe": d["p_S3sharpe"],
                              "p_TF": d["p_TF"]} for tf, d in dev.items()}).T, "usdjpy").round(4)
""")

md("## 7. Deviations from the directive")
code("""
Markdown((ROOT / "docs" / "deviations.md").read_text())
""")

md("## 8. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`docs/findings.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
