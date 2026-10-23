"""Section 2: market data (spec market-data)."""

import numpy as np
import pandas as pd
import pytest

from engine import bars, quality


def bar_frame(t, px, spread=0.0002):
    """Bid and ask frames with consistent OHLC around the given prices."""
    out = {}
    for side, add in (("Bid", 0.0), ("Ask", spread)):
        p = np.asarray(px, float) + add
        out[side] = pd.DataFrame({"timestamp": t, "open": p, "high": p + 0.0005, "low": p - 0.0005,
                                  "close": p, "volume": 1.0})
    return out


def write(raw_dir, pair, tf, frames):
    for side, df in frames.items():
        df.to_parquet(bars.raw_name(pair, tf, side, raw_dir))


T4 = pd.date_range("2024-10-10 00:00", periods=6, freq="4h", tz="UTC")


# --- 2.1 Data-quality gate ---------------------------------------------------------------------------

def defective(pair="AUDJPY"):
    """Bid bar 1 has close above high, a max(open, close) > high defect."""
    f = bar_frame(T4, 100.0 + 0.01 * np.arange(6), spread=0.02)
    f["Bid"].loc[1, "close"] = f["Bid"].loc[1, "high"] + 0.001
    return f


def ohlc_key(pair, tf, f, i, side="Bid"):
    r = f[side].iloc[i]
    return (pair, quality.TF_LABEL[tf], side.lower(), int(pd.Timestamp(r["timestamp"]).value // 1_000_000),
            r["open"], r["high"], r["low"], r["close"])


def test_known_defect_excused(tmp_path):
    f = defective()
    write(tmp_path, "AUDJPY", "4h", f)
    rep = quality.check("AUDJPY", "4h", tmp_path, exceptions=({ohlc_key("AUDJPY", "4h", f, 1)}, set()))
    assert rep.ok
    assert [(a["side"], a["check"]) for a in rep.accepted] == [("bid", quality.HIGH_RULE)]
    assert "## Accepted exceptions (1)" in rep.markdown()


def test_new_defect_stops(tmp_path):
    f = defective()
    write(tmp_path, "AUDJPY", "4h", f)
    rep = quality.check("AUDJPY", "4h", tmp_path, exceptions=(set(), set()))
    assert not rep.ok and len(rep.failures) == 1
    assert "2024-10-10 04:00" in rep.failures[0] and quality.HIGH_RULE in rep.failures[0]
    with pytest.raises(quality.QualityError):
        quality.gate("AUDJPY", "4h", tmp_path)


def test_exception_needs_exact_values(tmp_path):
    # Same bar and side, but a listed close that differs: not excused.
    f = defective()
    write(tmp_path, "AUDJPY", "4h", f)
    key = list(ohlc_key("AUDJPY", "4h", f, 1))
    key[7] += 1e-5
    assert not quality.check("AUDJPY", "4h", tmp_path, exceptions=({tuple(key)}, set())).ok


@pytest.mark.parametrize("bad", ["duplicate", "timestamps differ", "negative spread"])
def test_other_checks_fail(tmp_path, bad):
    f = bar_frame(T4, 1.0 + 0.001 * np.arange(6))
    if bad == "duplicate":
        for s in f:
            f[s].loc[2, "timestamp"] = f[s].loc[1, "timestamp"]
    elif bad == "timestamps differ":
        f["Ask"].loc[5, "timestamp"] += pd.Timedelta(hours=1)
    else:
        f["Ask"].loc[3, "close"] = f["Bid"].loc[3, "close"] - 0.00001
    write(tmp_path, "NZDUSD", "4h", f)
    assert not quality.check("NZDUSD", "4h", tmp_path, exceptions=(set(), set())).ok


def test_coverage_of_the_confirmation_set(tmp_path):
    for tf in bars.TIMEFRAMES:
        for pair in quality.CONFIRMATION_SET:
            (tmp_path / f"{pair}_{tf}.md").write_text("Result: **PASS**.\n")
    assert quality.coverage_gaps(tmp_path) == []
    quality.require_coverage(tmp_path)
    (tmp_path / "GBPJPY_1h.md").unlink()
    (tmp_path / "USDJPY_4h.md").write_text("Result: **FAIL**.\n")
    assert quality.coverage_gaps(tmp_path) == ["GBPJPY 1h: no report", "USDJPY 4h: report does not pass"]
    with pytest.raises(quality.QualityError):
        quality.require_coverage(tmp_path)


def test_study_instruments():
    assert len(bars.PAIRS) == 10 and bars.TIMEFRAMES == ("15m", "1h", "4h")
    assert set(quality.CONFIRMATION_SET) | {"AUDUSD"} == set(bars.PAIRS)


@pytest.mark.skipif(not quality.OUT.joinpath("AUDUSD_15m.md").exists(), reason="gate reports not written")
def test_real_gate_reports_cover_the_study():
    assert quality.coverage_gaps(pairs=bars.PAIRS) == []


# --- 2.2 Pair frame ----------------------------------------------------------------------------------

from engine import run  # noqa: E402
from research import statarb  # noqa: E402


def test_bar_missing_in_one_leg(tmp_path):
    fa = bar_frame(T4, 0.70 + 0.001 * np.arange(6))
    fb = bar_frame(T4, 1.30 + 0.001 * np.arange(6))
    for s in fb:
        fb[s] = fb[s].drop(index=2).reset_index(drop=True)      # leg B lacks bar 2
    write(tmp_path, "AUDUSD", "4h", fa)
    write(tmp_path, "USDCAD", "4h", fb)
    pf = run.pair_frame("AUDUSD", "USDCAD", "4h", tmp_path)
    t_all = pd.DatetimeIndex(T4).as_unit("ms").asi8
    assert np.array_equal(pf.t, np.delete(t_all, 2))
    # Rows after the gap carry their own bar's values, not a neighbour's.
    assert np.allclose(pf.a.cb, np.delete(0.70 + 0.001 * np.arange(6), 2))
    assert np.allclose(pf.b.cb, np.delete(1.30 + 0.001 * np.arange(6), 2))
    assert np.allclose(pf.a.mid_close, pf.a.cb + 0.0001) and np.allclose(pf.b.mid_open, pf.b.ob + 0.0001)
    assert (pf.a.pair, pf.b.pair) == ("AUDUSD", "USDCAD")


@pytest.mark.parametrize("case", ["missing", "duplicate"])
def test_missing_or_duplicate_file(tmp_path, case):
    write(tmp_path, "AUDUSD", "1h", bar_frame(T4, np.ones(6)))
    write(tmp_path, "USDCAD", "1h", bar_frame(T4, np.ones(6)))
    if case == "missing":
        bars.raw_name("USDCAD", "1h", "Ask", tmp_path).unlink()
    else:
        f = bars.raw_name("USDCAD", "1h", "Ask", tmp_path)
        f.with_name(f.name.replace("2014.09.01", "2015.01.01")).write_bytes(f.read_bytes())
    with pytest.raises(FileNotFoundError, match="USDCAD 1h Ask"):
        run.pair_frame("AUDUSD", "USDCAD", "1h", tmp_path)


def test_confirmation_frame_is_guarded(tmp_path):
    with pytest.raises(run.NotFrozen):
        run.pair_frame("NZDUSD", "USDCAD", "4h", tmp_path)


@pytest.mark.parametrize("tf", bars.TIMEFRAMES)
def test_dev_frame_matches_discovery(tf):
    pf = run.pair_frame("AUDUSD", "USDCAD", tf)
    ref = statarb.load_pair("AUDUSD", "USDCAD", tf)
    assert np.array_equal(pf.t, pd.DatetimeIndex(ref.index).as_unit("ms").asi8)
    for leg, x in (("a", pf.a), ("b", pf.b)):
        assert np.array_equal(x.ob, ref[f"{leg}_open_bid"].to_numpy())
        assert np.array_equal(x.ca, ref[f"{leg}_close_ask"].to_numpy())
        assert np.array_equal(x.mid_close, ref[f"{leg}_mid"].to_numpy())


# --- 2.3 USD conversion ------------------------------------------------------------------------------

FROZEN = lambda *a: {"status": "", "rev-parse": "c" * 40, "rev-list": "c" * 40}[a[0]]  # noqa: E731


def jpy_fixture(tmp_path, drop_usdjpy=None):
    write(tmp_path, "EURJPY", "4h", bar_frame(T4, 160.0 + 0.1 * np.arange(6), spread=0.02))
    write(tmp_path, "GBPJPY", "4h", bar_frame(T4, 190.0 + 0.1 * np.arange(6), spread=0.02))
    uj = bar_frame(T4, 150.0 + np.arange(6), spread=0.02)
    for s in uj:
        uj[s]["close"] = uj[s]["open"] + 0.5           # close differs from open, to tell them apart
        uj[s]["high"] = uj[s]["close"] + 0.1
        if drop_usdjpy is not None:
            uj[s] = uj[s].drop(index=drop_usdjpy).reset_index(drop=True)
    write(tmp_path, "USDJPY", "4h", uj)


def test_jpy_quoted_leg(tmp_path):
    jpy_fixture(tmp_path)
    pf = run.pair_frame("EURJPY", "GBPJPY", "4h", tmp_path, git=FROZEN)
    va, vb = run.conversions(pf, tmp_path, git=FROZEN)
    # Bar 3: USDJPY mid open 153.01, mid close 153.51 (bid + 0.01).
    assert va.v_open[3] == pytest.approx(1 / 153.01) and vb.v_close[3] == pytest.approx(1 / 153.51)
    assert va.n_fallback == vb.n_fallback == 0
    # A trade closing at an exit fill bar where the USDJPY mid open is 150.00: V = 1/150.
    conv = bars.load_bars("USDJPY", "4h", tmp_path)
    conv = bars.Bars(conv.t, conv.o - 0.01, conv.h, conv.l, conv.c, conv.oa - 0.01, conv.ha, conv.la, conv.ca)
    assert bars.conversion_on("EURJPY", pf.t, conv).v_open[0] == pytest.approx(1 / 150.0)


def test_conversion_bar_missing(tmp_path):
    jpy_fixture(tmp_path, drop_usdjpy=4)
    pf = run.pair_frame("EURJPY", "GBPJPY", "4h", tmp_path, git=FROZEN)
    va, _ = run.conversions(pf, tmp_path, git=FROZEN)
    assert va.n_fallback == 1 and va.fallback[4]
    # The last earlier bar (bar 3, mid close 153.51) is used, at the close and at the open.
    assert va.v_close[4] == pytest.approx(1 / 153.51) and va.v_open[4] == pytest.approx(1 / 153.51)
    assert va.v_close[5] == pytest.approx(1 / 155.51)
    # The pair frame, which carries every input of the bp statistic, does not depend on USDJPY.
    full = tmp_path / "full"
    full.mkdir()
    jpy_fixture(full)
    pf_full = run.pair_frame("EURJPY", "GBPJPY", "4h", full, git=FROZEN)
    assert np.array_equal(pf.t, pf_full.t) and np.array_equal(pf.a.ob, pf_full.a.ob)


def test_conversion_before_first_bar():
    conv = bars.Bars(*(np.array([10], dtype="int64"),) + tuple(np.ones(1) for _ in range(8)))
    with pytest.raises(ValueError, match="before the first USDJPY bar"):
        bars.conversion_on("AUDJPY", np.array([5, 10]), conv)


def test_cad_quote_hand_case(tmp_path):
    # USDCAD mid close 1.25 at the signal bar: V = 1 / 1.25 = 0.8 USD per CAD.
    # A trade that earns 0.0125 CAD per USD of base is worth 0.0125 x V = 0.01 USD per unit at a 1.25 exit mid open.
    write(tmp_path, "AUDUSD", "4h", bar_frame(T4, np.full(6, 0.7)))
    write(tmp_path, "USDCAD", "4h", bar_frame(T4, np.full(6, 1.2499)))
    pf = run.pair_frame("AUDUSD", "USDCAD", "4h", tmp_path)
    va, vb = run.conversions(pf, tmp_path)
    assert np.all(va.v_close == 1.0) and np.all(va.v_open == 1.0)
    assert vb.v_close[2] == pytest.approx(0.8) and vb.v_open[2] == pytest.approx(0.8)
    assert 0.0125 * vb.v_open[2] == pytest.approx(0.01)
    assert vb.n_fallback == 0


def test_dev_pair_conversion_has_no_fallback():
    pf = run.pair_frame("AUDUSD", "USDCAD", "1h")
    _, vb = run.conversions(pf)
    assert vb.n_fallback == 0 and np.allclose(vb.v_close, 1 / pf.b.mid_close)


# --- 2.4 Swaps ---------------------------------------------------------------------------------------

from engine import swaps  # noqa: E402

NY = "America/New_York"
FIRST_SIGNAL = bars.ms("2015-04-24 13:00")       # earliest first legal signal bar (4h)


def ny_ms(s):
    return int(pd.Timestamp(s, tz=NY).tz_convert("UTC").value // 1_000_000)


@pytest.fixture(scope="module")
def audusd():
    return swaps.load("AUDUSD")


@pytest.fixture(scope="module")
def frame_4h():
    return run.pair_frame("AUDUSD", "USDCAD", "4h")


@pytest.mark.parametrize("side", [1, -1])
def test_one_rollover_crossed(audusd, side):
    t_in, t_out = ny_ms("2024-07-09 16:59"), ny_ms("2024-07-09 17:01")       # a Tuesday
    k = int(np.searchsorted(audusd.t, ny_ms("2024-07-09 17:00")))
    one = (audusd.pips_long if side == 1 else audusd.pips_short)[k]
    for leg in ("AUDUSD", "USDCAD"):
        sw = audusd if leg == "AUDUSD" else swaps.load(leg)
        row = (sw.pips_long if side == 1 else sw.pips_short)[sw.index(t_out) - 1]
        assert sw.index(t_out) - sw.index(t_in) == 1
        assert sw.pips(side, t_in, t_out) == pytest.approx(row)
    assert audusd.pips(side, t_in, t_out) == pytest.approx(one)


def test_no_rollover_crossed(audusd):
    t_in, t_out = ny_ms("2024-07-09 17:01"), ny_ms("2024-07-10 16:59")
    assert audusd.pips(1, t_in, t_out) == 0.0 and audusd.pips(-1, t_in, t_out) == 0.0


def test_wednesday_triple(audusd):
    wed = ny_ms("2024-07-10 17:00")
    k = int(np.searchsorted(audusd.t, wed))
    assert audusd.t[k] == wed and audusd.days[k] == 3 and audusd.days[k - 1] == 1
    held = audusd.pips(1, wed - 3_600_000, wed + 3_600_000)
    assert held == pytest.approx(audusd.pips_long[k])
    assert held == pytest.approx(3 * audusd.pips_long[k - 1], rel=0.05)     # about three Tuesdays' worth


@pytest.mark.parametrize("day", ["2024-07-10", "2024-01-10"])               # summer time, winter time
def test_fill_exactly_at_the_rollover(audusd, frame_4h, day):
    r = ny_ms(f"{day} 17:00")
    i = int(np.searchsorted(frame_4h.t, r))
    assert frame_4h.t[i] == r                    # a real 4h bar opens exactly at the rollover
    ls = swaps.leg_swaps(audusd, frame_4h.t, FIRST_SIGNAL)
    k = int(np.searchsorted(audusd.t, r))
    # Entry fill at the rollover: not charged. The position is held to the bar before the next rollover.
    assert ls.pips(1, i, i + 5) == 0.0
    # Exit fill at the rollover: charged.
    assert ls.pips(1, i - 1, i) == pytest.approx(audusd.pips_long[k])
    assert ls.pips(-1, i - 1, i) == pytest.approx(audusd.pips_short[k])


@pytest.mark.parametrize("pair", swaps.TRADED_LEGS)
def test_traded_leg_tables_cover_the_window(pair):
    sw = swaps.load(pair)
    swaps.check_coverage(sw, FIRST_SIGNAL)
    assert len(sw.sha256) == 64 and sw.path.endswith(f"{pair}_swaps.parquet")


def test_coverage_check_stops():
    t = np.array([bars.ms("2015-01-05 22:00") + k * 86_400_000 for k in range(5000)], dtype="int64")
    df = pd.DataFrame({"time_ms": t, "days": 1, "long_pips": 0.1, "short_pips": -0.2})
    swaps.check_coverage(swaps.Swaps.from_frame(df, "X"), FIRST_SIGNAL)
    with pytest.raises(swaps.CoverageError, match="starts after"):
        swaps.check_coverage(swaps.Swaps.from_frame(df.iloc[200:], "X"), FIRST_SIGNAL)
    with pytest.raises(swaps.CoverageError, match="ends before"):
        swaps.check_coverage(swaps.Swaps.from_frame(df[df.time_ms < swaps.LAST_BAR], "X"), FIRST_SIGNAL)
    with pytest.raises(swaps.CoverageError, match="hole"):
        swaps.check_coverage(swaps.Swaps.from_frame(df.drop(index=range(1000, 1010)), "X"), FIRST_SIGNAL)
