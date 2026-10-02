"""Builds `exit_inside_analysis.ipynb` via nbformat (change `add-configurable-exit-mode`).

Compares the 9 R1 runs with `exitMode=FIRST_CLOSE_INSIDE` (study `EXIT_INSIDE`,
`docs/run-sheet-exit-inside.md`) with the 9 TSR-7 R1 runs (study `REDUCED`), which
used the middle-band exit. Every computation lives in `analysis/exit_compare.py`
and `analysis/tester_logs.py`, and every figure in `analysis/plots.py`; the
notebook only calls them and renders. Figures go to `outputs/figures/exit-inside/`,
tables to `outputs/metrics/exit-inside/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_exit_inside.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=900 notebooks/exit_inside_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("exit_inside_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_exit_inside.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Exit at the first close back inside the band vs the middle band

**Hypothesis** (`docs/change-add-exit-condition.md`): exiting at the first close back inside
the Bollinger band after the breakout cuts both tails of the P&L distribution, and raises
cumulative P&L.

* **H0:** Δ ≤ 0, where Δ = cumulative P&L(first close inside) − cumulative P&L(middle band).
* **H1:** Δ > 0.

**Design** (OpenSpec change `add-configurable-exit-mode`, design.md D4–D5):

* Both sides are R1 `UNITS_ONLY` (one Unit, fixed 2N stop, no adds) on EUR/USD, USD/JPY and
  GBP/USD × 1d, 4h and 1h, over 2020-09-01 → 2026-09-22. The middle-band side is the TSR-7
  R1 runs; the inside side is `docs/run-sheet-exit-inside.md`.
* Positions are matched on their Unit 1 fill time. For each matched entry,
  `d = P&L_inside − P&L_middle`, in N and net of commission, so differences in Unit size
  along the two equity paths do not enter Δ.
* **Primary test:** one-sided paired bootstrap of Δ = Σd, pooled over the 9 cells and
  stratified by cell, at α = 0.05. Per-cell p-values (Holm-adjusted) and a 9-cell sign
  test are descriptive.
* The variance claim is reported descriptively (SD, P5/P95, drawdown in N).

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
from analysis import tester_logs as tl, exit_compare as xc, plots as pl

FIG = ROOT / "outputs" / "figures" / "exit-inside"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "exit-inside"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

INSIDE, MIDDLE = tl.EXIT_INSIDE, tl.REDUCED
inside_sheet = tl.load_run_sheet(INSIDE)
inside_runs = tl.load_pass_runs(INSIDE, inside_sheet)
middle_runs = [r for r in tl.load_pass_runs(MIDDLE) if r.run == "R1"]
CFG = tl.config_hash(middle_runs + inside_runs)
print(f"run at      {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"inside      {INSIDE.name} · {len(inside_runs)} PASS of {len(inside_sheet)} rows · logs {INSIDE.messages}")
print(f"middle      {MIDDLE.name} · {len(middle_runs)} R1 PASS runs")
print(f"config hash {CFG}  (sha256 over the {len(middle_runs) + len(inside_runs)} log files)")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
save_table(tl.provenance(middle_runs + inside_runs), "provenance")
""")

md("""
## 1. Validation

Each inside-exit log is checked against its run-sheet row, as in TSR-7, plus
`exitMode=FIRST_CLOSE_INSIDE` in the header. The TSR-7 R1 logs carry no `exitMode`
and are read as `MIDDLE_BAND`.
""")
code("""
validation = save_table(tl.validation_table(inside_runs, INSIDE), "validation")
print("every header exitMode is FIRST_CLOSE_INSIDE:", all(r.exit_mode == "FIRST_CLOSE_INSIDE" for r in inside_runs))
print("every baseline exitMode is MIDDLE_BAND:", all(r.exit_mode == "MIDDLE_BAND" for r in middle_runs))
print("sum(net) reconciles with netPnl on every run:",
      bool((validation["sum_net"] - validation["netPnl_log"]).abs().max() < 0.05))
validation[["run", "mode", "positions", "rangeStart", "rangeEnd", "sum_net", "issues"]]
""")

md("""
## 2. Matching

The new exit is never later than the middle-band exit for the same entry. An earlier
exit can, however, free the strategy to take an entry that the middle-band run ignored
while it was still in a position. Such positions have no partner and are reported here,
outside the test.
""")
code("""
cells = xc.pair_runs(middle_runs, inside_runs)
unmatched = save_table(xc.unmatched_table(middle_runs, inside_runs), "matching")
unmatched
""")

md("""
## 3. Hypothesis test

Δ per cell with its bootstrap 95% CI and one-sided p-value; the pooled line is the decision.
""")
code("""
table, pooled = xc.paired_test(cells)
save_table(table, "delta_by_cell")
pd.Series(pooled).to_frame("pooled").to_csv(MET / "pooled_test.csv")
print(f"pooled Δ = {pooled['delta_n']:+.2f} N over {pooled['n']} matched entries")
print(f"one-sided p = {pooled['p']:.4f} (α = {pooled['alpha']}) -> H0 {'REJECTED' if pooled['reject_h0'] else 'not rejected'}")
print(f"sign test over cells (robustness): p = {pooled['sign_test_p']:.4f}")
save_fig(pl.delta_forest(table, pooled, CFG), "delta_forest")
table.style.format(precision=3)
""")

md("""
## 4. Equity in N on matched entries
""")
code("""
save_fig(pl.exit_pair_curves(cells, CFG, INSIDE), "exit_pair_curves")
""")

md("""
## 5. Dispersion and tails (descriptive)

Per-trade P&L in N for each exit on the matched entries: does the new exit cut both tails?
""")
code("""
dispersion = save_table(xc.dispersion_table(cells), "dispersion")
dispersion.style.format(precision=3)
""")

md("## 6. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_exit_inside.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
