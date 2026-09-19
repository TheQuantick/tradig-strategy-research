"""Stage 6 acceptance tests (tasks.md section 6). `resolve_exit` is exercised
directly against hand-built signal-timeframe and 5m-proxy arrays -- this
stage does not touch the event index or the state machine.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from strategy import exits
from strategy.config import FrozenParams
from strategy.paths import Paths
from strategy.positions import Position


@pytest.fixture
def paths(tmp_path):
    return Paths(
        root=tmp_path,
        config_dir=tmp_path / "config",
        frozen_params=tmp_path / "config" / "frozen_params.yaml",
        data_raw=tmp_path / "data" / "raw",
        data_interim=tmp_path / "data" / "interim",
        notebooks=tmp_path / "notebooks",
        docs=tmp_path / "docs",
        specification=tmp_path / "docs" / "spec.md",
        escalation_register=tmp_path / "openspec" / "escalation-register.md",
        known_ohlc_defects=tmp_path / "docs" / "raw-data-ohlc-defects.csv",
        known_negative_spread_exceptions=tmp_path / "docs" / "raw-data-negative-spread-exceptions.csv",
        tests=tmp_path / "tests",
        outputs=tmp_path / "outputs",
        outputs_quality=tmp_path / "outputs" / "quality",
        outputs_trades=tmp_path / "outputs" / "trades",
        outputs_metrics=tmp_path / "outputs" / "metrics",
        outputs_figures=tmp_path / "outputs" / "figures",
        outputs_tearsheets=tmp_path / "outputs" / "tearsheets",
    )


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


def _position(**overrides) -> Position:
    defaults = dict(
        side=1,
        entry_ts=pd.Timestamp("2024-01-01T04:00:00Z"),
        entry_bar_idx=4,
        entry_px=1.1000,
        size_units=1000,
        stop_level=1.0980,
        take_profit_level=None,
        time_stop_deadline_idx=104,
        fx_conversion_rate=1.0,
        equity_at_entry=100_000.0,
        config_hash="test-config-hash",
    )
    defaults.update(overrides)
    return Position(**defaults)


def _hourly_ts(n: int, start: str = "2024-01-01T00:00:00Z") -> np.ndarray:
    return pd.date_range(start, periods=n, freq="1h", tz="UTC").to_numpy()


def _5m_ts(n: int, start: str = "2024-01-01T00:00:00Z") -> np.ndarray:
    return pd.date_range(start, periods=n, freq="5min", tz="UTC").to_numpy()


def _far_proxy(
    n: int, *, high: float = 1.1001, low: float = 1.0999
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A 5m proxy that never breaches any stop level used in these tests
    (all comfortably outside the narrow [1.0999, 1.1001] band)."""
    return np.full(n, 1.10), np.full(n, low), np.full(n, high)


# ---------------------------------------------------------------------------
# Task: exit fill side -- longs sell at bid, shorts buy at ask
# ---------------------------------------------------------------------------


def test_select_exit_side_long_uses_bid():
    position = _position(side=1)
    bid, ask = np.array([1.0995, 1.0996]), np.array([1.1005, 1.1006])
    np.testing.assert_array_equal(exits.select_exit_side(position, bid, ask), bid)


def test_select_exit_side_short_uses_ask():
    position = _position(side=-1)
    bid, ask = np.array([1.0995, 1.0996]), np.array([1.1005, 1.1006])
    np.testing.assert_array_equal(exits.select_exit_side(position, bid, ask), ask)


# ---------------------------------------------------------------------------
# Task: middle-band conditional exit, signal-tf cadence, fills at next open
# ---------------------------------------------------------------------------


def test_conditional_exit_fills_at_next_bar_open():
    signal_ts = _hourly_ts(8)
    exit_pred = np.array([False] * 8, dtype=bool)
    exit_pred[6] = True  # close of bar 6 crosses back through the middle band
    exit_open = np.array([1.10 + 0.001 * i for i in range(8)])
    exit_close = exit_open - 0.0002
    position = _position(entry_bar_idx=4, time_stop_deadline_idx=400)

    proxy_ts = _5m_ts(200)
    proxy_open, proxy_low, proxy_high = _far_proxy(200)

    res = exits.resolve_exit(
        position,
        signal_ts,
        exit_pred,
        exit_open,
        exit_close,
        proxy_ts,
        proxy_open,
        proxy_low,  # long -> extreme is low
        is_native_5m=False,
    )
    assert res.exit_reason == "CONDITIONAL"
    assert res.exit_bar_idx == 7
    assert res.exit_px == pytest.approx(exit_open[7])
    assert res.exit_ts == pd.Timestamp(signal_ts[7])
    assert res.gap_fill_applied is False
    assert res.intrabar_ambiguity_flag is False


# ---------------------------------------------------------------------------
# Task (E9): Eq. (21) gap-fill correctness, both long and short
# ---------------------------------------------------------------------------


def test_stop_gap_fill_long_fills_at_open_not_level():
    position = _position(side=1, stop_level=1.0980, entry_bar_idx=1, time_stop_deadline_idx=400)
    signal_ts = _hourly_ts(20)
    exit_pred = np.zeros(20, dtype=bool)
    exit_open = exit_close = np.full(20, 1.10)

    proxy_ts = _5m_ts(50, start="2024-01-01T04:00:00Z")  # starts at entry_ts
    proxy_open = np.full(50, 1.10)
    proxy_low = np.full(50, 1.10)
    # Trigger bar gaps below the stop: open itself is already through it.
    trigger = 10
    proxy_open[trigger] = 1.0950
    proxy_low[trigger] = 1.0940

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_px == pytest.approx(1.0950)  # the open, not the 1.0980 level
    assert res.gap_fill_applied is True


def test_stop_no_gap_long_fills_at_level():
    position = _position(side=1, stop_level=1.0980, entry_bar_idx=1, time_stop_deadline_idx=400)
    signal_ts = _hourly_ts(20)
    exit_pred = np.zeros(20, dtype=bool)
    exit_open = exit_close = np.full(20, 1.10)

    proxy_ts = _5m_ts(50, start="2024-01-01T04:00:00Z")
    proxy_open = np.full(50, 1.10)
    proxy_low = np.full(50, 1.10)
    trigger = 10
    proxy_open[trigger] = 1.0985  # opens above the stop
    proxy_low[trigger] = 1.0975  # but trades through it

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_px == pytest.approx(1.0980)  # the level, not the open
    assert res.gap_fill_applied is False


def test_stop_gap_fill_short_fills_at_open_not_level():
    position = _position(side=-1, stop_level=1.1020, entry_bar_idx=1, time_stop_deadline_idx=400)
    signal_ts = _hourly_ts(20)
    exit_pred = np.zeros(20, dtype=bool)
    exit_open = exit_close = np.full(20, 1.10)

    proxy_ts = _5m_ts(50, start="2024-01-01T04:00:00Z")
    proxy_open = np.full(50, 1.10)
    proxy_high = np.full(50, 1.10)
    trigger = 10
    proxy_open[trigger] = 1.1050  # gaps above the stop
    proxy_high[trigger] = 1.1060

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_high, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_px == pytest.approx(1.1050)  # the open, not the 1.1020 level
    assert res.gap_fill_applied is True


def test_stop_no_gap_short_fills_at_level():
    position = _position(side=-1, stop_level=1.1020, entry_bar_idx=1, time_stop_deadline_idx=400)
    signal_ts = _hourly_ts(20)
    exit_pred = np.zeros(20, dtype=bool)
    exit_open = exit_close = np.full(20, 1.10)

    proxy_ts = _5m_ts(50, start="2024-01-01T04:00:00Z")
    proxy_open = np.full(50, 1.10)
    proxy_high = np.full(50, 1.10)
    trigger = 10
    proxy_open[trigger] = 1.1010  # opens below the stop
    proxy_high[trigger] = 1.1030  # but trades through it

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_high, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_px == pytest.approx(1.1020)
    assert res.gap_fill_applied is False


# ---------------------------------------------------------------------------
# Task: a stop breach mid-coarse-bar exits at that 5m bar, not the coarse
# close or open
# ---------------------------------------------------------------------------


def test_stop_breach_mid_4h_bar_exits_at_the_5m_bar():
    # Signal timeframe is 4H; the position is opened at 4H bar 1 (04:00),
    # whose holding window spans many 5m proxy bars. The stop breaches well
    # inside that window, long before the 4H bar's own close.
    signal_ts = pd.date_range("2024-01-01T00:00:00Z", periods=10, freq="4h", tz="UTC").to_numpy()
    position = _position(
        side=1, stop_level=1.0980, entry_ts=pd.Timestamp(signal_ts[1]),
        entry_bar_idx=1, time_stop_deadline_idx=400,
    )
    exit_pred = np.zeros(10, dtype=bool)
    exit_open = exit_close = np.full(10, 1.10)

    proxy_ts = _5m_ts(200)  # covers the whole 4H window many times over
    proxy_open = np.full(200, 1.10)
    proxy_low = np.full(200, 1.10)
    # The breach lands inside 4H bar index 1's window (04:00-08:00), well
    # before its close, at 05:35 (5m bar 19 after 04:00).
    breach_idx = int(pd.DatetimeIndex(proxy_ts).searchsorted(pd.Timestamp("2024-01-01T05:35:00Z")))
    proxy_low[breach_idx] = 1.0970

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_ts == pd.Timestamp("2024-01-01T05:35:00Z")
    # Not the 4H close (08:00) or the next 4H open.
    assert res.exit_ts != pd.Timestamp(signal_ts[2])
    # exit_bar_idx is the 4H bar whose window contains the breach (04:00,
    # index 1) -- not the entry bar echoed back, and not the 08:00 bar.
    assert res.exit_bar_idx == 1


# ---------------------------------------------------------------------------
# Task: cadence precedence -- earliest by timestamp wins across resolutions
# ---------------------------------------------------------------------------


def test_earlier_stop_beats_a_later_middle_band_close():
    # Stop at 09:35, middle-band close resolving to a 12:00 fill.
    signal_ts = pd.date_range("2024-01-01T00:00:00Z", periods=20, freq="1h", tz="UTC").to_numpy()
    position = _position(
        side=1, stop_level=1.0980, entry_ts=pd.Timestamp(signal_ts[1]),
        entry_bar_idx=1, time_stop_deadline_idx=400,
    )
    exit_pred = np.zeros(20, dtype=bool)
    exit_pred[11] = True  # close of the 11:00 bar -> fills at 12:00 open
    exit_open = exit_close = np.full(20, 1.10)

    proxy_ts = _5m_ts(400)
    proxy_open = np.full(400, 1.10)
    proxy_low = np.full(400, 1.10)
    breach_idx = int(pd.DatetimeIndex(proxy_ts).searchsorted(pd.Timestamp("2024-01-01T09:35:00Z")))
    proxy_low[breach_idx] = 1.0970

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_ts == pd.Timestamp("2024-01-01T09:35:00Z")


def test_stop_wins_an_exact_tie_against_a_close_based_exit_off_5m():
    # Every coarser timeframe's bar boundary is also a 5m boundary, so a
    # breach in the very first 5m sub-bar of a fill bar ties exactly with a
    # close-based exit's own fill timestamp -- reachable off the 5m sleeves,
    # not just the native-5m ambiguity case. The 4H time-stop deadline here
    # fills at 08:00; the 5m proxy bar starting at 08:00 also breaches.
    signal_ts = pd.date_range("2024-01-01T00:00:00Z", periods=5, freq="4h", tz="UTC").to_numpy()
    position = _position(
        side=1, stop_level=1.0980, entry_ts=pd.Timestamp(signal_ts[1]),
        entry_bar_idx=1, time_stop_deadline_idx=1,  # fills at signal_ts[2] == 08:00
    )
    exit_pred = np.zeros(5, dtype=bool)
    exit_open = exit_close = np.full(5, 1.10)

    proxy_ts = _5m_ts(200)
    proxy_open = np.full(200, 1.10)
    proxy_low = np.full(200, 1.10)
    breach_idx = int(pd.DatetimeIndex(proxy_ts).searchsorted(pd.Timestamp("2024-01-01T08:00:00Z")))
    proxy_low[breach_idx] = 1.0970  # breaches right at 08:00, tying TIME's fill ts

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "STOP"
    assert res.exit_ts == pd.Timestamp("2024-01-01T08:00:00Z")


# ---------------------------------------------------------------------------
# Task: a coincident conditional exit and time-stop deadline resolve to
# CONDITIONAL
# ---------------------------------------------------------------------------


def test_coincident_conditional_and_time_stop_resolves_to_conditional():
    signal_ts = _hourly_ts(120)
    position = _position(entry_bar_idx=4, time_stop_deadline_idx=10)
    exit_pred = np.zeros(120, dtype=bool)
    exit_pred[10] = True  # same bar the time-stop deadline lands on
    exit_open = exit_close = np.full(120, 1.10)

    proxy_ts = _5m_ts(2000)
    proxy_open, proxy_low, _ = _far_proxy(2000)

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "CONDITIONAL"
    assert res.exit_bar_idx == 11  # both would fill at bar 11's open


# ---------------------------------------------------------------------------
# Task: 5m intrabar ambiguity -- stop assumed first, flag set; never set
# above 5m
# ---------------------------------------------------------------------------


def test_ambiguous_5m_bar_books_stop_with_flag_set():
    # Native 5m: the proxy IS the signal series. Bar 6's low breaches the
    # stop AND its close is back through the middle band -- unknowable
    # ordering, conservative convention books STOP.
    signal_ts = _5m_ts(20)
    position = _position(
        side=1, stop_level=1.0980, entry_ts=pd.Timestamp(signal_ts[1]),
        entry_bar_idx=1, time_stop_deadline_idx=400,
    )
    exit_pred = np.zeros(20, dtype=bool)
    exit_pred[6] = True
    exit_open = np.full(20, 1.10)
    exit_close = np.full(20, 1.10)
    proxy_low = np.full(20, 1.10)
    proxy_low[6] = 1.0970  # same bar as the exit predicate

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        signal_ts, exit_open, proxy_low, is_native_5m=True,
    )
    assert res.exit_reason == "STOP"
    assert res.intrabar_ambiguity_flag is True


def test_no_combination_above_5m_ever_carries_the_ambiguity_flag():
    # Same coincidental setup, but is_native_5m=False (a coarser sleeve):
    # the flag must never be set, regardless of index coincidence.
    signal_ts = _hourly_ts(20)
    position = _position(side=1, stop_level=1.0980, entry_bar_idx=1, time_stop_deadline_idx=400)
    exit_pred = np.zeros(20, dtype=bool)
    exit_pred[6] = True
    exit_open = exit_close = np.full(20, 1.10)
    proxy_ts = _5m_ts(400)
    proxy_open = np.full(400, 1.10)
    proxy_low = np.full(400, 1.10)
    proxy_low[6] = 1.0970  # coincidentally index 6, but a different series

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.intrabar_ambiguity_flag is False


# ---------------------------------------------------------------------------
# END_OF_DATA: no barrier fires within the available window
# ---------------------------------------------------------------------------


def test_no_barrier_fires_within_data_window_yields_end_of_data():
    signal_ts = _hourly_ts(10)
    position = _position(entry_bar_idx=1, time_stop_deadline_idx=400)  # deadline past the window
    exit_pred = np.zeros(10, dtype=bool)
    exit_open = np.full(10, 1.10)
    exit_close = np.full(10, 1.1005)

    proxy_ts = _5m_ts(50)
    proxy_open, proxy_low, _ = _far_proxy(50)

    res = exits.resolve_exit(
        position, signal_ts, exit_pred, exit_open, exit_close,
        proxy_ts, proxy_open, proxy_low, is_native_5m=False,
    )
    assert res.exit_reason == "END_OF_DATA"
    assert res.exit_bar_idx == 9
    assert res.exit_px == pytest.approx(exit_close[9])
    assert res.exit_proxy_idx is None
    assert res.gap_fill_applied is False
    assert res.intrabar_ambiguity_flag is False


# ---------------------------------------------------------------------------
# Task (E15): trade log matches its declared schema; skip log likewise
# ---------------------------------------------------------------------------


def _trade_log_row(**overrides) -> dict:
    row = dict(
        instrument="EURUSD",
        timeframe="1H",
        side=1,
        signal_ts=pd.Timestamp("2024-01-01T03:00:00Z"),
        signal_bar_idx=3,
        entry_ts=pd.Timestamp("2024-01-01T04:00:00Z"),
        entry_px=1.1000,
        entry_fill_archetype="A_MARKET_NEXT_OPEN",
        entry_side_used="ASK",
        gap_fill_applied=False,
        atr_signal_bar=0.0010,
        size_units=1000,
        notional_account_ccy=1100.0,
        fx_conversion_rate=1.0,
        fx_fallback_used=False,
        equity_at_entry=100_000.0,
        stop_level=1.0980,
        take_profit_level=np.nan,
        time_stop_deadline_idx=103,
        exit_ts=pd.Timestamp("2024-01-01T07:00:00Z"),
        exit_px=1.1030,
        exit_reason="CONDITIONAL",
        exit_bar_idx=7,
        exit_proxy_idx=None,
        bars_held=3,
        gross_return=0.0027,
        gross_pnl_account_ccy=30.0,
        spread_cost=1.0,
        commission_cost=0.5,
        slippage_cost=0.2,
        net_pnl_account_ccy=28.3,
        quantisation_drag=0.05,
        intrabar_ambiguity_flag=False,
        portfolio_constraint_binding_flag=False,
        config_hash="test-config-hash",
    )
    row.update(overrides)
    return row


def _trade_log_df(*rows: dict) -> pd.DataFrame:
    df = pd.DataFrame(list(rows), columns=exits.TRADE_LOG_COLUMNS)
    for col in ("instrument", "timeframe", "entry_fill_archetype", "entry_side_used", "exit_reason"):
        df[col] = df[col].astype("category")
    for col in ("signal_ts", "entry_ts", "exit_ts"):
        df[col] = pd.to_datetime(df[col], utc=True)
    df["exit_proxy_idx"] = df["exit_proxy_idx"].astype("Int64")
    df["side"] = df["side"].astype("int8")
    return df


def test_trade_log_round_trips_and_matches_schema(paths):
    config = _config()
    df = _trade_log_df(
        _trade_log_row(),
        _trade_log_row(
            exit_reason="STOP", exit_proxy_idx=42, gap_fill_applied=True, exit_bar_idx=5
        ),
    )
    out_path = exits.write_trade_log(paths, df, "EURUSD", "1H", config)
    assert out_path.exists()

    read_back = pd.read_parquet(out_path)
    assert list(read_back.columns) == exits.TRADE_LOG_COLUMNS
    assert set(read_back["exit_reason"].astype(str)) == {"CONDITIONAL", "STOP"}
    assert read_back["take_profit_level"].isna().all()
    assert read_back.loc[read_back["exit_reason"] == "CONDITIONAL", "exit_proxy_idx"].isna().all()
    assert read_back.loc[read_back["exit_reason"] == "STOP", "exit_proxy_idx"].iloc[0] == 42


def test_trade_log_rejects_an_exit_reason_outside_the_closed_enum(paths):
    df = _trade_log_df(_trade_log_row(exit_reason="TAKE_PROFIT"))
    df["exit_reason"] = df["exit_reason"].astype("category")
    with pytest.raises(ValueError, match="exit_reason"):
        exits.write_trade_log(paths, df, "EURUSD", "1H", _config())


def test_trade_log_rejects_a_null_in_a_required_field(paths):
    df = _trade_log_df(_trade_log_row(exit_px=np.nan))
    with pytest.raises(ValueError, match="null"):
        exits.write_trade_log(paths, df, "EURUSD", "1H", _config())


def test_trade_log_rejects_a_non_null_take_profit_level(paths):
    df = _trade_log_df(_trade_log_row(take_profit_level=5.0))
    with pytest.raises(ValueError, match="take_profit_level"):
        exits.write_trade_log(paths, df, "EURUSD", "1H", _config())


def test_trade_log_rejects_a_non_stop_row_with_an_exit_proxy_idx(paths):
    df = _trade_log_df(_trade_log_row(exit_reason="CONDITIONAL", exit_proxy_idx=7))
    with pytest.raises(ValueError, match="exit_proxy_idx"):
        exits.write_trade_log(paths, df, "EURUSD", "1H", _config())


def test_trade_log_rejects_a_stop_row_missing_an_exit_proxy_idx(paths):
    df = _trade_log_df(_trade_log_row(exit_reason="STOP", exit_proxy_idx=None))
    with pytest.raises(ValueError, match="exit_proxy_idx"):
        exits.write_trade_log(paths, df, "EURUSD", "1H", _config())


def test_skip_log_round_trips_and_rejects_unknown_reason(paths):
    config = _config()
    df = pd.DataFrame(
        [
            dict(
                instrument="EURUSD",
                timeframe="1H",
                side=1,
                signal_ts=pd.Timestamp("2024-01-01T03:00:00Z"),
                signal_bar_idx=3,
                skip_reason="LEVERAGE_CAP",
                config_hash="test-config-hash",
            )
        ],
        columns=exits.SKIP_LOG_COLUMNS,
    )
    df["instrument"] = df["instrument"].astype("category")
    df["timeframe"] = df["timeframe"].astype("category")
    df["skip_reason"] = df["skip_reason"].astype("category")
    df["signal_ts"] = pd.to_datetime(df["signal_ts"], utc=True)
    df["side"] = df["side"].astype("int8")

    out_path = exits.write_skip_log(paths, df, "EURUSD", "1H", config)
    assert out_path.exists()
    read_back = pd.read_parquet(out_path)
    assert read_back["skip_reason"].iloc[0] == "LEVERAGE_CAP"

    bad = df.copy()
    bad["skip_reason"] = bad["skip_reason"].astype("object")
    bad.loc[0, "skip_reason"] = "MADE_UP_REASON"
    bad["skip_reason"] = bad["skip_reason"].astype("category")
    with pytest.raises(ValueError, match="skip_reason"):
        exits.write_skip_log(paths, bad, "EURUSD", "1H", config)
