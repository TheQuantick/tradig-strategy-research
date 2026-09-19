"""Stage 11: every figure the notebook renders, as a function returning a
`matplotlib.Figure` -- never plotted inline in the notebook itself (brief
Stage 11.1: "no strategy logic in the notebook", and a figure is part of
that boundary the same way a metric is). See specs/research-notebook/spec.md.

Charting conventions applied uniformly (design.md / research-notebook spec):
log vertical axis for every equity curve, a fixed colour per instrument
consistent across every figure (`instrument_colors`), an explicitly drawn
IS/OOS boundary on every time-series chart whose x-axis actually spans it
(`_mark_is_oos_boundary` is a no-op otherwise), explicit zero lines, units
on every axis, no dual-axis charts, and the configuration hash in every
caption (`_caption`) -- a chart whose hash does not match the configuration
on disk is stale.

Every function here takes `config: FrozenParams` and returns a `Figure`
with the caption already attached; `save_figure` is the only place that
writes to `outputs/figures/`, so a caller never has to remember the naming
convention.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # brief Stage 11.1: headless backend, set before pyplot is ever imported

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from strategy.config import FrozenParams
from strategy.paths import Paths

_PALETTE = plt.get_cmap("tab20").colors


def instrument_colors(instruments: list[str]) -> dict[str, str]:
    """One colour per instrument, assigned by sorted name so the mapping is
    identical however a caller enumerates the universe, and stable across
    every figure in the notebook (the research-notebook spec's own
    "instrument colours are stable across figures" scenario)."""
    ordered = sorted(instruments)
    return {instrument: _PALETTE[i % len(_PALETTE)] for i, instrument in enumerate(ordered)}


_TIMEFRAME_LINESTYLES = {"1D": "-", "4H": "--", "1H": "-.", "15m": ":", "5m": (0, (1, 1))}


def _caption(config: FrozenParams) -> str:
    return f"config_hash={config.config_hash[:12]}"


def _add_caption(fig: Figure, config: FrozenParams) -> None:
    fig.text(0.01, 0.01, _caption(config), fontsize=7, color="0.5", ha="left", va="bottom")


def _mark_is_oos_boundary(ax, config: FrozenParams) -> None:
    """Vertical line at the frozen OOS start date -- drawn only when it
    actually falls inside the axis' current x-range, since a chart scoped
    to one side of the boundary (an IS-only or OOS-only equity curve) has
    nothing to mark. Applied unconditionally by every time-series figure
    below so the decision of whether it is relevant is never made twice."""
    boundary = pd.Timestamp(config.meta["oos_start"], tz="UTC")
    xmin, xmax = ax.get_xlim()
    boundary_num = mdates.date2num(boundary)
    if xmin <= boundary_num <= xmax:
        ax.axvline(boundary_num, color="0.3", linestyle="--", linewidth=1.0, label="OOS start")


def save_figure(fig: Figure, name: str, paths: Paths) -> Path:
    """The only place a figure is written to `outputs/figures/` -- the
    research-notebook spec's "a figure exists on disk for every figure in
    the notebook" scenario."""
    paths.outputs_figures.mkdir(parents=True, exist_ok=True)
    out_path = paths.outputs_figures / f"{name}.png"
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    return out_path


# ---------------------------------------------------------------------------
# Section 1: data quality.
# ---------------------------------------------------------------------------


def gap_timeline_figure(outage_runs: pd.DataFrame, instruments: list[str], config: FrozenParams) -> Figure:
    """One horizontal segment per genuine-outage run (the only defect class
    Stage 1 individually localises; scheduled/holiday/thin-liquidity gaps
    are expected and only counted, not plotted -- see
    `quality.QualityReport.outage_runs`'s own docstring), one row per
    instrument, coloured red so a defect is unmistakable against an
    otherwise-empty timeline. An empty `outage_runs` -- the expected
    outcome once Stage 1 has passed -- renders as a clean, explicitly
    annotated empty timeline, not a blank figure a reader might mistake
    for a rendering failure."""
    colors = instrument_colors(instruments)
    fig, ax = plt.subplots(figsize=(11, 0.4 * len(instruments) + 1.5))
    order = sorted(instruments)
    y_pos = {instrument: i for i, instrument in enumerate(order)}

    if outage_runs.empty:
        ax.text(
            0.5, 0.5, "No genuine-outage defects found across the universe",
            transform=ax.transAxes, ha="center", va="center", fontsize=11, color="0.3",
        )
    else:
        for _, row in outage_runs.iterrows():
            start = mdates.date2num(pd.Timestamp(row["start_ts"]))
            end = mdates.date2num(pd.Timestamp(row["end_ts"]))
            ax.barh(
                y_pos[row["instrument"]], width=max(end - start, 0.5), left=start,
                height=0.6, color="crimson",
            )
        ax.xaxis_date()

    ax.set_yticks(list(y_pos.values()))
    ax.set_yticklabels(list(y_pos.keys()))
    ax.set_xlabel("Date (UTC)")
    ax.set_title("Section 1 -- Genuine-outage gap timeline (defect class only)")
    if not outage_runs.empty:
        _mark_is_oos_boundary(ax, config)
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Section 2: feature and signal sanity.
# ---------------------------------------------------------------------------


def price_overlay_figure(
    feat: pd.DataFrame,
    event_idx: np.ndarray,
    direction: np.ndarray,
    instrument: str,
    timeframe: str,
    config: FrozenParams,
    *,
    window_start: int,
    n_bars: int = 300,
) -> Figure:
    """Close price with the Bollinger bands overlaid and entry markers, over
    `n_bars` bars starting at `window_start` -- the research-notebook
    spec's "single most effective check that the signal logic does what
    the specification's prose describes". Long entries as green up-
    triangles, short entries as red down-triangles; only events whose
    fill bar (`event_idx + 1`) falls inside the window are marked, since a
    signal firing on the window's own last bar has no fill bar to show.
    `n_bars` is clamped to what `feat` actually has left from
    `window_start`, so a window requested near the end of the data can
    never leave `fill_idx` pointing past `feat`'s last row."""
    n_bars = min(n_bars, len(feat) - window_start)
    window = feat.iloc[window_start : window_start + n_bars]
    x = mdates.date2num(pd.DatetimeIndex(window["bar_start_ts"]))

    fig, ax = plt.subplots(figsize=(13, 5))
    ax.plot(x, window["close"], color="black", linewidth=0.9, label="Close (bid)")
    ax.plot(x, window["upper"], color="tab:blue", linewidth=0.8, linestyle="--", label="Upper band")
    ax.plot(x, window["middle"], color="tab:gray", linewidth=0.8, linestyle=":", label="Middle band")
    ax.plot(x, window["lower"], color="tab:blue", linewidth=0.8, linestyle="--", label="Lower band")

    in_window = (event_idx >= window_start) & (event_idx < window_start + n_bars - 1)
    fill_idx = event_idx[in_window] + 1
    fill_x = mdates.date2num(pd.DatetimeIndex(feat["bar_start_ts"].to_numpy()[fill_idx]))
    fill_y = feat["open"].to_numpy()[fill_idx]
    is_long = direction[in_window] == 1
    ax.scatter(fill_x[is_long], fill_y[is_long], marker="^", color="green", s=70, zorder=5, label="Long entry (fill)")
    ax.scatter(fill_x[~is_long], fill_y[~is_long], marker="v", color="red", s=70, zorder=5, label="Short entry (fill)")

    ax.xaxis_date()
    ax.set_xlabel("Date (UTC)")
    ax.set_ylabel(f"{instrument} price")
    ax.set_title(f"Section 2 -- {instrument}/{timeframe}: bands and entry fills over {n_bars} bars")
    _mark_is_oos_boundary(ax, config)
    ax.legend(loc="upper left", fontsize=8, ncol=3)
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Section 3: cost model.
# ---------------------------------------------------------------------------


def spread_distribution_figure(cost_table: pd.DataFrame, config: FrozenParams) -> Figure:
    """Median empirical half-spread (return units) per instrument, one box
    per instrument pooling its five timeframes -- "measured spread
    distributions" (research-notebook spec Section 3)."""
    colors = instrument_colors(sorted(cost_table["instrument"].unique()))
    fig, ax = plt.subplots(figsize=(11, 5))
    order = sorted(cost_table["instrument"].unique())
    data = [cost_table.loc[cost_table["instrument"] == i, "spread_return_units_median"].dropna() for i in order]
    bp = ax.boxplot(data, tick_labels=order, patch_artist=True)
    for patch, instrument in zip(bp["boxes"], order):
        patch.set_facecolor(colors[instrument])
    ax.set_ylabel("Median half-spread (return units)")
    ax.set_xlabel("Instrument")
    ax.axhline(0.0, color="0.6", linewidth=0.8)
    ax.set_title("Section 3 -- Empirical spread distribution by instrument (across all 5 timeframes)")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def cost_to_vol_heatmap(cost_table: pd.DataFrame, config: FrozenParams) -> Figure:
    """`C/sigma(T)` per (instrument, timeframe), with the first-order and
    second-order regime boundaries marked on the colour bar -- "the
    `C/sigma(T)` heatmap with regime boundaries marked" (research-notebook
    spec Section 3)."""
    instruments = sorted(cost_table["instrument"].unique())
    timeframes = sorted(
        cost_table["timeframe"].unique(),
        key=lambda tf: list(config.universe["timeframe_coarseness_order"]).index(tf),
    )
    grid = cost_table.pivot(index="instrument", columns="timeframe", values="cost_to_vol_ratio")
    grid = grid.reindex(index=instruments, columns=timeframes)

    fig, ax = plt.subplots(figsize=(8, 7))
    im = ax.imshow(grid.to_numpy(dtype="float64"), cmap="RdYlGn_r", aspect="auto")
    ax.set_xticks(range(len(timeframes)))
    ax.set_xticklabels(timeframes)
    ax.set_yticks(range(len(instruments)))
    ax.set_yticklabels(instruments)
    for i in range(len(instruments)):
        for j in range(len(timeframes)):
            value = grid.to_numpy()[i, j]
            if np.isfinite(value):
                ax.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=7, color="black")
    cbar = fig.colorbar(im, ax=ax, label="C / sigma(T)  [dimensionless]")
    first = float(config.costs["cost_to_vol_first_order_threshold"])
    second = float(config.costs["cost_to_vol_second_order_threshold"])
    cbar.ax.axhline(first, color="black", linewidth=1.2)
    cbar.ax.axhline(second, color="black", linewidth=1.2, linestyle="--")
    ax.set_title("Section 3 -- Cost-to-volatility ratio (solid line: first-order; dashed: second-order)")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Sections 4/5: IS and OOS results.
# ---------------------------------------------------------------------------


def equity_curves_grid(
    equity_by_combo: dict[tuple[str, str], pd.Series], instruments: list[str], config: FrozenParams, *, period: str
) -> Figure:
    """One subplot per instrument, every timeframe overlaid on it (fixed
    linestyle per timeframe, `_TIMEFRAME_LINESTYLES`) in that instrument's
    own colour -- "log-axis equity curves" per combination, without
    needing sixty separate figures. Log vertical axis throughout (research-
    notebook spec's own charting convention)."""
    colors = instrument_colors(instruments)
    order = sorted(instruments)
    ncols = 3
    nrows = -(-len(order) // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(15, 3.2 * nrows), squeeze=False)

    for idx, instrument in enumerate(order):
        ax = axes[idx // ncols][idx % ncols]
        for (inst, timeframe), equity in equity_by_combo.items():
            if inst != instrument or equity is None or equity.empty:
                continue
            ax.plot(
                equity.index, equity.to_numpy(), color=colors[instrument],
                linestyle=_TIMEFRAME_LINESTYLES.get(timeframe, "-"), linewidth=1.0, label=timeframe,
            )
        ax.set_yscale("log")
        ax.set_title(instrument, fontsize=10)
        ax.set_ylabel("Equity (account ccy, log)")
        _mark_is_oos_boundary(ax, config)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=6, loc="upper left")

    for idx in range(len(order), nrows * ncols):
        axes[idx // ncols][idx % ncols].axis("off")

    fig.suptitle(f"Section {'4' if period == 'IS' else '5'} -- {period} equity curves by instrument")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def underwater_plot_grid(
    equity_by_combo: dict[tuple[str, str], pd.Series], instruments: list[str], config: FrozenParams, *, period: str
) -> Figure:
    """Drawdown (%) from the running peak, same grid layout and colour/
    linestyle convention as `equity_curves_grid` -- the "underwater plot"
    the research-notebook spec names beside every equity curve."""
    colors = instrument_colors(instruments)
    order = sorted(instruments)
    ncols = 3
    nrows = -(-len(order) // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(15, 3.2 * nrows), squeeze=False)

    for idx, instrument in enumerate(order):
        ax = axes[idx // ncols][idx % ncols]
        for (inst, timeframe), equity in equity_by_combo.items():
            if inst != instrument or equity is None or equity.empty:
                continue
            drawdown = equity / equity.cummax() - 1.0
            ax.plot(
                drawdown.index, drawdown.to_numpy() * 100.0, color=colors[instrument],
                linestyle=_TIMEFRAME_LINESTYLES.get(timeframe, "-"), linewidth=1.0, label=timeframe,
            )
        ax.axhline(0.0, color="0.6", linewidth=0.8)
        ax.set_title(instrument, fontsize=10)
        ax.set_ylabel("Drawdown (%)")
        _mark_is_oos_boundary(ax, config)
        if ax.get_legend_handles_labels()[0]:
            ax.legend(fontsize=6, loc="lower left")

    for idx in range(len(order), nrows * ncols):
        axes[idx // ncols][idx % ncols].axis("off")

    fig.suptitle(f"Section {'4' if period == 'IS' else '5'} -- {period} underwater (drawdown) plots by instrument")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def sharpe_heatmap(performance: pd.DataFrame, config: FrozenParams, *, period: str, net: bool = True) -> Figure:
    """Instrument x timeframe heatmap of Sharpe (net by default, gross and
    net "always labelled" per the brief). `None` cells (undefined Sharpe on
    too short or too degenerate an equity curve) render blank, not zero."""
    column = "sharpe_net" if net else "sharpe_gross"
    subset = performance[performance["period"] == period]
    instruments = sorted(subset["instrument"].unique())
    timeframes = sorted(
        subset["timeframe"].unique(),
        key=lambda tf: list(config.universe["timeframe_coarseness_order"]).index(tf),
    )
    grid = subset.pivot(index="instrument", columns="timeframe", values=column)
    grid = grid.reindex(index=instruments, columns=timeframes)

    fig, ax = plt.subplots(figsize=(8, 7))
    values = grid.to_numpy(dtype="float64")
    limit = np.nanmax(np.abs(values)) if np.isfinite(values).any() else 1.0
    im = ax.imshow(values, cmap="RdYlGn", aspect="auto", vmin=-limit, vmax=limit)
    ax.set_xticks(range(len(timeframes)))
    ax.set_xticklabels(timeframes)
    ax.set_yticks(range(len(instruments)))
    ax.set_yticklabels(instruments)
    for i in range(len(instruments)):
        for j in range(len(timeframes)):
            value = values[i, j]
            if np.isfinite(value):
                ax.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=7, color="black")
    fig.colorbar(im, ax=ax, label=f"Sharpe ({'net' if net else 'gross'}, dimensionless, annualised)")
    ax.set_title(f"Section {'4' if period == 'IS' else '5'} -- {period} Sharpe ({'net' if net else 'gross'})")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Section 6: diagnostics.
# ---------------------------------------------------------------------------


def exit_reason_stacked_bar(diagnostics_table: pd.DataFrame, config: FrozenParams, *, period: str) -> Figure:
    """Exit-reason composition per combination, stacked to 100% -- the
    binding-rate diagnostic Section 10 mandates, shown per combination
    rather than pooled so a reader can see which combinations lean on
    which barrier."""
    subset = diagnostics_table[diagnostics_table["period"] == period].copy()
    subset["combo"] = subset["instrument"] + "/" + subset["timeframe"]
    reasons = ["CONDITIONAL", "STOP", "TIME", "END_OF_DATA"]
    reason_colors = {"CONDITIONAL": "tab:blue", "STOP": "tab:red", "TIME": "tab:orange", "END_OF_DATA": "0.6"}

    fig, ax = plt.subplots(figsize=(14, 6))
    bottoms = np.zeros(len(subset))
    x = np.arange(len(subset))
    for reason in reasons:
        heights = subset["exit_reason_binding_rate"].apply(
            lambda d, r=reason: (d or {}).get(r, 0.0)
        ).to_numpy(dtype="float64")
        ax.bar(x, heights, bottom=bottoms, color=reason_colors[reason], label=reason, width=0.8)
        bottoms += heights
    ax.set_xticks(x)
    ax.set_xticklabels(subset["combo"], rotation=90, fontsize=6)
    ax.set_ylabel("Share of exits")
    ax.set_ylim(0, 1.05)
    ax.legend(loc="upper right", fontsize=8)
    ax.set_title(f"Section 6 -- {period} exit-reason composition per combination")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def holding_period_histogram(trades: pd.DataFrame, config: FrozenParams, *, period_label: str) -> Figure:
    """Distribution of `bars_held` across all realised trades in the given
    period, pooled across combinations."""
    fig, ax = plt.subplots(figsize=(9, 5))
    if trades.empty:
        ax.text(0.5, 0.5, "No trades in this period", transform=ax.transAxes, ha="center", va="center")
    else:
        ax.hist(trades["bars_held"], bins=50, color="tab:blue", edgecolor="black", linewidth=0.3)
        median = trades["bars_held"].median()
        ax.axvline(median, color="crimson", linewidth=1.2, label=f"median = {median:.0f} bars")
        ax.legend()
    ax.set_xlabel("Holding period (signal-timeframe bars)")
    ax.set_ylabel("Trade count")
    ax.set_title(f"Section 6 -- {period_label} holding-period distribution")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def fired_vs_traded_bar(cost_table: pd.DataFrame, config: FrozenParams) -> Figure:
    """Signals fired vs. signals traded per combination -- Section 2/10's
    population-gap diagnostic, made visible rather than assumed small."""
    subset = cost_table.copy()
    subset["combo"] = subset["instrument"] + "/" + subset["timeframe"]
    subset = subset.sort_values("events_fired", ascending=False)
    fig, ax = plt.subplots(figsize=(14, 6))
    x = np.arange(len(subset))
    ax.bar(x, subset["events_fired"], color="0.75", label="Events fired (ungated)", width=0.8)
    ax.bar(x, subset["events_traded"], color="tab:blue", label="Events traded (gated)", width=0.6)
    ax.set_xticks(x)
    ax.set_xticklabels(subset["combo"], rotation=90, fontsize=6)
    ax.set_ylabel("Event count")
    ax.legend()
    ax.set_title("Section 6 -- Signals fired vs. traded per combination (whole window)")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def fixed_horizon_errorbar(cost_table: pd.DataFrame, config: FrozenParams) -> Figure:
    """Mean direction-adjusted return at each fixed horizon `h`, pooled
    (trade-count-weighted mean across combinations) with the standard
    error *of that same weighted mean* -- Section 2's diagnostic isolating
    the entry signal from the exit machinery, "reported alongside, never
    instead of, the realised-trade result". The SE uses the weighted
    variance around the weighted mean (not a plain unweighted std/sqrt(n)),
    since pairing a weighted mean with an unweighted SE would describe two
    different estimators on the same error bar (python-code-review, PR
    #10, I2)."""
    horizons = [int(h) for h in config.metrics["fixed_horizons_bars"]]
    means, ses = [], []
    for h in horizons:
        col_mean = f"fixed_horizon_h{h}_mean"
        col_n = f"fixed_horizon_h{h}_n"
        weights = cost_table[col_n].to_numpy(dtype="float64")
        values = cost_table[col_mean].to_numpy(dtype="float64")
        valid = np.isfinite(values) & (weights > 0)
        if valid.sum() > 1:
            pooled_mean = float(np.average(values[valid], weights=weights[valid]))
            weighted_variance = float(np.average((values[valid] - pooled_mean) ** 2, weights=weights[valid]))
            pooled_se = float(np.sqrt(weighted_variance / weights[valid].sum()))
        elif valid.any():
            pooled_mean = float(values[valid][0])
            pooled_se = float("nan")
        else:
            pooled_mean = float("nan")
            pooled_se = float("nan")
        means.append(pooled_mean)
        ses.append(pooled_se)

    fig, ax = plt.subplots(figsize=(7, 5))
    ax.errorbar(horizons, means, yerr=ses, fmt="o-", color="tab:blue", capsize=4)
    ax.axhline(0.0, color="0.6", linewidth=0.8)
    ax.set_xlabel("Fixed horizon h (bars)")
    ax.set_ylabel("Mean direction-adjusted return (fraction)")
    ax.set_title("Section 6 -- Fixed-horizon signal test (cross-combination weighted mean +/- SE)")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def quantisation_drag_histogram(diagnostics_table: pd.DataFrame, config: FrozenParams, *, period: str) -> Figure:
    subset = diagnostics_table[diagnostics_table["period"] == period]
    fig, ax = plt.subplots(figsize=(9, 5))
    values = subset["quantisation_drag_mean"].dropna()
    if values.empty:
        ax.text(0.5, 0.5, "No combinations with trades in this period", transform=ax.transAxes, ha="center", va="center")
    else:
        ax.hist(values, bins=30, color="tab:purple", edgecolor="black", linewidth=0.3)
    ax.set_xlabel("Mean quantisation drag per combination (account ccy)")
    ax.set_ylabel("Combination count")
    ax.set_title(f"Section 6 -- {period} quantisation-drag distribution")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def constraint_binding_bar(cost_table: pd.DataFrame, config: FrozenParams) -> Figure:
    """Mean skip rate per portfolio constraint, pooled across all 60
    combinations -- kept separable (leverage, aggregate risk, cross-
    timeframe suppression, last-row) so no single figure conflates three
    different rules."""
    reasons = ["AGGREGATE_RISK_CAP", "LEVERAGE_CAP", "CROSS_TIMEFRAME_SUPPRESSION", "LAST_ROW"]
    # A reason absent from every combination's skips never becomes a column
    # at all (`diagnostics.constraint_binding_rates` is a sparse dict), so
    # the fallback must be an explicit 0.0, not an empty Series whose
    # .mean() is NaN (python-code-review, PR #10, I4).
    means = [
        cost_table[f"binding_rate_{r}"].fillna(0.0).mean() if f"binding_rate_{r}" in cost_table.columns else 0.0
        for r in reasons
    ]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bar(range(len(reasons)), means, color=["tab:red", "tab:orange", "tab:blue", "0.6"])
    ax.set_ylabel("Mean skip rate across 60 combinations")
    ax.set_xticks(range(len(reasons)))
    ax.set_xticklabels(reasons, rotation=20, ha="right")
    ax.set_title("Section 6 -- Portfolio-constraint binding rates")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


def concurrency_distribution_figure(concurrency: dict, config: FrozenParams) -> Figure:
    """The distribution of the number of positions open at once, across the
    whole accepted trade set -- Stage 8.2's diagnostic ("a flat aggregate
    cap does not by itself prevent concentration")."""
    dist = concurrency.get("distribution", {})
    fig, ax = plt.subplots(figsize=(8, 5))
    if not dist:
        ax.text(0.5, 0.5, "No accepted trades", transform=ax.transAxes, ha="center", va="center")
    else:
        keys = sorted(int(k) for k in dist)
        values = [dist[k] for k in keys]
        ax.bar(keys, values, color="teal")
        ax.axvline(concurrency.get("mean_concurrent", 0.0), color="crimson", linestyle="--", label="mean")
        ax.legend()
    ax.set_xlabel("Number of simultaneously open positions")
    ax.set_ylabel("Fraction of time")
    ax.set_title(f"Section 6 -- Concurrency distribution (max observed: {concurrency.get('max_concurrent', 0)})")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Section 7: statistical evaluation.
# ---------------------------------------------------------------------------


def null_distribution_figure(
    null_values: np.ndarray, realized_value: float | None, config: FrozenParams, *, label: str, combo: str
) -> Figure:
    """Histogram of one combination's conditioned-null distribution
    (Sharpe or log-R^2) with the realised statistic marked -- Section 10's
    "null distribution with the realised statistic marked"."""
    fig, ax = plt.subplots(figsize=(8, 5))
    if null_values.size == 0:
        ax.text(0.5, 0.5, "No null distribution available", transform=ax.transAxes, ha="center", va="center")
    else:
        ax.hist(null_values, bins=40, color="0.7", edgecolor="black", linewidth=0.3, label="Null (direction-randomised)")
        ax.axvline(0.0, color="0.4", linewidth=0.8, linestyle=":")
        if realized_value is not None and np.isfinite(realized_value):
            ax.axvline(realized_value, color="crimson", linewidth=1.5, label=f"Realised = {realized_value:.3f}")
        ax.legend()
    ax.set_xlabel(label)
    ax.set_ylabel("Draw count")
    ax.set_title(f"Section 7 -- {combo}: {label} vs. conditioned null")
    _add_caption(fig, config)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Appendix: tearsheet reconciliation is a table, not a figure -- see the
# notebook's own Appendix cell, which renders `metrics.reconcile_tearsheet`'s
# output directly.
# ---------------------------------------------------------------------------
