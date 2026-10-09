"""Tests for engine/costs.py (task 5.2, spec market-data)."""

import numpy as np
import pandas as pd
import pytest

from engine.costs import COMMISSION, SwapTable, daily_series, session_marks, trade_daily, trade_return

NY = "America/New_York"


def ny_ms(ts):
    return pd.Timestamp(ts, tz=NY).value // 1_000_000


def bars15(start, end):
    t = pd.date_range(pd.Timestamp(start, tz=NY), pd.Timestamp(end, tz=NY), freq="15min", inclusive="left")
    t = t[~(((t.dayofweek == 4) & (t.hour >= 17)) | (t.dayofweek == 5) | ((t.dayofweek == 6) & (t.hour < 17)))]
    rng = np.random.default_rng(7)
    bid = 1.08 * np.exp(np.cumsum(rng.normal(0, 3e-4, len(t))))
    return pd.DataFrame({"time_ms": t.tz_convert("UTC").as_unit("ms").asi8, "bid_close": bid, "ask_close": bid + 0.0002})


def swap_table(times_ny, long_pips, short_pips, ref):
    df = pd.DataFrame({"time_ms": [ny_ms(x) for x in times_ny], "long_pips": long_pips, "short_pips": short_pips, "ref_bid": ref})
    return SwapTable.from_frame(df, 0.0001)


ROLL = ["2019-01-14 17:00", "2019-01-15 17:00", "2019-01-16 17:00", "2019-01-17 17:00", "2019-01-18 17:00"]


def test_long_trade_no_rollover():
    assert trade_return(1, 1.08000, 1.08540) == pytest.approx(np.log(1.08540 / 1.08000) - 0.000036, abs=1e-15)
    assert COMMISSION == 0.000036


@pytest.mark.parametrize("direction", [1, -1])
def test_daily_returns_sum_to_trade_return(direction):
    b = bars15("2019-01-13 17:00", "2019-01-21 17:00")
    marks = session_marks(b)
    swaps = swap_table(ROLL, [0.5, 1.5, 0.5, 0.5, 0.5], [-1.0, -3.0, -1.0, -1.0, -1.0], [1.08] * 5)
    entry_t, exit_t = ny_ms("2019-01-14 09:15"), ny_ms("2019-01-18 11:30")  # Monday to Friday, five sessions
    entry, exit_ = 1.0812, 1.0791
    d = trade_daily(direction, entry_t, entry, exit_t, exit_, marks, swaps)
    assert len(d) == 5
    expected = trade_return(direction, entry, exit_, swaps.total(direction, entry_t, exit_t))
    assert abs(d.sum() - expected) < 1e-12
    assert swaps.held(direction, entry_t, exit_t)[0].size == 4  # Monday to Thursday rollovers


def test_exit_at_rollover_pays_it_and_entry_at_rollover_does_not():
    swaps = swap_table(ROLL[:2], [0.5, 0.5], [-1.0, -1.0], [1.08, 1.08])
    entry_t, exit_t = ny_ms("2019-01-14 17:00"), ny_ms("2019-01-15 17:00")  # Monday 17:00 to Tuesday 17:00
    times, amounts = swaps.held(1, entry_t, exit_t)
    assert list(times) == [ny_ms("2019-01-15 17:00")]  # Tuesday's only
    assert amounts[0] == pytest.approx(0.5 * 0.0001 / 1.08)


def test_daily_series_flat_days_and_session_of_17h_entry():
    b = bars15("2019-01-13 17:00", "2019-01-19 00:00")
    marks = session_marks(b)
    swaps = swap_table(ROLL, [0.5] * 5, [-1.0] * 5, [1.08] * 5)
    # entry at the bar opening Monday 17:00 belongs to Tuesday's session; exit Wednesday 10:00
    tr = {"dir": 1, "entry_t": ny_ms("2019-01-14 17:00"), "entry_fill": 1.08, "exit_t": ny_ms("2019-01-16 10:00"), "exit_fill": 1.081}
    s = daily_series([tr], marks, swaps)
    assert list(s.index.strftime("%a")) == ["Mon", "Tue", "Wed", "Thu", "Fri"]
    assert s["2019-01-14"] == 0.0 and s["2019-01-17"] == 0.0 and s["2019-01-18"] == 0.0
    assert s.sum() == pytest.approx(trade_return(1, 1.08, 1.081, swaps.total(1, tr["entry_t"], tr["exit_t"])), abs=1e-12)
    # Tuesday's rollover (17:00 Tuesday) is booked on Tuesday's session
    tue_close = marks.loc["2019-01-15", "bid_close"]
    assert s["2019-01-15"] == pytest.approx(np.log(tue_close / 1.08) - COMMISSION / 2 + 0.5 * 0.0001 / 1.08, abs=1e-15)


def test_end_of_data_exit_at_17h_close_belongs_to_the_ending_session():
    b = bars15("2019-01-13 17:00", "2019-01-16 17:00")  # sessions Monday to Wednesday
    marks = session_marks(b)
    swaps = swap_table(ROLL[:3], [0.5] * 3, [-1.0] * 3, [1.08] * 3)
    tr = {"dir": 1, "entry_t": ny_ms("2019-01-15 10:00"), "entry_fill": 1.08, "exit_t": ny_ms("2019-01-16 17:00"),
          "exit_fill": marks.loc["2019-01-16", "bid_close"], "exit_reason": "end_of_data"}
    s = daily_series([tr], marks, swaps)
    assert s.index[-1] == pd.Timestamp("2019-01-16") and s["2019-01-16"] != 0.0
    total = trade_return(1, tr["entry_fill"], tr["exit_fill"], swaps.total(1, tr["entry_t"], tr["exit_t"]))
    assert s.sum() == pytest.approx(total, abs=1e-12)
    assert swaps.held(1, tr["entry_t"], tr["exit_t"])[0].size == 2  # Tuesday and Wednesday 17:00
