"""Stage 4: everything fixed at the moment of entry — fill price, position
size, stop level, the time-stop deadline, and the pre-trade leverage check.
See specs/execution-model/spec.md.

Computed **vectorised over the ungated event index** — the same population
Stage 3 produced, not yet gated by `state_t = FLAT`. Stage 7's state machine
decides which of these precomputed candidates is actually realised; nothing
here knows about position state.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from strategy.config import FrozenParams
from strategy.errors import ExecutionIntegrityError, SpecificationGapError

# Tolerance for the Eq. (23) sizing round-trip check. Floating-point
# comparison epsilon, not a strategy parameter (mirrors features.py's
# _BANDWIDTH_IDENTITY_RTOL/ATOL).
_ROUND_TRIP_RTOL = 1e-9
_ROUND_TRIP_ATOL = 1e-9


@dataclass(frozen=True)
class EntryCandidate:
    """One ungated event's would-be entry, fully determined at the moment of
    entry. `take_profit_level` is always `None` — the specification defines
    no profit target (Stage 4 requirement: "Assert the absence of every
    unrequested mechanism")."""

    side: int  # +1 long, -1 short
    signal_bar_idx: int  # row i
    signal_ts: pd.Timestamp
    entry_bar_idx: int  # row i+1, the fill bar -- ESC-01's "entry_i" convention
    entry_ts: pd.Timestamp  # row i+1's timestamp
    entry_px: float  # ask[i+1] for longs, bid[i+1] for shorts
    entry_fill_archetype: str
    entry_side_used: str  # "ASK" or "BID"
    atr_signal_bar: float  # ATR[i] — the ESC-01 provenance field
    size_units: int
    notional_account_ccy: float
    fx_conversion_rate: float
    fx_fallback_used: bool
    equity_at_entry: float
    stop_level: float
    take_profit_level: None
    time_stop_deadline_idx: int
    quantisation_drag: float


@dataclass(frozen=True)
class SkippedSignal:
    """An ungated event that never became a candidate — either it had no
    `i+1` row (`LAST_ROW`) or its sized notional breached the leverage cap
    (`LEVERAGE_CAP`, ESC-03)."""

    signal_bar_idx: int
    signal_ts: pd.Timestamp
    side: int
    skip_reason: str


def fx_quote_to_usd(
    query_ts: pd.Series,
    *,
    rule: str,
    conversion_series: pd.DataFrame | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Eq. (24): `FX_quote->USD(t)`, joined by `bar_start_ts` via `merge_asof`
    (direction backward), never by row position — two series with gaps in
    different places would silently misalign under a positional join.

    `rule` is one of `"identity"` (factor 1, e.g. EURUSD — already
    USD-quoted), `"inverse"` (factor `1/conversion_instrument(t)`, e.g.
    USDJPY-quoted pairs), or `"direct"` (factor `conversion_instrument(t)`
    itself, e.g. EURGBP via GBPUSD). `conversion_series` is the conversion
    instrument's own bid `(bar_start_ts, close)` series; required unless
    `rule == "identity"`.

    Returns `(rate, fallback_used)`, both aligned to `query_ts`.
    `fallback_used[j]` is `True` wherever no exact-timestamp match existed
    and the nearest prior bar was substituted.

    Raises `ExecutionIntegrityError` if any query timestamp precedes every
    row of `conversion_series` — `merge_asof(direction="backward")` then has
    no prior bar to substitute and returns `NaN`, which is not a fallback
    and must not be reported as one.
    """
    n = len(query_ts)
    if rule == "identity":
        return np.ones(n, dtype="float64"), np.zeros(n, dtype=bool)
    if conversion_series is None:
        raise ValueError(f"rule={rule!r} requires a conversion_series")
    if rule not in ("inverse", "direct"):
        raise ValueError(f"unknown fx rule {rule!r}")

    left = pd.DataFrame({"bar_start_ts": pd.Series(query_ts).to_numpy()})
    right = conversion_series[["bar_start_ts", "close"]].sort_values("bar_start_ts").copy()
    right["matched_ts"] = right["bar_start_ts"]
    merged = pd.merge_asof(left, right, on="bar_start_ts", direction="backward")

    raw_price = merged["close"].to_numpy(dtype="float64")
    if np.any(np.isnan(raw_price)):
        raise ExecutionIntegrityError(
            "FX conversion lookup found no prior bar in conversion_series for "
            "at least one query timestamp; there is no rate to substitute, "
            "let alone report as a nearest-prior fallback"
        )
    fallback_used = (merged["matched_ts"] != merged["bar_start_ts"]).to_numpy()
    rate = 1.0 / raw_price if rule == "inverse" else raw_price
    return rate, fallback_used


def position_size(
    equity: float,
    atr_signal_bar: np.ndarray,
    fx_rate: np.ndarray,
    *,
    r_target: float,
    k_stop: float,
    step: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Eq. (23): `floor(Equity * r_target / (k_stop * ATR_t * FX_quote_to_USD(t)))`,
    floored to `step` whole base-currency units. Returns
    `(size_units, quantisation_drag)`; `quantisation_drag` is the risk
    budget minus the realised risk-at-stop, always `>= 0` since flooring
    never sizes above budget.

    Raises `ExecutionIntegrityError` if `atr_signal_bar` or `fx_rate` is not
    finite and strictly positive everywhere: dividing by a zero or NaN risk
    distance produces a non-finite `raw_units`, whose cast to `int64` is
    undefined rather than a controlled failure, and `_assert_sizing_round_trip`
    cannot be relied on to catch every such case downstream (a NaN drag
    satisfies neither branch of that check, and a zero drag results whenever
    `equity` is also zero, regardless of `size_units`). `<= 0.0` alone is not
    enough here: `NaN <= 0.0` is `False`, so a NaN input would silently pass
    a positivity-only check.

    Also raises `ExecutionIntegrityError` if `equity` itself is not finite
    and strictly positive. This matters beyond Pass 1's own fixed equity:
    Stage 8's Pass 2 (`portfolio.py`) calls this against a *running* equity
    that P&L updates trade by trade, and a large enough single-trade loss
    (Eq. (21)'s gap-fill convention already realises losses many multiples
    of the nominal risk budget on real data) could in principle drive it
    negative. Un-guarded, negative equity produces a sign-flipped
    `size_units` -- `floor` of a negative `raw_units` -- and, worse, the
    leverage check that would normally reject an oversized position
    silently *fails* to catch it for exactly the instruments where it
    would otherwise bind (both sides of `notional > leverage_cap * equity`
    flip sign together). Rejecting the precondition here closes that hole
    at its root rather than relying on some other check downstream to
    catch the fallout by coincidence."""
    if not math.isfinite(equity) or equity <= 0.0:
        raise ExecutionIntegrityError(
            "position sizing requires a finite, strictly positive equity; "
            f"got {equity!r} -- a non-positive or non-finite equity would "
            "size a position with the wrong sign or magnitude, and can "
            "silently defeat the leverage-cap check downstream"
        )
    if np.any(~np.isfinite(atr_signal_bar)) or np.any(atr_signal_bar <= 0.0):
        raise ExecutionIntegrityError(
            "position sizing requires a finite, strictly positive ATR at "
            "the signal bar; a non-positive or non-finite value would "
            "divide by zero or propagate as NaN"
        )
    if np.any(~np.isfinite(fx_rate)) or np.any(fx_rate <= 0.0):
        raise ExecutionIntegrityError(
            "position sizing requires a finite, strictly positive FX "
            "conversion rate; a non-positive or non-finite value would "
            "divide by zero or propagate as NaN"
        )
    risk_budget = equity * r_target
    risk_distance_per_unit = k_stop * atr_signal_bar * fx_rate
    raw_units = risk_budget / risk_distance_per_unit
    size_units = (np.floor(raw_units / step) * step).astype(np.int64)
    realised_risk = size_units * risk_distance_per_unit
    quantisation_drag = risk_budget - realised_risk
    return size_units, quantisation_drag


def stop_level(
    entry_px: np.ndarray, atr_signal_bar: np.ndarray, side: np.ndarray, *, k_stop: float
) -> np.ndarray:
    """Eq. (20): `entry_px - k_stop*ATR_t` for a long, `entry_px + k_stop*ATR_t`
    for a short — `entry_px - side*k_stop*ATR_t` covers both since `side` is
    `+1`/`-1`. Fixed once here; never recalculated (Stage 5's job is only to
    assert it stays that way)."""
    return entry_px - side * k_stop * atr_signal_bar


def notional_account_ccy(
    size_units: np.ndarray, entry_px: np.ndarray, fx_rate: np.ndarray
) -> np.ndarray:
    """`size_units` (base-currency units) times `entry_px` (quote per base)
    gives notional in quote-currency terms; `fx_rate` — the same Eq. (24)
    factor used for sizing — converts that into account currency. This
    generalises correctly across all three `fx_quote_to_usd` rules: for an
    `identity` instrument (EURUSD) it is `size_units * entry_px`; for an
    `inverse` instrument sized in its own base currency (USDJPY, base=USD)
    `entry_px` and `fx_rate` are each ~`1/the other` (a same-instrument
    conversion), so the product is approximately `size_units` itself in USD
    terms — approximately, not exactly, since `entry_px` is read at the
    fill bar and `fx_rate` at the signal bar, and can differ in price
    side too."""
    return size_units * entry_px * fx_rate


def breaches_leverage_cap(notional: np.ndarray, equity: float, leverage_cap: float) -> np.ndarray:
    """20:1 notional-to-equity cap (Section 5), hard-enforced pre-trade.
    Strict `>`: a position landing exactly at the cap does not breach it."""
    return notional > leverage_cap * equity


def _assert_sizing_round_trip(
    quantisation_drag: np.ndarray, risk_distance_per_unit: np.ndarray, step: int
) -> None:
    """Brief Stage 4.2's verification: the sizing round trip must close to
    within one quantisation step. Validates the whole Eq. (23) chain,
    including the FX conversion, in one cheap vectorised check. Raises
    `ExecutionIntegrityError` rather than a bare `assert` — `assert` is
    compiled out under `python -O`/`PYTHONOPTIMIZE=1`."""
    upper_bound = step * risk_distance_per_unit
    if np.any(quantisation_drag < -_ROUND_TRIP_ATOL) or np.any(
        quantisation_drag > upper_bound + _ROUND_TRIP_RTOL * upper_bound + _ROUND_TRIP_ATOL
    ):
        raise ExecutionIntegrityError(
            "sizing round trip failed: quantisation_drag falls outside "
            "[0, one quantisation step) for at least one candidate"
        )


def compute_candidates(
    event_idx: np.ndarray,
    direction: np.ndarray,
    features: pd.DataFrame,
    ask_open: pd.Series,
    equity: float,
    config: FrozenParams,
    *,
    fx_rule: str,
    fx_conversion_series: pd.DataFrame | None = None,
) -> tuple[list[EntryCandidate], list[SkippedSignal]]:
    """Stage 4 deliverable for one (instrument, timeframe) combination:
    an `EntryCandidate` or a `SkippedSignal` for every ungated event in
    `event_idx`/`direction` (Stage 3's `SignalSet`).

    `features` is the Stage 2 bid feature table (needs `bar_start_ts`,
    `open`, `atr`); `ask_open` is the ask series' own `open` column, row-
    aligned with `features` (Stage 1 guarantees bid/ask timestamp-set
    identity). `equity` is a single value applied uniformly to every
    candidate here — Pass 1 only, per design.md's two-pass architecture;
    Pass 2 (Stage 8, not yet implemented) recomputes every size against
    running shared portfolio equity and never reuses these (ESC-02).
    `fx_rule`/`fx_conversion_series` are resolved by the caller from
    `config.universe.fx_conversion[instrument]` — this function stays
    agnostic to which instrument it is sizing, like `features.py`/
    `signals.py` before it.
    """
    exec_cfg = config.execution

    # Every config-driven behaviour selector is validated unconditionally,
    # before the last-row filter below can short-circuit past it on a
    # combination with no valid events. An unsupported value must halt the
    # run rather than have the code silently keep doing what it always does
    # while labelling the output with whatever the config says.
    rounding = str(exec_cfg["rounding"])
    if rounding != "floor":
        raise SpecificationGapError(
            f"unsupported rounding mode {rounding!r}; only 'floor' is implemented"
        )
    archetype = str(exec_cfg["entry_fill_archetype"])
    if archetype != "A_MARKET_NEXT_OPEN":
        raise SpecificationGapError(
            f"unsupported entry fill archetype {archetype!r}; only "
            "'A_MARKET_NEXT_OPEN' is implemented"
        )
    leverage_breach_remedy = str(exec_cfg["leverage_breach_remedy"])
    if leverage_breach_remedy != "skip_and_log":
        raise SpecificationGapError(
            f"unsupported leverage breach remedy {leverage_breach_remedy!r}; only "
            "'skip_and_log' is implemented"
        )

    n = len(features)
    last_row = n - 1

    bar_ts = features["bar_start_ts"].to_numpy()
    last_row_mask = event_idx >= last_row
    valid_mask = ~last_row_mask

    skips: list[SkippedSignal] = [
        SkippedSignal(
            signal_bar_idx=int(i),
            signal_ts=pd.Timestamp(bar_ts[i]),
            side=int(s),
            skip_reason="LAST_ROW",
        )
        for i, s in zip(event_idx[last_row_mask], direction[last_row_mask])
    ]

    idx = event_idx[valid_mask]
    side_arr = direction[valid_mask]
    if len(idx) == 0:
        return [], skips

    fill_idx = idx + 1
    ask_open_arr = ask_open.to_numpy(dtype="float64")
    bid_open_arr = features["open"].to_numpy(dtype="float64")
    atr_arr = features["atr"].to_numpy(dtype="float64")

    is_long = side_arr == 1
    entry_px = np.where(is_long, ask_open_arr[fill_idx], bid_open_arr[fill_idx])
    entry_side_used = np.where(is_long, "ASK", "BID")
    entry_ts = bar_ts[fill_idx]
    signal_ts = bar_ts[idx]
    atr_signal_bar = atr_arr[idx]

    fx_rate, fx_fallback = fx_quote_to_usd(
        pd.Series(signal_ts), rule=fx_rule, conversion_series=fx_conversion_series
    )

    r_target = float(exec_cfg["r_target"])
    k_stop = float(exec_cfg["k_stop"])
    step = int(exec_cfg["size_step"])
    time_stop_bars = int(exec_cfg["time_stop_bars"])
    leverage_cap = float(exec_cfg["leverage_cap"])

    size_units, drag = position_size(
        equity, atr_signal_bar, fx_rate, r_target=r_target, k_stop=k_stop, step=step
    )
    _assert_sizing_round_trip(drag, k_stop * atr_signal_bar * fx_rate, step)

    stop = stop_level(entry_px, atr_signal_bar, side_arr, k_stop=k_stop)
    notional = notional_account_ccy(size_units, entry_px, fx_rate)
    breach = breaches_leverage_cap(notional, equity, leverage_cap)

    candidates: list[EntryCandidate] = []
    for j in range(len(idx)):
        if breach[j]:
            skips.append(
                SkippedSignal(
                    signal_bar_idx=int(idx[j]),
                    signal_ts=pd.Timestamp(signal_ts[j]),
                    side=int(side_arr[j]),
                    skip_reason="LEVERAGE_CAP",
                )
            )
            continue
        candidates.append(
            EntryCandidate(
                side=int(side_arr[j]),
                signal_bar_idx=int(idx[j]),
                signal_ts=pd.Timestamp(signal_ts[j]),
                entry_bar_idx=int(fill_idx[j]),
                entry_ts=pd.Timestamp(entry_ts[j]),
                entry_px=float(entry_px[j]),
                entry_fill_archetype=archetype,
                entry_side_used=str(entry_side_used[j]),
                atr_signal_bar=float(atr_signal_bar[j]),
                size_units=int(size_units[j]),
                notional_account_ccy=float(notional[j]),
                fx_conversion_rate=float(fx_rate[j]),
                fx_fallback_used=bool(fx_fallback[j]),
                equity_at_entry=float(equity),
                stop_level=float(stop[j]),
                take_profit_level=None,
                time_stop_deadline_idx=int(idx[j]) + time_stop_bars,
                quantisation_drag=float(drag[j]),
            )
        )

    return candidates, skips
