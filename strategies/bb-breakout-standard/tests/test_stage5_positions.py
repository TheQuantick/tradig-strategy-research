"""Stage 5 acceptance tests (tasks.md section 5). `Position` is exercised
directly against hand-built `EntryCandidate` fixtures -- this stage does not
touch the event index or the feature table.
"""

from __future__ import annotations

import dataclasses

import pandas as pd
import pytest

from strategy import positions
from strategy.config import FrozenParams
from strategy.errors import PositionIntegrityError
from strategy.execution import EntryCandidate


def _config(config_hash: str = "test-config-hash") -> FrozenParams:
    return FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={},
        indicators={},
        execution={},
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash=config_hash,
    )


def _candidate(**overrides) -> EntryCandidate:
    defaults = dict(
        side=1,
        signal_bar_idx=200,
        signal_ts=pd.Timestamp("2024-01-04T20:00:00Z"),
        entry_bar_idx=201,
        entry_ts=pd.Timestamp("2024-01-05T00:00:00Z"),
        entry_px=1.1000,
        entry_fill_archetype="A_MARKET_NEXT_OPEN",
        entry_side_used="ASK",
        atr_signal_bar=0.0010,
        size_units=1000,
        notional_account_ccy=1100.0,
        fx_conversion_rate=1.0,
        fx_fallback_used=False,
        equity_at_entry=100_000.0,
        stop_level=1.0980,
        take_profit_level=None,
        time_stop_deadline_idx=300,
        quantisation_drag=0.05,
    )
    defaults.update(overrides)
    return EntryCandidate(**defaults)


def _position(**candidate_overrides) -> positions.Position:
    return positions.open_position(_candidate(**candidate_overrides), _config())


# ---------------------------------------------------------------------------
# Task 63: the frozen Position record
# ---------------------------------------------------------------------------


def test_open_position_captures_the_full_state_at_entry():
    candidate = _candidate()
    position = positions.open_position(candidate, _config("abc123"))

    assert position.side == candidate.side
    assert position.entry_ts == candidate.entry_ts
    assert position.entry_bar_idx == candidate.entry_bar_idx
    assert position.entry_px == candidate.entry_px
    assert position.size_units == candidate.size_units
    assert position.stop_level == candidate.stop_level
    assert position.take_profit_level is None
    assert position.time_stop_deadline_idx == candidate.time_stop_deadline_idx
    assert position.fx_conversion_rate == candidate.fx_conversion_rate
    assert position.equity_at_entry == candidate.equity_at_entry
    assert position.config_hash == "abc123"


def test_open_position_rejects_a_candidate_with_a_non_null_take_profit():
    # A corrupted fixture: EntryCandidate is itself asserted take-profit-free
    # by Stage 4's own tests, but Stage 5 must not trust that silently --
    # asserted here too, at the point Position is constructed.
    candidate = _candidate(take_profit_level=5.0)
    with pytest.raises(PositionIntegrityError, match="take_profit_level"):
        positions.open_position(candidate, _config())


# ---------------------------------------------------------------------------
# Task 64 / Test (E11): immutability guards
# ---------------------------------------------------------------------------


def test_mutating_stop_level_mid_position_raises():
    position = _position()
    with pytest.raises(dataclasses.FrozenInstanceError):
        position.stop_level = 1.2345


def test_mutating_size_units_mid_position_raises():
    # No pyramiding, no scaling out: size_units is fixed at entry.
    position = _position()
    with pytest.raises(dataclasses.FrozenInstanceError):
        position.size_units = position.size_units + 1


def test_mutating_take_profit_level_mid_position_raises():
    position = _position()
    with pytest.raises(dataclasses.FrozenInstanceError):
        position.take_profit_level = 1.5


def test_mutating_side_mid_position_raises():
    position = _position()
    with pytest.raises(dataclasses.FrozenInstanceError):
        position.side = -position.side


# ---------------------------------------------------------------------------
# Task 65 / Test: mark-to-market for diagnostics only, never feeds back
# ---------------------------------------------------------------------------


def test_mark_to_market_long_profits_when_price_rises():
    position = _position(side=1, entry_px=1.1000, size_units=1000)
    pnl = positions.mark_to_market(position, close_price=1.1050, fx_rate=1.0)
    assert pnl == pytest.approx((1.1050 - 1.1000) * 1000)


def test_mark_to_market_short_profits_when_price_falls():
    position = _position(side=-1, entry_px=1.1000, size_units=1000)
    pnl = positions.mark_to_market(position, close_price=1.0950, fx_rate=1.0)
    assert pnl == pytest.approx((1.1000 - 1.0950) * 1000)


def test_mark_to_market_never_changes_stop_or_size():
    position = _position(stop_level=1.0980, size_units=1000)
    for close_price in (1.0900, 1.1000, 1.1100, 1.2000):
        positions.mark_to_market(position, close_price=close_price, fx_rate=1.3)
    # Same object throughout -- immutability makes this trivially true, but
    # it is exactly the invariant the requirement names.
    assert position.stop_level == pytest.approx(1.0980)
    assert position.size_units == 1000


def test_mark_to_market_rejects_a_non_finite_close_price():
    position = _position()
    with pytest.raises(PositionIntegrityError, match="close_price"):
        positions.mark_to_market(position, close_price=float("nan"), fx_rate=1.0)


def test_mark_to_market_rejects_a_non_positive_fx_rate():
    position = _position()
    with pytest.raises(PositionIntegrityError, match="fx_rate"):
        positions.mark_to_market(position, close_price=1.1000, fx_rate=-1.0)
    with pytest.raises(PositionIntegrityError, match="fx_rate"):
        positions.mark_to_market(position, close_price=1.1000, fx_rate=0.0)


def test_mark_to_market_rejects_a_non_finite_fx_rate():
    position = _position()
    with pytest.raises(PositionIntegrityError, match="fx_rate"):
        positions.mark_to_market(position, close_price=1.1000, fx_rate=float("nan"))


# ---------------------------------------------------------------------------
# Task 68 / Test (E12): absent mechanisms asserted absent
# ---------------------------------------------------------------------------


def test_position_carries_no_field_for_any_unrequested_mechanism():
    field_names = {f.name for f in dataclasses.fields(positions.Position)}
    for forbidden in (
        "trailing_stop",
        "trailing_stop_level",
        "session_filter",
        "news_blackout",
        "friday_flatten",
        "force_close_on_friday",
    ):
        assert forbidden not in field_names


def test_take_profit_level_is_asserted_none_not_merely_absent():
    position = _position()
    positions.assert_take_profit_absent(position)  # must not raise
    assert position.take_profit_level is None


def test_position_open_across_a_friday_close_stays_open():
    # Friday 21:55 UTC entry, marked on the following Monday. Nothing in
    # this module knows what a Friday is -- there is no flattening
    # mechanism to trigger, which is exactly what this test demonstrates:
    # mark_to_market succeeds identically regardless of the calendar gap.
    position = _position(
        entry_ts=pd.Timestamp("2024-01-05T21:55:00Z"),  # a Friday
        entry_px=1.1000,
        size_units=1000,
    )
    pnl = positions.mark_to_market(
        position, close_price=1.1020, fx_rate=1.0
    )  # marked the following Monday, 2024-01-08
    assert pnl == pytest.approx((1.1020 - 1.1000) * 1000)
    assert position.size_units == 1000  # still open, unchanged


# ---------------------------------------------------------------------------
# Task 69 / Test: portfolio equity moving leaves an open position unchanged,
# while the next entry's size reflects the new equity
# ---------------------------------------------------------------------------


def test_equity_change_leaves_open_position_unchanged_but_resizes_next_entry():
    from strategy import execution

    exec_cfg = {
        "entry_fill_archetype": "A_MARKET_NEXT_OPEN",
        "r_target": 0.005,
        "k_stop": 2.0,
        "size_step": 1,
        "rounding": "floor",
        "leverage_cap": 20.0,
        "leverage_breach_remedy": "skip_and_log",
        "time_stop_bars": 100,
        "warmup_bars": 119,
    }
    config = FrozenParams(
        meta={},
        calendar="CME_FX",
        universe={},
        indicators={},
        execution=exec_cfg,
        portfolio={},
        costs={},
        data_quality={},
        metrics={},
        config_hash="test-config-hash",
    )
    hours = list(range(4))
    features = pd.DataFrame(
        {
            "bar_start_ts": pd.to_datetime(
                [f"2024-01-01T{h:02d}:00:00Z" for h in hours], utc=True
            ),
            "open": pd.Series([1.1000, 1.1010, 1.1020, 1.1030], dtype="float64"),
            "atr": pd.Series([0.0010] * 4, dtype="float64"),
        }
    )
    ask_open = pd.Series([1.1002, 1.1012, 1.1022, 1.1032], dtype="float64")
    event_idx_first = [0]

    import numpy as np

    first_candidates, _ = execution.compute_candidates(
        np.array(event_idx_first, dtype=np.int64),
        np.array([1], dtype=np.int8),
        features,
        ask_open,
        100_000.0,
        config,
        fx_rule="identity",
    )
    open_position = positions.open_position(first_candidates[0], config)

    # A run of winning trades raises portfolio equity before the next entry.
    second_candidates, _ = execution.compute_candidates(
        np.array([1], dtype=np.int64),
        np.array([1], dtype=np.int8),
        features,
        ask_open,
        150_000.0,  # higher equity
        config,
        fx_rule="identity",
    )

    # The open position's size and stop are untouched by the equity change.
    assert open_position.size_units == first_candidates[0].size_units
    assert open_position.stop_level == pytest.approx(first_candidates[0].stop_level)

    # The next entry's size reflects the higher equity.
    assert second_candidates[0].size_units > first_candidates[0].size_units
