"""Builds `research_report.ipynb` via `nbformat`. Run this script to
(re)generate the notebook's structure -- it is never hand-edited cell by
cell, so this script is the single source of truth for that structure.
Execute the result with:

    uv run jupyter nbconvert --to notebook --execute --inplace \\
        --ExecutePreprocessor.timeout=900 notebooks/research_report.ipynb

(the full run takes roughly 8-10 minutes: Stage 1's own quality gate
against the real raw universe is ~5 minutes by itself).
"""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
cells = []


def md(text: str) -> None:
    cells.append(nbf.v4.new_markdown_cell(text.strip() + "\n"))


def code(text: str) -> None:
    cells.append(nbf.v4.new_code_cell(text.strip() + "\n"))


# ---------------------------------------------------------------------------
md("""
# Bollinger Squeeze-Breakout FX -- Research Report

**Accept results from this notebook only if it was produced by Kernel > Restart Kernel and
Run All.** Any other execution order -- partial re-runs, out-of-order cells, a live-edited
kernel -- cannot be trusted, since cells can carry stale state between edits (Ambiguity
Register #13). This notebook contains no strategy logic of its own: every number here comes
from importing the `strategy` package, calling its functions, and rendering the result.
""")

code("""
import warnings
warnings.filterwarnings("ignore", message="Passing `palette` without assigning `hue`")

import matplotlib
matplotlib.use("Agg")  # headless backend, set before pyplot is ever imported elsewhere

import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import scipy
import statsmodels
import matplotlib as mpl
import pandas_market_calendars
import quantstats
from IPython.display import display

from strategy import config as config_module
from strategy import paths as paths_module
from strategy import dataio, features, signals, quality, portfolio, metrics, diagnostics, plots

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 160)
""")

# ---------------------------------------------------------------------------
md("## Section 0 -- Provenance\n\nWhat produced these numbers: the configuration, the code, and the data.")

code("""
PROJECT_ROOT = Path.cwd() if (Path.cwd() / "config" / "frozen_params.yaml").exists() else Path.cwd().parent
paths = paths_module.resolve(PROJECT_ROOT)
config = config_module.load(paths)

run_timestamp = datetime.now(timezone.utc).isoformat()
print("Run timestamp (UTC):      ", run_timestamp)
print("Resolved PROJECT_ROOT:    ", paths.root)
print("Config hash (SHA-256):    ", config.config_hash)
""")

code("""
print("Library versions:")
print(f"  python                  {sys.version.split()[0]}")
print(f"  pandas                  {pd.__version__}")
print(f"  numpy                   {np.__version__}")
print(f"  scipy                   {scipy.__version__}")
print(f"  statsmodels             {statsmodels.__version__}")
print(f"  matplotlib              {mpl.__version__}")
print(f"  pandas_market_calendars {pandas_market_calendars.__version__}")
print(f"  quantstats              {quantstats.__version__}")
""")

md("Frozen parameter set (`config/frozen_params.yaml`), printed verbatim -- not summarised.")
code("""
print(paths.frozen_params.read_text())
""")

md("Raw data file inventory (`data/raw/`), with a SHA-256 of each file's full content.")
code("""
inventory = dataio.data_file_inventory(paths)
display(inventory)
print(f"{len(inventory)} raw files, {inventory['size_bytes'].sum() / 1e6:.1f} MB total")
""")

# ---------------------------------------------------------------------------
md("""
## Section 1 -- Data quality

Rendered before any performance result: a reader who cannot see this first cannot interpret
anything that follows.
""")

code("""
quality_report = quality.run(paths, config)
print("Overall passed:", quality_report.passed)
display(quality_report.series)
""")

code("""
display(quality_report.conversion_coverage)
display(quality_report.proxy_coverage)
""")

md("Genuine-outage gap timeline -- the one defect class Stage 1 individually localises "
   "(scheduled, holiday and thin-liquidity gaps are expected and only counted above, not plotted).")
code("""
fig_gap_timeline = plots.gap_timeline_figure(quality_report.outage_runs, config.universe["instruments"], config)
plots.save_figure(fig_gap_timeline, "section1_gap_timeline", paths)
fig_gap_timeline
""")

# ---------------------------------------------------------------------------
md("""
## Section 2 -- Feature and signal sanity

The indicator tier table, the per-combination fired-event count (before any gating), and an
overlay chart -- the single most effective check that the signal logic does what the
specification's prose describes.
""")

code("""
features.run(paths, config)
signal_sets = signals.run(paths, config)

tier_table = pd.DataFrame(
    [{"indicator": name, "tier": tier} for name, tier in features.IMPLEMENTATION_TIERS.items()]
)
display(tier_table)
""")

code("""
event_counts = signals.event_count_table(signal_sets)
display(event_counts.sort_values("events_fired", ascending=False))
""")

md("Representative combination: **EURUSD/1H**, used consistently through this notebook "
   "(this same combination is the vectorbt cross-check's own designated pair in Section 7).")
code("""
REP_INSTRUMENT, REP_TIMEFRAME = "EURUSD", "1H"
rep_feat = features.load_features(paths, REP_INSTRUMENT, REP_TIMEFRAME)
rep_signal = signal_sets[(REP_INSTRUMENT, REP_TIMEFRAME)]
rep_window_start = max(int(rep_signal.event_idx[0]) - 50, 0) if len(rep_signal.event_idx) else 119

fig_overlay = plots.price_overlay_figure(
    rep_feat, rep_signal.event_idx, rep_signal.direction, REP_INSTRUMENT, REP_TIMEFRAME, config,
    window_start=rep_window_start, n_bars=300,
)
plots.save_figure(fig_overlay, "section2_price_overlay", paths)
fig_overlay
""")

# ---------------------------------------------------------------------------
md("""
## Section 3 -- Cost model

Runs the full Stage 8/9 pipeline once; every later section reuses this same `metrics_result`.
""")

code("""
portfolio_result = portfolio.run_portfolio(paths, config)
metrics_result = metrics.run(
    paths, config, portfolio_result=portfolio_result, write_outputs=True, write_tearsheets=False,
)
print("Trades in the final costed log:", len(metrics_result.trades))
""")

code("""
cost_columns = [
    "instrument", "timeframe", "spread_return_units_median", "spread_return_units_mean",
    "commission_return_units", "slippage_pips_assumed", "sigma_bar", "median_holding_bars",
    "c_one_way", "cost_to_vol_ratio", "cost_regime",
]
display(metrics_result.cost_table[cost_columns])
print(
    "Slippage is ASSUMED, not measured (Section 6, ESC-08): "
    f"{config.costs['slippage_assumed_pips']} pip per side, uniform across instruments "
    "(the correct per-instrument pip size is applied when converting to return units)."
)
""")

code("""
fig_spread = plots.spread_distribution_figure(metrics_result.cost_table, config)
plots.save_figure(fig_spread, "section3_spread_distribution", paths)
fig_spread
""")

code("""
fig_cost_heatmap = plots.cost_to_vol_heatmap(metrics_result.cost_table, config)
plots.save_figure(fig_cost_heatmap, "section3_cost_to_vol_heatmap", paths)
fig_cost_heatmap
""")

md("Slippage sensitivity sweep -- the cost-to-volatility ratio recomputed at every frozen "
   "slippage assumption, so the ESC-08 threshold crossing is visible without a re-run.")
code("""
sweep_columns = ["instrument", "timeframe"] + [
    c for c in metrics_result.cost_table.columns if c.startswith("cost_to_vol_ratio_slip_")
]
display(metrics_result.cost_table[sweep_columns])
""")

# ---------------------------------------------------------------------------
md("## Section 4 -- In-sample results")

code("""
is_performance = metrics_result.performance[metrics_result.performance["period"] == "IS"]
display(is_performance.drop(columns=["period"]))
""")

code("""
is_equity_curves = metrics.equity_curves_by_combination(metrics_result.trades, config, "IS")
fig_is_equity = plots.equity_curves_grid(is_equity_curves, config.universe["instruments"], config, period="IS")
plots.save_figure(fig_is_equity, "section4_equity_curves", paths)
fig_is_equity
""")

code("""
fig_is_underwater = plots.underwater_plot_grid(is_equity_curves, config.universe["instruments"], config, period="IS")
plots.save_figure(fig_is_underwater, "section4_underwater", paths)
fig_is_underwater
""")

code("""
fig_is_sharpe = plots.sharpe_heatmap(metrics_result.performance, config, period="IS")
plots.save_figure(fig_is_sharpe, "section4_sharpe_heatmap", paths)
fig_is_sharpe
""")

# ---------------------------------------------------------------------------
md("## Section 5 -- Out-of-sample results\n\nSame views as Section 4, over the frozen OOS window.")

code("""
oos_performance = metrics_result.performance[metrics_result.performance["period"] == "OOS"]
display(oos_performance.drop(columns=["period"]))
""")

code("""
oos_equity_curves = metrics.equity_curves_by_combination(metrics_result.trades, config, "OOS")
fig_oos_equity = plots.equity_curves_grid(oos_equity_curves, config.universe["instruments"], config, period="OOS")
plots.save_figure(fig_oos_equity, "section5_equity_curves", paths)
fig_oos_equity
""")

code("""
fig_oos_underwater = plots.underwater_plot_grid(oos_equity_curves, config.universe["instruments"], config, period="OOS")
plots.save_figure(fig_oos_underwater, "section5_underwater", paths)
fig_oos_underwater
""")

code("""
fig_oos_sharpe = plots.sharpe_heatmap(metrics_result.performance, config, period="OOS")
plots.save_figure(fig_oos_sharpe, "section5_sharpe_heatmap", paths)
fig_oos_sharpe
""")

# ---------------------------------------------------------------------------
md("## Section 6 -- Diagnostics")

code("""
is_trades, oos_trades = metrics.split_is_oos(metrics_result.trades, config)

fig_exit_is = plots.exit_reason_stacked_bar(metrics_result.diagnostics_table, config, period="IS")
plots.save_figure(fig_exit_is, "section6_exit_reason_is", paths)
fig_exit_is
""")

code("""
fig_exit_oos = plots.exit_reason_stacked_bar(metrics_result.diagnostics_table, config, period="OOS")
plots.save_figure(fig_exit_oos, "section6_exit_reason_oos", paths)
fig_exit_oos
""")

code("""
fig_holding_is = plots.holding_period_histogram(is_trades, config, period_label="IS")
plots.save_figure(fig_holding_is, "section6_holding_period_is", paths)
fig_holding_is
""")

code("""
fig_holding_oos = plots.holding_period_histogram(oos_trades, config, period_label="OOS")
plots.save_figure(fig_holding_oos, "section6_holding_period_oos", paths)
fig_holding_oos
""")

code("""
fig_fired_traded = plots.fired_vs_traded_bar(metrics_result.cost_table, config)
plots.save_figure(fig_fired_traded, "section6_fired_vs_traded", paths)
fig_fired_traded
""")

code("""
fig_fixed_horizon = plots.fixed_horizon_errorbar(metrics_result.cost_table, config)
plots.save_figure(fig_fixed_horizon, "section6_fixed_horizon", paths)
fig_fixed_horizon
""")

code("""
fig_drag_is = plots.quantisation_drag_histogram(metrics_result.diagnostics_table, config, period="IS")
plots.save_figure(fig_drag_is, "section6_quantisation_drag_is", paths)
fig_drag_is
""")

code("""
fig_drag_oos = plots.quantisation_drag_histogram(metrics_result.diagnostics_table, config, period="OOS")
plots.save_figure(fig_drag_oos, "section6_quantisation_drag_oos", paths)
fig_drag_oos
""")

md("Intrabar-ambiguity fraction and gap-fill incidence per combination -- both flag "
   "conventions Section 3/6 of the specification requires be visible rather than assumed small.")
code("""
flag_columns = ["instrument", "timeframe", "period", "intrabar_ambiguity_fraction", "gap_fill_incidence"]
display(metrics_result.diagnostics_table[flag_columns].sort_values(["period", "instrument", "timeframe"]))
""")

code("""
fig_binding = plots.constraint_binding_bar(metrics_result.cost_table, config)
plots.save_figure(fig_binding, "section6_constraint_binding", paths)
fig_binding
""")

code("""
fig_concurrency = plots.concurrency_distribution_figure(metrics_result.portfolio_diagnostics["concurrency"], config)
plots.save_figure(fig_concurrency, "section6_concurrency", paths)
fig_concurrency
""")

code("""
print(
    "Realised correlation among simultaneously open positions:",
    metrics_result.portfolio_diagnostics["realized_correlation_among_concurrent_positions"],
)
print("ESC-05 same-instrument entry ties:", metrics_result.portfolio_diagnostics["entry_tie_count"])
print("ESC-12 exit/entry ties:", metrics_result.portfolio_diagnostics["exit_entry_tie_count"])
""")

# ---------------------------------------------------------------------------
md("""
## Section 7 -- Statistical evaluation

The pre-registered accept/reject table, and the conditioned null distribution behind every
combination that has one to show.
""")

code("""
verdict_columns = [
    "instrument", "timeframe", "oos_trade_count", "oos_net_sharpe", "sharpe_se",
    "sharpe_p_value", "benchmark_percentile", "benchmark_p_value", "dsr", "log_r2",
    "log_r2_benchmark_percentile", "bonferroni_alpha", "bonferroni_family_size", "verdict",
]
display(metrics_result.verdicts[verdict_columns].sort_values(["verdict", "instrument", "timeframe"]))
print(metrics_result.verdicts["verdict"].value_counts())
""")

code("""
scorable = metrics_result.verdicts[metrics_result.verdicts["oos_net_sharpe"].notna()]
print(f"{len(scorable)} of {len(metrics_result.verdicts)} combinations have a non-degenerate "
      "OOS equity curve to score at all (see Section 8's finding on why).")

null_figures = []
for _, row in scorable.iterrows():
    combo = (row["instrument"], row["timeframe"])
    benchmark = metrics_result.benchmark_results[combo]
    fig = plots.null_distribution_figure(
        benchmark.null_sharpes, benchmark.realized_sharpe, config,
        label="Sharpe (annualised, net)", combo=f"{combo[0]}/{combo[1]}",
    )
    plots.save_figure(fig, f"section7_null_sharpe_{combo[0]}_{combo[1]}", paths)
    null_figures.append(fig)
null_figures[0] if null_figures else None
""")

code("""
null_figures[1] if len(null_figures) > 1 else None
""")

# ---------------------------------------------------------------------------
md("""
## Section 8 -- Findings

Plain prose: what was found, what could not be determined, and which of the specification's
stated falsification conditions were met. This section does not opine on whether the strategy
should be traded.
""")

code("""
pass_count = int((metrics_result.verdicts["verdict"] == metrics.VERDICT_PASS).sum())
fail_count = int((metrics_result.verdicts["verdict"] == metrics.VERDICT_FAIL).sum())
insufficient_count = int((metrics_result.verdicts["verdict"] == metrics.VERDICT_INSUFFICIENT_DATA).sum())
print(f"PASS: {pass_count}  FAIL: {fail_count}  INSUFFICIENT_DATA: {insufficient_count}")
print()
print(scorable[["instrument", "timeframe", "oos_net_sharpe", "benchmark_p_value", "verdict"]])
""")

md("""
**What was found.** Of the 60 instrument/timeframe combinations, only 2 (NZDJPY/5m and
NZDUSD/5m -- see the counts printed above) have a non-degenerate out-of-sample equity curve
to score at all. Both realise a negative OOS net Sharpe. Every one of the remaining 58
combinations returns `INSUFFICIENT_DATA` or `FAIL` because their equity curve is flat: shared
fixed-fractional equity across the 60 sleeves (ESC-02) is driven, on this real data, below
$100 (from a $100,000 start) about ten weeks into the eight-year in-sample window, and it
never recovers -- see the escalation register (ESC-02's own consequence note, ESC-13, ESC-14)
in Section 9 below. Once that happens, almost every subsequent signal's Eq. (23) risk budget
floors to zero whole units, so the position exists in the state machine but carries no
notional and no P&L. The accept/reject verdict table above is therefore not sixty independent
reads of the hypothesis -- it is at most two.

**What could not be determined.** Whether the squeeze-breakout signal carries genuine
out-of-sample directional edge on this data cannot be assessed for 58 of the 60 combinations,
because the shared-equity architecture extinguishes their ability to size a position long
before the frozen OOS window (2023-01-01 to 2026-08-31) even begins. For the two combinations
that do have a real OOS record, the pre-registration's own power statement already limits what
a 3.67-year window can show: `SE(SR) ~= 0.52`, so this window can *falsify* an implausibly
large claimed Sharpe but cannot *confirm* a modest positive one, and the Bonferroni-adjusted
threshold (`alpha ~= 0.00083`) sets a high bar on top of that.

**Which falsification conditions were met.** Section 2's own falsification statement: the idea
is falsified for a combination if its OOS directional Sharpe is not distinguishable from the
conditioned-random-entry benchmark, or if net-of-cost expected return is non-positive. For both
scorable combinations, the realised OOS net Sharpe is negative -- the net-of-cost condition is
met directly, and each combination's verdict above reflects that.
""")

# ---------------------------------------------------------------------------
md("""
## Section 9 -- Escalation register

Reproduced verbatim from `openspec/changes/implement-bb-breakout-standard/escalation-register.md`
-- every open item with its provisional choice and sensitivity, so a reader can see which
numbers above would move if an item were resolved differently.
""")

code("""
print(paths.escalation_register.read_text())
""")

# ---------------------------------------------------------------------------
md("""
## Appendix -- quantstats tearsheet

The representative combination's (EURUSD/1H) tearsheet, reconciled against `metrics.py`'s own
figures. `metrics.py` is the source of truth; any divergence beyond tolerance is reported, not
silently absorbed.
""")

code("""
rep_oos_equity = oos_equity_curves[(REP_INSTRUMENT, REP_TIMEFRAME)]
rep_net_sharpe = metrics_result.verdicts.loc[
    (metrics_result.verdicts["instrument"] == REP_INSTRUMENT)
    & (metrics_result.verdicts["timeframe"] == REP_TIMEFRAME),
    "oos_net_sharpe",
].iloc[0]

reconciliation = metrics.reconcile_tearsheet(rep_oos_equity, rep_net_sharpe, config)
display(pd.DataFrame([reconciliation]))
tearsheet_path = metrics.build_tearsheet(rep_oos_equity, config, paths, REP_INSTRUMENT, REP_TIMEFRAME)
print("Tearsheet written to:", tearsheet_path)
""")

nb["cells"] = cells
nb["metadata"] = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3"},
}

out_path = Path(__file__).resolve().parent / "research_report.ipynb"
out_path.parent.mkdir(parents=True, exist_ok=True)
nbf.write(nb, out_path)
print("wrote", out_path, "with", len(cells), "cells")
