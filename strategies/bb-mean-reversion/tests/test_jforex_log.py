"""Spec jforex-validation, read from the headless smoke runs in outputs/headless/ (task 6.2).

The logs are produced by java/tester/run.sh; a test is skipped when its log is not there.
"""

import glob
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path

import pytest

from engine import validate

HEADLESS = Path(__file__).resolve().parents[1] / "outputs" / "headless"


def _log(period: str):
    found = sorted(glob.glob(str(HEADLESS / f"BbMeanReversionAdx_EURUSD_{period}_smoke_*.log")))
    if not found:
        pytest.skip(f"no {period} smoke log in {HEADLESS}")
    return validate.parse_log(Path(found[-1]))


@pytest.fixture(scope="module")
def h1():
    return _log("ONE_HOUR")


def _ceil5(x):
    """Round up to 0.1 pip from the shortest decimal form of x, as the strategy does (BigDecimal.valueOf)."""
    return float(Decimal(repr(float(x))).quantize(Decimal("0.00001"), rounding=ROUND_CEILING))


def _floor5(x):
    return float(Decimal(repr(float(x))).quantize(Decimal("0.00001"), rounding=ROUND_FLOOR))


def test_complete_run(h1):
    """The log starts with the run header and ends with RUN_SUMMARY, and has bars, signals, fills and target updates."""
    assert len(h1["RUN_HEADER"]) == 1 and len(h1["RUN_SUMMARY"]) == 1
    for key in ("BAR", "SIGNAL", "FILL", "TARGET_UPDATE", "HALF_CLOSED", "EXIT"):
        assert len(h1[key]) > 0, key
    s = h1["RUN_SUMMARY"].iloc[0]
    assert s["bars"] == len(h1["BAR"]) and s["positions"] == len(h1["EXIT"])


def test_target_moved_at_the_close(h1):
    """At every close, an open half's take-profit is that bar's band, rounded to 0.1 pip in the trigger's direction."""
    bar = h1["BAR"].set_index("t")
    d = h1["FILL"].groupby("pos")["dir"].first()
    tu = h1["TARGET_UPDATE"]
    for r in tu.itertuples(index=False):
        b = bar.loc[r.t]
        lvl = b["mid"] if r.half == "A" else (b["ub"] if d[r.pos] == 1 else b["lb"])
        assert r.level == lvl
        assert r.tp == pytest.approx(_ceil5(lvl) if d[r.pos] == 1 else _floor5(lvl), abs=1e-9)
    assert (tu["half"] == "B").any()


def test_stop_unchanged_after_half_a(h1):
    st = h1["FILL"].groupby("pos")["order_stop"].first()
    hc = h1["HALF_CLOSED"]
    n = 0
    for p, g in hc.groupby("pos"):
        a, b = g[g["half"] == "A"].iloc[0], g[g["half"] == "B"].iloc[0]
        if a["reason"] == "E2_TARGET1" and b["t"] > a["t"]:
            n += 1
            assert a["stop"] == b["stop"] == st[p]
    tu = h1["TARGET_UPDATE"].merge(st.rename("s0"), left_on="pos", right_index=True)
    assert (tu["stop"] == tu["s0"]).all()
    assert n > 0


def test_level_already_crossed():
    """A new level already beyond the price closes the half at market, and the event is logged."""
    m5 = _log("FIVE_MINS")
    tc = m5.get("TARGET_CROSSED")
    if tc is None or not len(tc):
        pytest.skip("no crossed level in the 5-minute smoke window")
    d = m5["FILL"].groupby("pos")["dir"].first()
    hc = m5["HALF_CLOSED"].set_index(["pos", "half"])
    for r in tc.itertuples(index=False):
        if d[r.pos] == 1:
            assert r.level <= r.bid
        else:
            assert r.level >= r.ask
        closed = hc.loc[(r.pos, r.half)]
        assert closed["reason"] == ("E2_TARGET1" if r.half == "A" else "E3_TARGET2") and bool(closed["market"])
