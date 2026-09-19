"""Stage 9 acceptance tests (tasks.md section 9). `metrics.py`/`diagnostics.py`
are exercised directly against hand-built trade-log fixtures, in the same
style `test_stage8_portfolio.py` uses for `portfolio.py` -- except for the
look-ahead injection test (E7), which routes through the real Stage 2/3
pipeline on a synthetic price series, since that test's whole point is
sensitivity to which bar supplies which value, and a hand-built `SignalSet`
fixture cannot stand in for the pipeline that actually reads bars.
"""

from __future__ import annotations

import dataclasses
import math
import subprocess
import sys
from unittest import mock

import numpy as np
import pandas as pd
import pytest

from strategy import config as config_module
from strategy import diagnostics, execution, exits, features, metrics
from strategy import paths as paths_module
from strategy import portfolio as portfolio_module
from strategy import signals

PROJECT_ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]


def _real_config() -> config_module.FrozenParams:
    return config_module.load(paths_module.resolve(PROJECT_ROOT))


def _metrics_config(**overrides) -> config_module.FrozenParams:
    defaults = dict(
        equity_sampling="daily",
        calendar_year_basis_days=365.25,
        sharpe_annualisation_bars_per_year=252,
        risk_free_rate=0.0,
        monte_carlo_draws=200,
        base_seed=20260909,
        bonferroni_family_size=60,
        alpha_family=0.05,
        min_oos_trades=30,
        fixed_horizons_bars=[5, 20, 100],
    )
    defaults.update(overrides)
    return config_module.FrozenParams(
        meta={}, calendar="CME_FX", universe={}, indicators={}, execution={},
        portfolio={}, costs={
            "cost_to_vol_first_order_threshold": 0.2,
            "cost_to_vol_second_order_threshold": 0.05,
            "slippage_sweep_pips": [0.0, 0.1, 0.2, 0.5],
        },
        data_quality={}, metrics=defaults, config_hash="test-config-hash",
    )


def _cost_inputs(**overrides) -> metrics.CostInputs:
    defaults = dict(
        spread_return_units=0.0002, spread_return_units_median=0.0002,
        spread_return_units_mean=0.0002, commission_return_units=35e-6,
        slippage_pips=0.2, pip_size=0.0001,
    )
    defaults.update(overrides)
    return metrics.CostInputs(**defaults)


# ---------------------------------------------------------------------------
# Test (C5): total realised cost equals turnover x unit cost to 1e-8.
# ---------------------------------------------------------------------------


def test_cost_reconciliation_exact_by_construction():
    cost_inputs = _cost_inputs()
    trades = pd.DataFrame(
        {
            "instrument": ["EURUSD", "EURUSD"], "timeframe": ["1H", "1H"], "side": [1, -1],
            "entry_px": [1.1000, 1.2000], "exit_px": [1.1050, 1.1960],
            "notional_account_ccy": [100_000.0, 50_000.0],
            "gross_pnl_account_ccy": [500.0, -200.0],
        }
    )
    out = metrics.add_cost_columns(trades, {("EURUSD", "1H"): cost_inputs})
    metrics.assert_cost_reconciliation(out)

    c_one_way_0 = cost_inputs.spread_return_units / 2.0 + cost_inputs.commission_return_units + (
        cost_inputs.slippage_pips * cost_inputs.pip_size / 1.1000
    )
    expected_total_cost_0 = 2.0 * 100_000.0 * c_one_way_0
    total_cost_0 = out.loc[0, "spread_cost"] + out.loc[0, "commission_cost"] + out.loc[0, "slippage_cost"]
    assert total_cost_0 == pytest.approx(expected_total_cost_0, abs=1e-8)
    assert out.loc[0, "net_pnl_account_ccy"] == pytest.approx(500.0 - total_cost_0)


def test_cost_reconciliation_detects_a_tampered_column():
    cost_inputs = _cost_inputs()
    trades = pd.DataFrame(
        {
            "instrument": ["EURUSD"], "timeframe": ["1H"], "side": [1],
            "entry_px": [1.1000], "exit_px": [1.1050],
            "notional_account_ccy": [100_000.0], "gross_pnl_account_ccy": [500.0],
        }
    )
    out = metrics.add_cost_columns(trades, {("EURUSD", "1H"): cost_inputs})
    out.loc[0, "spread_cost"] += 1.0  # tamper
    with pytest.raises(ValueError, match="cost reconciliation failed"):
        metrics.assert_cost_reconciliation(out)


def test_zero_notional_trade_gets_a_size_independent_return_not_nan():
    """Reproduces a real defect found running the full 60-combination
    universe: a signal whose Eq. (23) risk budget floors to zero units
    (observed once the shared portfolio equity has drawn down far enough)
    has `notional_account_ccy == 0` and `gross_pnl_account_ccy == 0`
    together. `gross_pnl / notional` is an indeterminate `0/0`; Eq. (5)'s
    own return definition -- `side * (exit_px/entry_px - 1)` -- is not, and
    does not depend on position size at all."""
    cost_inputs = _cost_inputs()
    trades = pd.DataFrame(
        {
            "instrument": ["EURUSD"], "timeframe": ["1H"], "side": [1],
            "entry_px": [1.1000], "exit_px": [1.1050],
            "notional_account_ccy": [0.0], "gross_pnl_account_ccy": [0.0],
        }
    )
    out = metrics.add_cost_columns(trades, {("EURUSD", "1H"): cost_inputs})
    assert not out["gross_return"].isna().any()
    assert not out["net_return"].isna().any()
    assert out.loc[0, "gross_return"] == pytest.approx(1.1050 / 1.1000 - 1.0)
    metrics.assert_cost_reconciliation(out)  # total cost is still 0 x c_one_way = 0


# ---------------------------------------------------------------------------
# Test: JPY pip size 0.01 in cost conversion; a 0.0001 variant is 100x wrong.
# ---------------------------------------------------------------------------


def test_jpy_pip_size_is_100x_the_majors_pip_size():
    entry_px = np.array([150.00])
    ci_jpy = _cost_inputs(spread_return_units=0.0, commission_return_units=0.0, slippage_pips=0.2, pip_size=0.01)
    ci_wrong = dataclasses.replace(ci_jpy, pip_size=0.0001)

    c_correct = metrics.one_way_cost(ci_jpy, entry_px)
    c_wrong = metrics.one_way_cost(ci_wrong, entry_px)

    assert c_correct[0] == pytest.approx(100.0 * c_wrong[0])


def test_slippage_sensitivity_sweep_covers_every_frozen_pip_value_and_orders_monotonically():
    config = _metrics_config()
    cost_inputs = _cost_inputs(spread_return_units=0.0, commission_return_units=0.0)
    sweep = metrics.slippage_sensitivity_sweep(cost_inputs, 1.1000, sigma_bar_value=0.001, median_holding_bars=10.0, config=config)

    keys = {f"cost_to_vol_ratio_slip_{p:.1f}" for p in config.costs["slippage_sweep_pips"]}
    assert keys <= set(sweep)
    ratios = [sweep[f"cost_to_vol_ratio_slip_{p:.1f}"] for p in config.costs["slippage_sweep_pips"]]
    assert ratios == sorted(ratios)  # more assumed slippage never lowers the ratio
    assert sweep["cost_regime_slip_0.0"] == metrics.REGIME_SECOND_ORDER  # zero cost, zero ratio


def test_slippage_sensitivity_sweep_on_nan_median_price_reports_nan_not_a_crash():
    config = _metrics_config()
    cost_inputs = _cost_inputs()
    sweep = metrics.slippage_sensitivity_sweep(cost_inputs, float("nan"), 0.001, 10.0, config)
    assert all(math.isnan(v) for k, v in sweep.items() if k.startswith("cost_to_vol_ratio_"))


# ---------------------------------------------------------------------------
# Test (E16): degenerate inputs -- a zero-signal combination yields an empty
# trade log and an INSUFFICIENT DATA verdict, no exception, no NaN division;
# a combination with no losing trades reports profit factor as undefined.
# ---------------------------------------------------------------------------


def test_zero_signal_combination_yields_insufficient_data_not_an_exception():
    empty = pd.DataFrame(columns=["net_pnl_account_ccy", "notional_account_ccy"])
    stats = metrics.trade_stats(empty)
    assert stats == {
        "trade_count": 0, "win_rate": None, "avg_win": None, "avg_loss": None,
        "profit_factor": None, "expectancy_account_ccy": None, "expectancy_return": None,
    }
    verdict = metrics.score_verdict(0, None, None, None, _metrics_config())
    assert verdict == metrics.VERDICT_INSUFFICIENT_DATA


def test_no_losing_trades_profit_factor_is_undefined_not_infinite():
    trades = pd.DataFrame(
        {"net_pnl_account_ccy": [100.0, 50.0, 25.0], "notional_account_ccy": [1_000.0, 1_000.0, 1_000.0]}
    )
    stats = metrics.trade_stats(trades)
    assert stats["trade_count"] == 3
    assert stats["win_rate"] == 1.0
    assert stats["profit_factor"] is None  # undefined, never inf
    assert stats["avg_loss"] is None


def test_score_verdict_pass_fail_and_insufficient_data_branches():
    config = _metrics_config(min_oos_trades=30, alpha_family=0.05, bonferroni_family_size=60)
    alpha = metrics.bonferroni_alpha(config)

    assert metrics.score_verdict(29, 1.0, alpha / 2, alpha / 2, config) == metrics.VERDICT_INSUFFICIENT_DATA
    assert metrics.score_verdict(30, 1.0, alpha / 2, alpha / 2, config) == metrics.VERDICT_PASS
    assert metrics.score_verdict(30, -0.5, alpha / 2, alpha / 2, config) == metrics.VERDICT_FAIL
    assert metrics.score_verdict(30, 1.0, alpha * 2, alpha / 2, config) == metrics.VERDICT_FAIL
    assert metrics.score_verdict(30, 1.0, alpha / 2, alpha * 2, config) == metrics.VERDICT_FAIL


# ---------------------------------------------------------------------------
# Equity curve, drawdown, annualised return stats, log-equity R^2/K-ratio.
# ---------------------------------------------------------------------------


def test_equity_curve_and_drawdown_on_a_hand_verified_two_trade_path():
    grid = pd.date_range("2024-01-01", periods=10, freq="1D", tz="UTC")
    trades = pd.DataFrame(
        {
            "exit_ts": [grid[2], grid[6]],
            "net_pnl_account_ccy": [-2_000.0, 3_000.0],  # dip to 8000, then up to 11000
        }
    )
    equity = metrics.equity_curve(trades, "net_pnl_account_ccy", 10_000.0, grid)
    assert equity.iloc[0] == 10_000.0
    assert equity.iloc[2] == 8_000.0
    assert equity.iloc[-1] == 11_000.0

    dd = metrics.drawdown_stats(equity)
    assert dd["mdd"] == pytest.approx(-0.2)  # 10000 -> 8000
    assert dd["mdd_duration_days"] == 2
    assert dd["recovery_days"] == 4  # trough at day index 2, recovers by day index 6


def test_mar_ratio_is_cagr_over_absolute_mdd():
    assert metrics.mar_ratio(0.10, -0.2) == pytest.approx(0.5)
    assert metrics.mar_ratio(None, -0.2) is None
    assert metrics.mar_ratio(0.10, None) is None
    assert metrics.mar_ratio(0.10, 0.0) is None


def test_equity_curve_on_empty_trades_is_flat_at_initial_equity():
    grid = pd.date_range("2024-01-01", periods=5, freq="1D", tz="UTC")
    equity = metrics.equity_curve(pd.DataFrame(columns=["net_pnl_account_ccy"]), "net_pnl_account_ccy", 5_000.0, grid)
    assert (equity == 5_000.0).all()


def test_equity_curves_by_combination_covers_the_whole_universe_and_splits_by_period():
    """`equity_curves_by_combination` is the notebook's own entry point for
    Section 4/5's equity-curve grids -- it must cover every configured
    combination (so the grid never silently drops one) and must route
    each trade into the correct period via `split_is_oos`."""
    real = _real_config()
    is_start = pd.Timestamp(real.meta["is_start"], tz="UTC") + pd.Timedelta(hours=1)
    oos_start = pd.Timestamp(real.meta["oos_start"], tz="UTC") + pd.Timedelta(hours=1)
    trades = pd.DataFrame(
        {
            "instrument": ["EURUSD", "EURUSD"], "timeframe": ["1H", "1H"],
            "entry_ts": [is_start, oos_start],
            "exit_ts": [is_start + pd.Timedelta(hours=5), oos_start + pd.Timedelta(hours=5)],
            "net_pnl_account_ccy": [1_000.0, -500.0],
        }
    )

    is_curves = metrics.equity_curves_by_combination(trades, real, "IS")
    oos_curves = metrics.equity_curves_by_combination(trades, real, "OOS")

    expected_combos = {(i, t) for i in real.universe["instruments"] for t in real.universe["timeframes"]}
    assert set(is_curves) == expected_combos
    assert set(oos_curves) == expected_combos

    initial_equity = float(real.portfolio["initial_equity_account_ccy"])
    assert is_curves[("EURUSD", "1H")].iloc[-1] == pytest.approx(initial_equity + 1_000.0)
    assert oos_curves[("EURUSD", "1H")].iloc[-1] == pytest.approx(initial_equity - 500.0)
    # A combination with no trades at all is still present, flat at the
    # starting equity -- never dropped from the grid.
    assert (is_curves[("USDJPY", "4H")] == initial_equity).all()


def test_annualised_return_stats_on_a_simple_doubling_equity_curve():
    config = _metrics_config()
    grid = pd.date_range("2024-01-01", periods=253, freq="1D", tz="UTC")  # ~1 year on the 252-basis
    equity = pd.Series(np.linspace(100_000.0, 200_000.0, len(grid)), index=grid)
    stats = metrics.annualised_return_stats(equity, config)
    assert stats["cagr"] is not None and stats["cagr"] > 0.5  # doubled in ~1 year
    assert stats["ann_vol"] is not None and stats["ann_vol"] > 0
    assert stats["sharpe"] is not None and stats["sharpe"] > 0


def test_annualised_return_stats_on_too_short_a_series_returns_none_not_nan():
    config = _metrics_config()
    equity = pd.Series([100_000.0], index=pd.date_range("2024-01-01", periods=1, tz="UTC"))
    stats = metrics.annualised_return_stats(equity, config)
    assert stats["cagr"] is None
    assert stats["sharpe"] is None


def test_log_equity_r2_is_near_one_on_a_smooth_exponential_path():
    grid = pd.date_range("2024-01-01", periods=100, freq="1D", tz="UTC")
    equity = pd.Series(100_000.0 * np.exp(np.linspace(0, 0.5, len(grid))), index=grid)
    result = metrics.log_equity_r2_and_k_ratio(equity)
    assert result["log_r2"] > 0.99
    assert result["k_ratio"] > 0


def test_log_equity_r2_on_a_flat_equity_path_is_none_not_nan_or_a_warning(recwarn):
    """A combination with zero (or exactly offsetting) trades in a period
    has a perfectly flat equity curve -- zero variance for an R^2 to
    explain. Reproduces a real defect found running the full 60-combination
    universe: statsmodels' own R^2 divides by the centred total sum of
    squares and emits a silent RuntimeWarning plus a garbage value rather
    than raising."""
    grid = pd.date_range("2024-01-01", periods=10, freq="1D", tz="UTC")
    equity = pd.Series(100_000.0, index=grid)
    result = metrics.log_equity_r2_and_k_ratio(equity)
    assert result == {"log_r2": None, "k_ratio": None}
    assert not any("divide by zero" in str(w.message) for w in recwarn.list)


# ---------------------------------------------------------------------------
# Statistical evaluation: SE(SR), Bonferroni, PSR/DSR.
# ---------------------------------------------------------------------------


def test_sharpe_standard_error_matches_eq29():
    assert metrics.sharpe_standard_error(4.0) == pytest.approx(0.5)
    assert math.isnan(metrics.sharpe_standard_error(0.0))


def test_bonferroni_alpha_matches_eq28():
    config = _metrics_config(alpha_family=0.05, bonferroni_family_size=60)
    assert metrics.bonferroni_alpha(config) == pytest.approx(0.05 / 60)


def test_probabilistic_sharpe_ratio_is_one_half_at_the_benchmark():
    psr = metrics.probabilistic_sharpe_ratio(observed_sr=0.0, benchmark_sr=0.0, n_obs=100, skew=0.0, excess_kurtosis=0.0)
    assert psr == pytest.approx(0.5)


def test_deflated_sharpe_ratio_is_never_above_the_zero_benchmark_psr():
    # A positive number of trials always raises the benchmark above zero
    # (Bailey & Lopez de Prado's expected-max-Sharpe-under-the-null is >= 0),
    # so the DSR can never exceed the PSR computed against a zero benchmark.
    estimates = np.array([0.1, -0.2, 0.3, -0.1, 0.05, 0.2])
    dsr = metrics.deflated_sharpe_ratio(0.4, estimates, n_obs=200, skew=0.0, excess_kurtosis=0.0)
    psr_at_zero = metrics.probabilistic_sharpe_ratio(0.4, 0.0, 200, 0.0, 0.0)
    assert dsr <= psr_at_zero + 1e-12


# ---------------------------------------------------------------------------
# Diagnostics: exit-reason binding, signals fired vs traded, holding period,
# flags, constraint binding, concurrency, correlation, look-ahead assertion.
# ---------------------------------------------------------------------------


def _diagnostics_trades() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "entry_ts": pd.to_datetime(
                ["2024-01-01T00:00Z", "2024-01-01T01:00Z", "2024-01-05T00:00Z"]
            ),
            "exit_ts": pd.to_datetime(
                ["2024-01-01T05:00Z", "2024-01-01T03:00Z", "2024-01-05T10:00Z"]
            ),
            "signal_ts": pd.to_datetime(
                ["2023-12-31T23:00Z", "2024-01-01T00:00Z", "2024-01-04T23:00Z"]
            ),
            "exit_reason": ["STOP", "CONDITIONAL", "CONDITIONAL"],
            "bars_held": [5, 2, 10],
            "intrabar_ambiguity_flag": [True, False, False],
            "gap_fill_applied": [True, False, False],
            "quantisation_drag": [1.0, 2.0, 3.0],
            "net_return": [0.01, -0.02, 0.015],
        }
    )


def test_exit_reason_binding_rate_and_signals_fired_vs_traded():
    trades = _diagnostics_trades()
    rates = diagnostics.exit_reason_binding_rate(trades)
    assert rates["CONDITIONAL"] == pytest.approx(2 / 3)
    assert rates["STOP"] == pytest.approx(1 / 3)

    ratio = diagnostics.signals_fired_vs_traded(events_fired=10, events_traded=3)
    assert ratio == {"events_fired": 10, "events_traded": 3, "ratio": 0.3}
    assert diagnostics.signals_fired_vs_traded(0, 0)["ratio"] is None


def test_holding_period_distribution_and_flag_diagnostics():
    trades = _diagnostics_trades()
    dist = diagnostics.holding_period_distribution(trades)
    assert dist["median_bars"] == 5.0
    assert dist["max_bars"] == 10.0
    assert diagnostics.intrabar_ambiguity_fraction(trades) == pytest.approx(1 / 3)
    assert diagnostics.gap_fill_incidence(trades) == pytest.approx(1 / 3)
    drag = diagnostics.quantisation_drag_distribution(trades)
    assert drag["mean"] == pytest.approx(2.0)
    assert drag["max"] == 3.0


def test_zero_notional_trade_fraction_and_combination_diagnostics_reports_it():
    trades = pd.DataFrame({"notional_account_ccy": [1000.0, 0.0, 0.0, 500.0]})
    assert diagnostics.zero_notional_trade_fraction(trades) == pytest.approx(0.5)
    assert diagnostics.zero_notional_trade_fraction(pd.DataFrame(columns=["notional_account_ccy"])) is None

    full = _diagnostics_trades()
    full["notional_account_ccy"] = [1000.0, 0.0, 500.0]
    diag = diagnostics.combination_diagnostics(full)
    assert diag["zero_notional_trade_fraction"] == pytest.approx(1 / 3)


def test_constraint_binding_rates_and_cross_timeframe_suppression_count():
    skips = pd.DataFrame(
        {"skip_reason": ["AGGREGATE_RISK_CAP", "CROSS_TIMEFRAME_SUPPRESSION", "CROSS_TIMEFRAME_SUPPRESSION"]}
    )
    rates = diagnostics.constraint_binding_rates(skips, total_candidates=10)
    assert rates["AGGREGATE_RISK_CAP"] == pytest.approx(0.1)
    assert rates["CROSS_TIMEFRAME_SUPPRESSION"] == pytest.approx(0.2)
    assert diagnostics.cross_timeframe_suppression_count(skips) == 2
    assert diagnostics.constraint_binding_rates(pd.DataFrame(), 0) == {}


def test_concurrency_distribution_counts_overlaps_correctly():
    trades = pd.DataFrame(
        {
            "entry_ts": pd.to_datetime(["2024-01-01T00:00Z", "2024-01-01T01:00Z", "2024-01-01T05:00Z"]),
            "exit_ts": pd.to_datetime(["2024-01-01T04:00Z", "2024-01-01T02:00Z", "2024-01-01T06:00Z"]),
        }
    )
    dist = diagnostics.concurrency_distribution(trades)
    assert dist["max_concurrent"] == 2  # trade 0 and 1 overlap between 01:00-02:00
    assert dist["max_concurrent"] >= dist["mean_concurrent"]


def test_realized_correlation_among_concurrent_positions_perfectly_correlated():
    trades = pd.DataFrame(
        {
            "entry_ts": pd.to_datetime(["2024-01-01T00:00Z", "2024-01-01T00:30Z"]),
            "exit_ts": pd.to_datetime(["2024-01-01T02:00Z", "2024-01-01T02:00Z"]),
            "net_return": [0.01, 0.02],
        }
    )
    # Only one overlapping pair exists -- fewer than two pairs, so undefined.
    assert diagnostics.realized_correlation_among_concurrent_positions(trades) is None


def test_assert_no_lookahead_raises_on_entry_at_or_before_signal():
    bad = pd.DataFrame(
        {"entry_ts": pd.to_datetime(["2024-01-01T00:00Z"]), "signal_ts": pd.to_datetime(["2024-01-01T00:00Z"])}
    )
    with pytest.raises(ValueError, match="look-ahead"):
        diagnostics.assert_no_lookahead(bad)

    good = pd.DataFrame(
        {"entry_ts": pd.to_datetime(["2024-01-01T01:00Z"]), "signal_ts": pd.to_datetime(["2024-01-01T00:00Z"])}
    )
    diagnostics.assert_no_lookahead(good)  # does not raise


# ---------------------------------------------------------------------------
# Fixed-horizon signal test (Section 2/10), over all ungated events.
# ---------------------------------------------------------------------------


def test_fixed_horizon_signal_test_hand_computed():
    bid_open = np.array([1.00, 1.00, 1.02, 1.01, 1.05, 1.10, 1.00])
    event_idx = np.array([1], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)
    config = _metrics_config(fixed_horizons_bars=[1, 3])
    result = diagnostics.fixed_horizon_signal_test(event_idx, direction, bid_open, config)
    # entry at bid_open[2] = 1.02
    # h=1: exit at bid_open[3] = 1.01 -> return = 1*(1.01/1.02 - 1)
    assert result[1]["mean"] == pytest.approx(1.0 * (1.01 / 1.02 - 1.0))
    assert result[1]["n"] == 1
    # h=3: exit at bid_open[5] = 1.10
    assert result[3]["mean"] == pytest.approx(1.0 * (1.10 / 1.02 - 1.0))
    # h=100 would need bid_open[102], out of range -> n=0, mean None
    config_far = _metrics_config(fixed_horizons_bars=[100])
    far = diagnostics.fixed_horizon_signal_test(event_idx, direction, bid_open, config_far)
    assert far[100]["n"] == 0
    assert far[100]["mean"] is None


# ---------------------------------------------------------------------------
# Conditioned random-entry benchmark: seeded, deterministic across calls and
# independent of global numpy.random state (Acceptance Test #2).
# ---------------------------------------------------------------------------


def _benchmark_trades() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "exit_ts": pd.date_range("2024-01-01", periods=20, freq="6h", tz="UTC"),
            "gross_pnl_account_ccy": np.linspace(100.0, -50.0, 20),
            "spread_cost": np.full(20, 5.0),
            "commission_cost": np.full(20, 1.0),
            "slippage_cost": np.full(20, 2.0),
        }
    )


def test_conditioned_random_entry_benchmark_is_seeded_and_reproducible():
    config = _metrics_config(monte_carlo_draws=200, base_seed=777)
    trades = _benchmark_trades()
    grid = pd.date_range("2024-01-01", periods=10, freq="1D", tz="UTC")

    np.random.seed(1234)  # pollute global state -- must not affect the result
    result_a = diagnostics.conditioned_random_entry_benchmark(trades, 1.5, config, 3, 100_000.0, grid)
    np.random.seed(9999)  # pollute again, differently
    result_b = diagnostics.conditioned_random_entry_benchmark(trades, 1.5, config, 3, 100_000.0, grid)

    assert np.array_equal(result_a.null_sharpes, result_b.null_sharpes)
    assert result_a.percentile == result_b.percentile
    assert result_a.p_value == result_b.p_value


def test_conditioned_random_entry_benchmark_differs_by_combination_index():
    config = _metrics_config(monte_carlo_draws=200, base_seed=777)
    trades = _benchmark_trades()
    grid = pd.date_range("2024-01-01", periods=10, freq="1D", tz="UTC")

    result_a = diagnostics.conditioned_random_entry_benchmark(trades, 1.5, config, 3, 100_000.0, grid)
    result_b = diagnostics.conditioned_random_entry_benchmark(trades, 1.5, config, 4, 100_000.0, grid)

    assert not np.array_equal(result_a.null_sharpes, result_b.null_sharpes)


def test_conditioned_random_entry_benchmark_empty_trades_returns_nan_not_exception():
    config = _metrics_config()
    empty = pd.DataFrame(columns=["exit_ts", "gross_pnl_account_ccy", "spread_cost", "commission_cost", "slippage_cost"])
    grid = pd.date_range("2024-01-01", periods=5, freq="1D", tz="UTC")
    result = diagnostics.conditioned_random_entry_benchmark(empty, None, config, 0, 100_000.0, grid)
    assert result.null_sharpes.size == 0
    assert math.isnan(result.percentile)


def test_conditioned_random_entry_benchmark_scores_log_r2_against_the_same_null():
    """Section 9.2: log-equity R^2 must be scored against a randomised
    control, never an absolute threshold. A strongly directional realised
    trade set should land in the upper tail of its own null's R^2
    distribution -- the null only ever gets to keep the entry timing and
    holding lengths, never the direction, so a real directional edge
    should look less "random" than the population of direction-scrambled
    alternatives."""
    config = _metrics_config(monte_carlo_draws=300, base_seed=42)
    n = 40
    trades = pd.DataFrame(
        {
            "exit_ts": pd.date_range("2024-01-01", periods=n, freq="1D", tz="UTC"),
            "gross_pnl_account_ccy": np.full(n, 200.0),  # every trade wins by the same amount
            "net_pnl_account_ccy": np.full(n, 198.0),
            "spread_cost": np.full(n, 1.0),
            "commission_cost": np.full(n, 0.5),
            "slippage_cost": np.full(n, 0.5),
        }
    )
    grid = pd.date_range("2024-01-01", periods=n, freq="1D", tz="UTC")
    net_equity = metrics.equity_curve(trades, "net_pnl_account_ccy", 100_000.0, grid)
    realized_log_r2 = metrics.log_equity_r2_and_k_ratio(net_equity)["log_r2"]

    result = diagnostics.conditioned_random_entry_benchmark(
        trades, 1.0, config, 0, 100_000.0, grid, realized_log_r2=realized_log_r2
    )
    assert result.realized_log_r2 == pytest.approx(realized_log_r2)
    assert result.null_log_r2.size > 0
    assert 0.0 <= result.log_r2_percentile <= 1.0
    assert result.log_r2_percentile > 0.5  # a monotone-winning path beats most random-sign draws


def test_conditioned_random_entry_benchmark_log_r2_is_nan_without_a_realized_value():
    config = _metrics_config(monte_carlo_draws=50)
    trades = _benchmark_trades()
    grid = pd.date_range("2024-01-01", periods=10, freq="1D", tz="UTC")
    result = diagnostics.conditioned_random_entry_benchmark(trades, 1.5, config, 0, 100_000.0, grid)
    assert result.realized_log_r2 is None
    assert math.isnan(result.log_r2_percentile)


def test_conditioned_random_entry_benchmark_excludes_bankrupt_paths_from_null_sharpes():
    """Regression (PR #9 review, I1): `null_sharpes` used to be filtered
    only by `np.isfinite`, which never excludes a bankrupt simulated path
    -- a negative daily return divided by a negative prior equity is still
    a well-defined finite ratio, even though it means nothing economically.
    With `initial_equity` small relative to the per-trade P&L swings, most
    of the 3,000 draws go non-positive at some point; the fixed function
    must exclude every one of them, exactly as `_null_log_r2` already did
    for the log-R^2 side."""
    config = _metrics_config(monte_carlo_draws=3000, base_seed=99)
    combination_index = 7
    n = 50
    rng = np.random.default_rng(3)
    trades = pd.DataFrame(
        {
            "exit_ts": pd.date_range("2023-01-01", periods=n, freq="2D", tz="UTC"),
            "gross_pnl_account_ccy": rng.normal(0.0, 5000.0, n),
            "spread_cost": np.full(n, 30.0),
            "commission_cost": np.zeros(n),
            "slippage_cost": np.zeros(n),
        }
    )
    grid = pd.date_range("2023-01-01", periods=110, freq="1D", tz="UTC")
    initial_equity = 5000.0  # deliberately small relative to the trades' own P&L swings

    # Independently recompute, from the same seed, exactly which draws go
    # bankrupt -- the same computation `conditioned_random_entry_benchmark`
    # performs internally, kept separate here so the test does not simply
    # call the function and trust its own bookkeeping.
    draws = int(config.metrics["monte_carlo_draws"])
    ref_rng = np.random.default_rng(int(config.metrics["base_seed"]) + combination_index)
    gross = trades["gross_pnl_account_ccy"].to_numpy()
    total_cost = (trades["spread_cost"] + trades["commission_cost"] + trades["slippage_cost"]).to_numpy()
    bucket_pos = np.clip(grid.searchsorted(pd.DatetimeIndex(trades["exit_ts"]), side="left"), 0, len(grid) - 1)
    signs = ref_rng.choice(np.array([1.0, -1.0]), size=(draws, n))
    sim_pnl = signs * gross[None, :] - total_cost[None, :]
    daily_pnl = np.zeros((draws, len(grid)))
    for i in range(n):
        daily_pnl[:, bucket_pos[i]] += sim_pnl[:, i]
    equity_paths = initial_equity + np.cumsum(daily_pnl, axis=1)
    bankrupt_count = int(np.any(equity_paths <= 0, axis=1).sum())
    assert bankrupt_count > draws // 2, "fixture must actually force most draws bankrupt to exercise the fix"

    result = diagnostics.conditioned_random_entry_benchmark(
        trades, 0.5, config, combination_index, initial_equity, grid
    )
    assert result.null_sharpes.size <= draws - bankrupt_count


def test_conditioned_random_entry_benchmark_all_draws_bankrupt_degrades_cleanly():
    """Regression (PR #9 review, I4): the fix for I1 filters out any draw
    whose simulated equity ever goes non-positive -- but if *every* draw
    does (zero gross variance, a large fixed cost relative to a tiny
    `initial_equity`, so cost alone guarantees a monotone decline to
    bankruptcy), `equity_paths` empties out entirely. Acceptance Test
    #16's own doctrine: this must degrade to explicit `nan`/empty results,
    never a crash or a division-by-zero NaN silently propagated."""
    config = _metrics_config(monte_carlo_draws=500, base_seed=1)
    n = 20
    trades = pd.DataFrame(
        {
            "exit_ts": pd.date_range("2023-01-01", periods=n, freq="2D", tz="UTC"),
            "gross_pnl_account_ccy": np.zeros(n),
            "spread_cost": np.full(n, 1000.0),
            "commission_cost": np.zeros(n),
            "slippage_cost": np.zeros(n),
        }
    )
    grid = pd.date_range("2023-01-01", periods=50, freq="1D", tz="UTC")

    result = diagnostics.conditioned_random_entry_benchmark(
        trades, 0.5, config, 0, 100.0, grid, realized_log_r2=0.3
    )

    assert result.null_sharpes.size == 0
    assert math.isnan(result.percentile)
    assert math.isnan(result.p_value)
    assert result.null_log_r2.size == 0
    assert math.isnan(result.log_r2_percentile)


# ---------------------------------------------------------------------------
# Test (E7): look-ahead injection -- shifting the price series forward by
# one bar changes the ungated signal population materially.
# ---------------------------------------------------------------------------


def _synthetic_squeeze_breakout_df(n: int = 250) -> pd.DataFrame:
    """A long, tight-noise flat stretch (a genuine squeeze against its own
    trailing 100-bar BandWidth history), a one-bar jump, and enough
    post-jump bars for BandWidth to re-contract and re-trigger a clean
    band-crossing breakout well after the 119-bar warm-up floor."""
    rng = np.random.default_rng(42)
    ts = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    close = 1.1000 + rng.normal(0, 0.000005, n)
    close[200:] += 0.0150
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(open_, close) + 0.000005
    low = np.minimum(open_, close) - 0.000005
    return pd.DataFrame({"bar_start_ts": ts, "open": open_, "high": high, "low": low, "close": close})


def test_lookahead_injection_changes_entry_fill_prices_materially():
    """Acceptance Test #7: corrupt `execution.compute_candidates`'s fill
    inputs by shifting the open series backward by one bar -- as if the
    fill mistakenly read the signal bar's own open rather than the next
    bar's -- and assert the resulting entry prices change materially. If
    they did not, `compute_candidates` would not be reading the row it
    claims to (Section 4's Case A fill timestamp)."""
    config = _real_config()
    df = _synthetic_squeeze_breakout_df()
    feat = features.compute(df, config)
    sig = signals.compute(feat)
    assert len(sig.event_idx) > 0, "fixture must fire at least one event to exercise this test"

    ask_open = feat["open"] * 1.0002

    real_candidates, _ = execution.compute_candidates(
        sig.event_idx, sig.direction, feat, ask_open, equity=100_000.0, config=config, fx_rule="identity",
    )

    shifted_feat = feat.copy()
    shifted_feat["open"] = feat["open"].shift(1).bfill()
    shifted_ask_open = ask_open.shift(1).bfill()
    shifted_candidates, _ = execution.compute_candidates(
        sig.event_idx, sig.direction, shifted_feat, shifted_ask_open, equity=100_000.0, config=config, fx_rule="identity",
    )

    real_entry_px = np.array([c.entry_px for c in real_candidates])
    shifted_entry_px = np.array([c.entry_px for c in shifted_candidates])
    assert real_entry_px.size > 0 and shifted_entry_px.size > 0
    assert not np.allclose(real_entry_px, shifted_entry_px), (
        "shifting the fill-price series by one bar left entry prices "
        "unchanged -- execution.compute_candidates is not reading the row "
        "it should"
    )


# ---------------------------------------------------------------------------
# Restricted-subset replay and its vectorbt cross-check (design.md's
# "backtesting layer" -- close-based exits only, fixed size, no constraints).
# ---------------------------------------------------------------------------


def _toy_close_based_df() -> pd.DataFrame:
    # Bars 0-2 flat, breakout above 1.0300 at bar 3, back through 1.0100 (the
    # "middle") at bar 6. Entry fills at open[4]; exit fills at open[7].
    ts = pd.date_range("2024-01-01", periods=10, freq="1h", tz="UTC")
    close = [1.0100, 1.0100, 1.0100, 1.0350, 1.0360, 1.0200, 1.0050, 1.0040, 1.0040, 1.0040]
    open_ = [1.0100, 1.0100, 1.0100, 1.0100, 1.0350, 1.0360, 1.0200, 1.0050, 1.0040, 1.0040]
    high = [c + 0.0005 for c in close]
    low = [c - 0.0005 for c in close]
    return pd.DataFrame({"bar_start_ts": ts, "open": open_, "high": high, "low": low, "close": close})


def test_close_based_only_replay_matches_a_hand_verified_toy_trade():
    df = _toy_close_based_df()
    n = len(df)
    event_idx = np.array([3], dtype=np.int64)  # breakout bar
    direction = np.array([1], dtype=np.int8)
    exit_pred_long = np.zeros(n, dtype=bool)
    exit_pred_long[6] = True  # close crosses back through the middle at bar 6
    exit_pred_short = np.zeros(n, dtype=bool)

    replay = metrics.close_based_only_replay(
        df, event_idx, direction, exit_pred_long, exit_pred_short, time_stop_bars=100
    )
    assert len(replay) == 1
    trade = replay.iloc[0]
    assert trade["entry_bar_idx"] == 4
    assert trade["entry_px"] == pytest.approx(1.0350)
    assert trade["exit_bar_idx"] == 7
    assert trade["exit_px"] == pytest.approx(1.0050)
    assert trade["exit_reason"] == "CONDITIONAL"
    assert trade["gross_return"] == pytest.approx(1.0050 / 1.0350 - 1.0)


def test_vectorbt_cross_check_runs_or_degrades_gracefully():
    df = _toy_close_based_df()
    n = len(df)
    event_idx = np.array([3], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)
    exit_pred_long = np.zeros(n, dtype=bool)
    exit_pred_long[6] = True
    exit_pred_short = np.zeros(n, dtype=bool)

    result = metrics.vectorbt_cross_check(
        df, event_idx, direction, exit_pred_long, exit_pred_short, time_stop_bars=100
    )
    assert result["custom_trade_count"] == 1
    if result["vectorbt_available"]:
        assert isinstance(result["reconciled"], bool)
    else:
        assert "reason" in result


# ---------------------------------------------------------------------------
# Tearsheet reconciliation: quantstats' Sharpe compared against this
# module's, with the divergence explicitly reported.
# ---------------------------------------------------------------------------


def test_reconcile_tearsheet_reports_divergence_or_agreement():
    config = _metrics_config()
    grid = pd.date_range("2024-01-01", periods=100, freq="1D", tz="UTC")
    equity = pd.Series(100_000.0 * np.exp(np.linspace(0, 0.2, len(grid))), index=grid)
    own = metrics.annualised_return_stats(equity, config)["sharpe"]

    result = metrics.reconcile_tearsheet(equity, own, config, tolerance=0.5)
    assert result["metrics_module_sharpe"] == own
    assert result["quantstats_sharpe"] is not None
    assert isinstance(result["within_tolerance"], bool)


def test_reconcile_tearsheet_handles_missing_sharpe_without_raising():
    grid = pd.date_range("2024-01-01", periods=100, freq="1D", tz="UTC")
    equity = pd.Series(100_000.0, index=grid)
    result = metrics.reconcile_tearsheet(equity, None, _metrics_config())
    assert result["quantstats_sharpe"] is None
    assert result["within_tolerance"] is None


def test_reconcile_tearsheet_still_returns_a_float_after_a_tearsheet_has_rendered(tmp_path):
    """Regression: in this repo's quantstats version, `qs.stats.sharpe`
    returns a length-1 `Series` rather than a scalar once `qs.reports.html`
    has rendered at least one report in the same process -- an
    undocumented side effect discovered running the full 60-combination
    universe with `write_tearsheets=True`. `run()` avoids it by
    reconciling before rendering; this test pins the second line of
    defence (`reconcile_tearsheet`'s own `Series` coercion) directly."""
    paths = paths_module.resolve(tmp_path)
    config = _metrics_config()
    grid = pd.date_range("2024-01-01", periods=100, freq="1D", tz="UTC")
    equity = pd.Series(100_000.0 * np.exp(np.linspace(0, 0.1, len(grid))), index=grid)
    own_sharpe = metrics.annualised_return_stats(equity, config)["sharpe"]

    metrics.build_tearsheet(equity, config, paths, "EURUSD", "1H")  # mutates quantstats' state
    result = metrics.reconcile_tearsheet(equity, own_sharpe, config)

    assert isinstance(result["quantstats_sharpe"], float)


# ---------------------------------------------------------------------------
# The Stage 9 orchestrator: `write_final_logs` (in isolation, against a
# tmp_path-rooted `Paths` -- never the real project's `outputs/`) and
# `run()` end to end on a reduced real universe (real interim data, a real
# Stage 8 sweep, `write_outputs=False` so the automated suite stays
# side-effect-free against the real repo).
# ---------------------------------------------------------------------------


def _one_valid_trade_log_row(config_hash: str) -> pd.DataFrame:
    row = {
        "instrument": "EURUSD", "timeframe": "1H", "side": 1,
        "signal_ts": pd.Timestamp("2024-01-01T00:00:00Z"), "signal_bar_idx": 200,
        "entry_ts": pd.Timestamp("2024-01-01T01:00:00Z"), "entry_px": 1.1000,
        "entry_fill_archetype": "A_MARKET_NEXT_OPEN", "entry_side_used": "ASK",
        "gap_fill_applied": False, "atr_signal_bar": 0.0010,
        "size_units": 1000, "notional_account_ccy": 1100.0,
        "fx_conversion_rate": 1.0, "fx_fallback_used": False,
        "equity_at_entry": 100_000.0, "stop_level": 1.0980,
        "take_profit_level": None, "time_stop_deadline_idx": 300,
        "exit_ts": pd.Timestamp("2024-01-01T05:00:00Z"), "exit_px": 1.1050,
        "exit_reason": "CONDITIONAL", "exit_bar_idx": 205, "exit_proxy_idx": None,
        "bars_held": 5, "gross_pnl_account_ccy": 55.0,
        "quantisation_drag": 0.0, "intrabar_ambiguity_flag": False,
        "portfolio_constraint_binding_flag": False, "config_hash": config_hash,
    }
    return metrics.add_cost_columns(pd.DataFrame([row]), {("EURUSD", "1H"): _cost_inputs()})


def test_build_costed_trade_log_fallback_window_matches_period_bounds():
    """Regression (PR #9 review, I3): the fallback cost-input window (used
    when no `cost_inputs_by_combo` is supplied) used to be hand-computed as
    `oos_end + 1 day` -- one nanosecond later than `period_bounds`'s own
    inclusive OOS upper bound, used everywhere else in this module for the
    identical semantic boundary. It now reuses `period_bounds` directly,
    so the two can never drift apart again."""
    config = _real_config()
    candidate = execution.EntryCandidate(
        side=1, signal_bar_idx=200, signal_ts=pd.Timestamp("2024-01-01T00:00:00Z"),
        entry_bar_idx=201, entry_ts=pd.Timestamp("2024-01-01T01:00:00Z"), entry_px=1.1000,
        entry_fill_archetype="A_MARKET_NEXT_OPEN", entry_side_used="ASK",
        atr_signal_bar=0.0010, size_units=1000, notional_account_ccy=1100.0,
        fx_conversion_rate=1.0, fx_fallback_used=False, equity_at_entry=100_000.0,
        stop_level=1.0980, take_profit_level=None, time_stop_deadline_idx=300,
        quantisation_drag=0.0,
    )
    exit_resolution = exits.ExitResolution(
        exit_ts=pd.Timestamp("2024-01-01T05:00:00Z"), exit_px=1.1050, exit_reason="CONDITIONAL",
        exit_bar_idx=205, exit_proxy_idx=None, gap_fill_applied=False, intrabar_ambiguity_flag=False,
    )
    trade = portfolio_module.PortfolioTrade(
        instrument="EURUSD", timeframe="1H", candidate=candidate, exit=exit_resolution,
        gross_pnl_account_ccy=55.0,
    )
    fake_portfolio_result = mock.Mock(trades=[trade], skips=[])

    with mock.patch.object(metrics, "resolve_cost_inputs", wraps=metrics.resolve_cost_inputs) as spy:
        metrics.build_costed_trade_log(paths_module.resolve(PROJECT_ROOT), config, fake_portfolio_result)

    assert spy.call_count == 1
    _, _, _, _, start, end = spy.call_args.args
    expected_start, expected_end = metrics.period_bounds(config)["IS"][0], metrics.period_bounds(config)["OOS"][1]
    assert start == expected_start
    assert end == expected_end
    assert end.value % 1_000_000_000 == 999_999_999  # the -1ns convention, not a bare +1 day


def test_write_final_logs_persists_trades_and_skips_and_skips_empty_ones(tmp_path):
    paths = paths_module.resolve(tmp_path)
    config = _metrics_config()
    config = dataclasses.replace(config, config_hash="test-hash")
    trades_df = _one_valid_trade_log_row(config.config_hash)
    skip = portfolio_module.PortfolioSkip(
        instrument="GBPUSD", timeframe="1H", side=1, signal_bar_idx=50,
        signal_ts=pd.Timestamp("2024-01-01T00:00:00Z"), skip_reason="LAST_ROW",
    )

    metrics.write_final_logs(paths, config, trades_df, [skip])

    assert (paths.outputs_trades / "EURUSD" / "1H" / "trades.parquet").exists()
    assert (paths.outputs_trades / "GBPUSD" / "1H" / "skips.parquet").exists()
    assert not (paths.outputs_trades / "EURUSD" / "1H" / "skips.parquet").exists()
    assert not (paths.outputs_trades / "GBPUSD" / "1H" / "trades.parquet").exists()


def test_run_orchestrator_end_to_end_on_a_reduced_real_universe():
    """Exercises the real Stage 1-8 pipeline (real interim data, a real
    `portfolio.run_portfolio` sweep) on a two-combination slice of the real
    universe, then the full Stage 9 reduction -- costed trade log, IS/OOS
    performance and diagnostics tables, the cost/regime table, the OOS
    accept/reject table, and the vectorbt cross-check's graceful-degradation
    path. `write_outputs=False` so this stays side-effect-free against the
    real project's `outputs/`; `write_final_logs`'s own persistence is
    covered separately, against a tmp_path-rooted `Paths`."""
    real = _real_config()
    paths = paths_module.resolve(PROJECT_ROOT)
    reduced_universe = dict(real.universe)
    reduced_universe["instruments"] = ["EURUSD"]
    reduced_universe["timeframes"] = ["1H", "4H"]
    reduced_universe = config_module._freeze(reduced_universe)
    reduced_metrics = dict(real.metrics)
    reduced_metrics["monte_carlo_draws"] = 50
    reduced_metrics = config_module._freeze(reduced_metrics)
    config = dataclasses.replace(real, universe=reduced_universe, metrics=reduced_metrics)

    result = metrics.run(paths, config, write_outputs=False, cross_check_combination=("EURUSD", "1H"))

    assert len(result.performance) == 4  # 2 timeframes x {IS, OOS}
    assert set(result.performance["period"]) == {"IS", "OOS"}
    assert len(result.cost_table) == 2
    assert len(result.verdicts) == 2
    assert result.verdicts["verdict"].isin(
        [metrics.VERDICT_PASS, metrics.VERDICT_FAIL, metrics.VERDICT_INSUFFICIENT_DATA]
    ).all()
    assert (result.verdicts["bonferroni_family_size"] == int(real.metrics["bonferroni_family_size"])).all()
    assert not result.trades.empty

    diagnostics.assert_no_lookahead(result.trades)
    metrics.assert_cost_reconciliation(result.trades)
    assert result.cost_table["cost_regime"].isin(
        [metrics.REGIME_FIRST_ORDER, metrics.REGIME_SECOND_ORDER, metrics.REGIME_INTERMEDIATE]
    ).all()
    assert "custom_trade_count" in result.vectorbt_cross_check


def test_run_orchestrator_resolves_cost_context_exactly_once_per_combination():
    """Regression (PR #9 review, I2): `build_costed_trade_log` and the
    per-combination loop each used to call `resolve_cost_inputs`
    independently, reloading the same bid/ask interim Parquet a second
    time for the same combination and window purely to populate
    `cost_table`'s reporting columns. `run()` now resolves
    `_resolve_combination_cost_context` exactly once per combination and
    threads the result through both call sites."""
    real = _real_config()
    paths = paths_module.resolve(PROJECT_ROOT)
    reduced_universe = dict(real.universe)
    reduced_universe["instruments"] = ["EURUSD"]
    reduced_universe["timeframes"] = ["1H", "4H"]
    reduced_universe = config_module._freeze(reduced_universe)
    reduced_metrics = dict(real.metrics)
    reduced_metrics["monte_carlo_draws"] = 50
    reduced_metrics = config_module._freeze(reduced_metrics)
    config = dataclasses.replace(real, universe=reduced_universe, metrics=reduced_metrics)

    with mock.patch.object(
        metrics, "_resolve_combination_cost_context", wraps=metrics._resolve_combination_cost_context
    ) as spy:
        metrics.run(paths, config, write_outputs=False)

    calls = sorted((c.args[2], c.args[3]) for c in spy.call_args_list)
    assert calls == [("EURUSD", "1H"), ("EURUSD", "4H")]


# ---------------------------------------------------------------------------
# Test (C2): determinism -- two runs in independent fresh processes produce
# identical benchmark null distributions. `test_stage7_engine.py` already
# covers the trade-log side of Acceptance Test #2; this is Stage 9's own
# stochastic component, and the only one (design.md's "Determinism" note).
# ---------------------------------------------------------------------------

_BENCHMARK_DETERMINISM_SCRIPT = """
import hashlib
import numpy as np
import pandas as pd

from strategy import diagnostics
from strategy.config import FrozenParams

config = FrozenParams(
    meta={}, calendar="CME_FX", universe={}, indicators={}, execution={},
    portfolio={}, costs={},
    data_quality={},
    metrics={
        "monte_carlo_draws": 300, "base_seed": 424242,
        "sharpe_annualisation_bars_per_year": 252, "risk_free_rate": 0.0,
    },
    config_hash="test-config-hash",
)

n = 37
rng = np.random.default_rng(11)
trades = pd.DataFrame({
    "exit_ts": pd.date_range("2023-01-01", periods=n, freq="3D", tz="UTC"),
    "gross_pnl_account_ccy": rng.normal(50.0, 400.0, n),
    "spread_cost": np.full(n, 3.0),
    "commission_cost": np.full(n, 1.0),
    "slippage_cost": np.full(n, 2.0),
})
grid = pd.date_range("2023-01-01", periods=120, freq="1D", tz="UTC")

result = diagnostics.conditioned_random_entry_benchmark(
    trades, 0.8, config, combination_index=5, initial_equity=100_000.0, grid=grid,
    realized_log_r2=0.5,
)
payload = repr(
    (np.round(result.null_sharpes, 12).tolist(), np.round(result.null_log_r2, 12).tolist(),
     round(result.percentile, 12), round(result.p_value, 12), round(result.log_r2_percentile, 12))
)
print(hashlib.sha256(payload.encode("utf-8")).hexdigest())
"""


def test_benchmark_null_distribution_reproduces_across_independent_fresh_processes():
    runs = [
        subprocess.run(
            [sys.executable, "-c", _BENCHMARK_DETERMINISM_SCRIPT],
            cwd=PROJECT_ROOT, capture_output=True, text=True, check=True,
        )
        for _ in range(2)
    ]
    digests = [r.stdout.strip() for r in runs]
    assert digests[0] and digests[0] == digests[1]
