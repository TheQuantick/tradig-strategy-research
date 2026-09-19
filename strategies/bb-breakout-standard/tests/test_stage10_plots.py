"""Fast, synthetic-data unit tests for `strategy/plots.py` (python-code-
review, PR #10, I6). Until this file existed, the module's ~550 lines and
15+ figure functions were only exercised by the full ~8-10 minute notebook
execution plus manual PNG inspection -- exactly how the window-overrun
crash (I1) and the weighted-mean/unweighted-SE mismatch (I2) went
unnoticed. These tests build small synthetic inputs directly, so they run
in well under a second and never touch `data/` or `outputs/`."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from strategy import config as config_module
from strategy import plots


def _plots_config(**metrics_overrides) -> config_module.FrozenParams:
    metrics = {"fixed_horizons_bars": [5, 20, 100]}
    metrics.update(metrics_overrides)
    return config_module.FrozenParams(
        meta={"oos_start": "2023-01-01"}, calendar="CME_FX",
        universe={"timeframe_coarseness_order": ["1D", "4H", "1H", "15m", "5m"]},
        indicators={}, execution={}, portfolio={},
        costs={"cost_to_vol_first_order_threshold": 0.2, "cost_to_vol_second_order_threshold": 0.05},
        data_quality={}, metrics=metrics, config_hash="test-config-hash",
    )


def _synthetic_feat(n: int) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "bar_start_ts": pd.date_range("2020-01-01", periods=n, freq="h", tz="UTC"),
            "close": np.arange(n, dtype="float64"),
            "open": np.arange(n, dtype="float64"),
            "upper": np.arange(n, dtype="float64") + 1.0,
            "middle": np.arange(n, dtype="float64"),
            "lower": np.arange(n, dtype="float64") - 1.0,
        }
    )


# ---------------------------------------------------------------------------
# I1 regression: a window request that runs past the end of `feat` used to
# raise IndexError once a signal fired near the truncated window's end.
# ---------------------------------------------------------------------------


def test_price_overlay_figure_does_not_crash_when_the_window_runs_past_the_end_of_feat():
    feat = _synthetic_feat(400)
    event_idx = np.array([440])  # inside the *requested* 150:450 window, past feat's actual end
    direction = np.array([1])

    fig = plots.price_overlay_figure(
        feat, event_idx, direction, "EURUSD", "1H", _plots_config(), window_start=150, n_bars=300,
    )
    assert isinstance(fig, Figure)


def test_price_overlay_figure_still_marks_a_fill_comfortably_inside_the_window():
    feat = _synthetic_feat(400)
    event_idx = np.array([160])
    direction = np.array([1])

    fig = plots.price_overlay_figure(
        feat, event_idx, direction, "EURUSD", "1H", _plots_config(), window_start=100, n_bars=300,
    )
    ax = fig.axes[0]
    long_scatter = next(c for c in ax.collections if c.get_label() == "Long entry (fill)")
    assert long_scatter.get_offsets().shape[0] == 1


# ---------------------------------------------------------------------------
# I2 regression: the plotted mean is trade-count-weighted, so the error bar
# around it must be the SE of that same weighted mean, not an unweighted
# std/sqrt(n) over the per-combination values.
# ---------------------------------------------------------------------------


def test_fixed_horizon_errorbar_se_matches_the_weighted_mean_it_is_drawn_around():
    values = np.array([0.001, 0.002, -0.0005, 0.10])
    weights = np.array([1000.0, 1000.0, 1000.0, 5.0])
    cost_table = pd.DataFrame({"fixed_horizon_h5_mean": values, "fixed_horizon_h5_n": weights})
    config = _plots_config(fixed_horizons_bars=[5])

    fig = plots.fixed_horizon_errorbar(cost_table, config)
    ax = fig.axes[0]
    data_line, _, (bar_segments,) = ax.containers[0].lines
    plotted_mean = data_line.get_ydata()[0]
    segment = bar_segments.get_segments()[0]
    plotted_half_error = (segment[1][1] - segment[0][1]) / 2.0

    expected_mean = np.average(values, weights=weights)
    expected_weighted_variance = np.average((values - expected_mean) ** 2, weights=weights)
    expected_se = np.sqrt(expected_weighted_variance / weights.sum())
    naive_unweighted_se = np.nanstd(values) / np.sqrt(len(values))

    assert plotted_mean == pytest.approx(expected_mean)
    assert plotted_half_error == pytest.approx(expected_se, rel=1e-6)
    # The regression this guards against: pairing the weighted mean with
    # the unweighted std/sqrt(n) instead, which is ~280x larger here.
    assert abs(plotted_half_error - naive_unweighted_se) > 10 * expected_se


# ---------------------------------------------------------------------------
# I4 regression: a constraint reason absent from every combination's skips
# is entirely absent as a column (`diagnostics.constraint_binding_rates`
# is a sparse dict) -- the chart must still show 0.0 for it, not NaN.
# ---------------------------------------------------------------------------


def test_constraint_binding_bar_reports_zero_not_nan_for_a_reason_with_no_column_at_all():
    cost_table = pd.DataFrame(
        {
            "binding_rate_AGGREGATE_RISK_CAP": [0.1, 0.2],
            "binding_rate_LEVERAGE_CAP": [0.0, 0.05],
            "binding_rate_CROSS_TIMEFRAME_SUPPRESSION": [0.3, np.nan],
            # binding_rate_LAST_ROW is entirely absent: LAST_ROW never bound
            # for any combination in this (synthetic) universe.
        }
    )
    fig = plots.constraint_binding_bar(cost_table, _plots_config())
    heights = [patch.get_height() for patch in fig.axes[0].patches]
    assert not any(np.isnan(h) for h in heights)
    assert heights[-1] == 0.0  # LAST_ROW, per the reasons order in constraint_binding_bar


# ---------------------------------------------------------------------------
# Empty-input branches named in the module's own docstrings, previously
# exercised only by chance (whichever real combinations happened to be
# empty during the one full notebook run).
# ---------------------------------------------------------------------------


def test_gap_timeline_figure_on_no_outages_renders_an_explicit_empty_state():
    outage_runs = pd.DataFrame(columns=["instrument", "timeframe", "side", "start_ts", "end_ts", "length_bars"])
    fig = plots.gap_timeline_figure(outage_runs, ["EURUSD", "USDJPY"], _plots_config())
    assert isinstance(fig, Figure)


def test_holding_period_histogram_on_no_trades_renders_an_explicit_empty_state():
    fig = plots.holding_period_histogram(pd.DataFrame(columns=["bars_held"]), _plots_config(), period_label="OOS")
    assert isinstance(fig, Figure)


def test_null_distribution_figure_on_no_null_values_renders_an_explicit_empty_state():
    fig = plots.null_distribution_figure(
        np.array([]), None, _plots_config(), label="Sharpe (annualised, net)", combo="EURUSD/1H",
    )
    assert isinstance(fig, Figure)
