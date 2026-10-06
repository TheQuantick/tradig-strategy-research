"""Builds `holdout_crypto_analysis.ipynb` via nbformat (change `add-crypto-regime-holdout`, design D5/D8).

The frozen TSR-9 regime filter on crypto: 16 headless runs of `BbTurtleBreakoutCrypto` (study
`HOLDOUT_CRYPTO`, `docs/run-sheet-holdout-crypto.md`), BTC/USD and ETH/USD × 4h and 1h ×
`regimeFilter` OFF/ON × `mode` R1 (`UNITS_ONLY`) / FULL, middle-band exit, 2019-07-01 →
2026-09-22, scaled account (1e11 USD) with Units capped at 100,000 coins. The FX results appear
only as context, read from the FX strategy's saved tables (read-only). Every computation lives
in `analysis/regime_holdout.py` and `analysis/tester_logs.py` (this strategy's copies), every
figure in `analysis/plots.py`. Figures go to `outputs/figures/holdout-crypto/`, tables to
`outputs/metrics/holdout-crypto/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-crypto-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_holdout_crypto.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=1500 notebooks/holdout_crypto_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("holdout_crypto_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_holdout_crypto.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Regime filter on crypto: the pre-registered test, 2019-07 → 2026-09

**Question** (OpenSpec change `add-crypto-regime-holdout`, TSR-10). The frozen TSR-9 regime filter
takes an entry only when `ATR14/close` ranks above 2/3 of its trailing 500 host bars **and** the
trade follows the daily trend (last completed daily close vs its SMA50). It was found on FX trades
and never had an edge on six USD FX pairs (four tests). Does it have one on BTC/USD and ETH/USD,
which it has never seen?

**Tests** (design D5, fixed before the first crypto grid run):
* **Unit:** net P&L in N per closed position, all Units included.
* **R1:** the 4 filter-on R1 runs pooled; **FULL:** the 4 filter-on FULL runs pooled. Each H0: μ ≤ 0,
  H1: μ > 0; TSR-9's one-sided bootstrap stratified by cell (10,000 resamples, seed 20261002).
* **α = 0.025 each** (Bonferroni over the two). This change is its own family: no crypto data had
  been tested, so the FX tests are not counted against it.

**Setup.** The crypto strategy `BbTurtleBreakoutCrypto`, ported from the FX strategy at `876bbe1`
and checked to reproduce its EUR/USD logs exactly. 7-day calendar (no weekend filter, no Sunday
merge). Window: the 7-day era of the Dukascopy feeds, 2019-07-01 → 2026-09-22. The JForex tester
only accepts crypto orders of 1,000–100,000 coins, so the account is scaled to 1e11 USD and every
Unit is capped at 100,000 coins: positions are a fixed size, which P&L in N does not depend on.

**Accept results only from _Restart Kernel and Run All_.**
""")

md("## 0. Provenance")
code("""
import sys, pathlib, datetime, platform
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display, Image

ROOT = pathlib.Path.cwd().parent
sys.path.insert(0, str(ROOT))
from analysis import tester_logs as tl, regime_holdout as rh, plots as pl

ALPHA = 0.025
ST = tl.HOLDOUT_CRYPTO
# FX results, read-only, from the FX strategy's saved tables (no FX log is re-parsed here).
FX_MET = ROOT.parent / "bb-breakout-turtles-jforex" / "outputs" / "metrics" / "holdout-new-pairs"
FIG = ROOT / "outputs" / "figures" / "holdout-crypto"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "holdout-crypto"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

sheet = tl.load_run_sheet(ST)
runs = tl.load_pass_runs(ST)
r1_off, r1_on = rh.load_runs(ST, mode="UNITS_ONLY")
full_off, full_on = rh.load_runs(ST, mode="FULL")
CFG = tl.config_hash(runs)
print(f"run at      {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"study       {ST.name} · {ST.window} · {len(runs)} PASS of {len(sheet)} rows · starting equity {ST.starting_equity:,.0f} USD")
print(f"config hash {CFG}  (sha256 over the {len(runs)} log files)")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
save_table(tl.provenance(runs), "provenance")
""")

md("""
## 1. Validation

Each log against its run-sheet row (task 5.2): header mode, filter, instrument and period, the
scaled account, the window, and P&L reconciliation. No position is open at the end of any run.
""")
code("""
validation = save_table(tl.validation_table(runs, ST), "validation")
print("every header mode matches its row:", all(r.mode == r.sheet_mode for r in runs))
print("every header regimeFilter matches its row:", all(r.regime_filter == (r.run == "ON") for r in runs))
print("positions == positionsClosed on every run:", all(len(r.positions) == int(r.summary["positionsClosed"]) for r in runs))
print("sum(net) reconciles with netPnl on every run:", bool((validation["sum_net"] - validation["netPnl_log"]).abs().max() < 0.05))
print("every Unit capped at 100,000 coins:", all(int(r.summary["unitsCapped"]) == len(r.positions) + int(r.summary.get("openAtEnd", 0)) for r in runs))
validation[["run", "mode", "positions", "rangeStart", "rangeEnd", "assertions", "issues"]]
""")

md("""
## 2. The two tests (design D5)
""")
code("""
res_r1, boot_r1 = rh.primary_test(r1_on, alpha=ALPHA)
res_full, boot_full = rh.primary_test(full_on, alpha=ALPHA)
for name, res, rs in (("R1", res_r1, r1_on), ("FULL", res_full, full_on)):
    x = np.concatenate([r.positions["pnl_n"].to_numpy() for r in rs])
    print(f"{name:4s} positions {res['n']} in {res['cells']} filter-on runs; mean {res['mean_pnl_n']:+.4f} N "
          f"(SD {res['sd']:.3f}, SE {res['se']:.4f}); p = {res['p']:.4f} (alpha {res['alpha']}) -> "
          f"H0 {'REJECTED' if res['reject_h0'] else 'not rejected'}; check: mean from the logs {x.mean():+.4f} N")
keys = ["n", "mean_pnl_n", "sd", "se", "p", "alpha", "reject_h0", "ci95_low", "ci95_high", "one_sided_lower95", "mde_80pct"]
tests = save_table(pd.DataFrame({"R1": {k: res_r1[k] for k in keys}, "FULL": {k: res_full[k] for k in keys}}), "tests")
save_fig(pl.holdout_bootstrap(boot_r1, res_r1, CFG), "bootstrap_r1")
save_fig(pl.holdout_bootstrap(boot_full, res_full, CFG), "bootstrap_full")
tests
""")

md("""
## 3. Power, pre-stated vs realised

Design D5 used TSR-9's FX spreads (R1 SD 0.72–0.82 N, FULL 1.70–2.02 N) and about 380 positions:
minimum detectable means of about 0.11–0.13 N (R1) and 0.27–0.32 N (FULL) at 80% power and
α = 0.025 (2.80 × SD / √n).
""")
code("""
power = pd.DataFrame({
    "R1": {"positions_assumed": 380, "positions_realised": res_r1["n"], "sd_assumed_low": 0.72, "sd_assumed_high": 0.82,
           "sd_realised": res_r1["sd"], "mde_prestated_low": 0.11, "mde_prestated_high": 0.13, "mde_realised": res_r1["mde_80pct"]},
    "FULL": {"positions_assumed": 380, "positions_realised": res_full["n"], "sd_assumed_low": 1.70, "sd_assumed_high": 2.02,
             "sd_realised": res_full["sd"], "mde_prestated_low": 0.27, "mde_prestated_high": 0.32, "mde_realised": res_full["mde_80pct"]}})
save_table(power, "power").style.format(precision=3)
""")

md("""
## 4. Descriptive tables (design D8, no p-values)

### a. Filter on minus filter off, per mode

Net USD is on the scaled 1e11 account with capped Units, so only its sign and ratios carry meaning.
""")
code("""
a_r1 = save_table(rh.secondary_a(r1_off, r1_on), "a_on_minus_off_r1")
a_full = save_table(rh.secondary_a(full_off, full_on), "a_on_minus_off_full")
display(a_r1.style.format(precision=3).set_caption("R1"))
a_full.style.format(precision=3).set_caption("FULL")
""")
code("""
pairs = {(r_on.instrument, r_on.tf): (r_off.positions, r_on.positions) for r_off, r_on in zip(r1_off, r1_on)}
save_fig(pl.insample_curves(pairs, CFG, title="Crypto, 2019-07 → 2026-09: R1 cumulative P&L in N, filter off vs on",
                            note="R1 UNITS_ONLY, middle-band exit, Units capped at 100,000 coins; end labels: total N · positions",
                            off_name="filter off"), "pnl_n_r1_off_on")
""")

md("""
### b. Per measure (R1 filter-off runs), next to the FX holdouts

Every filter-off position carries the `REGIME` tag of the signal it was opened from. The FX columns
are read from the FX strategy's saved table (new pairs and TSR-9's original pairs).
""")
code("""
b_crypto = rh.secondary_b(r1_off)
b_fx = pd.read_csv(FX_MET / "b_per_measure.csv", header=[0, 1], index_col=[0, 1, 2])
b_fx.index = b_crypto.index[: len(b_fx)] if len(b_fx) == len(b_crypto) else b_fx.index
b = save_table(pd.concat({"crypto": b_crypto, "FX new pairs": b_fx["new pairs"],
                          "FX original pairs": b_fx["original pairs (TSR-9)"]}, axis=1), "b_per_measure")
b.style.format(precision=3)
""")

md("""
### c. FULL against R1 on the filter-on runs
""")
code("""
pairing, matched = rh.pairing_vs_r1(full_on, r1_on)
save_table(pairing, "c_pairing_full_vs_r1")
by_units = matched.groupby("units_full").agg(positions=("d", "size"), mean_pnl_n_full=("pnl_n_full", "mean"),
                                             mean_pnl_n_r1=("pnl_n_r1", "mean"), mean_d=("d", "mean"), sum_d=("d", "sum"))
save_table(by_units, "c_by_units")
pairs = {(r.instrument, r.tf): (r1.positions, r.positions) for r, r1 in zip(full_on, r1_on)}
save_fig(pl.insample_curves(pairs, CFG, title="Crypto, 2019-07 → 2026-09, filter on: cumulative P&L in N, R1 vs FULL",
                            note="middle-band exit, Units capped at 100,000 coins; end labels: total N · positions; descriptive",
                            off_name="R1 (one Unit)", on_name="FULL (pyramiding)", end_labels=("R1", "FULL")), "pnl_n_r1_vs_full")
display(pairing.style.format(precision=3))
by_units.style.format(precision=3)
""")

md("""
### d. By cell and year (each primary's runs), and without each cell's 5 best positions
""")
code("""
for name, rs in (("r1", r1_on), ("full", full_on)):
    c = save_table(rh.secondary_c(rs), f"d_by_cell_year_{name}")
    display(c.xs("all", level="year").style.format(precision=3).set_caption(name.upper()))
    display(c.drop("all", level="year")["sum_pnl_n"].unstack().round(2))
""")

md("""
### e. Costs, and adds and leverage skips per FULL run
""")
code("""
costs = save_table(pd.concat({"R1": rh.secondary_d(r1_off, r1_on), "FULL": rh.secondary_d(full_off, full_on)}), "e_costs")
display(costs.style.format(precision=3))
adds = save_table(rh.adds_table(full_off + full_on).set_index(
    pd.Index([f"{r.instrument} {r.tf} {r.run}" for r in full_off + full_on], name="run")), "e_adds")
adds.style.format(precision=3)
""")

md("""
### f. Context: crypto next to the 12 FX cells (filter on, no pooled test)

The FX rows are read from the FX strategy's saved table (`f_context.csv` of the new-pairs notebook).
""")
code("""
rows = []
for mode, rs in (("R1", r1_on), ("FULL", full_on)):
    for r in rs:
        x = r.positions["pnl_n"]
        rows.append(dict(mode=mode, pairs="crypto", cell=f"{r.instrument} {r.tf}", positions=len(x),
                         mean_pnl_n=x.mean(), sum_pnl_n=x.sum()))
fx = pd.read_csv(FX_MET / "f_context.csv").replace({"pairs": {"new": "FX new", "original": "FX original"}})
f = save_table(pd.concat([pd.DataFrame(rows), fx]).set_index(["mode", "pairs", "cell"]).sort_index(), "f_context")
f.style.format(precision=3)
""")

md("""
### Totals quoted in the findings
""")
code("""
totals = pd.Series({
    "R1 filter-off positions": sum(len(r.positions) for r in r1_off),
    "FULL filter-off positions": sum(len(r.positions) for r in full_off),
    "adds filled, FULL filter-on runs": adds.loc[[f"{r.instrument} {r.tf} ON" for r in full_on], "addsFilled"].sum(),
    "adds skipped by the leverage cap, all FULL runs": adds["skipLeverage"].sum(),
    "Units capped at 100,000 coins, all runs": sum(int(r.summary["unitsCapped"]) for r in runs),
    "positions open at end, all runs": sum(int(r.tag_counts.get("OPEN_AT_END", 0)) for r in runs),
}).to_frame("value")
save_table(totals, "totals")
""")

md("""
## 5. Which instruments have an edge? (exploratory, not pre-registered)

Asked after the D5 results were known. Every instrument tested in TSR-9 and TSR-10, R1 and FULL,
filter off and on, 4h and 1h pooled (resampled within timeframe), computed in
`analysis/edge_by_instrument.py`. Each row gets two one-sided bootstrap p-values (10,000
resamples), one for an edge (mean > 0) and one for a loss (mean < 0), each Holm-adjusted over all
rows together; **edge** and **loses** need an adjusted p < 0.05. The FX logs are read with the FX
strategy's own `tester_logs`, read-only.

- **Different windows:** FX is 2014-09 → 2020-08, crypto 2019-07 → 2026-09; the rows are not a like-for-like comparison.
- **Not run:** TSR-9 ran no FULL filter-off runs on EUR/USD, USD/JPY and GBP/USD.
- **Overlap:** filter-on positions are a subset of filter-off positions, so the off and on rows are not independent.
""")
code("""
from analysis import edge_by_instrument as eb
pos = eb.load_positions()
edge = save_table(eb.by_instrument(pos), "edge_by_instrument")
edge_cells = save_table(eb.by_cell(pos), "edge_by_cell")
print(f"{len(pos):,} positions · {edge['verdict'].ne('not run').sum()} instrument rows · {len(edge_cells)} cells")
save_table(eb.verdict_grid(edge), "edge_verdict_grid")
""")
code("""
save_fig(pl.edge_forest(edge), "edge_by_instrument")
""")
code("""
cols = ["asset", "window", "positions", "mean_pnl_n", "ci95_low", "ci95_high", "mean_without_top5",
        "p_edge", "p_edge_holm", "p_loss", "p_loss_holm", "verdict"]
edge[cols].style.format(precision=3, na_rep="")
""")
md("""
### By cell (instrument × timeframe), Holm over all cells

Only the cells with a verdict other than *no detectable edge*, and the five with the smallest raw edge p.
""")
code("""
show = edge_cells[(edge_cells["verdict"] != "no detectable edge")
                  | edge_cells.index.isin(edge_cells.nsmallest(5, "p_edge").index)]
print(edge_cells["verdict"].value_counts().to_string())
show.sort_values("p_edge")[cols[2:]].style.format(precision=3, na_rep="")
""")

md("## 6. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_holdout_crypto.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
