"""Stage 5: the position record and the guards proving nothing manages it.
See specs/position-management/spec.md.

Under this specification this stage is a deliberate no-op with assertions
attached — that is the requirement, not a gap in the implementation. The
stop is fixed at Stage 4 entry and never recalculated; `Position` exists to
carry that fixed state forward and to make "nothing changed it" a provable
fact rather than an assumption.

`Position` is `@dataclass(frozen=True)`: that IS the immutability guard.
Any attempt to write `position.stop_level = ...` (or `.size_units`,
`.take_profit_level`, `.side`) after construction raises
`dataclasses.FrozenInstanceError` rather than silently correcting or
logging. Nothing downstream may construct a second `Position` for the same
trade; `open_position` is the only producer, called once, at entry.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from strategy.config import FrozenParams
from strategy.execution import EntryCandidate


@dataclass(frozen=True)
class Position:
    """The full position state, fixed at entry and never recalculated.
    Nothing later in the holding period adds to or changes this record.

    Field list is exactly the specification's Requirement "Record the full
    position state at entry": side, entry timestamp, entry bar index, entry
    fill price, size in units, stop level, take-profit level (always
    `None`), time-stop deadline index, the conversion rate used, and the
    configuration hash.
    """

    side: int  # +1 long, -1 short
    entry_ts: pd.Timestamp
    entry_bar_idx: int  # row i+1, the fill bar -- ESC-01's "entry_i" convention
    entry_px: float
    size_units: int
    stop_level: float
    take_profit_level: None
    time_stop_deadline_idx: int
    fx_conversion_rate: float
    equity_at_entry: float
    config_hash: str


def assert_take_profit_absent(position: Position) -> None:
    """`take_profit_level` must be `None` for the whole run -- not merely
    absent from the schema, but asserted `None` on every instance. Frozen
    immutability guards a value from *changing* after construction; this
    guards it from being wrong *at* construction, which frozen alone does
    not catch."""
    if position.take_profit_level is not None:
        raise AssertionError(
            f"take_profit_level must be None; got {position.take_profit_level!r}"
        )


def open_position(candidate: EntryCandidate, config: FrozenParams) -> Position:
    """Stage 5's only producer of a `Position`: one frozen record per
    `EntryCandidate`, stamped with the run's configuration hash. Called
    once, at entry."""
    position = Position(
        side=candidate.side,
        entry_ts=candidate.entry_ts,
        entry_bar_idx=candidate.signal_bar_idx + 1,
        entry_px=candidate.entry_px,
        size_units=candidate.size_units,
        stop_level=candidate.stop_level,
        take_profit_level=candidate.take_profit_level,
        time_stop_deadline_idx=candidate.time_stop_deadline_idx,
        fx_conversion_rate=candidate.fx_conversion_rate,
        equity_at_entry=candidate.equity_at_entry,
        config_hash=config.config_hash,
    )
    assert_take_profit_absent(position)
    return position


def mark_to_market(position: Position, close_price: float, fx_rate: float) -> float:
    """Unrealised P&L in account currency, marked to the `close` of the most
    recently closed bar, for equity-curve and drawdown diagnostics only.

    Returns a plain float rather than a new or mutated `Position`: the
    requirement is that this mark SHALL NOT change an open position's size
    or stop, and returning anything position-shaped here would invite
    exactly that. The caller (Stage 8's running equity accumulator) adds
    this to realised equity; it never feeds back into `position` itself.
    """
    return position.side * (close_price - position.entry_px) * position.size_units * fx_rate
