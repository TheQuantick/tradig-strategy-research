"""Section 8: the freeze check and the full-study driver (spec study-decision: Freeze, Determinism)."""

import json

import pandas as pd
import pytest

from engine import freeze_check, run, study

HEAD = "f" * 40


def git(status="", head=HEAD, tagged=HEAD, tags="statarb-freeze"):
    def g(*args):
        return {"status": status, "rev-parse": head, "rev-list": tagged, "tag": tags}[args[0]]
    return g


def test_frozen_parameters_match_the_spec():
    spec = freeze_check.spec_values(freeze_check.SPEC.read_text())
    assert freeze_check.compare(spec, freeze_check.engine_values()) == []


@pytest.mark.parametrize("bad", [git(status=" M strategies/statistic-arbitrage/engine/core.py"), git(tagged="0" * 40),
                                 git(tagged="")])
def test_dirty_tree(tmp_path, bad):
    with pytest.raises(run.NotFrozen):
        study.run_study(out=tmp_path, git=bad)
    assert not any(tmp_path.iterdir())                    # nothing is computed or written


def test_real_tree_refuses():
    # Before the tag exists (task 8.3), the driver refuses to start from this checkout.
    with pytest.raises(run.NotFrozen):
        study.run_study(out=study.OUT / "never")


@pytest.fixture(scope="module")
def dev_study(tmp_path_factory):
    out = tmp_path_factory.mktemp("study")
    res = study.run_study(pairs=[run.DEV_PAIR], tfs=("4h",), out=out, git=git(), replays=200, pilot=200, dev=False)
    return out, res


def test_records_the_tag_commit_and_every_seed(dev_study):
    out, res = dev_study
    assert res["commit"] == HEAD
    man = json.loads((out / "runs" / "AUDUSDUSDCAD" / "4h" / "F" / "manifest.json").read_text())
    assert man["git"]["commit"] == HEAD and man["git"]["tags"] == ["statarb-freeze"]
    assert man["seeds"] == {"h1_bootstrap": 20261022, "run_r": 20261023, "run_r_pilots": 20261024,
                            "h2_bootstrap": 20261025, "run_d": 20261026}
    ctrl = json.loads((out / "controls" / "AUDUSDUSDCAD_4h.json").read_text())
    assert ctrl["commit"] == HEAD and ctrl["h1"]["seed"] == 20261022 and ctrl["h2"]["seed"] == 20261025
    assert ctrl["run_r"]["seed"] == 20261023 and ctrl["run_d"]["seed"] == 20261026
    assert json.loads((out / "report" / "study.json").read_text())["commit"] == HEAD


def test_dev_pair_never_enters_a_verdict(dev_study):
    out, res = dev_study
    assert res["table"].empty and res["verdict"] == {}
    assert not (out / "report" / "verdict.csv").exists()
    diag = json.loads((out / "report" / "diagnostics.json").read_text())
    assert "AUDUSD/USDCAD 4h" in diag["cells"]


def test_study_is_deterministic(dev_study, tmp_path):
    out, _ = dev_study
    study.run_study(pairs=[run.DEV_PAIR], tfs=("4h",), out=tmp_path, git=git(), replays=200, pilot=200, dev=False)
    for f in ("runs/AUDUSDUSDCAD/4h/F/trades.parquet", "runs/AUDUSDUSDCAD/4h/S/trades.parquet",
              "controls/AUDUSDUSDCAD_4h.json", "report/diagnostics.json", "report/study.json"):
        assert (out / f).read_bytes() == (tmp_path / f).read_bytes(), f
