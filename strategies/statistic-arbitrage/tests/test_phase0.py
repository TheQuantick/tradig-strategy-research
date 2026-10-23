"""Section 5: the Phase 0 gate (spec phase0-gate). The gate rules are tested on hand-made tables first."""

import numpy as np
import pytest

from engine import phase0

POS = {"15m": 1.0, "1h": 2.0, "4h": -0.5}       # positive: above 0 on 2 of 3
NEG = {"15m": -1.0, "1h": 0.5, "4h": -0.5}      # not positive: above 0 on 1 of 3


def table(*negative):
    """All seven settings positive, except the named ones."""
    assert set(negative) <= set(phase0.SETTINGS)
    return {s: dict(NEG if s in negative else POS) for s in phase0.SETTINGS}


def test_positive_needs_two_of_three():
    assert phase0.positive(POS) and not phase0.positive(NEG)
    assert not phase0.positive({"15m": 0.0, "1h": 0.0, "4h": 5.0})       # 0 is not above 0
    assert not phase0.positive({"15m": np.nan, "1h": 1.0, "4h": -1.0})   # no trades does not count


def test_gate_passes():
    r = phase0.gate(table())
    assert r["passed"] and r["verdict"] == "GO" and r["positive_neighbours"] == 6


def test_gate_fails_on_the_base():
    r = phase0.gate(table("base"))
    assert not r["A_base"] and r["B_plateau"] and r["C_no_spike"] and r["verdict"] == "NO-GO"


def test_gate_fails_on_the_plateau():
    # Three neighbours positive, one per axis: C holds, B fails.
    r = phase0.gate(table("M=16H", "entry 2.5", "H=30d"))
    assert r["A_base"] and not r["B_plateau"] and r["C_no_spike"] and r["positive_neighbours"] == 3
    assert r["verdict"] == "NO-GO"


def test_spike_on_one_axis():
    # Both entry neighbours not positive, every other setting positive: B holds (4 of 6), C fails.
    r = phase0.gate(table("entry 1.5", "entry 2.5"))
    assert r["A_base"] and r["B_plateau"] and r["positive_neighbours"] == 4
    assert not r["C_no_spike"] and r["axes"] == {"memory": True, "entry": False, "horizon": True}
    assert not r["passed"] and r["verdict"] == "NO-GO"


def test_four_of_six_with_every_axis_passes():
    r = phase0.gate(table("M=4H", "H=10d"))
    assert r["positive_neighbours"] == 4 and r["passed"]


def test_settings_and_windows():
    assert phase0.SETTINGS["base"] == phase0.indicators.Params(21, 8, 2.0)
    assert len(phase0.NEIGHBOURS) == 6
    assert {tf: phase0.common_start(tf) for tf in phase0.TIMEFRAMES} == {"15m": 32256, "1h": 8064, "4h": 2016}
    # The common window is the warm-up of the longest setting, M = 16H on H = 21 trading days.
    longest = max(p.windows("1h").m for p in phase0.SETTINGS.values())
    assert longest == phase0.common_start("1h")


# --- Real data (task 5.1, 5.2) -------------------------------------------------------------------------

@pytest.fixture(scope="module")
def scored():
    return phase0.score()


def test_bid_ask_layer_equals_the_discovery(scored):
    tab, _ = scored
    full = tab[(tab.setting == "base") & (tab.window == "full") & (tab.layer == "bid/ask")].set_index("tf")
    want = {"15m": (489, 10.321324), "1h": (353, 11.010813), "4h": (292, 12.042995)}
    for tf, (n, bp) in want.items():
        assert full.loc[tf, "trades"] == n and round(full.loc[tf, "net_bp"], 6) == bp


def test_same_calendar(scored):
    tab, trades = scored
    for tf in phase0.TIMEFRAMES:
        start = phase0.common_start(tf)
        firsts = [tr.signal.min() for (s, t), tr in trades.items() if t == tf]
        assert len(firsts) == 7 and min(firsts) >= start
        assert all((tr.signal >= start).all() for (s, t), tr in trades.items() if t == tf)
    common = tab[tab.window == "common"]
    assert set(common.setting) == set(phase0.SETTINGS) and (common.groupby("tf").setting.nunique() == 7).all()


def test_cost_layers_differ_by_the_added_component(scored):
    tab, _ = scored
    b = tab[(tab.setting == "base")].set_index(["window", "tf", "layer"])
    for w in ("full", "common"):
        for tf in phase0.TIMEFRAMES:
            ba, co, sw = (b.loc[(w, tf, layer)] for layer in phase0.LAYERS)
            assert ba.trades == co.trades == sw.trades
            assert co.net_bp == pytest.approx(ba.net_bp - co.commission_bp, abs=1e-9)
            assert sw.net_bp == pytest.approx(co.net_bp + sw.swap_bp, abs=1e-9)


def test_confirmation_data_untouched(scored, tmp_path):
    tab, trades = scored
    phase0.write(tab, trades, phase0.gate(phase0.all_cost_means(tab)), tmp_path)
    confirmation = ("NZDUSD", "EURUSD", "GBPUSD", "AUDJPY", "NZDJPY", "EURJPY", "GBPJPY")
    for f in tmp_path.iterdir():
        text = f.read_bytes().decode("latin-1")
        assert not any(p in text for p in confirmation), f.name
