"""Stage 7: the gated state machine that turns Stage 3's ungated event series
and Stage 4's precomputed candidates into the actually-traded sequence for one
(instrument, timeframe) combination. See Section 3's state table and
design.md's "justifying the two scans."

This is the pipeline's one genuinely sequential stage: whether an entry event
is tradeable depends on whether the machine is `FLAT`, and `FLAT` is a
function of every prior decision this same loop made. There is no correct
vectorised form of that. What keeps the loop cheap is that it walks the
**sparse event index** Stage 3 produced (hundreds of rows), not every bar
(hundreds of thousands): at a permitted entry, the exit is resolved in one
shot via Stage 6's `resolve_exit` -- never bar-by-bar -- and the cursor jumps
straight to the first event strictly after the exit bar, so every event an
open position swallows is skipped in bulk rather than visited one at a time.

**Why one comparison implements three separate specification rules.** The
cursor only ever resumes at the first event index strictly greater than the
just-closed trade's `exit_bar_idx`. That single fact is enough, on its own,
to give:

- *No trading while a position is open* -- every event up to and including
  the exit bar is consumed by the inner skip loop, never re-examined.
- *Reversal forbidden* (Ambiguity Register #6) -- a same-signal-bar opposite
  entry has an event index at or before the exit's own fill bar, so it falls
  inside the swallowed range by construction, not through a special case.
- *Minimum one flat bar between an exit fill and the next legal entry* --
  the boundary is strict (`>`, not `>=`), so the exit's own fill bar can
  never itself host the next entry either.

No separate branch encodes any of the three; they are one arithmetic fact
about where the cursor resumes. This mirrors `exits.py`'s stop-timestamp
convention, which gets its own precedence guarantee the same way.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd

from strategy import exits, positions
from strategy.config import FrozenParams
from strategy.errors import StateMachineError
from strategy.execution import EntryCandidate
from strategy.exits import ExitResolution
from strategy.positions import Position
from strategy.signals import SignalSet

# The Section 3 state table, transcribed for exactly the transitions this
# module ever attempts. "Neither" transitions (FLAT->FLAT, LONG->LONG,
# SHORT->SHORT while an event fires elsewhere) are never instantiated here:
# the sparse loop below only ever calls `_transition` at an entry or an
# exit, never per bar. Every combination absent from this table -- most
# pointedly `LONG`/`SHORT` plus an `ENTRY_*` event, marked "*illegal*" in
# the specification's own table -- raises rather than being reached, though
# by construction (see module docstring) the main loop never attempts one.
_TRANSITION_TABLE: dict[tuple[str, str], str] = {
    ("FLAT", "ENTRY_LONG"): "LONG",
    ("FLAT", "ENTRY_SHORT"): "SHORT",
    ("LONG", "EXIT"): "FLAT",
    ("SHORT", "EXIT"): "FLAT",
}


def _transition(state: str, event: str) -> str:
    """Look up one Section 3 state-table cell. Raises `StateMachineError` for
    any `(state, event)` pair the table does not list -- e.g. `("LONG",
    "ENTRY_SHORT")`, the direct-reversal transition the specification marks
    `*illegal*` -- rather than logging and continuing."""
    try:
        return _TRANSITION_TABLE[(state, event)]
    except KeyError:
        raise StateMachineError(
            f"illegal transition: event {event!r} from state {state!r} is not "
            "listed in the specification's Section 3 state table"
        ) from None


@dataclass(frozen=True)
class CandidateTrade:
    """One trade as Stage 7 sees it: a Stage 5 `Position`, frozen at entry,
    paired with the Stage 6 `ExitResolution` that closed it. "Candidate"
    because Stage 8's portfolio pass has not yet run -- no cross-combination
    constraint has been applied, and no cost or portfolio-flag field is
    attached. Not a trade-log row."""

    position: Position
    exit: ExitResolution


@dataclass(frozen=True)
class EngineResult:
    """Stage 7 deliverable for one (instrument, timeframe) combination:
    the candidate trades plus the two counts the signals-fired-vs-traded
    diagnostic needs. `events_fired` is `len(signal_set.event_idx)`;
    `swallowed_events` is every one of those events that fired while the
    machine was not `FLAT` (or, equivalently by the module docstring's
    argument, while still inside the mandatory post-exit flat gap) *and*
    still had a Stage 4 candidate -- an event Stage 4 already skipped
    (`LAST_ROW`/`LEVERAGE_CAP`) is never counted here even if it happens to
    fall inside that window, since Stage 4's own skip log already accounts
    for it and double-counting it would corrupt this diagnostic."""

    trades: list[CandidateTrade]
    events_fired: int
    swallowed_events: int


def run_state_machine(
    signal_set: SignalSet,
    candidates: Sequence[EntryCandidate],
    config: FrozenParams,
    *,
    signal_ts: np.ndarray,
    bid_open: np.ndarray,
    bid_close: np.ndarray,
    ask_open: np.ndarray,
    ask_close: np.ndarray,
    proxy_ts: np.ndarray,
    proxy_bid_open: np.ndarray,
    proxy_bid_low: np.ndarray,
    proxy_ask_open: np.ndarray,
    proxy_ask_high: np.ndarray,
    is_native_5m: bool,
) -> EngineResult:
    """Walk `signal_set.event_idx` in order, opening a position at every
    event the machine is `FLAT` for and a Stage 4 candidate exists for,
    resolving its exit via `exits.resolve_exit`, and jumping the cursor past
    every event the resulting holding period swallows.

    `candidates` is Stage 4's `compute_candidates` output for this same
    combination -- events that became a `SkippedSignal` there (`LAST_ROW`,
    `LEVERAGE_CAP`) are simply absent and are passed over here without
    comment; Stage 4's skip log already records them, and this stage's own
    `swallowed_events` counter is reserved for events state-gated out by
    *this* stage, not Stage 4's.

    `bid_open`/`bid_close`/`ask_open`/`ask_close` are the signal timeframe's
    own full-length arrays; `proxy_ts`/`proxy_bid_open`/`proxy_bid_low`/
    `proxy_ask_open`/`proxy_ask_high` are the 5-minute proxy's, needed on
    both sides because a trade's side -- and hence which of bid or ask prices
    its exit -- is only known once its `Position` opens (`is_native_5m=True`
    passes the signal timeframe's own arrays again, per design.md's "for the
    5m sleeves the proxy is the signal series itself").

    Raises `StateMachineError` if a candidate's `signal_bar_idx` precedes
    `config.execution["warmup_bars"]` -- defence in depth: Stage 3's
    predicates should never fire there (indicator warm-up NaNs resolve to
    `False`), so reaching this check at all is itself evidence of an
    upstream defect, and the doctrine is to raise loudly rather than
    silently drop the candidate.
    """
    warmup_bars = int(config.execution["warmup_bars"])
    candidate_by_idx = {c.signal_bar_idx: c for c in candidates}
    event_idx = signal_set.event_idx
    n_events = len(event_idx)

    # Built once and reused for every trade below, rather than inside
    # `exits.resolve_exit` per call: `signal_ts`/`proxy_ts` are fixed for
    # this whole combination, and rebuilding a `DatetimeIndex` from a
    # native-5m proxy's ~900k rows on every trade is what made a full
    # 60-combination run take hours instead of design.md's budgeted
    # minutes (see exits.py's `resolve_exit`/`_first_touch_stop`
    # docstrings).
    proxy_ts_index = pd.DatetimeIndex(proxy_ts)
    signal_ts_index = proxy_ts_index if is_native_5m else pd.DatetimeIndex(signal_ts)

    trades: list[CandidateTrade] = []
    swallowed = 0
    i = 0
    while i < n_events:
        idx = int(event_idx[i])
        candidate = candidate_by_idx.get(idx)
        if candidate is None:
            # Stage 4 already skipped this event (LAST_ROW/LEVERAGE_CAP) and
            # logged why; nothing for the state machine to gate here.
            i += 1
            continue
        if candidate.signal_bar_idx < warmup_bars:
            raise StateMachineError(
                f"candidate entry at signal_bar_idx={candidate.signal_bar_idx} "
                f"precedes the warm-up floor ({warmup_bars}); no position may "
                "open before it"
            )

        entry_event = "ENTRY_LONG" if candidate.side == 1 else "ENTRY_SHORT"
        state = _transition("FLAT", entry_event)
        position = positions.open_position(candidate, config)

        exit_pred = (
            signal_set.exit_pred_long if candidate.side == 1 else signal_set.exit_pred_short
        )
        exit_open = exits.select_exit_side(position, bid_open, ask_open)
        exit_close = exits.select_exit_side(position, bid_close, ask_close)
        proxy_open_side = exits.select_exit_side(position, proxy_bid_open, proxy_ask_open)
        proxy_extreme = exits.select_exit_side(position, proxy_bid_low, proxy_ask_high)

        resolution = exits.resolve_exit(
            position,
            signal_ts,
            exit_pred,
            exit_open,
            exit_close,
            proxy_ts,
            proxy_open_side,
            proxy_extreme,
            is_native_5m=is_native_5m,
            signal_ts_index=signal_ts_index,
            proxy_ts_index=proxy_ts_index,
        )
        _transition(state, "EXIT")

        trades.append(CandidateTrade(position=position, exit=resolution))

        next_i = i + 1
        while next_i < n_events and int(event_idx[next_i]) <= resolution.exit_bar_idx:
            if int(event_idx[next_i]) in candidate_by_idx:
                swallowed += 1
            next_i += 1
        i = next_i

    return EngineResult(trades=trades, events_fired=n_events, swallowed_events=swallowed)
