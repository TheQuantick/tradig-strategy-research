"""Spec indicators: Bollinger Bands, Wilder ADX(14) and ATR(14) on the traded timeframe; lookahead assertion."""

import numpy as np
import pandas as pd
import pytest
import talib

from engine import bars
from engine import indicators as ind

TOL = 1e-9
WARM = 300


@pytest.mark.parametrize("tf", bars.TIMEFRAMES)
@pytest.mark.parametrize("pair", bars.PAIRS)
def test_matches_the_reference(pair, tf):
    """Bands = TA-Lib BBANDS(20, 2, 2, SMA) everywhere; ADX(14) and ATR(14) = TA-Lib from bar 300 on."""
    b = bars.load_bars(pair, tf)
    x = ind.compute(b)
    tu, tm, tl = talib.BBANDS(b.c, 20, 2, 2, talib.MA_Type.SMA)
    for got, ref in ((x.mid, tm), (x.ub, tu), (x.lb, tl)):
        assert np.array_equal(np.isnan(got), np.isnan(ref))
        assert np.nanmax(np.abs(got - ref)) < TOL
    assert np.max(np.abs(x.adx[WARM:] - talib.ADX(b.h, b.l, b.c, 14)[WARM:])) < TOL
    assert np.max(np.abs(x.atr[WARM:] - talib.ATR(b.h, b.l, b.c, 14)[WARM:])) < TOL


@pytest.fixture(scope="module")
def eurusd_1h():
    return bars.load_bars("EURUSD", "1h")


def test_sample_standard_deviation_rejected(eurusd_1h):
    b = eurusd_1h
    _, tm, tl = talib.BBANDS(b.c, 20, 2, 2, talib.MA_Type.SMA)
    _, _, lb = ind.bollinger(b.c, 20, 2.0, 1)
    assert np.nanmax(np.abs(lb - tl)) > 1e-5


def test_bands_hand_case():
    c = np.arange(1.0, 21.0)
    mid, ub, lb = ind.bollinger(c, 20, 2.0, 0)
    sd = np.sqrt(np.mean((c - 10.5) ** 2))
    assert mid[-1] == 10.5 and ub[-1] == pytest.approx(10.5 + 2 * sd) and lb[-1] == pytest.approx(10.5 - 2 * sd)
    assert np.isnan(mid[18])
    flat = ind.bollinger(np.full(25, 1.2345), 20, 2.0, 0)
    assert abs(flat[1][-1] - 1.2345) < 1e-14 and abs(flat[2][-1] - 1.2345) < 1e-14   # SD of a flat window ~ 0


def test_not_span_based_smoothing(eurusd_1h):
    b = eurusd_1h
    span = ind.adx(b.h, b.l, b.c, 14, 2.0 / 15.0)
    assert np.max(np.abs(span[WARM:] - talib.ADX(b.h, b.l, b.c, 14)[WARM:])) > 0.1


def test_atr_hand_case():
    h = np.array([10.0, 11.0, 12.0] + [12.0] * 14)
    l = h - 1.0
    c = h - 0.5
    a = ind.atr(h, l, c, 14)
    trs = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, len(h))]
    assert np.isnan(a[13]) and a[14] == pytest.approx(np.mean(trs[:14]))
    assert a[15] == pytest.approx((13 * a[14] + trs[14]) / 14)


def test_per_timeframe_atr():
    """The 15-minute run's ATR is computed on 15-minute bars, not taken from another timeframe."""
    b15 = bars.load_bars("EURUSD", "15m")
    b1 = bars.load_bars("EURUSD", "1h")
    a15 = ind.compute(b15).atr
    assert np.max(np.abs(a15[WARM:] - talib.ATR(b15.h, b15.l, b15.c, 14)[WARM:])) < TOL
    # At the same instant the 1h ATR is roughly twice the 15m ATR (sqrt(4)), so a mix-up is visible.
    t = b1.t[40_000]
    k = int(np.searchsorted(b15.t, t + 45 * 60_000))
    assert b15.t[k] == t + 45 * 60_000
    ratio = ind.compute(b1).atr[40_000] / a15[k]
    assert 1.3 < ratio < 4


# --- Lookahead assertion -----------------------------------------------------------------------

H = 3_600_000
T_OPEN = np.arange(0, 20 * H, H, dtype="int64")


def _signals(**over):
    row = {"t": 10, "band_end": 10, "adx_end": 10, "atr_end": 10, "trig_lo": 9, "trig_hi": 10, "fill_t": 11 * H}
    row.update(over)
    return pd.DataFrame([row])


def _levels(src=10):
    return pd.DataFrame({"k": [11, 12], "src": [10, src]})


def test_clean_logs_pass():
    ind.check_lookahead(_signals(), _levels(11), T_OPEN, H)
    ind.check_lookahead(_signals(fill_t=-1), _levels(11), T_OPEN, H)      # a size-zero skip has no fill


def test_fill_on_the_signal_bar():
    with pytest.raises(ind.LookaheadError, match="fill comes before the close"):
        ind.check_lookahead(_signals(fill_t=10 * H + 5 * 60_000), _levels(11), T_OPEN, H)


def test_target_from_the_current_bar():
    with pytest.raises(ind.LookaheadError, match="target level inside bar k is not from bar k-1"):
        ind.check_lookahead(_signals(), _levels(src=12), T_OPEN, H)


@pytest.mark.parametrize("col,val,msg", [("band_end", 11, "bands"), ("adx_end", 9, "ADX"),
                                         ("atr_end", 11, "ATR"), ("trig_lo", 8, "trigger")])
def test_inputs_out_of_range(col, val, msg):
    with pytest.raises(ind.LookaheadError, match=msg):
        ind.check_lookahead(_signals(**{col: val}), _levels(11), T_OPEN, H)
