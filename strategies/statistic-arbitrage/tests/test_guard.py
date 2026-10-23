"""Task 1.3: the confirmation-pair guard (design D8)."""

import numpy as np
import pandas as pd
import pytest

from engine import bars, quality, run

HEAD = "a" * 40
OTHER = "b" * 40


def fake_git(status="", head=HEAD, tagged=HEAD):
    """A stand-in for git: the porcelain status, HEAD and the commit the freeze tag points at."""
    def git(*args):
        if args[0] == "status":
            return status
        if args[0] == "rev-parse":
            return head
        if args[0] == "rev-list":
            return tagged
        raise AssertionError(args)
    return git


def write_fixture(raw_dir, pair, tf="4h", n=5):
    t = pd.date_range("2024-01-01", periods=n, freq="4h", tz="UTC")
    for side, add in (("Bid", 0.0), ("Ask", 0.0002)):
        px = 1.0 + 0.001 * np.arange(n) + add
        df = pd.DataFrame({"timestamp": t, "open": px, "high": px + 0.0005, "low": px - 0.0005,
                           "close": px, "volume": 1.0})
        df.to_parquet(bars.raw_path(pair, tf, side, raw_dir))


NAMED = ["NZDUSD", "EURUSD", "AUDJPY", "EURJPY"]
NOT_FROZEN = {
    "dirty tree": fake_git(status=" M strategies/statistic-arbitrage/engine/core.py"),
    "HEAD not at the tag": fake_git(tagged=OTHER),
    "no tag": fake_git(tagged=""),
}


def test_guarded_set():
    assert set(NAMED) <= set(run.GUARDED)
    assert set(run.GUARDED) == {"NZDUSD", "EURUSD", "GBPUSD", "AUDJPY", "NZDJPY", "EURJPY", "GBPJPY", "USDJPY"}
    assert not set(run.DEV_PAIR) & set(run.GUARDED)


@pytest.mark.parametrize("pair", NAMED)
@pytest.mark.parametrize("state", list(NOT_FROZEN))
def test_confirmation_leg_raises_unless_frozen(tmp_path, pair, state):
    write_fixture(tmp_path, pair)
    with pytest.raises(run.NotFrozen, match=pair):
        run.load_leg(pair, "4h", tmp_path, git=NOT_FROZEN[state])


@pytest.mark.parametrize("pair", NAMED)
def test_confirmation_leg_loads_at_clean_tag(tmp_path, pair):
    write_fixture(tmp_path, pair)
    b = run.load_leg(pair, "4h", tmp_path, git=fake_git())
    assert len(b) == 5


def test_guard_runs_before_any_read(tmp_path):
    # No file exists: the guard must raise NotFrozen, not FileNotFoundError.
    with pytest.raises(run.NotFrozen):
        run.load_leg("EURUSD", "1h", tmp_path, git=NOT_FROZEN["dirty tree"])


@pytest.mark.parametrize("pair", run.DEV_PAIR)
def test_dev_pair_loads_from_any_tree(tmp_path, pair):
    write_fixture(tmp_path, pair)
    assert len(run.load_leg(pair, "4h", tmp_path, git=NOT_FROZEN["dirty tree"])) == 5


def test_freeze_commit_returns_head():
    assert run.freeze_commit(fake_git()) == HEAD


def test_real_tree_is_not_frozen():
    # The tag must not exist before task 8.3, so loading confirmation data from this tree raises.
    with pytest.raises(run.NotFrozen):
        run.check_blind("NZDUSD")


@pytest.mark.parametrize("pair", NAMED)
def test_quality_gate_is_exempt(tmp_path, pair):
    # The gate reads confirmation files without the guard and without a freeze tag.
    write_fixture(tmp_path, pair)
    rep = quality.check(pair, "4h", tmp_path, exceptions=(set(), set()))
    assert rep.ok and [f["rows"] for f in rep.files] == [5, 5]
