"""Task 7.1: random-filter and matched momentum controls (analysis/s2_controls.py)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from analysis.bootstrap import sharpe
from analysis.s2_controls import Pool, momentum_mask, momentum_scores, random_masks
from engine.s2_daily import DailyTriples

DATA = Path(__file__).resolve().parents[1] / "data"


def fake_item(pair, dirs, a_mask, days, cross_bar=None, score=None, seed=0):
    """A pair with one trade per entry of dirs, each spanning two consecutive days."""
    rng = np.random.default_rng(seed)
    n = len(dirs)
    trade = np.repeat(np.arange(n), 2)
    day = np.concatenate([[k % (len(days) - 1), k % (len(days) - 1) + 1] for k in range(n)]).astype(np.int64)
    value = rng.normal(0, 0.001, 2 * n)
    trades = [{"dir": int(d), "cross_bar": int(cross_bar[k] if cross_bar is not None else 10 * k),
               "ret": float(value[2 * k] + value[2 * k + 1])} for k, d in enumerate(dirs)]
    a = np.asarray(a_mask, bool)
    return {"pair": pair, "trades": trades, "masks": {"S2-0": np.ones(n, bool), "S2-A": a, "S2-B": np.ones(n, bool)},
            "triples": DailyTriples(days, trade, day, value),
            "score": np.asarray(score if score is not None else np.zeros(n), float)}


DAYS = pd.date_range("2015-01-05", periods=60, freq="B")


def test_random_masks_keep_long_and_short_counts_per_pair():
    items = [fake_item("EURUSD", [1, -1, 1, 1, -1, -1, 1, -1], [1, 0, 1, 0, 1, 0, 0, 0], DAYS),
             fake_item("GBPUSD", [-1, -1, 1, 1, -1, 1], [0, 1, 1, 0, 0, 1], DAYS, seed=1)]
    pool = Pool.build(items)
    want = {(p, d): int((pool.masks["S2-A"] & (pool.pair == p) & (pool.dirs == d)).sum()) for p in (0, 1) for d in (1, -1)}
    seen = set()
    for m in random_masks(pool, "S2-A", 200, np.random.default_rng(3)):
        for (p, d), k in want.items():
            assert int((m & (pool.pair == p) & (pool.dirs == d)).sum()) == k
        seen.add(m.tobytes())
    assert len(seen) > 20  # the draws really vary


def test_pool_series_matches_per_pair_sums():
    items = [fake_item("EURUSD", [1, -1, 1], [1, 0, 1], DAYS), fake_item("GBPUSD", [-1, 1], [0, 1], DAYS[5:], seed=2)]
    pool = Pool.build(items)
    m = pool.masks["S2-A"]
    want = np.zeros(len(pool.days))
    for p, it in enumerate(items):
        s = it["triples"].series(it["masks"]["S2-A"])
        want[pool.days.get_indexer(it["triples"].days)] += s
    np.testing.assert_allclose(pool.series(m), want, atol=1e-15)


def test_momentum_tie_takes_earlier_crossover():
    items = [fake_item("EURUSD", [1, 1, 1, -1], [1, 0, 0, 0], DAYS, cross_bar=[50, 20, 80, 30], score=[2.0, 2.0, 1.0, 5.0])]
    pool = Pool.build(items)
    m = momentum_mask(pool, "S2-A")
    assert m.tolist() == [False, True, False, False]  # bar 20 before bar 50 on the tied score 2.0; no short taken


def test_momentum_scores():
    close = np.exp(np.array([0.0, 0.01, -0.02, 0.03, 0.01]))
    sigma = np.full(5, 0.01)
    s = momentum_scores(close, sigma, np.array([4, 4]), np.array([1, -1]), window=4)
    assert s == pytest.approx([(0.01 - (-0.02)) / 0.01, (0.03 - 0.01) / 0.01])


@pytest.mark.skipif(not (DATA / "manifest.json").exists(), reason="no exported data")
def test_direct_resimulation_of_five_random_filters_usdjpy_4h():
    from analysis.study import END_NY, STUDY_START_NY, end_ms
    from analysis.s2_study import run_pair
    from engine.bars import filter_15m, load_15m
    from engine.costs import SwapTable, bar_session, daily_series, session_marks
    from engine.execution import study_start_ms
    from engine.swaps import pip_size

    item = run_pair("USDJPY", "4h")
    pool = Pool.build([item])
    raw = filter_15m(load_15m("USDJPY", DATA))
    raw = raw[raw["time_ms"] < end_ms(END_NY)].reset_index(drop=True)
    marks = session_marks(raw)
    marks = marks[marks.index >= pd.Timestamp(bar_session([study_start_ms(STUDY_START_NY)])[0])]
    swaps = SwapTable.from_frame(pd.read_parquet(DATA / "swaps" / "USDJPY_swaps.parquet"), pip_size("USDJPY"))
    for m in random_masks(pool, "S2-A", 5, np.random.default_rng(7)):
        chosen = [t for t, keep in zip(item["trades"], m) if keep]
        direct = daily_series(chosen, marks, swaps).reindex(pool.days, fill_value=0.0).to_numpy()
        assert sharpe(direct, pool.ann) == pytest.approx(pool.sharpe(m), abs=1e-12)
