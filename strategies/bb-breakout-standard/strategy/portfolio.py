"""Stage 8: portfolio-level aggregation across all 60 (instrument, timeframe)
combinations. Mandatory here -- not a default -- because two resolved
escalation items couple every combination together: ESC-02's single shared
fixed-fractional equity, and ESC-04's cross-timeframe one-position-per-
instrument suppression. Per-combination results are therefore **not**
standalone; Pass 2 can veto an entry a sleeve's own Stage 7 state machine
considered legal. See specs/portfolio-aggregation/spec.md.

Two-pass architecture (design.md's "map/scan split"):

**Pass 1** (`run_pass1`): Stages 2-7 per combination, independently, at
`config.portfolio["initial_equity_account_ccy"]`. Every one of Pass 1's own
sizing numbers is scratch, thrown away and replaced in Pass 2 -- ESC-02:
"Pass 2 must ... never reuse Pass 1's." What Pass 1 keeps that Pass 2 cannot
re-derive is exactly what never depends on equity in the first place: the
exit's timing/price/reason (Stage 6's barriers are set from ATR and price
levels, never from position size) and the entry's own fill timestamp, fill
price and stop level (Eqs. 20-22 never reference equity). See
`PortfolioCandidate`.

**Pass 2** (`run_pass2`), the genuinely sequential scan: merges every
combination's candidate trades into one chronologically ordered stream and
walks it once with a priority queue rather than a presorted list, because an
EXIT event is only knowable once its ENTRY has actually been *accepted* -- a
skipped entry never opens, so it never exits, and the naive "sort all
entries and exits up front" approach cannot know that in advance. At each
ENTRY event: skip and log if another timeframe already holds that instrument
(ESC-04); resize against the running portfolio equity, never Pass 1's fixed
value; skip and log if the resized position alone breaches the leverage cap
at the *current* equity; skip and log if adding its risk-at-stop would push
the portfolio's aggregate open risk past the 5% cap (Section 5). Otherwise
open it, track its risk-at-stop, and schedule its EXIT event.

**Equity basis, and why it is provisional (ESC-11).** Every accepted trade's
realised P&L updates one running equity figure, used both to resize every
later entry and to test the aggregate cap -- but that P&L is computed here
as *gross* (price return only), because Stage 9's empirical cost model does
not exist until after this stage runs. `PortfolioResult.equity_curve` is
therefore the shared *sizing-feedback* equity Stage 8 itself depends on, not
a net-of-cost performance record; Stage 9 computes its own net equity curve
from this same accepted-trade set once costs are known, and must never
present this one as if it were that. The same P&L also reuses the
*entry-time* `fx_conversion_rate` for the whole holding period rather than
reading a fresh rate at exit -- for a non-identity-FX instrument (a JPY
cross, EURGBP) held for weeks (real 1D-sleeve trades on this data run past
two months), that rate can have drifted meaningfully by the close. Both
approximations are acceptable for the sizing-feedback loop this stage owns,
and both are Stage 9's to do properly once it computes real net P&L.

**Determinism (ESC-05, ESC-12).** Two sleeves' entries landing on the exact
same fill timestamp resolve via `config.universe["timeframe_coarseness_
order"]` then instrument name, giving one deterministic winner every run. An
EXIT is additionally always ordered before an ENTRY at an identical
timestamp (ESC-12): the position is genuinely flat as of that fill instant,
so a same-instant competing entry sees the freed instrument slot as
available rather than being held hostage by tie-break machinery meant for
entries alone. This is unrelated to Stage 7's own one-flat-bar rule, which
is scoped to one sleeve reopening the *same* instrument, not restated here
across sleeves.

Costs (spread, commission, slippage) and the resulting net P&L are Stage 9's
job (specs/metrics-and-diagnostics/spec.md computes `c_one_way` "per
instrument and per timeframe over the actual backtest window"), so this
module never calls `exits.write_trade_log`/`write_skip_log`: those need the
cost columns `TRADE_LOG_SCHEMA` marks non-nullable, which do not exist yet
at Stage 8. `PortfolioResult` is Stage 9's input, not a written artefact.
"""

from __future__ import annotations

import dataclasses
import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd

from strategy import dataio, engine, execution, features, signals
from strategy.config import FrozenParams
from strategy.errors import PortfolioIntegrityError
from strategy.execution import EntryCandidate
from strategy.exits import ExitResolution
from strategy.paths import Paths

# Strict `>`, matching `execution.breaches_leverage_cap`'s own convention: a
# value landing exactly at a cap does not breach it.
_CAP_TOLERANCE = 0.0


@dataclass(frozen=True)
class PortfolioCandidate:
    """One Pass 1 candidate trade, tagged with the (instrument, timeframe)
    combination it came from. Carries the original Stage 4 `EntryCandidate`
    rather than its derived `Position`, since Pass 2 must resize --
    `size_units`/`notional_account_ccy`/`quantisation_drag` are
    equity-dependent and Pass 1's are scratch -- while `entry_px`,
    `stop_level`, `atr_signal_bar` and the already-resolved `exit` are
    equity-independent and carry forward unchanged."""

    instrument: str
    timeframe: str
    candidate: EntryCandidate
    exit: ExitResolution


@dataclass(frozen=True)
class PortfolioSkip:
    """One candidate entry that never became a portfolio-level trade,
    tagged with the reason `exits.SKIP_REASONS` enumerates. Distinct from
    Stage 4's own `SkippedSignal`: this covers both a Pass 1 skip
    (`LAST_ROW`/`LEVERAGE_CAP`, before the cross-combination merge even
    exists) and a Pass 2 skip (`LEVERAGE_CAP` rechecked at the running
    equity, `AGGREGATE_RISK_CAP`, `CROSS_TIMEFRAME_SUPPRESSION`), carrying
    the instrument/timeframe tag Stage 4's own record lacks."""

    instrument: str
    timeframe: str
    side: int
    signal_bar_idx: int
    signal_ts: pd.Timestamp
    skip_reason: str


@dataclass(frozen=True)
class PortfolioTrade:
    """One trade that survived every portfolio-level constraint:
    `candidate` is the Pass 1 `EntryCandidate` resized against the running
    portfolio equity at the instant it was accepted (Pass 2, ESC-02);
    `exit` is Pass 1's already-resolved, equity-independent exit, carried
    forward unchanged. `gross_pnl_account_ccy` is price-return P&L only,
    priced at the entry-time FX rate for the whole holding period -- see
    the module docstring's ESC-11 note before using it for anything beyond
    Stage 8's own equity bookkeeping."""

    instrument: str
    timeframe: str
    candidate: EntryCandidate
    exit: ExitResolution
    gross_pnl_account_ccy: float


@dataclass(frozen=True)
class PortfolioResult:
    """Stage 8's deliverable: the traded set, the skip log spanning both
    passes, the Stage 8 sizing-feedback equity curve (ESC-11 -- not a
    performance curve), and the two ESC-05/ESC-12 tie diagnostics the
    portfolio-aggregation spec requires be reported rather than assumed
    small."""

    trades: list[PortfolioTrade]
    skips: list[PortfolioSkip]
    equity_curve: pd.DataFrame  # columns: exit_ts, instrument, timeframe, gross_pnl_account_ccy, equity
    entry_tie_count: int  # ESC-05: same-instrument entries at an exact-timestamp tie
    exit_entry_tie_count: int  # ESC-12: a same-instant EXIT/ENTRY collision on one instrument


_EQUITY_CURVE_COLUMNS = ["exit_ts", "instrument", "timeframe", "gross_pnl_account_ccy", "equity"]


def _run_combination_pass1(
    paths: Paths,
    config: FrozenParams,
    instrument: str,
    timeframe: str,
    proxy_cache: dict[str, tuple[pd.DataFrame, pd.DataFrame]],
    equity: float,
) -> tuple[list[PortfolioCandidate], list[PortfolioSkip]]:
    """One combination through the real Stage 1 (already-validated
    `data/interim/`)/2/3/4/7 pipeline, at the fixed Pass 1 equity. Mirrors
    `tests/test_stage7_engine.py`'s own real-pipeline helper, but is
    production code here: Stage 8 is the first stage that must run every
    combination, not just one at a time under test."""
    bid = dataio.load_interim(paths, instrument, timeframe, "bid")
    ask = dataio.load_interim(paths, instrument, timeframe, "ask")

    feat = features.compute(bid, config)
    signal_set = signals.compute(feat)

    fx_conv = config.universe["fx_conversion"][instrument]
    fx_rule = fx_conv["rule"]
    fx_conversion_series = None
    if fx_rule != "identity":
        conversion_instrument = fx_conv["conversion_instrument"]
        fx_conversion_series = dataio.load_interim(paths, conversion_instrument, timeframe, "bid")

    candidates, stage4_skips = execution.compute_candidates(
        signal_set.event_idx,
        signal_set.direction,
        feat,
        ask["open"],
        equity=equity,
        config=config,
        fx_rule=fx_rule,
        fx_conversion_series=fx_conversion_series,
    )

    is_native_5m = timeframe == "5m"
    if is_native_5m:
        proxy_bid, proxy_ask = bid, ask
        # Seed the cache from data already loaded above, rather than
        # leaving the next (non-5m) timeframe for this instrument to reload
        # the identical Parquet files from disk a second time.
        proxy_cache.setdefault(instrument, (bid, ask))
    else:
        if instrument not in proxy_cache:
            proxy_cache[instrument] = (
                dataio.load_interim(paths, instrument, "5m", "bid"),
                dataio.load_interim(paths, instrument, "5m", "ask"),
            )
        proxy_bid, proxy_ask = proxy_cache[instrument]

    result = engine.run_state_machine(
        signal_set,
        candidates,
        config,
        signal_ts=feat["bar_start_ts"].to_numpy(),
        bid_open=feat["open"].to_numpy(),
        bid_close=feat["close"].to_numpy(),
        ask_open=ask["open"].to_numpy(),
        ask_close=ask["close"].to_numpy(),
        proxy_ts=proxy_bid["bar_start_ts"].to_numpy(),
        proxy_bid_open=proxy_bid["open"].to_numpy(),
        proxy_bid_low=proxy_bid["low"].to_numpy(),
        proxy_ask_open=proxy_ask["open"].to_numpy(),
        proxy_ask_high=proxy_ask["high"].to_numpy(),
        is_native_5m=is_native_5m,
    )

    candidate_by_signal_idx = {c.signal_bar_idx: c for c in candidates}
    portfolio_candidates = [
        PortfolioCandidate(
            instrument=instrument,
            timeframe=timeframe,
            candidate=candidate_by_signal_idx[trade.position.entry_bar_idx - 1],
            exit=trade.exit,
        )
        for trade in result.trades
    ]
    portfolio_skips = [
        PortfolioSkip(
            instrument=instrument,
            timeframe=timeframe,
            side=s.side,
            signal_bar_idx=s.signal_bar_idx,
            signal_ts=s.signal_ts,
            skip_reason=s.skip_reason,
        )
        for s in stage4_skips
    ]
    return portfolio_candidates, portfolio_skips


def run_pass1(
    paths: Paths, config: FrozenParams
) -> tuple[list[PortfolioCandidate], list[PortfolioSkip]]:
    """Stages 2-7 over every (instrument, timeframe) combination in
    `config.universe`, independently -- no combination's output depends on
    any other's (portfolio-aggregation spec's own "Pass 1 is independent
    across combinations" scenario). Run sequentially here since the full
    60-combination sweep already completes in minutes per design.md's
    budget; nothing below assumes sequential execution, so a parallel
    executor may be substituted without changing a single result."""
    equity = float(config.portfolio["initial_equity_account_ccy"])
    proxy_cache: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}

    all_candidates: list[PortfolioCandidate] = []
    all_skips: list[PortfolioSkip] = []
    for instrument in config.universe["instruments"]:
        for timeframe in config.universe["timeframes"]:
            candidates, skips = _run_combination_pass1(
                paths, config, instrument, timeframe, proxy_cache, equity
            )
            all_candidates.extend(candidates)
            all_skips.extend(skips)
    return all_candidates, all_skips


def _resize_candidate(
    candidate: EntryCandidate, equity: float, config: FrozenParams
) -> tuple[EntryCandidate, bool]:
    """Recompute `size_units`/`notional_account_ccy`/`quantisation_drag`/
    `equity_at_entry` against `equity` -- the running portfolio equity,
    never Pass 1's fixed value (ESC-02). Reuses `execution.position_size`/
    `notional_account_ccy`/`breaches_leverage_cap` verbatim -- the same
    validated code path Pass 1 used, applied to the same `atr_signal_bar`/
    `fx_conversion_rate` Pass 1 already read (both equity-independent) --
    rather than re-deriving Eq. (23)'s arithmetic a second time.

    Returns `(resized_candidate, leverage_breach)`. `size_units`/`notional`
    are always computed even when `leverage_breach` is True, matching
    `execution.compute_candidates`'s own convention.
    """
    exec_cfg = config.execution
    k_stop = float(exec_cfg["k_stop"])
    r_target = float(exec_cfg["r_target"])
    step = int(exec_cfg["size_step"])
    leverage_cap = float(exec_cfg["leverage_cap"])

    atr_arr = np.array([candidate.atr_signal_bar])
    fx_rate_arr = np.array([candidate.fx_conversion_rate])

    size_units, drag = execution.position_size(
        equity, atr_arr, fx_rate_arr, r_target=r_target, k_stop=k_stop, step=step
    )
    notional = execution.notional_account_ccy(
        size_units, np.array([candidate.entry_px]), fx_rate_arr
    )
    breach = bool(execution.breaches_leverage_cap(notional, equity, leverage_cap)[0])

    resized = dataclasses.replace(
        candidate,
        size_units=int(size_units[0]),
        notional_account_ccy=float(notional[0]),
        quantisation_drag=float(drag[0]),
        equity_at_entry=float(equity),
    )
    return resized, breach


@dataclass(frozen=True)
class _OpenSlot:
    risk_at_stop: float


def run_pass2(candidates: Sequence[PortfolioCandidate], config: FrozenParams) -> PortfolioResult:
    """The Stage 8 scan: merge `candidates` into one chronologically ordered
    stream (entries and, as they are scheduled, exits) and walk it once,
    maintaining running equity, the aggregate open risk, and which
    instrument each timeframe currently holds. See the module docstring for
    the full architecture and the ESC-02/04/05/11/12 decisions this
    implements.
    """
    equity = float(config.portfolio["initial_equity_account_ccy"])
    r_target = float(config.execution["r_target"])
    aggregate_cap_fraction = float(config.portfolio["aggregate_risk_cap"])
    timeframe_rank = {
        tf: i for i, tf in enumerate(config.universe["timeframe_coarseness_order"])
    }

    open_slots: dict[str, _OpenSlot] = {}
    open_risk_total = 0.0
    trades: list[PortfolioTrade] = []
    skips: list[PortfolioSkip] = []
    equity_rows: list[dict] = []
    entry_tie_count = 0
    exit_entry_tie_count = 0

    # A monotonically increasing counter is the heap's final tie-break so
    # `heapq` never needs to compare a `PortfolioCandidate`/`PortfolioTrade`
    # payload directly -- neither dataclass defines `__lt__`, and every
    # preceding key element is unique by construction (timestamp ties are
    # broken by rank/instrument/this counter, in that order).
    seq = itertools.count()
    heap: list[tuple] = []
    last_entry_ts_by_instrument: dict[str, pd.Timestamp] = {}
    last_exit_ts_by_instrument: dict[str, pd.Timestamp] = {}
    for pc in candidates:
        heapq.heappush(
            heap,
            (
                pc.candidate.entry_ts.value,
                1,  # ENTRY sorts after an EXIT at an identical timestamp (ESC-12)
                timeframe_rank[pc.timeframe],
                pc.instrument,
                next(seq),
                "ENTRY",
                pc,
            ),
        )

    while heap:
        _, _, _, _, _, kind, payload = heapq.heappop(heap)

        if kind == "EXIT":
            trade: PortfolioTrade = payload
            slot = open_slots.pop(trade.instrument)
            open_risk_total -= slot.risk_at_stop
            equity += trade.gross_pnl_account_ccy
            if not math.isfinite(equity):
                raise PortfolioIntegrityError(
                    f"portfolio equity turned non-finite after closing a trade on "
                    f"{trade.instrument}/{trade.timeframe}; got {equity!r}"
                )
            last_exit_ts_by_instrument[trade.instrument] = trade.exit.exit_ts
            equity_rows.append(
                {
                    "exit_ts": trade.exit.exit_ts,
                    "instrument": trade.instrument,
                    "timeframe": trade.timeframe,
                    "gross_pnl_account_ccy": trade.gross_pnl_account_ccy,
                    "equity": equity,
                }
            )
            continue

        pc: PortfolioCandidate = payload

        # ESC-05: two sleeves on this instrument landing on the exact same
        # fill timestamp -- tracked unconditionally, before any constraint
        # decides which one (if either) actually opens, since the tie is a
        # property of the *candidates arriving*, not of the outcome.
        if last_entry_ts_by_instrument.get(pc.instrument) == pc.candidate.entry_ts:
            entry_tie_count += 1
        last_entry_ts_by_instrument[pc.instrument] = pc.candidate.entry_ts

        held = open_slots.get(pc.instrument)
        if held is not None:
            skips.append(
                PortfolioSkip(
                    instrument=pc.instrument,
                    timeframe=pc.timeframe,
                    side=pc.candidate.side,
                    signal_bar_idx=pc.candidate.signal_bar_idx,
                    signal_ts=pc.candidate.signal_ts,
                    skip_reason="CROSS_TIMEFRAME_SUPPRESSION",
                )
            )
            continue

        # ESC-12: this instrument's slot was freed by an EXIT at exactly
        # this candidate's own entry timestamp. Only reachable here, never
        # in the `held` branch above, because an EXIT is always ordered
        # before an ENTRY at an identical timestamp (module docstring) --
        # by the time a same-instant ENTRY is popped, a same-instant EXIT
        # on that instrument has already freed the slot.
        if last_exit_ts_by_instrument.get(pc.instrument) == pc.candidate.entry_ts:
            exit_entry_tie_count += 1

        resized, breach = _resize_candidate(pc.candidate, equity, config)
        if breach:
            skips.append(
                PortfolioSkip(
                    instrument=pc.instrument,
                    timeframe=pc.timeframe,
                    side=resized.side,
                    signal_bar_idx=resized.signal_bar_idx,
                    signal_ts=resized.signal_ts,
                    skip_reason="LEVERAGE_CAP",
                )
            )
            continue

        # The realised (post-quantisation) risk-at-stop this position would
        # add: `risk_budget - quantisation_drag`, exactly
        # `execution.position_size`'s own `realised_risk` -- recovered here
        # without re-deriving it, since `position_size` returns the drag,
        # not the realised risk itself.
        risk_at_stop = equity * r_target - resized.quantisation_drag
        if open_risk_total + risk_at_stop > aggregate_cap_fraction * equity + _CAP_TOLERANCE:
            skips.append(
                PortfolioSkip(
                    instrument=pc.instrument,
                    timeframe=pc.timeframe,
                    side=resized.side,
                    signal_bar_idx=resized.signal_bar_idx,
                    signal_ts=resized.signal_ts,
                    skip_reason="AGGREGATE_RISK_CAP",
                )
            )
            continue

        gross_pnl = (
            resized.side
            * (pc.exit.exit_px - resized.entry_px)
            * resized.size_units
            * resized.fx_conversion_rate
        )
        trade = PortfolioTrade(
            instrument=pc.instrument,
            timeframe=pc.timeframe,
            candidate=resized,
            exit=pc.exit,
            gross_pnl_account_ccy=gross_pnl,
        )
        open_slots[pc.instrument] = _OpenSlot(risk_at_stop=risk_at_stop)
        open_risk_total += risk_at_stop
        trades.append(trade)
        heapq.heappush(
            heap,
            (pc.exit.exit_ts.value, 0, 0, "", next(seq), "EXIT", trade),
        )

    if open_slots:
        raise PortfolioIntegrityError(
            f"{len(open_slots)} position(s) still open after the merged stream was "
            "fully consumed; every scheduled EXIT event must be walked before the "
            "heap empties"
        )

    equity_curve = (
        pd.DataFrame(equity_rows, columns=_EQUITY_CURVE_COLUMNS)
        if equity_rows
        else pd.DataFrame(columns=_EQUITY_CURVE_COLUMNS)
    )
    return PortfolioResult(
        trades=trades,
        skips=skips,
        equity_curve=equity_curve,
        entry_tie_count=entry_tie_count,
        exit_entry_tie_count=exit_entry_tie_count,
    )


def run_portfolio(paths: Paths, config: FrozenParams) -> PortfolioResult:
    """Stage 8's entry point: Pass 1 over every real combination, then
    Pass 2's single sequential walk over the merged candidate stream."""
    candidates, pass1_skips = run_pass1(paths, config)
    result = run_pass2(candidates, config)
    return dataclasses.replace(result, skips=pass1_skips + result.skips)
