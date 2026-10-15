"""The copied swap table reproduces study 1's swaps (task 1.4)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_usdjpy_known_trade_swap_matches_study1():
    from engine.bars import load_swaps
    if not (ROOT / "data" / "swaps" / "USDJPY_swaps.parquet").exists():
        pytest.skip("swap tables are gitignored and not present in this checkout")
    table = load_swaps("USDJPY", ROOT / "data")
    # study 1, outputs/usdjpy/1d/s1_trades.csv: a short held 2015-08-24 21:00Z -> 2015-08-26 21:00Z
    assert table.total(-1, 1440450000000, 1440622800000) == pytest.approx(-6.202130141162226e-05, abs=1e-15)
