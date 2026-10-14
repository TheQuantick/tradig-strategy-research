"""Study 3 checks on the real USDJPY bars (tasks 3.3, 3.4, 4.2). Trade lists only: no summary is computed."""

from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "data"
ROOT = Path(__file__).resolve().parents[1]
KEYS = ("dir", "cross_bar", "entry_bar", "entry_t", "entry_fill", "stop", "exit_bar", "exit_t", "exit_fill",
        "exit_reason", "swap", "ret")

pytestmark = pytest.mark.skipif(not (DATA / "manifest.json").exists(), reason="no exported data")


@pytest.fixture(scope="module", params=["15m", "1h"])
def tf_run(request, monkeypatch_module):
    from analysis.study3_run import load, run_tf
    d = load(request.param, DATA)
    r, oc = run_tf(d)
    return request.param, d, r, oc


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    mp.chdir(ROOT)
    yield mp
    mp.undo()


def test_s20_equals_frozen_s2(tf_run):
    from analysis.study3_run import compare_frozen
    tf, _, r, _ = tf_run
    res = compare_frozen(r, tf, ROOT / "outputs" / "s2" / "usdjpy")
    assert res["n_study3"] == res["n_frozen"] > 0
    assert res["equal"], res["fields"]


def test_own_direction_outcome_is_the_trade(tf_run):
    from analysis.study3_run import check_own_direction
    _, _, r, oc = tf_run
    res = check_own_direction(r, oc)
    assert res["all_within_tol"] and res["all_identical"]


def test_state_machine_1h(tf_run):
    from analysis.study import BAR_MS
    from study3_state_machine import simulate
    tf, d, r, _ = tf_run
    if tf != "1h":
        pytest.skip("S2-0G runs on 1h only")
    sm = simulate(d["bars"], d["params"], d["swaps"], BAR_MS[tf])
    assert len(sm) > 0
    assert [{k: t[k] for k in KEYS} for t in sm] == [{k: t[k] for k in KEYS} for t in r.s20g_trades()]
