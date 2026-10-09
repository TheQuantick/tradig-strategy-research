"""Task 4.4: the bar-by-bar simulation gives exactly the trades of engine/s2.py's one-trade-per-crossover pass."""

from pathlib import Path

import pandas as pd
import pytest

from engine.s2 import VERSIONS, Params, price_scale, run_s2
from s2_state_machine import simulate
from vectors_util import s2_breakouts, s2_params, s2_vectors, vector_bars

KEYS = ("dir", "cross_bar", "entry_bar", "entry_t", "entry_fill", "stop", "exit_bar", "exit_t", "exit_fill",
        "exit_reason", "swap", "ret")
VECTORS = s2_vectors()
DATA = Path(__file__).resolve().parents[1] / "data"


def same(a, b):
    return [{k: x[k] for k in KEYS} for x in a] == [{k: x[k] for k in KEYS} for x in b]


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
@pytest.mark.parametrize("version", VERSIONS)
def test_vectors(v, version):
    bars, brk, p = vector_bars(v), s2_breakouts(v), s2_params(v)
    assert same(simulate(bars, brk, p, version), run_s2(bars, brk, p).version_trades(version))


@pytest.mark.skipif(not (DATA / "manifest.json").exists() and not any(DATA.glob("*USDJPY*")), reason="no exported data")
@pytest.mark.parametrize("tf", ["15m", "1h", "4h"])
def test_usdjpy(tf):
    from analysis.study import BAR_MS, END_NY, end_ms
    from engine.bars import aggregate, filter_15m, load_15m, to_bars
    from engine.costs import SwapTable
    from engine.s2_signals import breakouts
    from engine.swaps import pip_size
    from engine.swings import theta_series

    raw = filter_15m(load_15m("USDJPY", DATA))
    raw = raw[raw["time_ms"] < end_ms(END_NY)].reset_index(drop=True)
    b = to_bars(aggregate(raw, tf))
    brk, _ = breakouts(b, theta_series(b.bid[:, 3]))
    swaps = SwapTable.from_frame(pd.read_parquet(DATA / "swaps" / "USDJPY_swaps.parquet"), pip_size("USDJPY"))
    p = Params(price_scale=price_scale("USDJPY"))
    run = run_s2(b, brk, p, swaps, BAR_MS[tf])
    for version in VERSIONS:
        sm = simulate(b, brk, p, version, swaps, BAR_MS[tf])
        assert len(sm) > 0
        assert same(sm, run.version_trades(version)), version
