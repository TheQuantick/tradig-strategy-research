"""Stage 4 acceptance tests (tasks.md section 4). Fixtures are synthetic and
small by design, exercising `execution.py`'s pure functions directly against
feature-shaped DataFrames and event arrays.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from strategy import execution
from strategy.config import FrozenParams
from strategy.errors import ExecutionIntegrityError, SpecificationGapError


def _config(**execution_overrides) -> FrozenParams:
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
        **execution_overrides,
    }
    return FrozenParams(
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


def _ts(hours: list[int]) -> pd.DatetimeIndex:
    return pd.to_datetime(
        [f"2024-01-01T{h:02d}:00:00Z" for h in hours], utc=True
    )


def _features_df(*, hours: list[int], open_: list[float], atr: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "bar_start_ts": _ts(hours),
            "open": pd.Series(open_, dtype="float64"),
            "atr": pd.Series(atr, dtype="float64"),
        }
    )


def _ask_open(hours: list[int], open_: list[float]) -> pd.Series:
    return pd.Series(open_, dtype="float64")


# ---------------------------------------------------------------------------
# Task 48: fill archetype A -- entry at open[i+1]; final-row signal dropped
# ---------------------------------------------------------------------------


def test_entry_fills_at_open_of_next_row_not_signal_rows_own_close():
    hours = list(range(6))
    features = _features_df(
        hours=hours,
        open_=[1.1000, 1.1010, 1.1020, 1.1030, 1.1040, 1.1050],
        atr=[0.0010] * 6,
    )
    ask_open = _ask_open(hours, [1.1002, 1.1012, 1.1022, 1.1032, 1.1042, 1.1052])
    event_idx = np.array([2], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    candidates, skips = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )

    assert skips == []
    assert len(candidates) == 1
    c = candidates[0]
    assert c.entry_px == pytest.approx(1.1032)  # ask_open[3], not row 2's own price
    assert c.entry_ts == features["bar_start_ts"].iloc[3]
    assert c.signal_bar_idx == 2
    assert c.entry_bar_idx == 3  # the fill row, the single source of truth
    # Stage 5's Position record must read this field rather than re-deriving
    # signal_bar_idx + 1 independently -- pinning it here means a future
    # fill archetype with a different offset breaks this assertion instead
    # of silently drifting from what Position carries forward.
    assert c.entry_bar_idx == c.signal_bar_idx + 1


def test_signal_on_final_row_is_dropped_and_counted():
    hours = list(range(4))
    features = _features_df(
        hours=hours, open_=[1.1000, 1.1010, 1.1020, 1.1030], atr=[0.0010] * 4
    )
    ask_open = _ask_open(hours, [1.1002, 1.1012, 1.1022, 1.1032])
    event_idx = np.array([1, 3], dtype=np.int64)  # row 3 is the final row
    direction = np.array([1, -1], dtype=np.int8)

    candidates, skips = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )

    assert len(candidates) == 1
    assert candidates[0].signal_bar_idx == 1
    assert len(skips) == 1
    assert skips[0].signal_bar_idx == 3
    assert skips[0].skip_reason == "LAST_ROW"
    assert skips[0].side == -1


def test_all_events_on_final_row_yields_no_candidates_not_an_exception():
    hours = list(range(3))
    features = _features_df(hours=hours, open_=[1.1, 1.1, 1.1], atr=[0.001] * 3)
    ask_open = _ask_open(hours, [1.1, 1.1, 1.1])
    event_idx = np.array([2], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    candidates, skips = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    assert candidates == []
    assert len(skips) == 1 and skips[0].skip_reason == "LAST_ROW"


# ---------------------------------------------------------------------------
# Task 49: correct side of the market
# ---------------------------------------------------------------------------


def test_long_entry_fills_at_ask_short_entry_fills_at_bid():
    hours = list(range(4))
    features = _features_df(
        hours=hours, open_=[1.1000, 1.1010, 1.1020, 1.1030], atr=[0.0010] * 4
    )
    # ask deliberately offset from bid so the two are distinguishable
    ask_open = _ask_open(hours, [1.1005, 1.1015, 1.1025, 1.1035])
    event_idx = np.array([0, 1], dtype=np.int64)
    direction = np.array([1, -1], dtype=np.int8)

    candidates, _ = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    long_c = next(c for c in candidates if c.side == 1)
    short_c = next(c for c in candidates if c.side == -1)

    assert long_c.entry_px == pytest.approx(1.1015)  # ask[1]
    assert long_c.entry_side_used == "ASK"
    assert short_c.entry_px == pytest.approx(1.1020)  # bid (features["open"])[2]
    assert short_c.entry_side_used == "BID"


# ---------------------------------------------------------------------------
# Task 50 / ESC-01: sizing per Eq. (23), ATR read at the signal bar
# ---------------------------------------------------------------------------


def test_position_size_matches_eq23_with_identity_fx():
    equity = 100_000.0
    atr = np.array([0.0010])
    fx_rate = np.array([1.0])
    size_units, drag = execution.position_size(
        equity, atr, fx_rate, r_target=0.005, k_stop=2.0, step=1
    )
    risk_budget = equity * 0.005
    risk_distance = 2.0 * atr[0] * fx_rate[0]
    expected_units = int(np.floor(risk_budget / risk_distance))
    assert size_units[0] == expected_units
    assert drag[0] == pytest.approx(risk_budget - expected_units * risk_distance)
    assert drag[0] >= 0.0


def test_atr_read_index_is_the_signal_bar_substituting_fill_bar_atr_differs():
    hours = list(range(3))
    # ATR strictly increasing by row so signal-bar (i) and fill-bar (i+1)
    # reads are numerically distinguishable.
    features = _features_df(
        hours=hours, open_=[1.1000, 1.1010, 1.1020], atr=[0.0010, 0.0020, 0.0030]
    )
    ask_open = _ask_open(hours, [1.1005, 1.1015, 1.1025])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    candidates, _ = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    correct = candidates[0]
    assert correct.atr_signal_bar == pytest.approx(0.0010)  # ATR[0], not ATR[1]

    # Substituting the fill bar's ATR (row 1) must produce a different stop
    # and a different size, proving the read index matters operationally.
    wrong_stop = execution.stop_level(
        np.array([correct.entry_px]), np.array([0.0020]), np.array([1]), k_stop=2.0
    )[0]
    wrong_size, _ = execution.position_size(
        100_000.0, np.array([0.0020]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
    )
    assert wrong_stop != pytest.approx(correct.stop_level)
    assert wrong_size[0] != correct.size_units


def test_zero_atr_raises_execution_integrity_error_not_a_garbage_size():
    # A zero ATR at the signal bar (a stale/duplicated quote, or a flat bar
    # Stage 1's finite-and-strictly-positive OHLC check would not reject)
    # must not be allowed to divide by zero and cast +inf/nan to int64.
    with pytest.raises(ExecutionIntegrityError, match="ATR"):
        execution.position_size(
            100_000.0, np.array([0.0]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_zero_atr_and_zero_equity_together_still_raises():
    # Both equity and ATR are invalid here; the equity guard (checked first)
    # is what actually fires. Without it, quantisation_drag from the old
    # unguarded division worked out to exactly 0 regardless of the garbage
    # size_units produced -- silently slipping past _assert_sizing_round_trip.
    with pytest.raises(ExecutionIntegrityError, match="equity"):
        execution.position_size(
            0.0, np.array([0.0]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_zero_equity_raises_execution_integrity_error():
    with pytest.raises(ExecutionIntegrityError, match="equity"):
        execution.position_size(
            0.0, np.array([0.0010]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_negative_equity_raises_execution_integrity_error():
    with pytest.raises(ExecutionIntegrityError, match="equity"):
        execution.position_size(
            -1_000.0, np.array([0.0010]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_nan_equity_raises_execution_integrity_error_not_a_garbage_size():
    # NaN <= 0.0 is False, so a positivity-only check would silently miss
    # this -- the guard must check finiteness too.
    with pytest.raises(ExecutionIntegrityError, match="equity"):
        execution.position_size(
            float("nan"), np.array([0.0010]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_zero_fx_rate_raises_execution_integrity_error():
    with pytest.raises(ExecutionIntegrityError, match="FX conversion rate"):
        execution.position_size(
            100_000.0, np.array([0.0010]), np.array([0.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_negative_atr_raises_execution_integrity_error():
    with pytest.raises(ExecutionIntegrityError, match="ATR"):
        execution.position_size(
            100_000.0, np.array([-0.0010]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_nan_atr_raises_execution_integrity_error_not_a_garbage_size():
    # NaN <= 0.0 is False, so a positivity-only check would silently miss
    # this -- the guard must check finiteness too.
    with pytest.raises(ExecutionIntegrityError, match="ATR"):
        execution.position_size(
            100_000.0, np.array([np.nan]), np.array([1.0]), r_target=0.005, k_stop=2.0, step=1
        )


def test_nan_fx_rate_raises_execution_integrity_error_not_a_garbage_size():
    with pytest.raises(ExecutionIntegrityError, match="FX conversion rate"):
        execution.position_size(
            100_000.0, np.array([0.0010]), np.array([np.nan]), r_target=0.005, k_stop=2.0, step=1
        )


# ---------------------------------------------------------------------------
# Task 51: FX conversion per Eq. (24)
# ---------------------------------------------------------------------------


def test_fx_quote_to_usd_identity_rule_is_always_one():
    rate, fallback = execution.fx_quote_to_usd(pd.Series(_ts([0, 1, 2])), rule="identity")
    np.testing.assert_array_equal(rate, [1.0, 1.0, 1.0])
    np.testing.assert_array_equal(fallback, [False, False, False])


def test_fx_quote_to_usd_inverse_rule():
    conv = pd.DataFrame({"bar_start_ts": _ts([0, 1, 2]), "close": [150.0, 151.0, 152.0]})
    rate, fallback = execution.fx_quote_to_usd(
        pd.Series(_ts([0, 1, 2])), rule="inverse", conversion_series=conv
    )
    np.testing.assert_allclose(rate, [1 / 150.0, 1 / 151.0, 1 / 152.0])
    np.testing.assert_array_equal(fallback, [False, False, False])


def test_fx_quote_to_usd_direct_rule():
    conv = pd.DataFrame({"bar_start_ts": _ts([0, 1, 2]), "close": [1.25, 1.26, 1.27]})
    rate, fallback = execution.fx_quote_to_usd(
        pd.Series(_ts([0, 1, 2])), rule="direct", conversion_series=conv
    )
    np.testing.assert_allclose(rate, [1.25, 1.26, 1.27])
    np.testing.assert_array_equal(fallback, [False, False, False])


def test_fx_quote_to_usd_requires_conversion_series_unless_identity():
    with pytest.raises(ValueError, match="conversion_series"):
        execution.fx_quote_to_usd(pd.Series(_ts([0])), rule="inverse")


def test_fx_conversion_joins_by_timestamp_not_row_position():
    # Conversion series is missing the bar at hour 3 (a gap the traded
    # instrument's own series does not share) -- a positional join would
    # silently pair query row 3 with the conversion series' row 3 (hour 4,
    # price 104.0), which is wrong. The timestamp join must fall back to
    # the nearest PRIOR bar (hour 2, price 102.0) instead.
    conv = pd.DataFrame(
        {"bar_start_ts": _ts([0, 1, 2, 4]), "close": [100.0, 101.0, 102.0, 104.0]}
    )
    query_ts = pd.Series(_ts([0, 1, 2, 3, 4]))

    rate, fallback = execution.fx_quote_to_usd(query_ts, rule="direct", conversion_series=conv)

    np.testing.assert_allclose(rate, [100.0, 101.0, 102.0, 102.0, 104.0])
    np.testing.assert_array_equal(fallback, [False, False, False, True, False])
    # The positional-join value (104.0) must NOT be what row 3 gets.
    assert rate[3] != pytest.approx(104.0)


def test_fx_conversion_with_no_prior_bar_raises_rather_than_nan():
    # The query timestamp precedes every row of conversion_series, so
    # merge_asof(direction="backward") has no prior bar to substitute and
    # would otherwise return NaN -- silently, and mislabeled as a normal
    # fallback (fallback_used=True) rather than a missing rate.
    conv = pd.DataFrame({"bar_start_ts": _ts([2, 3, 4]), "close": [100.0, 101.0, 102.0]})
    query_ts = pd.Series(_ts([0]))  # earlier than any conversion bar

    with pytest.raises(ExecutionIntegrityError, match="no prior bar"):
        execution.fx_quote_to_usd(query_ts, rule="direct", conversion_series=conv)


# ---------------------------------------------------------------------------
# Task 52: stop level fixed at entry; time-stop deadline
# ---------------------------------------------------------------------------


def test_stop_level_and_time_stop_deadline():
    hours = list(range(3))
    features = _features_df(hours=hours, open_=[1.1000, 1.1010, 1.1020], atr=[0.0020] * 3)
    ask_open = _ask_open(hours, [1.1005, 1.1015, 1.1025])
    event_idx = np.array([0], dtype=np.int64)

    long_candidates, _ = execution.compute_candidates(
        event_idx, np.array([1], dtype=np.int8), features, ask_open, 100_000.0, _config(),
        fx_rule="identity",
    )
    short_candidates, _ = execution.compute_candidates(
        event_idx, np.array([-1], dtype=np.int8), features, ask_open, 100_000.0, _config(),
        fx_rule="identity",
    )

    long_c, short_c = long_candidates[0], short_candidates[0]
    assert long_c.stop_level == pytest.approx(long_c.entry_px - 2.0 * 0.0020)
    assert short_c.stop_level == pytest.approx(short_c.entry_px + 2.0 * 0.0020)
    assert long_c.time_stop_deadline_idx == 0 + 100
    assert short_c.time_stop_deadline_idx == 0 + 100


# ---------------------------------------------------------------------------
# Task 53 / Test (E12, part): take_profit_level always None
# ---------------------------------------------------------------------------


def test_take_profit_level_is_always_none():
    hours = list(range(4))
    features = _features_df(
        hours=hours, open_=[1.1000, 1.1010, 1.1020, 1.1030], atr=[0.0010] * 4
    )
    ask_open = _ask_open(hours, [1.1005, 1.1015, 1.1025, 1.1035])
    event_idx = np.array([0, 1], dtype=np.int64)
    direction = np.array([1, -1], dtype=np.int8)

    candidates, _ = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    assert len(candidates) == 2
    assert all(c.take_profit_level is None for c in candidates)


# ---------------------------------------------------------------------------
# Task 54 / ESC-03: leverage cap enforced pre-trade, skip and log
# ---------------------------------------------------------------------------


def test_leverage_cap_breach_is_skipped_and_logged_with_distinct_reason():
    hours = [0, 1]
    # Tiny ATR -> huge size_units -> notional far above 20x a small equity.
    features = _features_df(hours=hours, open_=[1.0, 1.0], atr=[0.0000001, 0.0000001])
    ask_open = _ask_open(hours, [1.0, 1.0])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    candidates, skips = execution.compute_candidates(
        event_idx, direction, features, ask_open, 1_000.0, _config(), fx_rule="identity"
    )

    assert candidates == []
    assert len(skips) == 1
    assert skips[0].skip_reason == "LEVERAGE_CAP"
    assert skips[0].signal_bar_idx == 0


def test_leverage_cap_not_breached_produces_a_candidate():
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.0010, 0.0010])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    candidates, skips = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    assert len(candidates) == 1
    assert skips == []


def test_zero_binding_leverage_cap_is_reported_as_zero_not_omitted():
    hours = [0, 1, 2]
    features = _features_df(hours=hours, open_=[1.1, 1.1, 1.1], atr=[0.0010, 0.0010, 0.0010])
    ask_open = _ask_open(hours, [1.1, 1.1, 1.1])
    event_idx = np.array([0, 1], dtype=np.int64)
    direction = np.array([1, -1], dtype=np.int8)

    candidates, skips = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    leverage_skip_count = sum(1 for s in skips if s.skip_reason == "LEVERAGE_CAP")
    assert leverage_skip_count == 0
    assert len(candidates) == 2


# ---------------------------------------------------------------------------
# Task 55: quantisation_drag and equity_at_entry recorded per candidate
# ---------------------------------------------------------------------------


def test_quantisation_drag_and_equity_at_entry_recorded():
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.00099, 0.00099])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    candidates, _ = execution.compute_candidates(
        event_idx, direction, features, ask_open, 100_000.0, _config(), fx_rule="identity"
    )
    c = candidates[0]
    assert c.equity_at_entry == pytest.approx(100_000.0)
    assert c.quantisation_drag >= 0.0
    risk_distance = 2.0 * 0.00099 * 1.0
    assert c.quantisation_drag < risk_distance  # less than one quantisation step's worth


# ---------------------------------------------------------------------------
# Task 56 / Test (E8): sizing round trip, all three FX rule shapes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "fx_rule, conv_price",
    [("identity", None), ("inverse", 150.0), ("direct", 1.25)],
)
def test_sizing_round_trip_closes_to_within_one_unit(fx_rule, conv_price):
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.0013, 0.0013])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    conv_series = None
    if conv_price is not None:
        conv_series = pd.DataFrame({"bar_start_ts": _ts(hours), "close": [conv_price] * 2})

    equity = 250_000.0
    candidates, _ = execution.compute_candidates(
        event_idx,
        direction,
        features,
        ask_open,
        equity,
        _config(),
        fx_rule=fx_rule,
        fx_conversion_series=conv_series,
    )
    c = candidates[0]
    risk_distance = 2.0 * c.atr_signal_bar * c.fx_conversion_rate
    realised_risk = c.size_units * risk_distance
    risk_budget = equity * 0.005
    assert realised_risk == pytest.approx(risk_budget - c.quantisation_drag)
    assert abs(risk_budget - realised_risk) < risk_distance  # within one unit


# ---------------------------------------------------------------------------
# Task 60: floor rounding never exceeds the risk budget
# ---------------------------------------------------------------------------


def test_floor_rounding_realised_risk_never_exceeds_budget():
    rng = np.random.default_rng(7)
    equity = 100_000.0
    atr = rng.uniform(0.0001, 0.02, size=200)
    fx_rate = rng.uniform(0.5, 2.0, size=200)
    size_units, drag = execution.position_size(
        equity, atr, fx_rate, r_target=0.005, k_stop=2.0, step=1
    )
    realised_risk = size_units * 2.0 * atr * fx_rate
    risk_budget = equity * 0.005
    assert np.all(realised_risk <= risk_budget + 1e-9)
    assert np.all(drag >= -1e-9)


def test_unsupported_rounding_mode_raises_specification_gap_error():
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.001, 0.001])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    with pytest.raises(SpecificationGapError, match="rounding"):
        execution.compute_candidates(
            event_idx,
            direction,
            features,
            ask_open,
            100_000.0,
            _config(rounding="ceil"),
            fx_rule="identity",
        )


def test_unsupported_rounding_mode_raises_even_with_no_valid_events():
    # All events fall on the final row (LAST_ROW), which the old
    # implementation short-circuited past the rounding-mode check with an
    # early return -- config validation must not depend on there being any
    # valid event left to process.
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.001, 0.001])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([1], dtype=np.int64)  # row 1 is the final row
    direction = np.array([1], dtype=np.int8)

    with pytest.raises(SpecificationGapError, match="rounding"):
        execution.compute_candidates(
            event_idx,
            direction,
            features,
            ask_open,
            100_000.0,
            _config(rounding="ceil"),
            fx_rule="identity",
        )


def test_unsupported_entry_fill_archetype_raises_specification_gap_error():
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.001, 0.001])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    with pytest.raises(SpecificationGapError, match="entry fill archetype"):
        execution.compute_candidates(
            event_idx,
            direction,
            features,
            ask_open,
            100_000.0,
            _config(entry_fill_archetype="B_RESTING_ORDER_AT_LEVEL"),
            fx_rule="identity",
        )


def test_unsupported_leverage_breach_remedy_raises_specification_gap_error():
    hours = [0, 1]
    features = _features_df(hours=hours, open_=[1.1, 1.1], atr=[0.001, 0.001])
    ask_open = _ask_open(hours, [1.1, 1.1])
    event_idx = np.array([0], dtype=np.int64)
    direction = np.array([1], dtype=np.int8)

    with pytest.raises(SpecificationGapError, match="leverage breach remedy"):
        execution.compute_candidates(
            event_idx,
            direction,
            features,
            ask_open,
            100_000.0,
            _config(leverage_breach_remedy="CANCEL_AND_RAISE"),
            fx_rule="identity",
        )


# ---------------------------------------------------------------------------
# _assert_sizing_round_trip: raises ExecutionIntegrityError, not AssertionError
# ---------------------------------------------------------------------------


def test_assert_sizing_round_trip_raises_execution_integrity_error_not_assertion_error():
    # drag far outside [0, one quantisation step) -- a corrupted fixture.
    drag = np.array([-5.0])
    risk_distance_per_unit = np.array([0.002])
    with pytest.raises(ExecutionIntegrityError, match="round trip"):
        execution._assert_sizing_round_trip(drag, risk_distance_per_unit, step=1)


def test_assert_sizing_round_trip_accepts_a_valid_drag():
    drag = np.array([0.0005])
    risk_distance_per_unit = np.array([0.002])
    execution._assert_sizing_round_trip(drag, risk_distance_per_unit, step=1)  # must not raise
