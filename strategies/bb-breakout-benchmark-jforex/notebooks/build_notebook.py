"""Builds `jforex_reports_analysis.ipynb` via nbformat.

The notebook is never hand-edited cell by cell -- this script is the single source of
truth for its structure. Every computation lives in `analysis/jforex_reports.py`; the
notebook only calls it and renders. One section is emitted per report file found in
`outputs/jforex-reports`, so adding a report and re-running this script extends it.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-benchmark-jforex`):

    PYTHONPATH=. python notebooks/build_notebook.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=900 notebooks/jforex_reports_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

from analysis import jforex_reports as jr

ROOT = Path(__file__).resolve().parent.parent
REPORTS = jr.load_reports(ROOT / "outputs" / "jforex-reports")
FINDINGS = Path(__file__).with_name("findings.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# BB Squeeze Breakout — JForex Strategy Tester results

Performance analysis of every manual JForex backtest execution stored in
`outputs/jforex-reports/`. Each HTML report is parsed into a trade list, exported to
`outputs/jforex-trades/<SYMBOL>-<execution-time>.csv`, and analysed here.

**Conventions** (details in `analysis/jforex_reports.py`):

* **P&L** is the report's per-trade `Profit/Loss` in USD. It already includes overnight
  swaps (JForex folds them into the reported open price). Commissions are charged by
  JForex as daily events; they are excluded from per-trade P&L and subtracted from the
  equity / drawdown curves. The curves reconcile with each report's *Final Equity*.
* **R-multiple** = trade P&L ÷ (0.5 % × equity at entry), the risk budget from
  `docs/directive.md`. A trade stopped at its 2×ATR stop should land at about −1R.
  R is sizing-independent, so it is the fair unit for comparing timeframes; USD
  results compound and are not.
* **Equity** is closed-trade equity (the strategy only sizes while flat). Sharpe,
  Sortino and drawdown are computed on that equity sampled daily.
""")

code("""
import sys, pathlib
import pandas as pd
import matplotlib.pyplot as plt

ROOT = pathlib.Path.cwd().parent
sys.path.insert(0, str(ROOT))
from analysis import jforex_reports as jr

pd.set_option("display.max_columns", 60)
pd.set_option("display.width", 220)
plt.rcParams["figure.dpi"] = 85

reports = jr.load_reports(ROOT / "outputs" / "jforex-reports")
by_id = {r.execution_id: r for r in reports}
print(f"{len(reports)} report files, {sum(not r.trades.empty for r in reports)} with closed trades")
""")

md("## 1. Trade CSV export\n\nOne CSV per report file, closed trades first, then any "
   "position still open at the end of the test (`status = OPEN`). Reports without trades "
   "produce a header-only CSV so every execution is accounted for.")
code("""
csv_dir = ROOT / "outputs" / "jforex-trades"
written = [jr.export_csv(r, csv_dir) for r in reports]
pd.DataFrame({
    "report": [r.path.name for r in reports],
    "csv": [p.name for p in written],
    "rows": [len(r.trades) + len(r.open_positions) for r in reports],
})
""")

md("""
## 2. Execution inventory and run assertions

`duplicate_of` marks executions whose trade list is identical to an earlier run
(re-runs of the same configuration). The run assertions come from the directive's
*Run Assertions* section and are checked from what the report exposes:

* **initial_equity_ok** — the directive fixes starting equity at 100,000 USD.
* **completed** — the tester reached the requested end date (otherwise it aborted).
* **instrument_param_ok** — the strategy's `instrument` parameter matches the instrument
  the tester actually ran.
* **stop_loss_pct_of_equity** — realized loss on stopped-out trades as % of equity at
  entry; it should be ≈ 0.50 %. The *max* column exposes gap slippage through the stop.
* **requested_eq_filled_amount** — every submitted amount was filled in full.
""")
code("""
summary = jr.summary_table(reports)
checks = jr.assertions_table(reports)
checks.join(summary[["trades", "duplicate_of", "notes"]]).style.format(precision=3, na_rep="")
""")

md("""
## 3. Cross-execution comparison

Metrics for every execution with trades. The charts and grids below use one
**canonical run per (symbol, timeframe)** — the latest completed run — so duplicate
re-runs are not double counted.
""")
code("""
cols = ["symbol", "timeframe", "trades", "net_pnl_usd", "total_return_pct", "cagr_pct",
        "max_drawdown_pct", "win_rate_pct", "profit_factor", "payoff_ratio",
        "expectancy_R", "sqn", "sharpe_daily_ann", "net_pips", "avg_holding_bars",
        "stop_loss_exits_pct", "stop_loss_avg_R", "duplicate_of"]
(summary[summary["trades"] > 0][cols]
    .style.format(precision=2, na_rep="")
    .background_gradient(subset=["expectancy_R"], cmap="RdYlGn", vmin=-0.35, vmax=0.35)
    .background_gradient(subset=["max_drawdown_pct"], cmap="Reds_r"))
""")

md("""
### 3.1 P&L curves by symbol and timeframe

Net return on initial equity (after commissions), one curve per timeframe. Position size
is 0.5 % of *live* equity, so results compound: the intraday curves that trend to −100 %
are the geometric consequence of a persistent negative expectancy traded thousands of
times, not of a single blow-up.
""")
code("fig = jr.plot_pnl_overview(reports); plt.show()")

md("### 3.2 Metric grid")
code("fig = jr.plot_metric_heatmaps(summary, reports); plt.show()")

md("""
### 3.3 Edge per trade by timeframe

R-multiples pooled across symbols. The error bars are a 95 % confidence interval of the
mean assuming independent trades — a rough guide, not a formal test.
""")
code("fig, r_stats = jr.plot_r_by_timeframe(reports); plt.show(); r_stats")

# --- Per execution ---------------------------------------------------------------
md("""
## 4. Per-execution analysis

For every execution with trades: key metrics, splits by direction / exit reason / year,
and a dashboard whose top panel is the **P&L curve** (net, long-only and short-only
cumulative USD, with cumulative pips on the right axis), followed by the underwater
equity, the R distribution split by exit reason, the trade-by-trade return sequence with
a rolling expectancy, holding time vs outcome, and yearly P&L by direction.
""")

for symbol in sorted({r.symbol for r in REPORTS if not r.trades.empty}):
    md(f"### {symbol}")
    runs = sorted((r for r in REPORTS if r.symbol == symbol and not r.trades.empty),
                  key=lambda r: (jr.TIMEFRAME_ORDER.index(r.timeframe), r.execution_id))
    for rep in runs:
        md(f"#### {rep.instrument} · {rep.timeframe} · run `{rep.execution_id}`")
        code(f'jr.show_execution(by_id["{rep.execution_id}"])')

md("""
### Executions without trades

These runs closed no position. The notes explain why where the report shows it
(aborted run, exception, instrument parameter not matching the tested instrument).
""")
code("""
empty = [r for r in reports if r.trades.empty]
pd.DataFrame({
    "report": [r.path.name for r in empty],
    "instrument": [r.instrument for r in empty],
    "param_instrument": [r.param_instrument for r in empty],
    "timeframe": [r.timeframe for r in empty],
    "last_tick": [r.last_tick for r in empty],
    "notes": ["; ".join(r.notes) for r in empty],
}).set_index("report")
""")

if FINDINGS.exists():
    md(FINDINGS.read_text())

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
out = Path(__file__).with_name("jforex_reports_analysis.ipynb")
nbf.write(nb, out)
print(f"wrote {out} ({len(cells)} cells)")
