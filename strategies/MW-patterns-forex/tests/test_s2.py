"""Tests for engine/s2.py (tasks 4.1-4.3): every S2 shared vector (tests/vectors/s2)."""

import math

import pytest

from engine.s2 import VERSIONS, run_s2, signals
from vectors_util import s2_breakouts, s2_params, s2_vectors, vector_bars

VECTORS = s2_vectors()
IDS = [v["name"] for v in VECTORS]
EXACT = ("dir", "cross_bar", "entry_bar", "exit_bar", "exit_reason")
PRICES = ("entry_fill", "stop", "exit_fill")


def run(v):
    return run_s2(vector_bars(v), s2_breakouts(v), s2_params(v))


@pytest.mark.parametrize("v", VECTORS, ids=IDS)
def test_crossovers(v):
    got = [{k: e[k] for k in ("bar", "dir", "counted")} for e in run(v).cross]
    assert got == v["expected"]["crossovers"]


@pytest.mark.parametrize("v", VECTORS, ids=IDS)
def test_atr(v):
    if "atr" not in v["expected"]:
        pytest.skip("no ATR expectations")
    atr = signals(vector_bars(v), s2_params(v)).atr
    for bar, want in v["expected"]["atr"].items():
        if want is None:
            assert math.isnan(atr[int(bar)])
        else:
            assert atr[int(bar)] == pytest.approx(want, abs=1e-12)


@pytest.mark.parametrize("v", VECTORS, ids=IDS)
def test_decisions(v):
    got = [{k: e[k] for k in ("bar", *VERSIONS)} for e in run(v).cross if e["counted"]]
    assert got == v["expected"]["decisions"]


@pytest.mark.parametrize("v", VECTORS, ids=IDS)
@pytest.mark.parametrize("version", VERSIONS)
def test_trades(v, version):
    got = run(v).version_trades(version)
    want = v["expected"]["trades"][version]
    assert [{k: t[k] for k in EXACT} for t in got] == [{k: t[k] for k in EXACT} for t in want]
    for g, w in zip(got, want):
        for k in PRICES:
            assert g[k] == pytest.approx(w[k], abs=1e-9), k
        assert g["ret"] == pytest.approx(w["ret"], abs=1e-12)
