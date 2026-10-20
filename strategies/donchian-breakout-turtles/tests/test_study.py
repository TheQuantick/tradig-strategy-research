"""The full-run driver refuses to start unless HEAD is the clean donchian-freeze commit."""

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
    with pytest.raises(study.NotFrozen, match="is not the donchian-freeze commit"):
        study.freeze_commit(fake_git(head="def456"))


def test_records_the_tag_commit():
    assert study.freeze_commit(fake_git()) == "abc123"


def test_the_real_tree_is_not_frozen_yet():
    with pytest.raises(study.NotFrozen):
        study.freeze_commit()
