"""End-to-end smoke run of analysis.study3_tests.study on synthetic bars (task 5.4).

The study's own code path runs once only, after the freeze. This test runs it beforehand on a synthetic random walk
over the same calendar, with few replications, so that a crash or a malformed output shows up before the freeze.
It never reads the USDJPY export."""

import json

import numpy as np
import pandas as pd
import pytest

from analysis.study3_run import from_raw
from analysis.study3_tests import study
from engine.bars import COLUMNS, filter_15m
from engine.costs import SwapTable


@pytest.fixture(scope="module")
def synthetic_raw():
    t = np.arange(pd.Timestamp("2013-07-01T00:00Z").value // 1_000_000,
                  pd.Timestamp("2026-10-01T00:00Z").value // 1_000_000, 900_000, dtype=np.int64)
    rng = np.random.default_rng(0)
    close = np.round(110 * np.exp(np.cumsum(rng.normal(0, 0.0008, len(t)))), 3)
    opn = np.concatenate([[close[0]], close[:-1]])
    wig = np.round(np.abs(rng.normal(0, 0.03, len(t))), 3)
    hi, lo = np.maximum(opn, close) + wig, np.minimum(opn, close) - wig
    df = pd.DataFrame({"time_ms": t})
    for side, add in (("bid", 0.0), ("ask", 0.01)):
        for f, x in (("open", opn), ("high", hi), ("low", lo), ("close", close)):
            df[f"{side}_{f}"] = np.round(x + add, 3)
        df[f"{side}_volume"] = 1.0
    return filter_15m(df[COLUMNS])


def test_study_runs_end_to_end(synthetic_raw, tmp_path):
    res = study("synthetic", n_rep=20, out=tmp_path, loader=lambda tf: from_raw(synthetic_raw, SwapTable.empty(), tf))
    assert set(res["family"]) == {"H1-15m", "H1-1h", "H2"}
    for k, f in res["family"].items():
        assert 0 < f["p"] <= 1 and "min_detectable_effect" in f["power"]
    assert set(res["reported"]) == {"S2-0 15m", "S2-0 1h", "S2-0G 1h"}
    assert set(res["reported"]["S2-0G 1h"]) == {"window", "P1", "P2", "P3"}
    g = res["gap_filter"]["window"]
    assert g["kept"] + g["skipped"] == res["reported"]["S2-0 1h"]["window"]["all"]["n"]
    assert res["extra_h2_from_2021_03_01"]["test"]["n_rep"] == 20
    assert set(res["buy_and_hold"]) == {"window", "P1", "P2", "P3"}
    for f in ("results.json", "pnl_by_year.csv", "trades_15m.csv", "trades_1h.csv", "daily_15m.csv", "daily_1h.csv"):
        assert (tmp_path / f).exists()
        text = (tmp_path / f).read_text()
        assert "synthetic" in text                       # the commit hash is in every output
    json.loads((tmp_path / "results.json").read_text())
