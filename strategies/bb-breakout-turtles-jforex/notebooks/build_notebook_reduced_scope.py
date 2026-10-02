"""Builds `reduced_scope_analysis.ipynb` via nbformat (TSR-7, study `REDUCED`).

Same structure as `build_notebook.py` (the TSR-4 notebook), on the 27-run sheet
`docs/run-sheet-reduced-scope.md`. Every computation lives in `analysis/tester_logs.py`
and every figure in `analysis/plots.py`; the notebook only calls them and renders.
Figures go to `outputs/figures/reduced-scope/`, tables to `outputs/metrics/reduced-scope/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_reduced_scope.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=900 notebooks/reduced_scope_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("reduced_scope_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_reduced_scope.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# TSR-7 — Turtle position sizing on BB squeeze breakout: reduced-scope reruns

The 27 Historical Tester runs in `docs/run-sheet-reduced-scope.md`: EUR/USD, USD/JPY and
GBP/USD × 1d, 4h and 1h × R0 (`FIXED`), R1 (`UNITS_ONLY`) and R2 (`FULL`), over six years.
Only rows whose **ASSERTIONS** column reads **PASS** are loaded; section 0 says how many.

**Accept results only from _Restart Kernel and Run All_.** All logic is in
`analysis/tester_logs.py` and `analysis/plots.py`; this notebook calls and renders.
Figures are saved to `outputs/figures/reduced-scope/`, tables to
`outputs/metrics/reduced-scope/`.

**Conventions** (pinned in `analysis/tester_logs.py`):

* **Net P&L** = `POSITION_CLOSED net`: after commission. Fills are at bid/ask, so the
  spread is already inside it. **Gross** = before commission (spread still inside;
  the tester gives no spread-free price to separate it).
* **Realised**: P&L and equity curves step at position closes. Positions still open
  at the end are reported separately (`open_pnl_at_end`) beside the tester's
  mark-to-market `equity_change_mtm`.
* **Profitable run** = realised net P&L > 0.
* **Sharpe**: daily realised equity on a Monday-Friday grid, sqrt(260), risk-free 0.
  Its standard error is about 1/sqrt(years) = **~0.41** for this six-year window.
* One sample, 2020-09-01 → 2026-09-22 (the TSR-3 window), riskPerN = 0.01, 50,000 USD.
  The spec calls these *descriptive results on one sample, not confirmatory tests* (spec §2).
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
from analysis import tester_logs as tl, plots as pl

FIG = ROOT / "outputs" / "figures" / "reduced-scope"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "reduced-scope"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)
pd.set_option("display.max_colwidth", 140)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

STUDY = tl.REDUCED
sheet = tl.load_run_sheet(STUDY)
runs = tl.load_pass_runs(STUDY, sheet)
CFG = tl.config_hash(runs)
print(f"run at      {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"PROJECT_ROOT {ROOT}")
print(f"study       {STUDY.name} · {STUDY.window} · {len(STUDY.instruments)} × {len(STUDY.timeframes)} grid · m = {STUDY.m}")
print(f"config hash {CFG}  (sha256 over the {len(runs)} PASS log files)")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__} · matplotlib {matplotlib.__version__}")
not_pass = sheet.index[sheet['assertions'] != 'PASS']
print(f"run sheet rows {len(sheet)} · PASS {len(runs)} · not PASS {len(not_pass)}"
      + (f" (rows {', '.join(map(str, not_pass))})" if len(not_pass) else ""))
print(f"fixed parameters (RUN_PARAMS, identical in every PASS log): "
      f"{len({tuple(sorted(r.params.items())) for r in runs}) == 1}")
print(runs[0].params)
save_table(tl.provenance(runs), "provenance")
""")

md("""
## 1. Run inventory and validation

Each log's `RUN_HEADER` is checked against its run-sheet row (instrument, period, mode,
riskPerN, currency, starting equity), each R0's `fixedUnits` against its R1's
`MATCHED_SIZE`, the observed `rangeStart`/`rangeEnd` against the window, and each log's
summed position P&L against its own `RUN_DIAGNOSTICS netPnl`.
`issues` lists everything worth a reader's attention; blank means none.
""")
code("""
validation = save_table(tl.validation_table(runs, STUDY), "validation")
print("sum(net) reconciles with netPnl on every run:",
      bool((validation["sum_net"] - validation["netPnl_log"]).abs().max() < 0.05))
print("every rangeStart is", STUDY.start, ":", bool(validation["rangeStart"].str.startswith(STUDY.start).all()))
print("latest rangeEnd:", validation["rangeEnd"].max())
validation[["run", "mode", "positions", "rangeStart", "rangeEnd", "sum_net", "issues"]]
""")

md("""
## 2. Profitable runs: P&L curves

Runs with realised net P&L > 0. Each panel shows cumulative **net** P&L (after
commission, solid) and **gross** P&L (before commission, dashed); the gap between them
is the commission paid. Runs with fewer than 30 positions are flagged
`INSUFFICIENT_DATA` by the strategy (spec §9).
""")
code("""
metrics = save_table(tl.metrics_table(runs, STUDY), "run_metrics")
profitable = [r for r in runs if r.positions["net"].sum() > 0]
print(f"{len(profitable)} of {len(runs)} PASS runs are profitable (net)")
print("runs whose sign changes with the open P&L added:",
      list(metrics.index[metrics["sign_flips_with_open"]]) or "none")
save_fig(pl.pnl_curves(profitable, CFG, STUDY), "pnl_curves_profitable")
""")
code("""
cols = ["instrument", "tf", "run", "mode", "positions", "insufficient", "net_pnl",
        "gross_pnl_before_commission", "commission", "open_pnl_at_end", "equity_change_mtm",
        "return_pct", "win_rate_pct", "profit_factor_net", "max_dd_realised_usd",
        "max_dd_log_usd", "sharpe_daily_net", "sharpe_se", "added_units_pnl"]
metrics.loc[[r.row for r in profitable], cols].style.format(precision=2, thousands=",")
""")
md("""
**Context.** The same combinations with all three runs, so each profitable run
can be read against its siblings on identical host signals.
""")
code("""
combos = sorted({(r.instrument, r.tf) for r in profitable},
                key=lambda c: (STUDY.timeframes.index(c[1]), STUDY.instruments.index(c[0])))
save_fig(pl.combo_curves(runs, combos, CFG, STUDY), "pnl_curves_combinations")
save_fig(pl.drawdown_curves(profitable, CFG, STUDY), "drawdown_profitable")
""")
md("""
**Concentration.** How much of each profitable run's P&L rests on its best positions.
`net_without_top5` below zero means the run's profit depends on five positions or fewer.
""")
code("""
save_table(tl.concentration_table(profitable), "concentration_profitable").style.format(precision=0, thousands=",")
""")

md("## 3. All PASS runs: metrics")
code("""
metrics[cols + ["stdev_losses", "largest_loss", "cov_n_z", "reach2_pct", "reach4_pct",
                "exit_stop_pct", "hold_median_h", "fills"]].style.format(precision=2, thousands=",")
""")
code("""
save_fig(pl.pnl_heatmaps(metrics, CFG, STUDY), "net_pnl_heatmaps")
""")

md("""
## 4. Costs

Commission is known exactly per position. The spread is inside the fills; the strategy
only **estimates** it (`spread_cost_est`), so `pnl_before_costs_est` = gross + estimated
spread is an estimate, not a measurement. Summed over the PASS runs of each timeframe.
""")
code("""
cost = metrics.groupby("tf")[["positions", "gross_pnl_before_commission", "commission",
                              "spread_cost_est", "net_pnl"]].sum().reindex(list(STUDY.timeframes))
cost["commission_per_position"] = cost["commission"] / cost["positions"]
cost["pnl_before_costs_est"] = cost["gross_pnl_before_commission"] + cost["spread_cost_est"]
cost["costs_share_of_loss_pct"] = np.where(cost["net_pnl"] < 0,
    100 * (cost["commission"] + cost["spread_cost_est"]) / -cost["net_pnl"], np.nan)
display(save_table(cost, "costs_by_timeframe").style.format(precision=2, thousands=","))
save_fig(pl.cost_bars(metrics, CFG, STUDY), "costs_by_timeframe")
""")

md("""
## 5. Pre-registered checks (spec §2)

Per instrument × timeframe, using PASS runs only (`n/a` where a needed run is not PASS):

* **(A) sizing** holds if R1's standard deviation of losing positions is lower than R0's.
* **(B) pyramiding** holds if the summed net P&L of added Units (2-4) in R2 is positive.
* **Overall** holds if R2's net P&L is higher than R0's.

`insufficient` marks combinations with fewer than 30 positions. With **m = 9**
combinations, the spec requires a finding to survive a Bonferroni threshold (0.05/9 ≈
0.0056) **or** the consistency rule before it is carried forward. The spec defines no test
statistic for the Bonferroni route, so only the consistency rule is evaluated here.
`R0_row`, `R1_row` and `R2_row` are the run-sheet rows each cell is computed from.
""")
code("""
fals = save_table(tl.falsification_table(metrics, STUDY), "falsification")
fals.style.format(precision=1, thousands=",", na_rep="")
""")
code("""
summary = fals.melt(id_vars=["instrument", "tf"], value_vars=["A", "B", "overall"],
                    var_name="check", value_name="result")
display(pd.crosstab(summary["check"], summary["result"]))
""")
md("""
**Consistency rule** — the same sign of R2 − R1, checked two ways (only combinations where
both R1 and R2 PASS have a sign):

* `consistent`: on the adjacent timeframes of the same instrument (1d–4h, 4h–1h).
* `related_consistent`: on the same timeframe of the related instrument. EUR/USD and
  GBP/USD are related (both quoted in USD); USD/JPY has no related instrument in this
  grid, so its cell is `n/a`.

Neither part is confirmatory: three instruments and three timeframes give each cell
at most two neighbours.
""")
code("""
consistency = save_table(tl.consistency_table(fals, STUDY), "consistency")
consistency
""")

md("""
## 6. Results per combination

One row per instrument × timeframe (the successor to TSR-4 task 3.6). `rows` gives the
R0/R1/R2 run-sheet rows behind every cell, as in `falsification.csv`.

* **A:** R1 − R0 net P&L, and the R1/R0 ratio of the standard deviation of losing positions.
* **B:** R2 − R1 net P&L, and the summed net P&L of added Units in R2.
* **Overall:** R2 − R0 net P&L.
* **Binding rates:** the share of R2 positions reaching 2, 3 and 4 Units, and the share of
  exits by the 2N stop in each run.
* `insufficient_data`: any of the three runs has fewer than 30 positions. `m` = 9.
* Both parts of the consistency rule.
""")
code("""
results = save_table(tl.results_table(fals, consistency, metrics, STUDY), "results_per_combination")
results.style.format(precision=2, thousands=",", na_rep="")
""")

md("## 7. Diagnostics")
code("""
units = save_table(tl.pnl_by_units_table(runs), "pnl_by_units_R2")
save_fig(pl.pnl_by_units_bars(units, CFG), "pnl_by_units_R2")
units.pivot(index="combo", columns="units", values="total").style.format(precision=0, thousands=",")
""")
code("""
four = save_table(tl.concentration_table([r for r in runs if r.run == "R2"]), "concentration_R2")
four[["run", "positions", "net_pnl", "four_unit_positions", "four_unit_net", "net_without_top5"]] \\
    .style.format(precision=0, thousands=",")
""")
code("""
save_fig(pl.exit_composition(metrics, CFG, STUDY), "exit_composition")
save_fig(pl.holding_hist(runs, CFG, STUDY), "holding_period")
""")

md("## 8. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_reduced_scope.md` not written yet.*")

md("""
## 9. Open items

| # | Item | Provisional handling here | What would move |
|---|---|---|---|
| 1 | The spec asks for a Bonferroni threshold (0.05/9 ≈ 0.0056) but defines no test statistic for a p-value. | Only the consistency rule is evaluated; no finding is claimed to pass Bonferroni. | Which findings count as carried forward. |
| 2 | The run header carries no build identifier. | The `.jfx` sha256 is recorded in the run sheet and `src/` was kept clean; build identity is asserted, not proven per log. | Nothing expected. |
| 3 | Rows 3 and 6 (R2, `FULL`) ran with a leftover `fixedUnits` (66,000 and 59,000). | Included: `FULL` ignores `fixedUnits`. | Nothing expected. |
| 4 | Positions open at the end (rows 1-3, 7-9; all 1d EUR/USD and GBP/USD) are not in realised P&L. | Reported in `open_pnl_at_end`; section 2 lists any run whose sign it changes. | Net P&L of those runs by the open amount (+120 to +2,350). |
| 5 | In USD/JPY 1d and GBP/USD 1d, R2 has one position more than R0/R1 (27 vs 26, 30 vs 29). | Included as is: added Units move the stop, which can change an exit and so the next entry. | A small difference in those R2 comparisons. |
""")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
