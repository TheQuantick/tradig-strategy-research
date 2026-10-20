"""Spec market-data, requirement Swaps."""

import json
import subprocess
import sys

import numpy as np
import pytest

from engine import bars, swaps
from engine.bars import REPO


@pytest.fixture(scope="module")
def eurusd():
    h4 = bars.load_4h("EURUSD")
    return swaps.load("EURUSD", bars.conversion("EURUSD", h4))


@pytest.fixture(scope="module")
def eurjpy():
    h4 = bars.load_4h("EURJPY")
    conv = bars.conversion("EURJPY", h4)
    return swaps.load("EURJPY", conv), conv


def test_tables_and_checksums():
    for pair in bars.PAIRS:
        p = swaps.table_path(pair)
        assert p.exists(), pair
        expected_dir = "donchian-breakout-turtles" if pair == "GBPJPY" else "MW-with-trend_filter"
        assert expected_dir in str(p)
    h4 = bars.load_4h("GBPJPY")
    s = swaps.load("GBPJPY", bars.conversion("GBPJPY", h4))
    assert len(s.sha256) == 64 and s.path.startswith("strategies/donchian-breakout-turtles/")


def test_wednesday_triple(eurjpy):
    """A Unit held through exactly one Wednesday rollover is charged that rollover's triple."""
    s, conv = eurjpy
    wed = np.where((s.days == 3) & (s.t > bars.ms("2020-01-01")))[0][0]
    r = s.t[wed]
    t_in, t_out = s.t[wed - 1] + 60_000, r + 60_000         # after the previous rollover, just after this one
    expected = s.pips_long[wed] * 0.01 * conv.at([r])[0]
    assert s.credit(1, t_in, t_out) == pytest.approx(expected, rel=1e-12)
    # The triple is about three single nights.
    assert abs(s.pips_long[wed]) == pytest.approx(3 * abs(s.pips_long[wed - 1]), rel=0.1)


def test_fill_at_the_rollover_instant(eurusd):
    """A Unit filled exactly at R is not charged R; a Unit closed exactly at R is."""
    r = eurusd.t[np.searchsorted(eurusd.t, bars.ms("2021-06-01"))]
    assert eurusd.credit(1, r, r + 3_600_000) == 0.0
    assert eurusd.credit(-1, r - 3_600_000, r) == pytest.approx(eurusd.usd_short[np.searchsorted(eurusd.t, r)])


def test_vectorised_credit(eurusd):
    t_in = np.array([bars.ms("2019-03-04"), bars.ms("2022-02-01")])
    t_out = t_in + 10 * 86_400_000
    got = eurusd.credit(1, t_in, t_out)
    assert got.tolist() == [eurusd.credit(1, int(a), int(b)) for a, b in zip(t_in, t_out)]


def test_eurusd_unit_pips_match_mw_swaptable(eurusd):
    """One EURUSD Unit's swap pips equal MW-with-trend_filter's costs.SwapTable.total over the same hold.

    MW's total is sum(pips x pip / ref_bid); with pip = 1 and ref_bid = 1 it is the plain pip sum.
    It runs in a subprocess because both projects name their package `engine`.
    """
    t_in, t_out = bars.ms("2023-03-01 14:00"), bars.ms("2023-03-20 09:00")
    code = (
        "import json, sys, pandas as pd\n"
        "from engine.costs import SwapTable\n"
        "df = pd.read_parquet('data/swaps/EURUSD_swaps.parquet').assign(ref_bid=1.0)\n"
        "tab = SwapTable.from_frame(df, 1.0)\n"
        f"print(json.dumps([tab.total(1, {t_in}, {t_out}), tab.total(-1, {t_in}, {t_out})]))\n"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO / "strategies" / "MW-with-trend_filter",
                         capture_output=True, text=True, check=True)
    mw_long, mw_short = json.loads(out.stdout)
    assert eurusd.pips(1, t_in, t_out) == pytest.approx(mw_long, abs=1e-12)
    assert eurusd.pips(-1, t_in, t_out) == pytest.approx(mw_short, abs=1e-12)
    # EURUSD: V = 1, so the USD credit per unit is pips x 0.0001.
    assert eurusd.credit(1, t_in, t_out) == pytest.approx(mw_long * 1e-4, abs=1e-15)
