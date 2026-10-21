"""Spec study-decision, requirement Diagnostics (IS only before the freeze)."""

import numpy as np
import pytest

from engine import core, run
from engine import diagnostics as dg
from tests.toy import make


@pytest.fixture(scope="module")
def u_eurusd_1h():
    return run.run_pair("EURUSD", "1h", "U", run.OOS_START, None)


def test_every_diagnostic_has_a_value_or_a_reason(u_eurusd_1h):
    prep, f = u_eurusd_1h
    d = dg.diagnose(prep, f, windows=("IS",))["IS"]
    assert set(d) == set(dg.DIAGNOSTICS)
    for k, v in d.items():
        assert ("value" in v) != ("empty" in v), k
        if "empty" in v:
            assert v["empty"], k
    # Before the freeze only the multi-run diagnostics may be empty.
    assert {k for k, v in d.items() if "empty" in v} == {"cross_pair_overlap", "cross_timeframe_overlap", "controls"}


def test_losing_target_exits_are_visible(u_eurusd_1h):
    """Moving targets can close half A below its entry: the E2 row shows a share of halves with R < 0."""
    prep, f = u_eurusd_1h
    eo = dg.diagnose(prep, f, windows=("IS",))["IS"]["exit_outcome"]["value"]
    assert eo["A_E2"]["halves"] > 0 and eo["A_E2"]["share_R_below_0"] > 0
    assert eo["A_E1"]["share_R_below_0"] == 1.0
    assert eo["A_E3"]["halves"] == 0 or eo["A_E3"]["halves"] < eo["B_E3"]["halves"]


def test_exit_binding_shares_sum_to_one(u_eurusd_1h):
    prep, f = u_eurusd_1h
    eb = dg.diagnose(prep, f, windows=("IS",))["IS"]["exit_binding"]["value"]
    for half in ("A", "B"):
        assert sum(eb[half].values()) == pytest.approx(1.0)
    assert eb["B"]["E2"] == 0.0                              # half B never closes by target 1
    assert eb["A"]["E4"] == 0.0 and eb["B"]["E4"] == 0.0     # run U has no E4


def test_filter_binding_counts_reentries_while_flat(u_eurusd_1h):
    prep, f = u_eurusd_1h
    fb = dg.diagnose(prep, f, windows=("IS",))["IS"]["filter_binding"]["value"]
    # In run U every band re-entry while FLAT is taken (or skipped for size zero).
    assert fb["reentries_while_flat"] == len(f["positions"]) + len(f["skips"])
    assert 0 < fb["share_adx_ge_25"] < 1


def test_zero_cost_counterfactual_hand_case():
    """With spread 0.0001 on both fills, no commission and no swaps, zero-cost R = R + spread / risk."""
    n0 = (1.1000, 1.1010, 1.0990, 1.1000)
    long_ = (1.0950, 1.0960, 1.0900, 1.0950)
    q = (1.0950, 1.0960, 1.0940, 1.0950)
    x = make([n0, n0, long_, q, q], mid=np.full(5, 1.1), ub=np.full(5, 1.11), lb=np.full(5, 1.09),
             atr=np.full(5, 0.002), spread=0.0001)
    res = core.run(x, core.Params(start_bar=1, commission=0.0))
    f = run.frames(res, x.t0, 1)
    pos, hf = f["positions"], f["halves"]
    sc = dg.spread_cost(pos, hf).sum()
    u = pos["U"].iloc[0]
    assert sc == pytest.approx(u / 2 * (0.0001 + 0.0001) / 2 * 2)
    assert (pos["gross"].iloc[0] + sc) / pos["risk"].iloc[0] == pytest.approx(
        u * (1.0950 - 1.0950) / pos["risk"].iloc[0], abs=1e-12)          # flat move: zero gross at the mid


def test_mismatch_bars_toy():
    x = make([(1.0, 1.2, 0.9, 1.1), (1.1, 1.3, 1.0, 1.2)],
             m5=[(1.0, 1.2, 0.95, 1.1), (1.1, 1.15, 0.9, 1.1), (1.1, 1.25, 1.0, 1.2), (1.2, 1.25, 1.05, 1.2)],
             m5_per_bar=2)
    prep = run.Prepared("EURUSD", "1h", x, None, None, 0)
    assert dg.mismatch_bars(prep).tolist() == [False, True]
