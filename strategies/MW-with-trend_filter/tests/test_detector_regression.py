"""Section 3 and the mode-"none" regression: study 1's copied vectors, run through the copied detector and the
new execution module, must give exactly study 1's turning points, setup events and trades (spec
swing-pattern-detection; design D1, D3)."""

import statistics

import numpy as np
import pandas as pd
import pytest

from engine.costs import SwapTable
from engine.execution import assert_no_look_ahead, run, simulate_trade, tp_types
from engine.setups import match
from engine.swings import TurningPoint, detect, sigma_series, theta_series
from vectors_util import all_vectors, vector_bars, vector_theta

VECTORS = all_vectors()
SETUP_KEYS = ("bar", "kind", "setup", "id", "neckline", "stop", "cause")
TRADE_KEYS = ("setup", "dir", "signal_bar", "entry_bar", "entry_fill", "stop", "exit_bar", "exit_fill", "exit_reason")
BAR_MS = 4 * 3_600_000


def ny_ms(s: str) -> int:
    return pd.Timestamp(s, tz="America/New_York").value // 1_000_000


def run_vector(v, mode="none", **kw):
    bars = vector_bars(v)
    theta = vector_theta(v, bars.bid[:, 3])
    swaps = SwapTable.empty()
    if v["swaps"]:
        df = pd.DataFrame(v["swaps"])
        df["time_ms"] = pd.to_datetime(df["t"], utc=True).dt.as_unit("ms").astype("int64")
        swaps = SwapTable.from_frame(df, v["pip"])
    p = v["params"]
    return run(bars, theta, swaps, bar_ms=BAR_MS, mode=mode, expiry_bars=p["setup_expiry_bars"],
               time_stop_bars=p["time_stop_bars"], study_start_ms=ny_ms(p["study_start_ny"]), **kw)


# --- 3.1: detector on the copied vectors

@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_vector_turning_points(v):
    bars = vector_bars(v)
    theta = vector_theta(v, bars.bid[:, 3])
    got = [{"type": tp.type, "price": tp.price, "extreme_bar": tp.extreme_bar, "confirm_bar": tp.confirm_bar}
           for tp in detect(bars.bid, theta)]
    assert got == v["expected"]["turning_points"]


def test_sigma_matches_statistics_stdev():
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 1e-3, 400)))
    s = sigma_series(close)
    r = np.diff(np.log(close))
    assert np.isnan(s[:100]).all()
    for t in (100, 101, 250, 399):
        assert s[t] == pytest.approx(statistics.stdev(r[t - 100:t]), rel=1e-12)


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_mode_none_reproduces_study1_setup_events(v):
    res = run_vector(v)
    got = [{k: e[k] for k in SETUP_KEYS if k in e} for e in res.setup_events()]
    assert got == v["expected"]["setup_events"]


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_mode_none_reproduces_study1_trades(v):
    res = run_vector(v)
    exp = v["expected"]["trades"]
    assert [{k: tr[k] for k in TRADE_KEYS} for tr in res.trades] == [{k: tr[k] for k in TRADE_KEYS} for tr in exp]
    for got, want in zip(res.trades, exp):
        assert got["swap"] == pytest.approx(want["swap"], abs=1e-15)
        assert got["ret"] == pytest.approx(want["ret"], abs=1e-12)
    assert_no_look_ahead(res)


S3_KEYS = ("dir", "entry_bar", "entry_fill", "exit_bar", "exit_fill", "exit_reason")
S3_VECTORS = [v for v in VECTORS if "s3_trades" in v["expected"]]


@pytest.mark.parametrize("v", S3_VECTORS, ids=[v["name"] for v in S3_VECTORS])
def test_vector_s3(v):
    from engine.s3 import run_s3
    res = run_vector(v)
    trades = run_s3(vector_bars(v), res.turning_points, bar_ms=BAR_MS, study_start_ms=ny_ms(v["params"]["study_start_ny"]))
    exp = v["expected"]["s3_trades"]
    assert [{k: tr[k] for k in S3_KEYS} for tr in trades] == [{k: tr[k] for k in S3_KEYS} for tr in exp]


@pytest.mark.parametrize("v", VECTORS, ids=[v["name"] for v in VECTORS])
def test_simulate_trade_reproduces_trades(v):
    res = run_vector(v)
    bars = vector_bars(v)
    conf = tp_types(res.turning_points, len(bars))
    for tr in res.trades:
        sim = simulate_trade(bars, conf, tr["entry_bar"], tr["dir"], tr["stop"], bar_ms=BAR_MS,
                             time_stop_bars=v["params"]["time_stop_bars"])
        for k in ("entry_fill", "exit_bar", "exit_fill", "exit_reason"):
            assert sim[k] == tr[k], (k, sim[k], tr[k])


# --- 3.2: new vectors

def tp(kind, price, bar):
    return TurningPoint(kind, price, bar, bar)


def test_tolerance_boundary_creates_double():
    p2, p4 = 1.0820, 1.0812
    theta = 2 * abs(np.log(p4) - np.log(p2))  # abs(ln P4 - ln P2) equals exactly 0.5 theta
    shapes = match([tp("H", 1.0945, 1), tp("L", p2, 2), tp("H", 1.0912, 3), tp("L", p4, 4)], theta)
    assert [s.kind for s in shapes] == ["DB"]
    shapes = match([tp("H", 1.0945, 1), tp("L", p2, 2), tp("H", 1.0912, 3), tp("L", p4, 4)], np.nextafter(theta, 0))
    assert shapes == []


def test_breakout_on_the_60th_bar_is_not_expired():
    v = next(x for x in VECTORS if x["name"] == "expiry_default_60")
    bars = vector_bars(v)
    res = run_vector(v)
    act = next(e for e in res.setup_events() if e["kind"] == "activate")
    exp = next(e for e in res.setup_events() if e["kind"] == "cancel" and e["cause"] == "expiry")
    sixtieth = act["bar"] + 59
    assert exp["bar"] == sixtieth
    # make the 60th bar close beyond the neckline: it must break out instead of expiring
    direction = 1 if act["setup"] in ("DB", "IHS") else -1
    bid, ask = bars.bid.copy(), bars.ask.copy()
    target = act["neckline"] + direction * 0.0001 * (100 if v["pip"] == 0.01 else 1)
    for side in (bid, ask):
        side[sixtieth, 3] = target + (side is ask) * (bars.ask[sixtieth, 3] - bars.bid[sixtieth, 3])
        side[sixtieth, 1] = max(side[sixtieth, 1], side[sixtieth, 3])
        side[sixtieth, 2] = min(side[sixtieth, 2], side[sixtieth, 3])
    from engine.bars import Bars
    b2 = Bars(bars.t, bid, ask)
    theta = vector_theta(v, b2.bid[:, 3])
    p = v["params"]
    res2 = run(b2, theta, bar_ms=BAR_MS, mode="none", expiry_bars=p["setup_expiry_bars"],
               time_stop_bars=p["time_stop_bars"], study_start_ms=ny_ms(p["study_start_ny"]))
    assert [tp.confirm_bar for tp in res2.turning_points] == [tp.confirm_bar for tp in res.turning_points]
    kinds = [(e["kind"], e.get("cause")) for e in res2.setup_events() if e["bar"] == sixtieth]
    assert ("signal", None) in kinds and ("cancel", "expiry") not in kinds
