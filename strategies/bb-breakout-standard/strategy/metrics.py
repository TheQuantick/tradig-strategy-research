"""Stage 9: performance and statistical metrics -- the source of truth every
other presentation (the notebook, the quantstats tearsheet) is reconciled
against. See specs/metrics-and-diagnostics/spec.md and brief Stage 9.

Every convention this module depends on is pinned in `config.metrics`/
`config.costs`, never a literal here: the equity sampling grid (daily, on the
`CME_FX` session calendar -- ESC-09), the calendar year-count basis (365.25,
not a 252-day equities convention), the Sharpe annualisation basis (derived
from that same daily grid), and the risk-free rate (0%, shared with the
quantstats reconciliation in `reconcile_tearsheet`).

**ESC-13 (new, OPEN, provisional) -- per-combination equity-curve basis.**
Section 9.2 asks for performance metrics "per combination, IS and OOS
separately" but Stage 8's sizing is shared-portfolio fixed-fractional
(ESC-02): a combination's own trades are not a self-contained compounding
system, because their size already depends on every other combination's
realised P&L. This module's per-combination equity curves (`equity_curve`)
therefore compound *only* that combination's own realised net P&L,
independently, starting from the same `initial_equity_account_ccy` Stage 8
used -- the standard convention for comparing sleeves "on equal footing",
analogous to reporting a per-strategy Sharpe inside a shared-capital fund.
Trade counts and win rates still reflect the real, portfolio-gated
population (a combination whose entries were frequently skipped by the
aggregate-risk cap shows fewer trades here, exactly as it should).
Sensitivity: this curve is a comparison tool, not a claim about what that
combination would have earned running alone -- Stage 8's own shared
`PortfolioResult.equity_curve` remains the only true portfolio-level
performance record. Raised here rather than decided silently because it is
a reporting convention with a real sensitivity, not a strategy question the
specification could have answered.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pandas_market_calendars as mcal
import statsmodels.api as sm
from scipy.stats import norm

from strategy import dataio, diagnostics, exits, features
from strategy.config import FrozenParams
from strategy.paths import Paths

_EULER_GAMMA = 0.5772156649015329  # Bailey & Lopez de Prado (2014), expected max Sharpe under the null.

REGIME_FIRST_ORDER = "first_order"
REGIME_SECOND_ORDER = "second_order"
REGIME_INTERMEDIATE = "intermediate"

VERDICT_PASS = "PASS"
VERDICT_FAIL = "FAIL"
VERDICT_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


# ---------------------------------------------------------------------------
# Cost model -- Section 6, Eqs. (25)-(27). Computed per instrument/timeframe
# from the actual backtest window, never as a shared constant across the 60.
# ---------------------------------------------------------------------------


def _spread_return_units_from_series(bid_close: pd.Series, ask_close: pd.Series) -> tuple[float, float]:
    """The realised bar-level `(ask_close - bid_close)` spread, in return
    units (divided by the bid close, the price level the signal series
    itself uses). Returns `(median, mean)` -- ESC-07 picks the median as
    the cost input but the specification says "report both ... alongside",
    so both are always computed. Takes already-loaded, already-windowed
    series rather than loading them itself, so a caller resolving several
    figures for one combination (`_resolve_combination_cost_context`) reads
    the underlying interim Parquet once, not once per figure."""
    bid_arr = bid_close.to_numpy(dtype="float64")
    ask_arr = ask_close.to_numpy(dtype="float64")
    if bid_arr.size == 0:
        return float("nan"), float("nan")
    spread_return = (ask_arr - bid_arr) / bid_arr
    return float(np.median(spread_return)), float(np.mean(spread_return))


def empirical_spread_return_units(
    paths: Paths, instrument: str, timeframe: str, start: pd.Timestamp, end: pd.Timestamp
) -> tuple[float, float]:
    """`_spread_return_units_from_series`, loading bid/ask itself over
    `[start, end]` -- the standalone entry point for a caller that has not
    already loaded the combination's interim data. Bid and ask are loaded
    from `data/interim/`, already validated by Stage 1 and row-aligned by
    construction (Stage 1's own bid/ask timestamp-set identity check), so
    no timestamp join is needed here -- the same positional-alignment
    convention `execution.compute_candidates` already relies on for
    `ask_open`.
    """
    bid = dataio.load_interim(paths, instrument, timeframe, "bid")
    ask = dataio.load_interim(paths, instrument, timeframe, "ask")
    mask = (bid["bar_start_ts"] >= start) & (bid["bar_start_ts"] <= end)
    return _spread_return_units_from_series(bid.loc[mask, "close"], ask.loc[mask, "close"])


@dataclass(frozen=True)
class CostInputs:
    """One instrument/timeframe combination's Eq. (27) cost-model inputs,
    resolved once and reused for every trade in that combination -- the
    spread statistic is a property of the combination, not of a single
    trade."""

    spread_return_units: float  # the chosen statistic (median or mean, per ESC-07)
    spread_return_units_median: float
    spread_return_units_mean: float
    commission_return_units: float  # per side, Eq. (27)'s constant term
    slippage_pips: float  # per side, ESC-08's assumed value
    pip_size: float


def _cost_inputs_from_spread_stats(
    median: float, mean: float, config: FrozenParams, instrument: str
) -> CostInputs:
    statistic = str(config.costs["half_spread_statistic"])
    if statistic not in ("median", "mean"):
        raise ValueError(f"unsupported half_spread_statistic {statistic!r}; use 'median' or 'mean'")
    chosen = median if statistic == "median" else mean
    return CostInputs(
        spread_return_units=chosen,
        spread_return_units_median=median,
        spread_return_units_mean=mean,
        commission_return_units=float(config.costs["commission_per_million_notional"]) / 1e6,
        slippage_pips=float(config.costs["slippage_assumed_pips"]),
        pip_size=float(config.universe["pip_sizes"][instrument]),
    )


def resolve_cost_inputs(
    paths: Paths, config: FrozenParams, instrument: str, timeframe: str,
    start: pd.Timestamp, end: pd.Timestamp,
) -> CostInputs:
    median, mean = empirical_spread_return_units(paths, instrument, timeframe, start, end)
    return _cost_inputs_from_spread_stats(median, mean, config, instrument)


@dataclass(frozen=True)
class _CombinationCostContext:
    """Everything one (instrument, timeframe) combination's Stage 9 cost
    figures need, resolved from a single bid/ask interim load: the full
    (unmasked) bid close series for `sigma_bar`, and the windowed
    `CostInputs` for every dollar-cost column. Previously
    `build_costed_trade_log` and `run()`'s own per-combination loop each
    called `resolve_cost_inputs` independently -- reloading the same
    interim Parquet a second time purely to populate `cost_table`'s
    reporting columns (PR #9 review, I2). `run()` now resolves this once
    per combination and threads it through both."""

    bid_close_full: pd.Series
    cost_inputs: CostInputs


def _resolve_combination_cost_context(
    paths: Paths, config: FrozenParams, instrument: str, timeframe: str,
    window_start: pd.Timestamp, window_end: pd.Timestamp,
) -> _CombinationCostContext:
    bid = dataio.load_interim(paths, instrument, timeframe, "bid")
    ask = dataio.load_interim(paths, instrument, timeframe, "ask")
    mask = (bid["bar_start_ts"] >= window_start) & (bid["bar_start_ts"] <= window_end)
    median, mean = _spread_return_units_from_series(bid.loc[mask, "close"], ask.loc[mask, "close"])
    cost_inputs = _cost_inputs_from_spread_stats(median, mean, config, instrument)
    return _CombinationCostContext(bid_close_full=bid["close"], cost_inputs=cost_inputs)


def one_way_cost(cost_inputs: CostInputs, entry_px: np.ndarray, *, slippage_pips: float | None = None) -> np.ndarray:
    """`c_one_way`, Eq. (27): half the empirical spread, plus commission,
    plus slippage -- all in return units, all per side. `entry_px` sets the
    price level slippage (stated in pips) converts against; it varies per
    trade, so `c_one_way` is an array even though the spread and commission
    terms are combination-level constants. `slippage_pips` overrides the
    frozen assumption for the Section 6 sensitivity sweep; left `None`, the
    frozen `slippage_assumed_pips` is used."""
    pips = cost_inputs.slippage_pips if slippage_pips is None else slippage_pips
    half_spread = cost_inputs.spread_return_units / 2.0
    slippage = pips * cost_inputs.pip_size / entry_px
    return half_spread + cost_inputs.commission_return_units + slippage


def add_cost_columns(
    trades_df: pd.DataFrame, cost_inputs_by_combo: dict[tuple[str, str], CostInputs]
) -> pd.DataFrame:
    """Decomposes each trade's round-trip cost (Eq. 6's factor of 2) into
    the three separable dollar columns the trade-log schema names --
    `spread_cost`, `commission_cost`, `slippage_cost` -- plus `gross_return`,
    `net_pnl_account_ccy` and `net_return`. Built so that, by construction,
    `spread_cost + commission_cost + slippage_cost == 2 * notional_account_ccy
    * c_one_way` exactly: Acceptance Test #5's reconciliation is an algebraic
    identity of this function, not a coincidence to be separately verified
    at the aggregate level (though `assert_cost_reconciliation` below still
    checks it, since a future edit here could break the identity)."""
    if trades_df.empty:
        out = trades_df.copy()
        for col in ("spread_cost", "commission_cost", "slippage_cost", "gross_return",
                    "net_pnl_account_ccy", "net_return", "c_one_way"):
            out[col] = pd.Series(dtype="float64")
        return out

    out = trades_df.copy()
    notional = out["notional_account_ccy"].to_numpy(dtype="float64")
    entry_px = out["entry_px"].to_numpy(dtype="float64")
    exit_px = out["exit_px"].to_numpy(dtype="float64")
    side = out["side"].to_numpy(dtype="float64")
    gross_pnl = out["gross_pnl_account_ccy"].to_numpy(dtype="float64")

    c_one_way = np.empty(len(out), dtype="float64")
    spread_cost = np.empty(len(out), dtype="float64")
    commission_cost = np.empty(len(out), dtype="float64")
    slippage_cost = np.empty(len(out), dtype="float64")

    for (instrument, timeframe), rows in out.groupby(["instrument", "timeframe"]).groups.items():
        cost_inputs = cost_inputs_by_combo[(instrument, timeframe)]
        pos = out.index.get_indexer(rows)
        c1way = one_way_cost(cost_inputs, entry_px[pos])
        c_one_way[pos] = c1way
        spread_cost[pos] = cost_inputs.spread_return_units * notional[pos]
        commission_cost[pos] = 2.0 * cost_inputs.commission_return_units * notional[pos]
        slippage_pips_return = cost_inputs.slippage_pips * cost_inputs.pip_size / entry_px[pos]
        slippage_cost[pos] = 2.0 * slippage_pips_return * notional[pos]

    total_cost = spread_cost + commission_cost + slippage_cost
    out["c_one_way"] = c_one_way
    out["spread_cost"] = spread_cost
    out["commission_cost"] = commission_cost
    out["slippage_cost"] = slippage_cost
    # Eq. (5): return is a property of the price path, independent of
    # position size -- `side * (exit_px/entry_px - 1)`, never
    # `gross_pnl / notional`. The two are algebraically identical whenever
    # `notional > 0` (both reduce to the same ratio), but a signal whose
    # risk budget floors to zero units (Eq. 23's flooring; observed on the
    # real universe once the shared portfolio equity has drawn down far
    # enough) has `notional == 0` and `gross_pnl == 0` together, and
    # `0 / 0` is an indeterminate NaN that the size-independent formula
    # never produces. Net return follows the same reasoning: round-trip
    # cost is a fixed rate (`2 * c_one_way`) of notional, so subtracting it
    # in return-unit terms needs no division either.
    out["gross_return"] = side * (exit_px / entry_px - 1.0)
    out["net_pnl_account_ccy"] = gross_pnl - total_cost
    out["net_return"] = out["gross_return"].to_numpy() - 2.0 * c_one_way
    return out


def assert_cost_reconciliation(trades_df: pd.DataFrame, *, tolerance: float = 1e-8) -> None:
    """Acceptance Test #5: total realised cost equals turnover (`2 *
    notional`, one leg for the entry and one for the exit) times `c_one_way`,
    to `tolerance` in return units."""
    if trades_df.empty:
        return
    total_cost = (
        trades_df["spread_cost"] + trades_df["commission_cost"] + trades_df["slippage_cost"]
    ).to_numpy(dtype="float64")
    turnover = 2.0 * trades_df["notional_account_ccy"].to_numpy(dtype="float64")
    expected = turnover * trades_df["c_one_way"].to_numpy(dtype="float64")
    return_unit_diff = np.abs(total_cost - expected) / np.where(turnover != 0, turnover, 1.0)
    if np.any(return_unit_diff > tolerance):
        raise ValueError(
            "cost reconciliation failed: total realised cost does not equal "
            f"turnover x c_one_way to {tolerance} in return units"
        )


def sigma_bar(bid_close: pd.Series) -> float:
    """Per-bar close-to-close return standard deviation, the volatility term
    of Eq. (26)'s `C/sigma(T)`."""
    returns = bid_close.pct_change().dropna()
    return float(returns.std(ddof=1))


def cost_to_vol_ratio(c_one_way: float, sigma_bar_value: float, median_holding_bars: float) -> float:
    """Eq. (26): `c_one_way / (sigma_bar * sqrt(T))`, `T` the realised
    median holding period."""
    if sigma_bar_value <= 0 or median_holding_bars <= 0:
        return float("nan")
    return c_one_way / (sigma_bar_value * math.sqrt(median_holding_bars))


def classify_cost_regime(ratio: float, config: FrozenParams) -> str:
    """First-order (>~0.2): a negative result is plausibly attributable to
    costs. Second-order (<~0.05): costs cannot explain it. Between: labelled
    intermediate rather than forced into either bucket."""
    if not math.isfinite(ratio):
        return REGIME_INTERMEDIATE
    first = float(config.costs["cost_to_vol_first_order_threshold"])
    second = float(config.costs["cost_to_vol_second_order_threshold"])
    if ratio >= first:
        return REGIME_FIRST_ORDER
    if ratio <= second:
        return REGIME_SECOND_ORDER
    return REGIME_INTERMEDIATE


def slippage_sensitivity_sweep(
    cost_inputs: CostInputs, median_entry_px: float, sigma_bar_value: float,
    median_holding_bars: float, config: FrozenParams,
) -> dict:
    """`C/sigma(T)` and its regime, recomputed at every slippage assumption
    in `config.costs["slippage_sweep_pips"]` -- so ESC-08's threshold
    crossing (the frozen 0.2-pip assumption is the one term in the cost
    model that is assumed rather than measured) is visible without a
    re-run. Keyed by the swept pip value, formatted to one decimal so the
    keys are stable and readable (`slip_0.0`, `slip_0.1`, ...)."""
    rows: dict = {}
    for pips in config.costs["slippage_sweep_pips"]:
        pips = float(pips)
        key = f"slip_{pips:.1f}"
        if not math.isfinite(median_entry_px):
            rows[f"cost_to_vol_ratio_{key}"] = float("nan")
            rows[f"cost_regime_{key}"] = REGIME_INTERMEDIATE
            continue
        c_one_way = float(one_way_cost(cost_inputs, np.array([median_entry_px]), slippage_pips=pips)[0])
        ratio = cost_to_vol_ratio(c_one_way, sigma_bar_value, median_holding_bars)
        rows[f"cost_to_vol_ratio_{key}"] = ratio
        rows[f"cost_regime_{key}"] = classify_cost_regime(ratio, config)
    return rows


# ---------------------------------------------------------------------------
# Equity curve -- the common daily grid (ESC-09), gross and net variants.
# ---------------------------------------------------------------------------


def daily_calendar_grid(config: FrozenParams, start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    """The one grid every combination is marked on, regardless of its own
    signal timeframe (ESC-09): `CME_FX`'s own trading days over `[start,
    end]`. A coarser grid systematically understates drawdown; a shared grid
    is what makes that understatement identical, and therefore comparable,
    across all sixty."""
    cal = mcal.get_calendar(config.calendar)
    sched = cal.schedule(start_date=start.date(), end_date=end.date())
    return pd.DatetimeIndex(sched.index).tz_localize("UTC")


def equity_curve(
    trades_df: pd.DataFrame, pnl_column: str, initial_equity: float, grid: pd.DatetimeIndex
) -> pd.Series:
    """Realised P&L, bucketed onto `grid` by the first grid day at or after
    each trade's `exit_ts`, cumulatively summed and added to
    `initial_equity`. Equity is flat between realisation dates -- there is
    no open-position mark-to-market here, consistent with Stage 5's "the
    default posture is nothing happens": Section 9's equity curve reduces
    the trade log, it does not re-simulate intra-holding-period P&L."""
    if len(grid) == 0:
        return pd.Series(dtype="float64")
    daily_pnl = pd.Series(0.0, index=grid)
    if not trades_df.empty:
        exit_ts = pd.DatetimeIndex(trades_df["exit_ts"])
        bucket_pos = np.clip(grid.searchsorted(exit_ts, side="left"), 0, len(grid) - 1)
        buckets = grid[bucket_pos]
        bucketed = pd.Series(trades_df[pnl_column].to_numpy(dtype="float64"), index=buckets)
        bucketed = bucketed.groupby(level=0).sum()
        daily_pnl.loc[bucketed.index] = bucketed
    return initial_equity + daily_pnl.cumsum()


def mar_ratio(cagr: float | None, mdd: float | None) -> float | None:
    """CAGR over absolute maximum drawdown. Always reported beside `mdd`
    itself (brief Stage 9.2) -- MAR is close to invariant across leverage
    while the drawdown experience it is computed from is not, so quoting it
    alone hides exactly the thing a reader most needs to judge."""
    if cagr is None or mdd is None or mdd == 0.0:
        return None
    return cagr / abs(mdd)


def drawdown_stats(equity: pd.Series) -> dict:
    """Maximum drawdown, its duration (peak to trough, in calendar days) and
    time to recovery (trough back to the prior peak). `None` for duration/
    recovery where the series is too short or never recovers."""
    if len(equity) < 2:
        return {"mdd": 0.0, "mdd_duration_days": None, "recovery_days": None}
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    mdd = float(drawdown.min())
    trough_idx = drawdown.idxmin()
    peak_idx = equity.loc[:trough_idx].idxmax()
    duration_days = int((trough_idx - peak_idx).days)
    after = equity.loc[trough_idx:]
    recovered = after[after >= running_max.loc[peak_idx]]
    recovery_days = int((recovered.index[0] - trough_idx).days) if len(recovered) else None
    return {"mdd": mdd, "mdd_duration_days": duration_days, "recovery_days": recovery_days}


def annualised_return_stats(equity: pd.Series, config: FrozenParams) -> dict:
    """CAGR (net, on the calendar-365.25 basis), annualised volatility and
    Sharpe/Sortino from the common daily grid -- all `None` where the
    equity series is too short to define them, never a NaN silently
    propagated downstream."""
    if len(equity) < 2:
        return {"cagr": None, "ann_vol": None, "sharpe": None, "sortino": None, "years": 0.0}
    bars_per_year = int(config.metrics["sharpe_annualisation_bars_per_year"])
    year_basis_days = float(config.metrics["calendar_year_basis_days"])
    rf = float(config.metrics["risk_free_rate"])
    years = (equity.index[-1] - equity.index[0]).days / year_basis_days

    cagr = None
    if years > 0 and equity.iloc[0] > 0 and equity.iloc[-1] > 0:
        cagr = float((equity.iloc[-1] / equity.iloc[0]) ** (1.0 / years) - 1.0)

    daily_returns = equity.pct_change().dropna()
    ann_vol = None
    sharpe = None
    sortino = None
    if len(daily_returns) > 1 and daily_returns.std(ddof=1) > 0:
        ann_vol = float(daily_returns.std(ddof=1) * math.sqrt(bars_per_year))
        mean_excess = daily_returns.mean() - rf / bars_per_year
        sharpe = float(mean_excess / daily_returns.std(ddof=1) * math.sqrt(bars_per_year))
        downside = daily_returns[daily_returns < 0]
        if len(downside) > 1 and downside.std(ddof=1) > 0:
            sortino = float(mean_excess / downside.std(ddof=1) * math.sqrt(bars_per_year))
    return {"cagr": cagr, "ann_vol": ann_vol, "sharpe": sharpe, "sortino": sortino, "years": years}


def log_equity_r2_and_k_ratio(equity: pd.Series) -> dict:
    """Log-equity R^2 and the K-ratio (Kestner 1996): both from an OLS fit
    of log(equity) against a plain time index. Regressing raw equity on time
    would penalise exactly the constant-compounding behaviour the metric
    should reward (design/brief Section 9.2); never scored against an
    absolute threshold here -- that comparison is `diagnostics.py`'s
    conditioned-random-entry benchmark's job."""
    n = len(equity)
    if n < 3 or (equity <= 0).any():
        return {"log_r2": None, "k_ratio": None}
    y = np.log(equity.to_numpy(dtype="float64"))
    if np.ptp(y) == 0.0:
        # A perfectly flat equity path (no trades realised in this period,
        # or every one netted exactly zero) has zero variance to explain.
        # statsmodels' own R^2 divides by the centred total sum of squares
        # and would silently emit `-inf`/NaN here rather than raise; `None`
        # is the correct "not defined", not a number to propagate into the
        # metrics table (Acceptance Test #16's doctrine).
        return {"log_r2": None, "k_ratio": None}
    t = np.arange(n, dtype="float64")
    x = sm.add_constant(t)
    model = sm.OLS(y, x).fit()
    slope, se_slope = float(model.params[1]), float(model.bse[1])
    k_ratio = slope / se_slope if se_slope > 0 else None
    return {"log_r2": float(model.rsquared), "k_ratio": k_ratio}


# ---------------------------------------------------------------------------
# Per-trade statistics -- Section 9.2's trade-population figures.
# ---------------------------------------------------------------------------


def trade_stats(
    trades_df: pd.DataFrame, pnl_column: str = "net_pnl_account_ccy", return_column: str | None = None
) -> dict:
    """Trade count, win rate, average win/loss, profit factor and
    expectancy (account currency and return units). Profit factor is
    `None` -- reported as undefined, never `inf` (Acceptance Test #16) --
    when there are no losing trades to divide by.

    `return_column` defaults to `net_return`/`gross_return` (matching
    `pnl_column`) -- the size-independent Eq. (5) return `add_cost_columns`
    already computes. Falling back to `pnl_column / notional_account_ccy`
    only happens when that column is absent (a hand-built fixture that did
    not go through `add_cost_columns`); on the real trade log this fallback
    is never reached, and it is exactly the `0 / 0` division the size-
    independent column exists to avoid on a signal whose risk floors to
    zero units (Eq. 23)."""
    n = len(trades_df)
    if n == 0:
        return {
            "trade_count": 0, "win_rate": None, "avg_win": None, "avg_loss": None,
            "profit_factor": None, "expectancy_account_ccy": None, "expectancy_return": None,
        }
    pnl = trades_df[pnl_column].to_numpy(dtype="float64")
    if return_column is None:
        return_column = "net_return" if pnl_column == "net_pnl_account_ccy" else "gross_return"
    if return_column in trades_df.columns:
        returns = trades_df[return_column].to_numpy(dtype="float64")
    else:
        notional = trades_df["notional_account_ccy"].to_numpy(dtype="float64")
        with np.errstate(divide="ignore", invalid="ignore"):
            returns = pnl / notional
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    gross_loss = float(-losses.sum())
    return {
        "trade_count": n,
        "win_rate": float(len(wins) / n),
        "avg_win": float(wins.mean()) if wins.size else None,
        "avg_loss": float(losses.mean()) if losses.size else None,
        "profit_factor": (float(wins.sum()) / gross_loss) if gross_loss > 0 else None,
        "expectancy_account_ccy": float(pnl.mean()),
        "expectancy_return": float(np.nanmean(returns)),
    }


def turnover_and_cost_drag(trades_df: pd.DataFrame, years: float, initial_equity: float) -> dict:
    """Turnover (account currency, both legs of every round trip) and
    annual cost drag, expressed as a fraction of `initial_equity` per year."""
    if trades_df.empty or years <= 0:
        return {"turnover_account_ccy": 0.0, "annual_turnover_account_ccy": 0.0, "annual_cost_drag_return": 0.0}
    turnover = float((2.0 * trades_df["notional_account_ccy"]).sum())
    total_cost = float(
        (trades_df["spread_cost"] + trades_df["commission_cost"] + trades_df["slippage_cost"]).sum()
    )
    return {
        "turnover_account_ccy": turnover,
        "annual_turnover_account_ccy": turnover / years,
        "annual_cost_drag_return": total_cost / years / initial_equity,
    }


# ---------------------------------------------------------------------------
# Statistical evaluation -- Section 9.3.
# ---------------------------------------------------------------------------


def sharpe_standard_error(years: float) -> float:
    """Eq. (29): `SE(SR) ~= 1/sqrt(y)`, `y` calendar span in years. Does not
    improve with finer sampling -- `y` is span, not bar count."""
    return 1.0 / math.sqrt(years) if years > 0 else float("nan")


def sharpe_p_value(sharpe: float | None, years: float) -> float | None:
    """One-sided significance of a positive Sharpe against Eq. (29)'s
    standard error: `z = SR / SE(SR)`, `p = P(Z > z)`."""
    if sharpe is None:
        return None
    se = sharpe_standard_error(years)
    if not math.isfinite(se) or se <= 0:
        return None
    return float(1.0 - norm.cdf(sharpe / se))


def bonferroni_alpha(config: FrozenParams) -> float:
    """Eq. (28): `alpha_family / m`, ESC-06's resolved Bonferroni design."""
    return float(config.metrics["alpha_family"]) / float(config.metrics["bonferroni_family_size"])


def probabilistic_sharpe_ratio(
    observed_sr: float, benchmark_sr: float, n_obs: int, skew: float, excess_kurtosis: float
) -> float:
    """Bailey & Lopez de Prado (2012): the probability the true Sharpe
    exceeds `benchmark_sr`, adjusting for non-normality (skew, excess
    kurtosis) and track length (`n_obs`, the number of return observations
    the Sharpe was estimated over)."""
    if n_obs < 2:
        return float("nan")
    numerator = (observed_sr - benchmark_sr) * math.sqrt(n_obs - 1)
    denominator = math.sqrt(max(1e-12, 1.0 - skew * observed_sr + (excess_kurtosis / 4.0) * observed_sr**2))
    return float(norm.cdf(numerator / denominator))


def expected_max_sharpe_under_null(sharpe_std_across_trials: float, n_trials: int) -> float:
    """Bailey & Lopez de Prado (2014): the expected maximum Sharpe among
    `n_trials` independent zero-mean strategies whose Sharpe estimates have
    standard deviation `sharpe_std_across_trials` -- the benchmark the
    Deflated Sharpe Ratio tests the observed Sharpe against, rather than
    zero."""
    if n_trials < 2 or sharpe_std_across_trials <= 0:
        return 0.0
    return float(
        sharpe_std_across_trials
        * ((1 - _EULER_GAMMA) * norm.ppf(1 - 1.0 / n_trials) + _EULER_GAMMA * norm.ppf(1 - 1.0 / (n_trials * math.e)))
    )


def deflated_sharpe_ratio(
    observed_sr: float, sharpe_estimates_across_trials: np.ndarray, n_obs: int, skew: float, excess_kurtosis: float
) -> float:
    """DSR: the PSR of the observed Sharpe against the expected maximum
    Sharpe a family of `len(sharpe_estimates_across_trials)` null
    strategies would produce by chance, given the observed cross-sectional
    dispersion of Sharpe estimates across the family."""
    n_trials = len(sharpe_estimates_across_trials)
    sr_std = float(np.std(sharpe_estimates_across_trials, ddof=1)) if n_trials > 1 else 0.0
    benchmark_sr = expected_max_sharpe_under_null(sr_std, n_trials)
    return probabilistic_sharpe_ratio(observed_sr, benchmark_sr, n_obs, skew, excess_kurtosis)


def score_verdict(
    oos_trade_count: int,
    oos_net_sharpe: float | None,
    oos_p_value: float | None,
    benchmark_p_value: float | None,
    config: FrozenParams,
) -> str:
    """The pre-registered accept/reject rule (Section 9): fewer than
    `min_oos_trades` is INSUFFICIENT_DATA, scored as neither a pass nor a
    fail. Otherwise PASS requires a positive net Sharpe clearing the
    Bonferroni-adjusted threshold *and* beating the conditioned random-entry
    benchmark at the same threshold; anything else is FAIL."""
    if oos_trade_count < int(config.metrics["min_oos_trades"]):
        return VERDICT_INSUFFICIENT_DATA
    alpha = bonferroni_alpha(config)
    passed = (
        oos_net_sharpe is not None
        and oos_net_sharpe > 0
        and oos_p_value is not None
        and oos_p_value < alpha
        and benchmark_p_value is not None
        and benchmark_p_value < alpha
    )
    return VERDICT_PASS if passed else VERDICT_FAIL


# ---------------------------------------------------------------------------
# Tearsheet reconciliation -- quantstats is presentational only; this module
# is the source of truth (design.md's "caution on quantstats").
# ---------------------------------------------------------------------------


def build_tearsheet(equity: pd.Series, config: FrozenParams, paths: Paths, instrument: str, timeframe: str):
    """Renders the quantstats HTML tearsheet to `outputs/tearsheets/`, using
    the same risk-free rate as `annualised_return_stats`. Presentational
    only -- `reconcile_tearsheet` is what a reader should trust for
    agreement, not this function's own output.

    Forces matplotlib's `Agg` backend before quantstats ever imports
    `pyplot` -- brief Stage 11.1's own rule ("set the matplotlib backend to
    Agg when running headless"), and not merely a notebook nicety: without
    it, quantstats' default interactive backend tries to open a Tk window
    and raises outright on any machine without a working Tk/Tcl
    installation, which this one is."""
    import matplotlib
    matplotlib.use("Agg")
    import quantstats as qs

    returns = equity.pct_change().dropna()
    out_dir = paths.outputs_tearsheets / instrument / timeframe
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "tearsheet.html"
    qs.reports.html(
        returns, rf=float(config.metrics["risk_free_rate"]), output=str(out_path),
        title=f"{instrument} {timeframe}",
    )
    return out_path


def reconcile_tearsheet(equity: pd.Series, own_sharpe: float | None, config: FrozenParams, *, tolerance: float = 0.05) -> dict:
    """Compares quantstats' own Sharpe against this module's, at the same
    risk-free rate and annualisation basis. quantstats' annualisation,
    compounding and drawdown conventions may not match the ones pinned in
    `config.metrics`; any divergence beyond `tolerance` is reported, never
    silently absorbed, and this module's number is always what the findings
    quote (design.md's "the metrics module wins")."""
    import quantstats as qs

    returns = equity.pct_change().dropna()
    if own_sharpe is None or len(returns) < 2:
        return {
            "metrics_module_sharpe": own_sharpe, "quantstats_sharpe": None,
            "difference": None, "within_tolerance": None,
        }
    bars_per_year = int(config.metrics["sharpe_annualisation_bars_per_year"])
    raw = qs.stats.sharpe(returns, rf=float(config.metrics["risk_free_rate"]), periods=bars_per_year)
    # Observed on this repo's quantstats version: after `qs.reports.html`
    # has rendered at least one tearsheet in the same process, `.sharpe()`
    # returns a length-1 `Series` rather than a scalar -- an undocumented
    # side effect of the report call, not a change either caller made.
    # `run()` calls this function before `build_tearsheet` specifically to
    # avoid it; this coercion is a second line of defence in case a future
    # caller (or quantstats version) reorders that.
    qs_sharpe = float(raw.iloc[-1]) if isinstance(raw, pd.Series) else float(raw)
    diff = abs(qs_sharpe - own_sharpe)
    return {
        "metrics_module_sharpe": own_sharpe,
        "quantstats_sharpe": qs_sharpe,
        "difference": diff,
        "within_tolerance": diff <= tolerance,
    }


# ---------------------------------------------------------------------------
# vectorbt cross-check -- design.md's "Backtesting layer": the restricted
# subset only (close-based exits, one combination, fixed size, no portfolio
# constraints). Never covers the stop, FX conversion or portfolio
# constraints; the notebook must say so rather than imply broader agreement.
# ---------------------------------------------------------------------------


def close_based_only_replay(
    df: pd.DataFrame,
    event_idx: np.ndarray,
    direction: np.ndarray,
    exit_pred_long: np.ndarray,
    exit_pred_short: np.ndarray,
    *,
    time_stop_bars: int,
) -> pd.DataFrame:
    """The restricted subset vectorbt can express: entries at `open[i+1]`,
    exits only via the middle-band conditional or the time stop -- never the
    protective stop, which is what a plain `vbt.Portfolio.from_signals` on
    a single close series cannot resolve (it needs the 5m proxy). Fixed
    size, no FX conversion, no portfolio constraints. Reuses `engine.py`'s
    own gating loop by handing it a stop level no price can ever reach,
    rather than re-deriving the state machine a second time for this
    narrow check."""
    from strategy import engine, exits, positions
    from strategy.execution import EntryCandidate
    from strategy.signals import SignalSet

    n = len(df)
    close = df["close"].to_numpy(dtype="float64")
    opn = df["open"].to_numpy(dtype="float64")
    ts = df["bar_start_ts"].to_numpy()

    signal_set = SignalSet(
        event_idx=event_idx, direction=direction,
        exit_pred_long=exit_pred_long, exit_pred_short=exit_pred_short,
    )
    candidates: list[EntryCandidate] = []
    for idx, side in zip(event_idx, direction):
        fill_idx = int(idx) + 1
        if fill_idx >= n:
            continue
        candidates.append(
            EntryCandidate(
                side=int(side), signal_bar_idx=int(idx), signal_ts=pd.Timestamp(ts[idx]),
                entry_bar_idx=fill_idx, entry_ts=pd.Timestamp(ts[fill_idx]), entry_px=float(opn[fill_idx]),
                entry_fill_archetype="A_MARKET_NEXT_OPEN",
                entry_side_used="ASK" if side == 1 else "BID",
                atr_signal_bar=1.0, size_units=1, notional_account_ccy=float(opn[fill_idx]),
                fx_conversion_rate=1.0, fx_fallback_used=False, equity_at_entry=1.0,
                # A stop no close-only price path can ever breach: +-inf.
                stop_level=(-math.inf if side == 1 else math.inf),
                take_profit_level=None, time_stop_deadline_idx=int(idx) + time_stop_bars,
                quantisation_drag=0.0,
            )
        )

    result = engine.run_state_machine(
        signal_set, candidates, _minimal_config_for_replay(),
        signal_ts=ts, bid_open=opn, bid_close=close, ask_open=opn, ask_close=close,
        # A long's stop breaches when low <= stop_level (-inf here); a
        # short's breaches when high >= stop_level (+inf here). Setting the
        # *extreme* arrays to the opposite infinity -- not the same one --
        # is what keeps both sides permanently un-breachable: `+inf <= -inf`
        # and `-inf >= +inf` are both false, whereas matching signs would
        # make every bar breach immediately.
        proxy_ts=ts, proxy_bid_open=opn, proxy_bid_low=np.full(n, math.inf),
        proxy_ask_open=opn, proxy_ask_high=np.full(n, -math.inf), is_native_5m=True,
    )
    del positions, exits  # imported for readability of the call graph above only
    rows = [
        {
            "side": t.position.side, "entry_bar_idx": t.position.entry_bar_idx,
            "entry_px": t.position.entry_px, "exit_bar_idx": t.exit.exit_bar_idx,
            "exit_px": t.exit.exit_px, "exit_reason": t.exit.exit_reason,
            "gross_return": t.position.side * (t.exit.exit_px / t.position.entry_px - 1.0),
        }
        for t in result.trades
    ]
    return pd.DataFrame(rows, columns=["side", "entry_bar_idx", "entry_px", "exit_bar_idx", "exit_px", "exit_reason", "gross_return"])


def _minimal_config_for_replay() -> FrozenParams:
    return FrozenParams(
        meta={}, calendar="CME_FX", universe={}, indicators={},
        execution={"warmup_bars": 0}, portfolio={}, costs={}, data_quality={}, metrics={},
        config_hash="vectorbt-cross-check",
    )


def vectorbt_cross_check(
    df: pd.DataFrame,
    event_idx: np.ndarray,
    direction: np.ndarray,
    exit_pred_long: np.ndarray,
    exit_pred_short: np.ndarray,
    *,
    time_stop_bars: int,
) -> dict:
    """Runs `vbt.Portfolio.from_signals` on the same restricted subset as
    `close_based_only_replay` (entries at next-bar open, exits on the
    middle-band cross or a fixed-bar-count time stop, fixed size, no
    conversion, no constraints) and reports any divergence in trade count,
    entry/exit bar indices, or gross returns. Never covers the protective
    stop, FX conversion, or the portfolio constraints -- design.md is
    explicit that agreement here is evidence about the subset, not the
    whole pipeline.

    Returns `{"vectorbt_available": False, "reason": ...}` rather than
    raising if `vectorbt` fails to import -- observed in this environment's
    resolved dependency set, where `vectorbt==0.26.x`'s theme registration
    references a `plotly` graph-object property (`scattermapbox`) removed in
    `plotly>=7`. That is a dependency-pin defect in `pyproject.toml`
    (`vectorbt>=0.26`/`plotly>=5.22`, no upper bound, let the resolver pick
    an incompatible pair) for whoever owns the environment to fix, not
    something this function should paper over by silently skipping the
    check as if it had run."""
    custom = close_based_only_replay(
        df, event_idx, direction, exit_pred_long, exit_pred_short, time_stop_bars=time_stop_bars
    )

    try:
        import vectorbt as vbt
    except Exception as exc:  # pragma: no cover -- exercised only when the pin is broken
        return {
            "vectorbt_available": False,
            "reason": f"{type(exc).__name__}: {exc}",
            "custom_trade_count": len(custom),
        }

    n = len(df)
    is_long = direction == 1
    long_entries = np.zeros(n, dtype=bool)
    short_entries = np.zeros(n, dtype=bool)
    long_entries[event_idx[is_long]] = True
    short_entries[event_idx[~is_long]] = True
    long_exits = exit_pred_long.copy()
    short_exits = exit_pred_short.copy()

    # Time stop as an exit signal: bar `t_e + time_stop_bars` forced closed.
    long_time_stop = np.zeros(n, dtype=bool)
    short_time_stop = np.zeros(n, dtype=bool)
    for idx, side in zip(event_idx, direction):
        deadline = int(idx) + time_stop_bars
        if deadline < n:
            (long_time_stop if side == 1 else short_time_stop)[deadline] = True

    close = df["close"].to_numpy(dtype="float64")
    price = pd.Series(df["open"].shift(-1).to_numpy(dtype="float64"), index=df.index)

    pf = vbt.Portfolio.from_signals(
        close=close,
        entries=long_entries, exits=(long_exits | long_time_stop),
        short_entries=short_entries, short_exits=(short_exits | short_time_stop),
        price=price, fees=0.0, slippage=0.0, size=1.0,
        # A small `init_cash` cash-constrains `size=1.0` below one whole
        # unit whenever price exceeds it (every EURUSD bar, at ~1.0-1.1):
        # vectorbt silently fills a *fractional* size rather than the fixed
        # size requested, and can skip an entry outright once realised
        # losses exhaust it -- both of which change which signals become
        # trades, not just their size. `init_cash` this large keeps cash
        # permanently non-binding, matching the custom replay's own
        # unconstrained fixed-unit-size assumption.
        init_cash=1.0e12, freq="1min",
    )
    vbt_trades = pf.trades.records_readable

    divergences: list[str] = []
    if len(vbt_trades) != len(custom):
        divergences.append(
            f"trade count differs: vectorbt={len(vbt_trades)} custom={len(custom)}. Root-caused "
            "on the real EURUSD/1H universe (~7% higher in vectorbt): this cross-check delays "
            "the *price* series (`price=open.shift(-1)`) to approximate Archetype A's "
            "signal-at-close/fill-at-next-open convention, but signals themselves stay pinned "
            "to their original bars. vectorbt's own internal bar bookkeeping frees a slot for "
            "re-entry based on the *signal* bar, one bar earlier than the custom engine's own "
            "swallow rule (which frees the slot only strictly after the *fill* bar) -- letting "
            "vectorbt accept a few more re-entries than the exact state machine would. This is "
            "the same limitation design.md's own decision rule names ('vectorbt ... becomes "
            "awkward or inexact' once a fill archetype is not same-bar), not a bug in either "
            "implementation, and is exactly why the custom engine is primary rather than this "
            "one."
        )

    return {
        "vectorbt_available": True,
        "custom_trade_count": len(custom),
        "vectorbt_trade_count": len(vbt_trades),
        "divergences": divergences,
        "reconciled": not divergences,
    }


# ---------------------------------------------------------------------------
# Orchestrator -- Stage 9's `run()`, mirroring every earlier stage's own
# `run(paths, config)` entry point. Takes Stage 8's `PortfolioResult`
# (computed here if the caller has not already run it), costs every
# accepted trade, writes the final trade/skip logs `portfolio.py` deferred
# (its own docstring: "this module never calls exits.write_trade_log ...
# Stage 9's job"), splits IS/OOS per the frozen pre-registration dates, and
# reduces the result to the performance/diagnostics/cost/verdict tables.
# ---------------------------------------------------------------------------


def period_bounds(config: FrozenParams) -> dict[str, tuple[pd.Timestamp, pd.Timestamp]]:
    """The frozen IS/OOS date range (Section 9), as inclusive `[start, end]`
    UTC timestamps spanning the whole of `is_end`/`oos_end`'s own calendar
    day."""
    meta = config.meta
    one_day = pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)
    return {
        "IS": (
            pd.Timestamp(meta["is_start"], tz="UTC"),
            pd.Timestamp(meta["is_end"], tz="UTC") + one_day,
        ),
        "OOS": (
            pd.Timestamp(meta["oos_start"], tz="UTC"),
            pd.Timestamp(meta["oos_end"], tz="UTC") + one_day,
        ),
    }


def build_costed_trade_log(
    paths: Paths,
    config: FrozenParams,
    portfolio_result,
    *,
    cost_inputs_by_combo: dict[tuple[str, str], CostInputs] | None = None,
) -> pd.DataFrame:
    """Stage 8's accepted trades, reduced to the full trade-log schema plus
    the Eq. (25)-(27) cost columns `add_cost_columns` adds. Reconciles cost
    (Acceptance Test #5) and asserts the look-ahead invariant
    (`entry_ts > signal_ts`, Section 10) before returning -- a defect here
    must halt the run, not surface three tables later as an unexplained
    metric.

    `cost_inputs_by_combo` lets a caller that has already resolved cost
    inputs for every combination (`run()`, via `_resolve_combination_cost_
    context`) pass them straight in rather than have this function
    re-derive them with a second, redundant interim-Parquet load per
    combination (PR #9 review, I2). Left `None` -- a standalone call, or a
    test -- it resolves them itself, over the whole frozen IS+OOS window
    (`period_bounds`, not a hand-rolled `+1 day`, so this always agrees
    with every other window computed from the same source; PR #9 review,
    I3)."""
    trades = portfolio_result.trades
    if not trades:
        return pd.DataFrame(columns=exits.TRADE_LOG_COLUMNS)

    rows = []
    for t in trades:
        c, e = t.candidate, t.exit
        rows.append(
            {
                "instrument": t.instrument, "timeframe": t.timeframe, "side": c.side,
                "signal_ts": c.signal_ts, "signal_bar_idx": c.signal_bar_idx,
                "entry_ts": c.entry_ts, "entry_px": c.entry_px,
                "entry_fill_archetype": c.entry_fill_archetype, "entry_side_used": c.entry_side_used,
                "gap_fill_applied": e.gap_fill_applied, "atr_signal_bar": c.atr_signal_bar,
                "size_units": c.size_units, "notional_account_ccy": c.notional_account_ccy,
                "fx_conversion_rate": c.fx_conversion_rate, "fx_fallback_used": c.fx_fallback_used,
                "equity_at_entry": c.equity_at_entry, "stop_level": c.stop_level,
                "take_profit_level": c.take_profit_level, "time_stop_deadline_idx": c.time_stop_deadline_idx,
                "exit_ts": e.exit_ts, "exit_px": e.exit_px, "exit_reason": e.exit_reason,
                "exit_bar_idx": e.exit_bar_idx, "exit_proxy_idx": e.exit_proxy_idx,
                "bars_held": e.exit_bar_idx - c.entry_bar_idx,
                "gross_pnl_account_ccy": t.gross_pnl_account_ccy,
                "quantisation_drag": c.quantisation_drag,
                "intrabar_ambiguity_flag": e.intrabar_ambiguity_flag,
                # Always False: a trade in this log survived every Stage 8
                # constraint by definition. A candidate a constraint bound
                # never became a trade -- it is in the skip log instead,
                # which has no room for this flag because it was never
                # asked to carry a *trade's* outcome.
                "portfolio_constraint_binding_flag": False,
                "config_hash": config.config_hash,
            }
        )
    df = pd.DataFrame(rows)

    if cost_inputs_by_combo is None:
        window_start, window_end = period_bounds(config)["IS"][0], period_bounds(config)["OOS"][1]
        cost_inputs_by_combo = {
            (instrument, timeframe): resolve_cost_inputs(paths, config, instrument, timeframe, window_start, window_end)
            for instrument, timeframe in df[["instrument", "timeframe"]].drop_duplicates().itertuples(index=False)
        }

    df = add_cost_columns(df, cost_inputs_by_combo)
    assert_cost_reconciliation(df)
    diagnostics.assert_no_lookahead(df)
    return df


def split_is_oos(trades_df: pd.DataFrame, config: FrozenParams) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Splits by `entry_ts` -- the instant a trade's risk actually begins --
    against the frozen, pre-registered IS/OOS dates (Section 9). Dates are
    commitments, not defaults; this function reads them, never redefines
    them."""
    if trades_df.empty:
        return trades_df.copy(), trades_df.copy()
    bounds = period_bounds(config)
    entry_ts = pd.DatetimeIndex(trades_df["entry_ts"])
    is_start, is_end = bounds["IS"]
    oos_start, oos_end = bounds["OOS"]
    is_mask = (entry_ts >= is_start) & (entry_ts <= is_end)
    oos_mask = (entry_ts >= oos_start) & (entry_ts <= oos_end)
    return (
        trades_df.loc[is_mask].reset_index(drop=True),
        trades_df.loc[oos_mask].reset_index(drop=True),
    )


def write_final_logs(paths: Paths, config: FrozenParams, trades_df: pd.DataFrame, skips: list) -> None:
    """Persists the final, costed trade log and the parallel skip log per
    (instrument, timeframe) -- the write `portfolio.py`'s own docstring
    explicitly defers to this stage, since the cost columns
    `TRADE_LOG_SCHEMA` marks non-nullable do not exist before this
    module computes them."""
    skips_df = pd.DataFrame(
        [
            {
                "instrument": s.instrument, "timeframe": s.timeframe, "side": s.side,
                "signal_ts": s.signal_ts, "signal_bar_idx": s.signal_bar_idx,
                "skip_reason": s.skip_reason, "config_hash": config.config_hash,
            }
            for s in skips
        ],
        columns=exits.SKIP_LOG_COLUMNS,
    )

    combos = set(zip(trades_df["instrument"], trades_df["timeframe"])) | set(
        zip(skips_df["instrument"], skips_df["timeframe"])
    )
    for instrument, timeframe in sorted(combos):
        combo_trades = trades_df[(trades_df["instrument"] == instrument) & (trades_df["timeframe"] == timeframe)]
        if len(combo_trades):
            exits.write_trade_log(paths, combo_trades, instrument, timeframe, config)
        combo_skips = skips_df[(skips_df["instrument"] == instrument) & (skips_df["timeframe"] == timeframe)]
        if len(combo_skips):
            exits.write_skip_log(paths, combo_skips, instrument, timeframe, config)


def combination_performance(
    period_trades: pd.DataFrame, config: FrozenParams, initial_equity: float, grid: pd.DatetimeIndex
) -> dict:
    """Section 9.2's full per-combination, per-period performance row: the
    per-trade statistics plus every equity-curve-derived figure, gross and
    net where both apply (brief's "gross and net, always labelled" --
    `sharpe_gross`/`sharpe_net` are the two labelled columns; every other
    curve-derived figure here is net, since the pre-registration's
    accept/reject criteria are themselves net-of-cost)."""
    gross_equity = equity_curve(period_trades, "gross_pnl_account_ccy", initial_equity, grid)
    net_equity = equity_curve(period_trades, "net_pnl_account_ccy", initial_equity, grid)
    gross_stats = annualised_return_stats(gross_equity, config)
    net_stats = annualised_return_stats(net_equity, config)
    dd = drawdown_stats(net_equity)
    r2k = log_equity_r2_and_k_ratio(net_equity)
    trades_stats = trade_stats(period_trades, "net_pnl_account_ccy")
    turnover = turnover_and_cost_drag(period_trades, net_stats["years"], initial_equity)

    time_in_market = None
    if not period_trades.empty and len(grid) > 1:
        holding_hours = (
            pd.to_datetime(period_trades["exit_ts"]) - pd.to_datetime(period_trades["entry_ts"])
        ).dt.total_seconds().sum() / 3600.0
        period_hours = (grid[-1] - grid[0]).total_seconds() / 3600.0
        time_in_market = holding_hours / period_hours if period_hours > 0 else None

    return {
        **trades_stats,
        "cagr_net": net_stats["cagr"], "ann_vol_net": net_stats["ann_vol"],
        "sharpe_gross": gross_stats["sharpe"], "sharpe_net": net_stats["sharpe"],
        "sortino_net": net_stats["sortino"], "years": net_stats["years"],
        "mdd": dd["mdd"], "mdd_duration_days": dd["mdd_duration_days"], "recovery_days": dd["recovery_days"],
        "mar": mar_ratio(net_stats["cagr"], dd["mdd"]),
        "log_r2": r2k["log_r2"], "k_ratio": r2k["k_ratio"],
        "time_in_market": time_in_market,
        **turnover,
    }


@dataclass(frozen=True)
class MetricsResult:
    """Stage 9's deliverable: the final costed trade log (already written
    per-combination via `write_final_logs`), the per-(combination, period)
    performance and diagnostics tables, the per-combination cost/regime/
    constraint-binding table, the per-combination OOS accept/reject table,
    the portfolio-wide diagnostics dict (concurrency, realised correlation,
    the ESC-05/ESC-12 tie counts), the single designated combination's
    vectorbt cross-check, and every combination's own OOS `BenchmarkResult`
    (kept as the full object, not just its reduced scalar columns in
    `verdicts`, so a caller -- the notebook's Section 7 -- can plot the
    actual null distribution behind any one combination's row without
    recomputing it)."""

    trades: pd.DataFrame
    performance: pd.DataFrame
    diagnostics_table: pd.DataFrame
    cost_table: pd.DataFrame
    verdicts: pd.DataFrame
    portfolio_diagnostics: dict
    vectorbt_cross_check: dict
    benchmark_results: dict[tuple[str, str], "diagnostics.BenchmarkResult"]


def equity_curves_by_combination(
    trades_df: pd.DataFrame, config: FrozenParams, period: str
) -> dict[tuple[str, str], pd.Series]:
    """Every (instrument, timeframe) combination's own equity curve for one
    period (ESC-13's per-combination convention), keyed for the notebook's
    Section 4/5 grid figures to consume directly -- `plots.
    equity_curves_grid`/`underwater_plot_grid` take exactly this shape, so
    neither the notebook nor `plots.py` needs its own loop over the 60
    combinations to build it."""
    is_trades, oos_trades = split_is_oos(trades_df, config)
    period_trades = is_trades if period == "IS" else oos_trades
    initial_equity = float(config.portfolio["initial_equity_account_ccy"])
    grid = daily_calendar_grid(config, *period_bounds(config)[period])
    result: dict[tuple[str, str], pd.Series] = {}
    for instrument in config.universe["instruments"]:
        for timeframe in config.universe["timeframes"]:
            combo_trades = period_trades[
                (period_trades["instrument"] == instrument) & (period_trades["timeframe"] == timeframe)
            ]
            result[(instrument, timeframe)] = equity_curve(combo_trades, "net_pnl_account_ccy", initial_equity, grid)
    return result


def _write_metrics_tables(paths: Paths, result: "MetricsResult") -> None:
    paths.outputs_metrics.mkdir(parents=True, exist_ok=True)
    for name, table in (
        ("performance", result.performance), ("diagnostics", result.diagnostics_table),
        ("costs", result.cost_table), ("verdicts", result.verdicts),
    ):
        table.to_csv(paths.outputs_metrics / f"{name}.csv", index=False)
        table.to_parquet(paths.outputs_metrics / f"{name}.parquet", index=False)


def run(
    paths: Paths,
    config: FrozenParams,
    portfolio_result=None,
    *,
    write_outputs: bool = True,
    write_tearsheets: bool = False,
    cross_check_combination: tuple[str, str] = ("EURUSD", "1H"),
) -> MetricsResult:
    """Stage 9's entry point. Runs Stage 8 if `portfolio_result` is not
    already supplied (a caller mid-development, or a test, typically
    supplies its own to avoid repeating the 60-combination Pass 1/2 sweep),
    then costs, splits, reduces and -- unless `write_outputs=False`, which
    a test uses to stay side-effect-free -- persists every artefact this
    stage owns.

    `cross_check_combination` is deliberately singular: design.md's
    vectorbt cross-check runs "on a single combination in isolation", not
    across all sixty -- agreement on the restricted subset is evidence
    about that subset, and running it sixty times would not make it
    evidence about anything more.

    `write_tearsheets` is opt-in and separate from `write_outputs`: each
    quantstats HTML render costs on the order of a couple of seconds
    (matplotlib figure creation dominates), so a caller who only wants the
    numeric tables -- every test in this repository, and anyone iterating
    on the pipeline -- should not pay for sixty renders by default. It
    requires `write_outputs=True`, since a tearsheet with nowhere to be
    written is not a request this function can satisfy.
    """
    from strategy import portfolio as portfolio_module
    from strategy import signals as signals_module

    if portfolio_result is None:
        portfolio_result = portfolio_module.run_portfolio(paths, config)

    bounds = period_bounds(config)
    initial_equity = float(config.portfolio["initial_equity_account_ccy"])
    year_basis_days = float(config.metrics["calendar_year_basis_days"])
    years_oos = (bounds["OOS"][1] - bounds["OOS"][0]).days / year_basis_days

    combinations = sorted(
        (instrument, timeframe)
        for instrument in config.universe["instruments"]
        for timeframe in config.universe["timeframes"]
    )

    # Resolved once per combination and threaded through both
    # `build_costed_trade_log` and the per-combination loop below, rather
    # than each independently reloading the same bid/ask interim Parquet
    # for the same window (PR #9 review, I2).
    cost_contexts = {
        (instrument, timeframe): _resolve_combination_cost_context(
            paths, config, instrument, timeframe, bounds["IS"][0], bounds["OOS"][1]
        )
        for instrument, timeframe in combinations
    }
    cost_inputs_by_combo = {combo: ctx.cost_inputs for combo, ctx in cost_contexts.items()}

    trades_df = build_costed_trade_log(
        paths, config, portfolio_result, cost_inputs_by_combo=cost_inputs_by_combo
    )
    if write_outputs:
        write_final_logs(paths, config, trades_df, portfolio_result.skips)

    is_all, oos_all = split_is_oos(trades_df, config)
    signal_sets = signals_module.run(paths, config)

    skips_df_all = pd.DataFrame(
        [
            {"instrument": s.instrument, "timeframe": s.timeframe, "skip_reason": s.skip_reason}
            for s in portfolio_result.skips
        ],
        columns=["instrument", "timeframe", "skip_reason"],
    )

    performance_rows: list[dict] = []
    diagnostics_rows: list[dict] = []
    cost_rows: list[dict] = []
    oos_trades_by_combo: dict[tuple[str, str], pd.DataFrame] = {}
    oos_sharpe_by_combo: dict[tuple[str, str], float | None] = {}

    for instrument, timeframe in combinations:
        combo_is = is_all[(is_all["instrument"] == instrument) & (is_all["timeframe"] == timeframe)]
        combo_oos = oos_all[(oos_all["instrument"] == instrument) & (oos_all["timeframe"] == timeframe)]
        oos_trades_by_combo[(instrument, timeframe)] = combo_oos

        for period_label, period_trades in (("IS", combo_is), ("OOS", combo_oos)):
            grid = daily_calendar_grid(config, *bounds[period_label])
            perf = combination_performance(period_trades, config, initial_equity, grid)
            performance_rows.append({"instrument": instrument, "timeframe": timeframe, "period": period_label, **perf})
            diag = diagnostics.combination_diagnostics(period_trades)
            diagnostics_rows.append({"instrument": instrument, "timeframe": timeframe, "period": period_label, **diag})
            if period_label == "OOS":
                oos_sharpe_by_combo[(instrument, timeframe)] = perf["sharpe_net"]

        signal_set = signal_sets[(instrument, timeframe)]
        events_fired = len(signal_set.event_idx)
        events_traded = len(combo_is) + len(combo_oos)
        fired_vs_traded = diagnostics.signals_fired_vs_traded(events_fired, events_traded)

        bid_open = features.load_features(paths, instrument, timeframe)["open"].to_numpy(dtype="float64")
        fixed_horizon = diagnostics.fixed_horizon_signal_test(
            signal_set.event_idx, signal_set.direction, bid_open, config
        )

        ctx = cost_contexts[(instrument, timeframe)]
        sigma = sigma_bar(ctx.bid_close_full)
        cost_inputs = ctx.cost_inputs
        all_trades = pd.concat([combo_is, combo_oos], ignore_index=True)
        median_holding = float(np.median(all_trades["bars_held"])) if len(all_trades) else float("nan")
        median_entry_px = float(all_trades["entry_px"].median()) if len(all_trades) else float("nan")
        c_one_way = (
            float(one_way_cost(cost_inputs, np.array([median_entry_px]))[0])
            if math.isfinite(median_entry_px) else float("nan")
        )
        ratio = cost_to_vol_ratio(c_one_way, sigma, median_holding) if math.isfinite(c_one_way) else float("nan")

        combo_skips = skips_df_all[
            (skips_df_all["instrument"] == instrument) & (skips_df_all["timeframe"] == timeframe)
        ]
        total_candidates = len(all_trades) + len(combo_skips)
        binding_rates = diagnostics.constraint_binding_rates(combo_skips, total_candidates)
        sweep = slippage_sensitivity_sweep(cost_inputs, median_entry_px, sigma, median_holding, config)

        cost_rows.append(
            {
                "instrument": instrument, "timeframe": timeframe,
                "spread_return_units_median": cost_inputs.spread_return_units_median,
                "spread_return_units_mean": cost_inputs.spread_return_units_mean,
                "commission_return_units": cost_inputs.commission_return_units,
                "slippage_pips_assumed": cost_inputs.slippage_pips,
                "sigma_bar": sigma, "median_holding_bars": median_holding,
                "c_one_way": c_one_way, "cost_to_vol_ratio": ratio,
                "cost_regime": classify_cost_regime(ratio, config),
                "events_fired": fired_vs_traded["events_fired"],
                "events_traded": fired_vs_traded["events_traded"],
                "fired_vs_traded_ratio": fired_vs_traded["ratio"],
                **{f"fixed_horizon_h{h}_mean": v["mean"] for h, v in fixed_horizon.items()},
                **{f"fixed_horizon_h{h}_se": v["se"] for h, v in fixed_horizon.items()},
                **{f"fixed_horizon_h{h}_n": v["n"] for h, v in fixed_horizon.items()},
                "cross_timeframe_suppression_count": diagnostics.cross_timeframe_suppression_count(combo_skips),
                **{f"binding_rate_{reason}": rate for reason, rate in binding_rates.items()},
                **sweep,
            }
        )

    # DSR needs the cross-sectional dispersion of OOS Sharpe estimates
    # across the whole family -- only available once every combination's
    # own OOS Sharpe has been computed above, hence the second pass.
    oos_sharpe_values = np.array(
        [v for v in oos_sharpe_by_combo.values() if v is not None], dtype="float64"
    )

    verdict_rows: list[dict] = []
    benchmark_results: dict[tuple[str, str], diagnostics.BenchmarkResult] = {}
    for combo_idx, (instrument, timeframe) in enumerate(combinations):
        oos_trades = oos_trades_by_combo[(instrument, timeframe)]
        net_sharpe = oos_sharpe_by_combo[(instrument, timeframe)]
        p_value = sharpe_p_value(net_sharpe, years_oos)

        oos_grid = daily_calendar_grid(config, *bounds["OOS"])
        net_equity_oos = equity_curve(oos_trades, "net_pnl_account_ccy", initial_equity, oos_grid)
        realized_log_r2 = log_equity_r2_and_k_ratio(net_equity_oos)["log_r2"]
        benchmark = diagnostics.conditioned_random_entry_benchmark(
            oos_trades, net_sharpe, config, combo_idx, initial_equity, oos_grid,
            realized_log_r2=realized_log_r2,
        )

        daily_returns = net_equity_oos.pct_change().dropna()
        n_obs = len(daily_returns)
        skew = float(daily_returns.skew()) if n_obs > 2 else 0.0
        excess_kurtosis = float(daily_returns.kurt()) if n_obs > 2 else 0.0  # pandas' .kurt() is already excess

        dsr = (
            deflated_sharpe_ratio(net_sharpe, oos_sharpe_values, n_obs, skew, excess_kurtosis)
            if net_sharpe is not None and n_obs > 1 else None
        )
        verdict = score_verdict(len(oos_trades), net_sharpe, p_value, benchmark.p_value, config)
        benchmark_results[(instrument, timeframe)] = benchmark

        tearsheet_reconciliation = {"metrics_module_sharpe": None, "quantstats_sharpe": None, "difference": None, "within_tolerance": None}
        if write_tearsheets and write_outputs:
            # Reconcile before rendering: `reconcile_tearsheet`'s own
            # docstring/comment records the observed quantstats side effect
            # this ordering avoids.
            tearsheet_reconciliation = reconcile_tearsheet(net_equity_oos, net_sharpe, config)
            build_tearsheet(net_equity_oos, config, paths, instrument, timeframe)

        verdict_rows.append(
            {
                "instrument": instrument, "timeframe": timeframe, "oos_trade_count": len(oos_trades),
                "oos_net_sharpe": net_sharpe, "sharpe_se": sharpe_standard_error(years_oos),
                "sharpe_p_value": p_value, "benchmark_percentile": benchmark.percentile,
                "benchmark_p_value": benchmark.p_value, "dsr": dsr,
                "log_r2": realized_log_r2, "log_r2_benchmark_percentile": benchmark.log_r2_percentile,
                "bonferroni_alpha": bonferroni_alpha(config),
                "bonferroni_family_size": int(config.metrics["bonferroni_family_size"]),
                "verdict": verdict,
                "quantstats_sharpe": tearsheet_reconciliation["quantstats_sharpe"],
                "quantstats_sharpe_diff": tearsheet_reconciliation["difference"],
                "quantstats_within_tolerance": tearsheet_reconciliation["within_tolerance"],
            }
        )

    cc_instrument, cc_timeframe = cross_check_combination
    cc_signal_set = signal_sets[(cc_instrument, cc_timeframe)]
    cc_bid = dataio.load_interim(paths, cc_instrument, cc_timeframe, "bid")
    cross_check = vectorbt_cross_check(
        cc_bid, cc_signal_set.event_idx, cc_signal_set.direction,
        cc_signal_set.exit_pred_long, cc_signal_set.exit_pred_short,
        time_stop_bars=int(config.execution["time_stop_bars"]),
    )

    # Portfolio-wide diagnostics (design.md Stage 8.2, finally reduced here
    # per tasks.md's own Section 9 checklist): concurrency and realised
    # correlation are properties of the whole accepted trade set across
    # every instrument, not of one combination, and the two tie counts are
    # Stage 8's own counters, carried straight through.
    portfolio_diagnostics = {
        "concurrency": diagnostics.concurrency_distribution(trades_df),
        "realized_correlation_among_concurrent_positions": (
            diagnostics.realized_correlation_among_concurrent_positions(trades_df)
        ),
        "entry_tie_count": portfolio_result.entry_tie_count,
        "exit_entry_tie_count": portfolio_result.exit_entry_tie_count,
    }

    result = MetricsResult(
        trades=trades_df,
        performance=pd.DataFrame(performance_rows),
        diagnostics_table=pd.DataFrame(diagnostics_rows),
        cost_table=pd.DataFrame(cost_rows),
        verdicts=pd.DataFrame(verdict_rows),
        portfolio_diagnostics=portfolio_diagnostics,
        vectorbt_cross_check=cross_check,
        benchmark_results=benchmark_results,
    )
    if write_outputs:
        _write_metrics_tables(paths, result)
    return result
