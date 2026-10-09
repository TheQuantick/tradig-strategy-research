"""Task 4.5: per-trade daily triples and pooled series for any mask (engine/s2_daily.py), on USDJPY."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

DATA = Path(__file__).resolve().parents[1] / "data"
pytestmark = pytest.mark.skipif(not (DATA / "manifest.json").exists(), reason="no exported data")


@pytest.fixture(scope="module", params=["15m", "4h"])
def usdjpy(request):
    from analysis.study import BAR_MS, END_NY, STUDY_START_NY, end_ms
    from engine.bars import aggregate, filter_15m, load_15m, to_bars
    from engine.costs import SwapTable, bar_session, session_marks
    from engine.execution import study_start_ms
    from engine.s2 import Params, price_scale, run_s2
    from engine.s2_signals import breakouts
    from engine.swaps import pip_size
    from engine.swings import theta_series

    tf = request.param
    raw = filter_15m(load_15m("USDJPY", DATA))
    raw = raw[raw["time_ms"] < end_ms(END_NY)].reset_index(drop=True)
    b = to_bars(aggregate(raw, tf))
    brk, _ = breakouts(b, theta_series(b.bid[:, 3]))
    swaps = SwapTable.from_frame(pd.read_parquet(DATA / "swaps" / "USDJPY_swaps.parquet"), pip_size("USDJPY"))
    run = run_s2(b, brk, Params(price_scale=price_scale("USDJPY")), swaps, BAR_MS[tf])
    marks = session_marks(raw)
    marks = marks[marks.index >= pd.Timestamp(bar_session([study_start_ms(STUDY_START_NY)])[0])]
    return run, marks, swaps


def test_triples_sum_to_trade_returns(usdjpy):
    from engine.s2_daily import DailyTriples
    run, marks, swaps = usdjpy
    tri = DailyTriples.build(run.trades, marks, swaps)
    assert tri.n_trades == len(run.trades)
    np.testing.assert_allclose(tri.per_trade_sum(), [t["ret"] for t in run.trades], rtol=0, atol=1e-12)


def test_all_true_mask_equals_daily_series(usdjpy):
    from engine.costs import daily_series
    from engine.s2_daily import DailyTriples
    run, marks, swaps = usdjpy
    tri = DailyTriples.build(run.trades, marks, swaps)
    want = daily_series(run.version_trades("S2-0"), marks, swaps)
    np.testing.assert_allclose(tri.series(run.masks["S2-0"]), want.to_numpy(), rtol=0, atol=1e-12)
    want_a = daily_series(run.version_trades("S2-A"), marks, swaps)
    np.testing.assert_allclose(tri.series(run.masks["S2-A"]), want_a.to_numpy(), rtol=0, atol=1e-12)
