"""Section 10 diagnostics on run U of EURUSD over IS (pre-freeze)."""

import json

import pytest

from engine import diagnostics, run


@pytest.fixture(scope="module")
def diag():
    prep, f = run.run_pair("EURUSD", "U", run.OOS_START, out=None)
    return diagnostics.diagnose(prep, f)


def test_every_diagnostic_has_a_value_or_a_reason(diag):
    for w in ("IS", "OOS"):
        assert set(diag[w]) == set(diagnostics.DIAGNOSTICS)
        for name, d in diag[w].items():
            assert ("value" in d) != ("empty" in d), (w, name)
            if "empty" in d:
                assert isinstance(d["empty"], str) and d["empty"], (w, name)
    json.dumps(diag)


def test_is_diagnostics_are_filled(diag):
    is_ = diag["IS"]
    must = {"exit_binding", "filter_binding", "skip_rule", "pyramiding", "lookahead", "costs", "time_in_market",
            "r_distribution", "sizing", "intrabar_data", "buy_and_hold", "cost_to_volatility"}
    assert must <= {k for k, v in is_.items() if "value" in v}
    eb = is_["exit_binding"]["value"]
    assert eb["E1_stop"] + eb["E2_channel"] + eb["E3_end_of_data"] == pytest.approx(1.0)
    fb = is_["filter_binding"]["value"]
    assert fb["passed"] + fb["rejected_adx_only"] + fb["rejected_mid55_only"] + fb["rejected_both"] == pytest.approx(1.0)
    py = is_["pyramiding"]["value"]
    assert sum(py[f"share_{k}_units"] for k in (1, 2, 3, 4)) == pytest.approx(1.0)
    # Run U over IS: the filters never block, so the cost ratio and intrabar counts are data properties.
    assert 0.003 < is_["cost_to_volatility"]["value"]["ratio_T20"] < 0.02
    assert is_["intrabar_data"]["value"]["bars"] > 10_000
    assert is_["cross_pair_overlap"]["empty"] and is_["controls"]["empty"]
