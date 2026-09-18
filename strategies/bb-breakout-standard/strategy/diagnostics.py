"""Stage 9: the Section 10 mandated diagnostics -- the numbers that let a
reader judge whether `metrics.py`'s headline figures mean anything. See
specs/metrics-and-diagnostics/spec.md.

Nothing here is optional. The specification names most of these directly
(Section 10); the rest (concurrency, realised correlation, the two Stage
8-tie counts) are named by `tasks.md`'s own Section 9 checklist even though
the brief first introduces them under Stage 8.2 -- Stage 8 produces the raw
counters (`PortfolioResult.entry_tie_count`/`exit_entry_tie_count`), and this
module is where they are finally reduced to a reported number.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import sparse

from strategy.config import FrozenParams


# ---------------------------------------------------------------------------
# Look-ahead assertion -- Section 10's own named diagnostic, run pre-delivery
# and in CI, not just at test time.
# ---------------------------------------------------------------------------


def assert_no_lookahead(trades_df: pd.DataFrame) -> None:
    """No fill occurs at or before its own signal bar's close: every
    `entry_ts` must be strictly after its `signal_ts`. A comment saying
    there is no look-ahead is not a control (brief, Stage 9.4); this
    function, plus the shift-injection test in `tests/test_stage9_metrics.py`,
    is."""
    if trades_df.empty:
        return
    bad = trades_df["entry_ts"] <= trades_df["signal_ts"]
    if bad.any():
        raise ValueError(
            f"{int(bad.sum())} trade(s) have entry_ts at or before their own "
            "signal_ts -- look-ahead"
        )


# ---------------------------------------------------------------------------
# Exit-reason binding, signals-fired-vs-traded, holding period, flags.
# ---------------------------------------------------------------------------


def exit_reason_binding_rate(trades_df: pd.DataFrame) -> dict[str, float]:
    """% of exits triggered by each reason. A condition binding on under 10%
    of exits should be reported as such (Section 10): removing it would
    barely change the system."""
    if trades_df.empty:
        return {}
    return trades_df["exit_reason"].value_counts(normalize=True).to_dict()


def signals_fired_vs_traded(events_fired: int, events_traded: int) -> dict:
    """The population gap Section 2 requires be visible: the null is stated
    over every ungated event; realised P&L is earned only on the subset
    that also happened to be flat."""
    ratio = (events_traded / events_fired) if events_fired > 0 else None
    return {"events_fired": events_fired, "events_traded": events_traded, "ratio": ratio}


def holding_period_distribution(trades_df: pd.DataFrame) -> dict:
    """Median, 90th percentile and maximum holding period, in signal-
    timeframe bars and in wall-clock hours."""
    if trades_df.empty:
        return {
            "median_bars": None, "p90_bars": None, "max_bars": None,
            "median_wallclock_hours": None, "p90_wallclock_hours": None, "max_wallclock_hours": None,
        }
    bars = trades_df["bars_held"].to_numpy(dtype="float64")
    wallclock_hours = (
        (pd.to_datetime(trades_df["exit_ts"]) - pd.to_datetime(trades_df["entry_ts"])).dt.total_seconds() / 3600.0
    )
    return {
        "median_bars": float(np.median(bars)),
        "p90_bars": float(np.percentile(bars, 90)),
        "max_bars": float(bars.max()),
        "median_wallclock_hours": float(wallclock_hours.median()),
        "p90_wallclock_hours": float(wallclock_hours.quantile(0.9)),
        "max_wallclock_hours": float(wallclock_hours.max()),
    }


def intrabar_ambiguity_fraction(trades_df: pd.DataFrame) -> float:
    """Fraction of exits resolved under the 5m intrabar-ambiguity
    convention (Section 3). Zero above the 5m sleeves by construction."""
    if trades_df.empty:
        return 0.0
    return float(trades_df["intrabar_ambiguity_flag"].mean())


def gap_fill_incidence(trades_df: pd.DataFrame) -> float:
    """Fraction of exits that filled at the open rather than at the stop
    level, per Eq. (21)'s gap convention."""
    if trades_df.empty:
        return 0.0
    return float(trades_df["gap_fill_applied"].mean())


def quantisation_drag_distribution(trades_df: pd.DataFrame) -> dict:
    """Mean/median/max of the risk-budget-minus-realised-risk gap Section
    4.2's floor-rounding leaves on every trade."""
    if trades_df.empty:
        return {"mean": None, "median": None, "max": None}
    drag = trades_df["quantisation_drag"].to_numpy(dtype="float64")
    return {"mean": float(drag.mean()), "median": float(np.median(drag)), "max": float(drag.max())}


def zero_notional_trade_fraction(period_trades: pd.DataFrame) -> float | None:
    """Fraction of trades whose Eq. (23) risk budget floored all the way to
    zero units -- observed on the real universe once shared portfolio
    equity has drawn down far enough that the risk budget itself is smaller
    than one whole base-currency unit's risk distance. A zero-unit trade
    carries zero notional and exactly zero P&L (ESC-14), but it did occupy
    a real state-machine holding period -- Section 3's state table has no
    "too small to count" exception -- so it is not excluded from
    `trade_count` upstream; this fraction is what lets a reader see how
    much of a combination's reported trade count is economically inert
    rather than assume it away."""
    if period_trades.empty:
        return None
    return float((period_trades["notional_account_ccy"] == 0.0).mean())


def combination_diagnostics(period_trades: pd.DataFrame) -> dict:
    """One (instrument, timeframe, period) diagnostics row: exit-reason
    binding rate, holding-period distribution, and the three per-trade flag
    diagnostics -- everything that reduces from the trade log alone, with
    no need for the skip log or the ungated event population (those are
    reported separately by `constraint_binding_rates`/
    `signals_fired_vs_traded`, which need inputs this function does not
    take)."""
    drag = quantisation_drag_distribution(period_trades)
    return {
        "exit_reason_binding_rate": exit_reason_binding_rate(period_trades),
        **holding_period_distribution(period_trades),
        "intrabar_ambiguity_fraction": intrabar_ambiguity_fraction(period_trades),
        "gap_fill_incidence": gap_fill_incidence(period_trades),
        "quantisation_drag_mean": drag["mean"],
        "quantisation_drag_median": drag["median"],
        "quantisation_drag_max": drag["max"],
        "zero_notional_trade_fraction": zero_notional_trade_fraction(period_trades),
    }


def constraint_binding_rates(skips_df: pd.DataFrame, total_candidates: int) -> dict[str, float]:
    """Per-constraint skip rate, kept separable (leverage, aggregate risk,
    cross-timeframe suppression, last-row) so no single figure conflates
    three different rules with three different trade populations."""
    if total_candidates == 0 or skips_df.empty:
        return {}
    counts = skips_df["skip_reason"].value_counts()
    return {reason: float(count / total_candidates) for reason, count in counts.items()}


def cross_timeframe_suppression_count(skips_df: pd.DataFrame) -> int:
    """ESC-04's own diagnostic: how often a second timeframe's entry on an
    instrument another sleeve already held was skipped."""
    if skips_df.empty:
        return 0
    return int((skips_df["skip_reason"] == "CROSS_TIMEFRAME_SUPPRESSION").sum())


# ---------------------------------------------------------------------------
# Concurrency and realised correlation among simultaneously open positions
# -- Stage 8.2's own diagnostics, finally reduced here (tasks.md Section 9).
# ---------------------------------------------------------------------------


def concurrency_distribution(trades_df: pd.DataFrame) -> dict:
    """The distribution of the number of positions open at once, across the
    whole accepted trade set. A flat aggregate risk cap does not by itself
    prevent concentration; this is the first half of showing that (the
    second half is `realized_correlation_among_concurrent_positions`)."""
    if trades_df.empty:
        return {"max_concurrent": 0, "mean_concurrent": 0.0, "distribution": {}}
    events = [(ts, 1) for ts in pd.to_datetime(trades_df["entry_ts"])] + [
        (ts, -1) for ts in pd.to_datetime(trades_df["exit_ts"])
    ]
    events.sort(key=lambda e: (e[0], e[1]))  # exits (-1) before entries (+1) at an exact tie
    counts = np.cumsum([delta for _, delta in events])
    return {
        "max_concurrent": int(counts.max()),
        "mean_concurrent": float(counts.mean()),
        "distribution": pd.Series(counts).value_counts(normalize=True).sort_index().to_dict(),
    }


def realized_correlation_among_concurrent_positions(
    trades_df: pd.DataFrame, *, max_trades: int = 2000, sample_seed: int = 0
) -> float | None:
    """The mean pairwise correlation of `net_return` between every pair of
    trades whose holding periods overlap -- an approximation of Section
    8.2's "realised return correlation among simultaneously open positions"
    that avoids resampling every position to a shared time grid, since
    positions open and close at arbitrary instants rather than on a common
    bar. `None` with fewer than two overlapping pairs, or where either leg
    of every pair is a constant (zero variance).

    `O(n^2)` in the accepted trade count -- fine for a diagnostic computed
    once per combination (at most a few thousand rows even at 5m), but the
    real 60-combination universe's *portfolio-wide* trade log runs into six
    figures, where the naive pairwise loop does not finish in any
    reasonable time. Above `max_trades`, a deterministic random sample
    (seeded, never bare `numpy.random` state) stands in for the full
    population: an estimate of the concentration this diagnostic exists to
    surface, not the exact figure, and reported as such."""
    n = len(trades_df)
    if n < 2:
        return None
    if n > max_trades:
        rng = np.random.default_rng(sample_seed)
        sample_pos = rng.choice(n, size=max_trades, replace=False)
        trades_df = trades_df.iloc[sample_pos]
        n = max_trades
    entry = pd.to_datetime(trades_df["entry_ts"]).to_numpy()
    exit_ = pd.to_datetime(trades_df["exit_ts"]).to_numpy()
    returns = trades_df["net_return"].to_numpy(dtype="float64")
    a_vals, b_vals = [], []
    for i in range(n):
        for j in range(i + 1, n):
            if entry[i] < exit_[j] and entry[j] < exit_[i]:
                a_vals.append(returns[i])
                b_vals.append(returns[j])
    if len(a_vals) < 2:
        return None
    a, b = np.array(a_vals), np.array(b_vals)
    if a.std() == 0 or b.std() == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


# ---------------------------------------------------------------------------
# Fixed-horizon signal test -- Section 2/10: isolates the entry signal's
# edge from the exit machinery, over all ungated events.
# ---------------------------------------------------------------------------


def fixed_horizon_signal_test(
    event_idx: np.ndarray, direction: np.ndarray, bid_open: np.ndarray, config: FrozenParams
) -> dict[int, dict]:
    """Eq. (5) with the endogenous holding period `T` replaced by each fixed
    `h` in `config.metrics["fixed_horizons_bars"]`, computed over every
    ungated event (not just the traded subset). Uses the bid-open series
    exclusively for both legs of the ratio -- "signals stay on bid
    throughout" (Section 7) -- deliberately not the entry/exit fill sides
    Stage 4/6 use, since this diagnostic isolates the signal from the
    execution machinery by construction (Section 2's own framing) and a
    fill-side asymmetry here would reintroduce exactly the machinery being
    isolated away.
    """
    horizons = [int(h) for h in config.metrics["fixed_horizons_bars"]]
    n = len(bid_open)
    results: dict[int, dict] = {}
    for h in horizons:
        entry_idx = event_idx + 1
        exit_idx = event_idx + 1 + h
        valid = exit_idx < n
        entry_px = bid_open[entry_idx[valid]]
        exit_px = bid_open[exit_idx[valid]]
        d = direction[valid].astype("float64")
        r = d * (exit_px / entry_px - 1.0)
        results[h] = {
            "mean": float(r.mean()) if r.size else None,
            "se": float(r.std(ddof=1) / math.sqrt(r.size)) if r.size > 1 else None,
            "n": int(r.size),
        }
    return results


# ---------------------------------------------------------------------------
# Conditioned random-entry benchmark -- Section 10: entry instants and
# holding lengths held fixed, only direction randomised, from a seeded RNG.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BenchmarkResult:
    """The realised net Sharpe located in its own conditioned null
    distribution: `percentile` is the fraction of null draws at or below
    the realised statistic; `p_value` is the fraction at or above it (the
    one-sided test the accept/reject rule scores against). `log_r2_*`
    fields do the same for the log-equity R^2 -- Section 9.2's own
    requirement that R^2 "must be scored against a randomised control on
    the same data", never an absolute threshold, since a zero-edge random
    walk posts a high median R^2 over typical window lengths."""

    realized_sharpe: float | None
    null_sharpes: np.ndarray
    percentile: float
    p_value: float
    realized_log_r2: float | None = None
    null_log_r2: np.ndarray = field(default_factory=lambda: np.array([]))
    log_r2_percentile: float = float("nan")


def _null_log_r2(equity_paths: np.ndarray) -> np.ndarray:
    """Vectorised log-equity R^2 (matching `metrics.log_equity_r2_and_
    k_ratio`'s own OLS-with-intercept formula, `1 - SS_res/SS_tot`) across
    every simulated draw at once. A draw whose simulated path touches zero
    or goes negative has no log to take -- costs are never randomised, so a
    long enough run of adverse random signs can still drive a draw's
    equity non-positive -- and is excluded rather than propagated as NaN
    into the null distribution."""
    valid = np.flatnonzero(np.all(equity_paths > 0, axis=1))
    if valid.size == 0:
        return np.array([])
    y = np.log(equity_paths[valid])
    n_days = y.shape[1]
    t_centered = np.arange(n_days, dtype="float64") - (n_days - 1) / 2.0
    denom = float(np.sum(t_centered**2))
    y_mean = y.mean(axis=1, keepdims=True)
    y_centered = y - y_mean
    slope = (y_centered @ t_centered) / denom
    y_hat = y_mean + np.outer(slope, t_centered)
    ss_res = np.sum((y - y_hat) ** 2, axis=1)
    ss_tot = np.sum(y_centered**2, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        r2 = np.where(ss_tot > 0, 1.0 - ss_res / ss_tot, np.nan)
    return r2[np.isfinite(r2)]


def conditioned_random_entry_benchmark(
    trades_df: pd.DataFrame,
    realized_net_sharpe: float | None,
    config: FrozenParams,
    combination_index: int,
    initial_equity: float,
    grid: pd.DatetimeIndex,
    *,
    realized_log_r2: float | None = None,
) -> BenchmarkResult:
    """Holds each trade's realised entry instant and holding length fixed
    (the market's own realised move over that exact window, `raw_move =
    D_real * gross_return`, is therefore also fixed) and randomises only the
    direction: a draw's simulated P&L is `sign * gross_pnl - total_cost`,
    `sign` uniform in `{+1, -1}` and independent of the trade's own realised
    direction -- costs are direction-independent and so are never
    randomised. Draws from `numpy.random.default_rng(base_seed +
    combination_index)`, never bare `numpy.random` global state, so the
    null distribution reproduces byte-for-byte across independent processes
    (Acceptance Test #2) and adding a combination cannot change an existing
    one's draws.

    `realized_log_r2`, if supplied, is located in the same simulated equity
    paths' own log-R^2 null distribution (`log_r2_percentile`) -- the
    control Section 9.2 requires before an R^2 figure means anything.
    """
    n = len(trades_df)
    n_days = len(grid)
    if n == 0 or n_days == 0 or realized_net_sharpe is None:
        return BenchmarkResult(
            realized_net_sharpe, np.array([]), float("nan"), float("nan"), realized_log_r2
        )

    draws = int(config.metrics["monte_carlo_draws"])
    rng = np.random.default_rng(int(config.metrics["base_seed"]) + combination_index)

    gross = trades_df["gross_pnl_account_ccy"].to_numpy(dtype="float64")
    total_cost = (
        trades_df["spread_cost"] + trades_df["commission_cost"] + trades_df["slippage_cost"]
    ).to_numpy(dtype="float64")
    exit_ts = pd.DatetimeIndex(trades_df["exit_ts"])
    bucket_pos = np.clip(grid.searchsorted(exit_ts, side="left"), 0, n_days - 1)

    signs = rng.choice(np.array([1.0, -1.0]), size=(draws, n))
    sim_pnl = signs * gross[None, :] - total_cost[None, :]

    # A dense (n_trades x n_days) one-hot bucket matrix, multiplied against
    # `sim_pnl`, costs O(draws * n_trades * n_days) -- tens of billions of
    # flops per combination once a 5m sleeve's trade count runs into the
    # tens of thousands, which is exactly what made the first version of
    # this function unusable across the real 60-combination universe. A
    # sparse one-hot (nnz = n_trades) reduces the same multiply to
    # O(draws * n_trades), independent of the grid's length.
    onehot = sparse.csr_matrix(
        (np.ones(n, dtype="float64"), (bucket_pos, np.arange(n))), shape=(n_days, n)
    )
    daily_pnl = (onehot @ sim_pnl.T).T  # (draws, n_days)
    equity_paths = initial_equity + np.cumsum(daily_pnl, axis=1)

    # Exclude any draw whose simulated equity ever touches zero or goes
    # negative before deriving *any* statistic from it, not only the log-R^2
    # one. Costs are never randomised, so a long enough run of adverse
    # random signs can still drive a draw bankrupt, and a bankrupt path's
    # daily "return" is still numerically finite -- a negative value
    # divided by a negative prior value is a well-defined ratio -- even
    # though it means nothing economically. Filtering here, once, before
    # either statistic, is what keeps the Sharpe and log-R^2 null
    # distributions built from the same restricted, economically valid set
    # of paths; the previous version filtered only for log-R^2 and let
    # `null_sharpes` absorb Sharpe values computed from bankrupt paths.
    equity_paths = equity_paths[np.all(equity_paths > 0, axis=1)]

    bars_per_year = int(config.metrics["sharpe_annualisation_bars_per_year"])
    rf = float(config.metrics["risk_free_rate"])
    if equity_paths.shape[0] == 0:
        null_sharpes = np.array([])
    else:
        daily_returns = np.diff(equity_paths, axis=1) / equity_paths[:, :-1]
        std = daily_returns.std(axis=1, ddof=1)
        mean_excess = daily_returns.mean(axis=1) - rf / bars_per_year
        with np.errstate(divide="ignore", invalid="ignore"):
            null_sharpes = np.where(std > 0, mean_excess / std * math.sqrt(bars_per_year), np.nan)
        null_sharpes = null_sharpes[np.isfinite(null_sharpes)]

    null_log_r2 = _null_log_r2(equity_paths)
    log_r2_percentile = (
        float((null_log_r2 <= realized_log_r2).mean())
        if null_log_r2.size and realized_log_r2 is not None else float("nan")
    )

    if null_sharpes.size == 0:
        return BenchmarkResult(
            realized_net_sharpe, null_sharpes, float("nan"), float("nan"),
            realized_log_r2, null_log_r2, log_r2_percentile,
        )
    percentile = float((null_sharpes <= realized_net_sharpe).mean())
    p_value = float((null_sharpes >= realized_net_sharpe).mean())
    return BenchmarkResult(
        realized_net_sharpe, null_sharpes, percentile, p_value,
        realized_log_r2, null_log_r2, log_r2_percentile,
    )
