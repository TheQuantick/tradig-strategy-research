"""Spec market-data, requirement Swaps: per-rollover charges, applied to each half separately."""

import numpy as np
import pytest

from engine import bars, swaps

DAY_MS = 86_400_000


@pytest.fixture(scope="module")
def eurusd():
    b = bars.load_bars("EURUSD", "1h")
    return swaps.load("EURUSD", bars.conversion("EURUSD", "1h", b))


@pytest.fixture(scope="module")
def eurjpy():
    b = bars.load_bars("EURJPY", "1h")
    conv = bars.conversion("EURJPY", "1h", b)
    return swaps.load("EURJPY", conv), conv


def test_tables_and_checksums():
    for pair in bars.PAIRS:
        p = swaps.table_path(pair)
        assert p.exists(), pair
        expected_dir = "donchian-breakout-turtles" if pair == "GBPJPY" else "MW-with-trend_filter"
        assert expected_dir in str(p)
    b = bars.load_bars("GBPJPY", "4h")
    s = swaps.load("GBPJPY", bars.conversion("GBPJPY", "4h", b))
    assert len(s.sha256) == 64 and s.sha256 == swaps.sha256(swaps.table_path("GBPJPY"))
    assert s.path.startswith("strategies/donchian-breakout-turtles/")


def test_wednesday_triple(eurjpy):
    """A half held through exactly one Wednesday rollover is charged that rollover's triple."""
    s, conv = eurjpy
    wed = np.where((s.days == 3) & (s.t > bars.ms("2020-01-01")))[0][0]
    r = s.t[wed]
    t_in, t_out = s.t[wed - 1] + 60_000, r + 60_000         # after the previous rollover, just after this one
    expected = s.pips_long[wed] * 0.01 * conv.at([r])[0]
    assert s.credit(1, t_in, t_out) == pytest.approx(expected, rel=1e-12)
    # The triple is about three single nights.
    assert abs(s.pips_long[wed]) == pytest.approx(3 * abs(s.pips_long[wed - 1]), rel=0.1)


def test_fill_at_the_rollover_instant(eurusd):
    """A half filled exactly at R is not charged R; a half closed exactly at R is."""
    r = eurusd.t[np.searchsorted(eurusd.t, bars.ms("2021-06-01"))]
    assert eurusd.credit(1, r, r + 3_600_000) == 0.0
    assert eurusd.credit(-1, r - 3_600_000, r) == pytest.approx(eurusd.usd_short[np.searchsorted(eurusd.t, r)])


def test_halves_charged_separately(eurusd):
    """Half A closes before a rollover and half B is held through it: only half B is charged."""
    r = eurusd.t[np.searchsorted(eurusd.t, bars.ms("2021-06-08"))]
    t_in = r - 4 * 3_600_000
    a, b = eurusd.half_credits(-1, 64_000, t_in, r - 3_600_000, r + 3_600_000)
    assert a == 0.0
    assert b == pytest.approx(64_000 * eurusd.usd_short[np.searchsorted(eurusd.t, r)], rel=1e-12)
    assert b < 0                                             # EURUSD short pays


def test_vectorised_credit(eurusd):
    t_in = np.array([bars.ms("2019-03-04"), bars.ms("2022-02-01")])
    t_out = t_in + 10 * DAY_MS
    got = eurusd.credit(1, t_in, t_out)
    assert got.tolist() == [eurusd.credit(1, int(a), int(b)) for a, b in zip(t_in, t_out)]


def test_rollover_v_from_the_traded_timeframe():
    """V at a rollover is the close mid of the traded-timeframe bar containing it."""
    b = bars.load_bars("EURJPY", "15m")
    conv = bars.conversion("EURJPY", "15m", b)
    s = swaps.load("EURJPY", conv)
    k = np.searchsorted(s.t, bars.ms("2023-05-10"))
    j = np.searchsorted(b.t, s.t[k], side="right") - 1
    assert s.usd_long[k] == pytest.approx(s.pips_long[k] * 0.01 * conv.v_close[j], rel=1e-15)
