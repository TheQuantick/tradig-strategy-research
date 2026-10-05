"""Builds `holdout_new_pairs_analysis.ipynb` via nbformat (change `add-regime-filter-holdout-new-pairs`, design D3/D4).

The pre-registered test of the regime filter on three pairs not yet tested with it: 24
headless runs (study `HOLDOUT_NEW_PAIRS`, `docs/run-sheet-holdout-new-pairs.md`), AUD/USD,
NZD/USD and USD/CAD × 4h and 1h × `regimeFilter` OFF/ON × `mode` R1 (`UNITS_ONLY`) / FULL,
middle-band exit, 2014-09-01 → 2020-08-31. The original pairs' runs (studies `HOLDOUT` and
`HOLDOUT_FULL`) appear only as context. Every computation lives in `analysis/regime_holdout.py`
and `analysis/tester_logs.py`, every figure in `analysis/plots.py`. Figures go to
`outputs/figures/holdout-new-pairs/`, tables to `outputs/metrics/holdout-new-pairs/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_holdout_new_pairs.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=1200 notebooks/holdout_new_pairs_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("holdout_new_pairs_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_holdout_new_pairs.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Regime filter on new pairs: the pre-registered holdout test, 2014-09 → 2020-08

**Question** (OpenSpec change `add-regime-filter-holdout-new-pairs`). The frozen regime filter
was tested on this holdout for EUR/USD, USD/JPY and GBP/USD, with one Unit (R1: +0.0004 N per
position, p = 0.5059) and with pyramiding (FULL: +0.066 N, p = 0.2702). Neither rejected H0, and
both designs closed the filter for this signal. This notebook runs the same frozen filter on
AUD/USD, NZD/USD and USD/CAD, which no Turtles run had used: a replication on new pairs, not a
new feature search.

**Tests** (design D3, fixed before the first holdout run on these pairs):
* **Unit:** `pnl_n = net / (unitSize × dv)` per closed position, all Units included.
* **Primary R1:** pooled mean `pnl_n` of the 6 R1 filter-on runs (rows 7–12). H0: μ ≤ 0, H1: μ > 0.
* **Primary FULL:** pooled mean `pnl_n` of the 6 FULL filter-on runs (rows 19–24). Same hypotheses.
* One-sided bootstrap of the mean, resampling within each cell at its own size, 10,000
  resamples, seed 20261002; p = share of resampled means ≤ 0. Identical to TSR-9 D5.
* **α = 0.025 for each test** (Bonferroni over the two). This change is its own family: the
  new pairs' data had not been tested.
* **Decision:** see design D3. Neither rejected → the filter stays closed, now on six USD pairs.
  Either rejected → a pair-dependent effect, to be confirmed on 2008-09 → 2014-08 before anything else.

**Setup.** Middle-band exit, 50,000 USD, headless JForex tester, every tick, 2014-09-01 →
2020-08-31, every other setting as TSR-9.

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
ST = tl.HOLDOUT_NEW_PAIRS
FIG = ROOT / "outputs" / "figures" / "holdout-new-pairs"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "holdout-new-pairs"; MET.mkdir(parents=True, exist_ok=True)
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
print(f"study       {ST.name} · {ST.window} · {len(runs)} PASS of {len(sheet)} rows")
print(f"config hash {CFG}  (sha256 over the {len(runs)} log files)")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
save_table(tl.provenance(runs), "provenance")
""")

md("""
## 1. Validation

Each log against its run-sheet row (task 4.2): header mode, filter, instrument and period, the
window, and P&L reconciliation. Positions still open on 2020-08-31 are not in the sample.
""")
code("""
validation = save_table(tl.validation_table(runs, ST), "validation")
print("every header mode matches its row:", all(r.mode == r.sheet_mode for r in runs))
print("every header regimeFilter matches its row:", all(r.regime_filter == (r.run == "ON") for r in runs))
print("positions == positionsClosed on every run:", all(len(r.positions) == int(r.summary["positionsClosed"]) for r in runs))
print("sum(net) reconciles with netPnl on every run:", bool((validation["sum_net"] - validation["netPnl_log"]).abs().max() < 0.05))
validation[["run", "mode", "positions", "rangeStart", "rangeEnd", "assertions", "issues"]]
""")

md("""
## 2. The two tests (design D3)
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

Design D3 assumed about 382 filter-on positions per mode (as on the original pairs) and the
original pairs' SDs (R1 0.824 N, FULL 2.019 N): minimum detectable means of about 0.12 N (R1)
and 0.29 N (FULL) at 80% power and α = 0.025 (2.80 × SD / √n).
""")
code("""
power = pd.DataFrame({
    "R1": {"positions_assumed": 382, "positions_realised": res_r1["n"], "sd_assumed": 0.824,
           "sd_realised": res_r1["sd"], "mde_prestated": 0.12, "mde_realised": res_r1["mde_80pct"]},
    "FULL": {"positions_assumed": 382, "positions_realised": res_full["n"], "sd_assumed": 2.019,
             "sd_realised": res_full["sd"], "mde_prestated": 0.29, "mde_realised": res_full["mde_80pct"]}})
save_table(power, "power").style.format(precision=3)
""")

md("""
## 4. Descriptive tables (design D4, no p-values)

### a. Filter on minus filter off, per mode
""")
code("""
a_r1 = save_table(rh.secondary_a(r1_off, r1_on), "a_on_minus_off_r1")
a_full = save_table(rh.secondary_a(full_off, full_on), "a_on_minus_off_full")
display(a_r1.style.format(precision=3).set_caption("R1"))
a_full.style.format(precision=3).set_caption("FULL")
""")
code("""
pairs = {(r_on.instrument, r_on.tf): (r_off.positions, r_on.positions) for r_off, r_on in zip(r1_off, r1_on)}
save_fig(pl.insample_curves(pairs, CFG, title="New pairs, holdout 2014-09 → 2020-08: R1 account equity, filter off vs on",
                            note="R1 UNITS_ONLY, middle-band exit; realised equity: 50,000 USD + cumulative net P&L; "
                                 "end labels: final equity (change) · positions",
                            off_name="filter off", equity=True), "equity_r1_off_on")
""")

md("""
### b. Per measure (R1 filter-off runs), next to the original pairs

Every filter-off position carries the `REGIME` tag of the signal it was opened from.
""")
code("""
b_new = rh.secondary_b(r1_off)
b_orig = rh.secondary_b(rh.load_runs()[0])
b = save_table(pd.concat({"new pairs": b_new, "original pairs (TSR-9)": b_orig}, axis=1), "b_per_measure")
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
save_fig(pl.insample_curves(pairs, CFG, title="New pairs, holdout 2014-09 → 2020-08, filter on: account equity, R1 vs FULL",
                            note="realised equity: 50,000 USD + cumulative net P&L; middle-band exit; "
                                 "end labels: final equity (change) · positions; descriptive",
                            off_name="R1 (one Unit)", on_name="FULL (pyramiding)", end_labels=("R1", "FULL"),
                            equity=True), "equity_r1_vs_full")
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
### f. Context: new pairs next to the original pairs (filter on, no pooled test)
""")
code("""
_, orig_r1 = rh.load_runs()
_, orig_full = rh.load_runs(tl.HOLDOUT_FULL)
rows = []
for group, mode, rs in (("new", "R1", r1_on), ("new", "FULL", full_on), ("original", "R1", orig_r1), ("original", "FULL", orig_full)):
    for r in rs:
        x = r.positions["pnl_n"]
        rows.append(dict(pairs=group, mode=mode, cell=f"{r.instrument} {r.tf}", positions=len(x), mean_pnl_n=x.mean(),
                         sum_pnl_n=x.sum()))
f = save_table(pd.DataFrame(rows).set_index(["mode", "pairs", "cell"]).sort_index(), "f_context")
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
    "positions open at end, all runs": sum(int(r.tag_counts.get("OPEN_AT_END", 0)) for r in runs),
}).to_frame("value")
save_table(totals, "totals")
""")

md("## 5. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_holdout_new_pairs.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
