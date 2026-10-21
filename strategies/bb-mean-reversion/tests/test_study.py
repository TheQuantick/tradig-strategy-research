"""The full-run driver refuses to start unless HEAD is the clean bb-mr-freeze commit."""

import pytest

from engine import study


def fake_git(status="", head="abc123", tag="abc123"):
    def git(*args):
        if args[0] == "status":
            return status
        if args[0] == "rev-parse":
            return head
        if args[0] == "rev-list":
            return tag
        raise AssertionError(args)
    return git


def test_refuses_a_dirty_tree():
    with pytest.raises(study.NotFrozen, match="uncommitted"):
        study.freeze_commit(fake_git(status=" M engine/core.py"))


def test_refuses_without_the_tag():
    with pytest.raises(study.NotFrozen, match="does not exist"):
        study.freeze_commit(fake_git(tag=""))


def test_refuses_head_not_at_the_tag():
    with pytest.raises(study.NotFrozen, match="is not the bb-mr-freeze commit"):
        study.freeze_commit(fake_git(head="def456"))


def test_records_the_tag_commit():
    assert study.freeze_commit(fake_git()) == "abc123"


def test_the_real_tree_is_not_frozen_yet():
    with pytest.raises(study.NotFrozen):
        study.freeze_commit()


def test_trial_on_a_tiny_replay_count(monkeypatch, tmp_path):
    """One trial end to end (IS only, 20 replays): every control is computed and records its seed."""
    from engine import run
    monkeypatch.setattr(run, "OUT", tmp_path)
    orig = run.run_pair
    monkeypatch.setattr(run, "run_pair", lambda pair, tf, r="F", until=None, out=tmp_path, prep=None, params=None:
                        orig(pair, tf, r, run.OOS_START, out, prep, params))
    monkeypatch.setattr(study.controls, "PILOT", 50)
    res = study.trial_controls("EURUSD", "4h", 20, "abc123")
    assert res["run_r"]["replays"] == 20 and res["run_r"]["seed"] == 20261024
    assert res["seeds"] == study.SEEDS and res["commit"] == "abc123"
    assert res["h2"]["IS"]["seed"] == 20261026 and res["n_oos"] == 0
    assert (tmp_path / "4h" / "U" / "EURUSD" / "positions.csv").exists()
