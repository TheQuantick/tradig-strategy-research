"""The OOS run's dirty-tree guard (task 7.4) and the JForex/Python comparer (task 6.3)."""

import copy
import json

import pytest

from engine import pipeline
from engine import validate as val
from engine.bars import Bars
from test_trade_execution import study1_bars


def test_dirty_tree_stops_the_oos_run(monkeypatch):
    monkeypatch.setattr(pipeline, "git", lambda *a: " M engine/execution.py" if a[0] == "status" else "abc")
    with pytest.raises(pipeline.DirtyTreeError, match="uncommitted"):
        pipeline.require_clean_tree()


def test_clean_tree_returns_commit(monkeypatch):
    monkeypatch.setattr(pipeline, "git", lambda *a: "" if a[0] == "status" else "abc123")
    assert pipeline.require_clean_tree() == "abc123"


def fake_log(tmp_path, bars, first_live_index, mode="trend"):
    """A JForex-format log made from a Python run on the same slice, as the native strategy would print it."""
    first_replay_t, first_live_t = int(bars.t[0]), int(bars.t[first_live_index])
    py = val.python_side(bars, first_replay_t, first_live_t, int(bars.t[-1]), "15m", mode, None)
    lines = [f"WARMUP_DONE candles={first_live_index} first_replay_t={first_replay_t} first_live_t={first_live_t} turning_points=5"]
    for e in py.breakouts():
        lines.append("MW_EVENT " + json.dumps({**e, "replay": e["t"] < first_live_t}))
    for tr in py.trades:
        lines.append("MW_EVENT " + json.dumps({"ev": "trade", "ledger": "bar_model", "dir": tr["dir"], "signal_t": tr["signal_t"],
                                               "entry_t": tr["entry_t"], "entry_fill": tr["entry_fill"], "exit_t": tr["exit_t"],
                                               "exit_fill": tr["exit_fill"], "exit_reason": tr["exit_reason"],
                                               "gross": tr["gross"], "replay": False}))
    lines.append(f"RUN_SUMMARY strategy=MwBreakoutTrend mode=TREND last_t={int(bars.t[-1])}")
    path = tmp_path / "jforex.log"
    path.write_text("\n".join(lines) + "\n")
    return path, py


@pytest.fixture
def sample():
    b = study1_bars()
    n = 12_000
    return Bars(b.t[:n], b.bid[:n], b.ask[:n])


def test_identical_runs_pass(tmp_path, sample):
    path, py = fake_log(tmp_path, sample, 2100)
    log = val.parse_log(path)
    assert log.first_live_t == int(sample.t[2100]) and log.last_t == int(sample.t[-1])
    rep = val.compare(log, val.python_side(sample, log.first_replay_t, log.first_live_t, log.last_t, "15m", "trend", None), "USDJPY")
    assert rep.passed, rep.mismatches
    assert rep.trades > 10 and rep.breakouts > rep.trades
    assert all(tr["entry_t"] > log.first_live_t for tr in py.trades)  # the replay never enters


def test_price_mismatch_fails(tmp_path, sample):
    path, _ = fake_log(tmp_path, sample, 2100)
    log = val.parse_log(path)
    tr = log.live("trade", ledger="bar_model")[0]
    tr["exit_fill"] += 0.3 * 0.01  # 0.3 pip on USDJPY
    rep = val.compare(log, val.python_side(sample, log.first_replay_t, log.first_live_t, log.last_t, "15m", "trend", None), "USDJPY")
    assert not rep.passed and any("exit_fill" in m and "0.30 pip" in m for m in rep.mismatches)


def test_near_tie_allowed_other_flips_fail(tmp_path, sample):
    path, _ = fake_log(tmp_path, sample, 2100)
    log = val.parse_log(path)
    py = val.python_side(sample, log.first_replay_t, log.first_live_t, log.last_t, "15m", "trend", None)
    jb = log.live("breakout")
    k = next(i for i, e in enumerate(jb) if e["outcome"] == "taken")
    log2 = copy.deepcopy(log)
    flip = next(e for e in log2.events if e["ev"] == "breakout" and e["t"] == jb[k]["t"] and not e.get("replay"))
    flip["outcome"] = "rejected_trend"
    rep = val.compare(log2, py, "USDJPY")
    assert not rep.passed  # a real disagreement
    pe = next(e for e in py.breakouts() if e["t"] == jb[k]["t"])
    pe["sma_fast"] = pe["sma_slow"] * (1 + 1e-12)  # make Python's SMAs an exact near-tie at that candle
    rep = val.compare(log2, py, "USDJPY")
    assert rep.near_ties and all("breakout" not in m for m in rep.mismatches)
