"""Builds `holdout_full_analysis.ipynb` via nbformat (change `add-regime-filter-holdout-full`, design D3/D4).

The pre-registered test of the regime filter with pyramiding (`mode=FULL`, R2) on the
2014-09-01 → 2020-08-31 holdout: 6 headless filter-on runs (study `HOLDOUT_FULL`,
`docs/run-sheet-holdout-full.md`), EUR/USD, USD/JPY and GBP/USD × 4h and 1h, middle-band
exit, set against TSR-9's R1 filter-on runs of the same cells (study `HOLDOUT`). Every
computation lives in `analysis/regime_holdout.py` and `analysis/tester_logs.py`, every figure
in `analysis/plots.py`. Figures go to `outputs/figures/holdout-full/`, tables to
`outputs/metrics/holdout-full/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_holdout_full.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=1200 notebooks/holdout_full_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("holdout_full_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_holdout_full.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Regime filter with pyramiding: the pre-registered holdout test, 2014-09 → 2020-08

**Question** (OpenSpec change `add-regime-filter-holdout-full`). TSR-9 tested the frozen regime
filter on this holdout with R1 (`UNITS_ONLY`, one Unit per position): 382 filter-on positions,
mean +0.0004 N, p = 0.5059, H0 not rejected. R1 leaves out the Turtle pyramid, which adds up to
three Units as a trade moves N/2 at a time in its favour. FULL takes the same entries, so this
test asks whether **adding to winners** makes the filter's trades pay.

**Test** (design D3, fixed before the first FULL holdout run):
* **Unit:** `pnl_n = net / (unitSize × dv)` per closed position: the whole position's net P&L,
  all Units included, in "one-Unit N", directly comparable with R1's.
* **H0:** μ ≤ 0, where μ is the mean over all positions of the 6 FULL filter-on runs pooled. **H1:** μ > 0.
* One-sided bootstrap of the mean, resampling within each cell at its own size, 10,000
  resamples, seed 20261002; p = share of resampled means ≤ 0. Identical to TSR-9 D5.
* **α = 0.025**: the second test on this holdout, Bonferroni over the two (R1 and FULL).
* **Decision:** reject H0 → pyramiding the filter's trades has a positive mean on the holdout;
  the next step is a fresh-holdout test of pyramiding with and without the filter. Do not reject
  → the regime filter stays closed for this signal, with or without pyramiding.

**Setup.** `mode=FULL` (up to 4 Units, one 2N stop from the last fill moved after every add,
middle-band exit), `regimeFilter=true`, 50,000 USD, headless JForex tester, every tick,
2014-09-01 → 2020-08-31. Settings are TSR-9's except `mode`.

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
FIG = ROOT / "outputs" / "figures" / "holdout-full"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "holdout-full"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

sheet = tl.load_run_sheet(tl.HOLDOUT_FULL)
_, runs = rh.load_runs(tl.HOLDOUT_FULL)
_, r1_runs = rh.load_runs()
CFG = tl.config_hash(runs)
print(f"run at      {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"study       {tl.HOLDOUT_FULL.name} · {tl.HOLDOUT_FULL.window} · {len(runs)} PASS of {len(sheet)} rows")
print(f"config hash {CFG}  (sha256 over the {len(runs)} FULL log files)")
print(f"R1 runs     {len(r1_runs)} TSR-9 filter-on runs, config hash {tl.config_hash(r1_runs)}")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
save_table(tl.provenance(runs), "provenance")
""")

md("""
## 1. Validation

Each log against its run-sheet row (task 4.2). Positions still open on 2020-08-31 are not
closed, so they are not in the sample.
""")
code("""
validation = save_table(tl.validation_table(runs, tl.HOLDOUT_FULL), "validation")
print("every header mode=FULL regimeFilter=true:", all(r.mode == "FULL" and r.regime_filter for r in runs))
print("positions == positionsClosed on every run:", all(len(r.positions) == int(r.summary["positionsClosed"]) for r in runs))
print("sum(net) reconciles with netPnl on every run:", bool((validation["sum_net"] - validation["netPnl_log"]).abs().max() < 0.05))
validation[["run", "mode", "positions", "rangeStart", "rangeEnd", "assertions", "issues"]]
""")

md("""
## 2. The test (design D3)
""")
code("""
res, boot = rh.primary_test(runs, alpha=ALPHA)
pd.Series(res).to_frame("primary").to_csv(MET / "primary_test.csv")
print(f"positions {res['n']} in {res['cells']} FULL filter-on runs")
print(f"mean net P&L per position {res['mean_pnl_n']:+.4f} N  (SD {res['sd']:.3f}, SE {res['se']:.4f})")
print(f"one-sided bootstrap p = {res['p']:.4f}  (alpha = {res['alpha']}) -> H0 {'REJECTED' if res['reject_h0'] else 'not rejected'}")
print(f"95% interval of the resampled mean [{res['ci95_low']:+.4f}, {res['ci95_high']:+.4f}] N; one-sided 95% lower bound {res['one_sided_lower95']:+.4f} N")
x = np.concatenate([r.positions["pnl_n"].to_numpy() for r in runs])
print(f"check: pooled mean recomputed from the logs {x.mean():+.4f} N over {len(x)} positions")
save_fig(pl.holdout_bootstrap(boot, res, CFG), "bootstrap")
""")

md("""
The two tests on this holdout side by side: TSR-9's R1 test (α = 0.05 as pre-registered there,
also above 0.025) and this FULL test, both on the same 382 entries.
""")
code("""
res_r1, _ = rh.primary_test(r1_runs)
keys = ["n", "mean_pnl_n", "sd", "se", "p", "alpha", "reject_h0", "ci95_low", "ci95_high", "one_sided_lower95", "mde_80pct"]
both = save_table(pd.DataFrame({"R1 (TSR-9)": {k: res_r1[k] for k in keys}, "FULL": {k: res[k] for k in keys}}), "tests_r1_full")
both
""")

md("""
## 3. Power, pre-stated vs realised

Design D3 expected about the same 382 positions as R1 and an SD between 1.48 N (TSR-7's R2 SD on
this grid) and 1.94 N (R1's holdout SD × the R2/R1 ratio 2.35), so a minimum detectable mean of
about 0.21–0.28 N at 80% power and α = 0.025 (2.80 × SD / √n). The realised figures:
""")
code("""
print(f"positions: expected ~382, realised {res['n']}")
print(f"SD per position: assumed 1.48-1.94 N, realised {res['sd']:.3f} N")
print(f"minimum detectable mean at 80% power ({rh.power_z(ALPHA):.2f} x SD / sqrt(n)): pre-stated ~0.21-0.28 N, realised {res['mde_80pct']:.3f} N")
""")

md("""
## 4. FULL against R1 (design D4, descriptive, no p-values)

### Pairing on entry time

Each FULL filter-on position is matched to TSR-9's R1 filter-on position of the same cell with
the same entry (Unit 1 fill) time. `d = pnl_n(FULL) − pnl_n(R1)` is what the added Units contributed.

The figure shows each run's realised account equity in USD: its own 50,000 starting equity plus
cumulative net P&L after commission, stepped at each position's close. A Unit is sized so that a 1 N
move is 1% of equity; R1 holds one Unit per position, FULL up to four. Positions still open at the end
are left out, as in the test.
""")
code("""
pairing, matched = rh.pairing_vs_r1(runs, r1_runs)
save_table(pairing, "pairing_vs_r1")
save_table(matched[["cell", "entry_time", "units_full", "exit_time_full", "exit_time_r1", "cause_full", "cause_r1",
                    "pnl_n_full", "pnl_n_r1", "d"]], "pairing_positions")
pairs = {(r.instrument, r.tf): (r1.positions, r.positions) for r, r1 in zip(runs, r1_runs)}
save_fig(pl.insample_curves(pairs, CFG, title="Holdout 2014-09 → 2020-08, filter on: account equity, R1 vs FULL",
                            note="realised equity: 50,000 USD + cumulative net P&L; middle-band exit; "
                                 "end labels: final equity (change) · positions; descriptive",
                            off_name="R1 (one Unit, TSR-9)", on_name="FULL (pyramiding)",
                            end_labels=("R1", "FULL"), equity=True), "equity_r1_vs_full")
pairing.style.format(precision=3)
""")

md("""
### By units at exit

Mean `pnl_n` and `d` by how many Units the FULL position had when it closed.
""")
code("""
by_units = matched.groupby("units_full").agg(positions=("d", "size"), mean_pnl_n_full=("pnl_n_full", "mean"),
                                             mean_pnl_n_r1=("pnl_n_r1", "mean"), mean_d=("d", "mean"),
                                             sum_d=("d", "sum"))
save_table(by_units, "by_units").style.format(precision=3)
""")

md("""
### By cell and year (FULL filter-on runs), and without each cell's 5 best positions
""")
code("""
c = save_table(rh.secondary_c(runs), "by_cell_year")
display(c.xs("all", level="year").style.format(precision=3))
c.drop("all", level="year")["sum_pnl_n"].unstack().round(2)
""")

md("""
### Costs: P&L before commission
""")
code("""
d = save_table(rh.secondary_d([], runs), "costs")
d.style.format(precision=3)
""")

md("""
### Adds and leverage skips per run
""")
code("""
adds = save_table(rh.adds_table(runs), "adds")
adds.style.format(precision=3)
""")

md("""
### Totals quoted in the findings
""")
code("""
mid = by_units.loc[[2, 3]]
totals = pd.Series({
    "adds submitted, all runs": adds["addsSubmitted"].sum(),
    "adds filled, all runs": adds["addsFilled"].sum(),
    "adds skipped by the leverage cap, all runs": adds["skipLeverage"].sum(),
    "full pyramids, all runs": adds["fullPyramids"].sum(),
    "positions closing with 2 or 3 Units": mid["positions"].sum(),
    "total d of positions closing with 2 or 3 Units, N": round(mid["sum_d"].sum(), 2),
    "4h positions": sum(len(r.positions) for r in runs if r.tf == "4h"),
}).to_frame("value")
save_table(totals, "totals")
""")

md("## 5. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_holdout_full.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
