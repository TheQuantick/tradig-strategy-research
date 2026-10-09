"""Tests for engine/setups.py and engine/execution.py (tasks 5.4, 5.5): every shared vector."""

import pandas as pd
import pytest

from engine.costs import SwapTable
from engine.execution import run_s1
from vectors_util import all_vectors, vector_bars, vector_theta

VECTORS = all_vectors()
SETUP_KEYS = ("bar", "kind", "setup", "id", "neckline", "stop", "cause")
TRADE_KEYS = ("setup", "dir", "signal_bar", "entry_bar", "entry_fill", "stop", "exit_bar", "exit_fill", "exit_reason")


def run_vector(v):
    bars = vector_bars(v)
    theta = vector_theta(v, bars.bid[:, 3])
    swaps = SwapTable.empty()
    if v["swaps"]:
        df = pd.DataFrame(v["swaps"])
        df["time_ms"] = pd.to_datetime(df["t"], utc=True).dt.as_unit("ms").astype("int64")
        swaps = SwapTable.from_frame(df, v["pip"])
    p = v["params"]
    return run_s1(bars, theta, swaps, bar_ms=4 * 3_600_000, expiry_bars=p["setup_expiry_bars"],
                  time_stop_bars=p["time_stop_bars"], study_start_ny=p["study_start_ny"])


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_vector_setup_events(v):
    res = run_vector(v)
    got = [{k: e[k] for k in SETUP_KEYS if k in e} for e in res.setup_events()]
    assert got == v["expected"]["setup_events"]


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_vector_trades(v):
    res = run_vector(v)
    exp = v["expected"]["trades"]
    assert [{k: tr[k] for k in TRADE_KEYS} for tr in res.trades] == [{k: tr[k] for k in TRADE_KEYS} for tr in exp]
    for got, want in zip(res.trades, exp):
        assert got["swap"] == pytest.approx(want["swap"], abs=1e-15)
        assert got["ret"] == pytest.approx(want["ret"], abs=1e-12)


S3_KEYS = ("dir", "entry_bar", "entry_fill", "exit_bar", "exit_fill", "exit_reason")
S3_VECTORS = [v for v in VECTORS if "s3_trades" in v["expected"]]


@pytest.mark.parametrize("v", S3_VECTORS, ids=[v["name"] for v in S3_VECTORS])
def test_vector_s3(v):
    from engine.s3 import run_s3
    res = run_vector(v)
    trades = run_s3(vector_bars(v), res.turning_points, bar_ms=4 * 3_600_000, study_start_ny=v["params"]["study_start_ny"])
    exp = v["expected"]["s3_trades"]
    assert [{k: tr[k] for k in S3_KEYS} for tr in trades] == [{k: tr[k] for k in S3_KEYS} for tr in exp]
    for got, want in zip(trades, exp):
        assert got["ret"] == pytest.approx(want["ret"], abs=1e-12)


def test_s3_one_reversal_per_turning_point_with_commission_both_sides():
    from engine.costs import COMMISSION
    from engine.s3 import run_s3
    v = next(x for x in VECTORS if x["name"] == "double_bottom_basic")
    res = run_vector(v)
    trades = run_s3(vector_bars(v), res.turning_points)
    assert len(res.turning_points) == 5 and len(trades) == 5
    # each trade's exit bar is the next one's entry bar (reversal at the same open)
    assert all(a["exit_bar"] == b["entry_bar"] for a, b in zip(trades, trades[1:]))
    for tr in trades:
        assert tr["ret"] == pytest.approx(tr["gross"] - COMMISSION, abs=1e-15)


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_simulate_trade_reproduces_s1_trades(v):
    from engine.execution import simulate_trade, tp_types
    res = run_vector(v)
    bars = vector_bars(v)
    conf = tp_types(res.turning_points, len(bars))
    for tr in res.trades:
        sim = simulate_trade(bars, conf, tr["entry_bar"], tr["dir"], tr["stop"], bar_ms=4 * 3_600_000,
                             time_stop_bars=v["params"]["time_stop_bars"])
        for k in ("entry_fill", "exit_bar", "exit_fill", "exit_reason"):
            assert sim[k] == tr[k], (k, sim[k], tr[k])
        assert sim["ret"] == pytest.approx(tr["ret"] - tr["swap"], abs=1e-15)  # no swap table passed here
