"""Spec indicators: channels, ADX(14), N from completed daily bars, lookahead assertion."""

import numpy as np
import pandas as pd
import pytest
import talib

from engine import bars, indicators as ind
from engine.bars import H4_MS


@pytest.fixture(scope="module")
def eurusd():
    h4 = bars.load_4h("EURUSD")
    d = bars.load_daily("EURUSD")
    return h4, d, ind.compute(h4, d)


# --- Channels ----------------------------------------------------------------------------------

def test_signal_bar_excluded():
    h = np.array([1.0, 2.0, 3.0, 2.5, 9.0])           # bar 4 has the highest high of bars 0..4
    hh = ind.channel_high(h, 4)
    assert hh[4] == 3.0                              # max of bars 0..3, not H[4]
    assert np.isnan(hh[3])                           # needs 4 prior bars
    assert ind.channel_low(np.array([5.0, 4.0, 6.0, 1.0]), 2)[3] == 4.0


def test_channels_recomputed_by_hand(eurusd):
    """100 random signal bars: every channel equals the max/min of bid bars t-n .. t-1."""
    h4, _, x = eurusd
    rng = np.random.default_rng(4)
    for t in rng.integers(300, len(h4), 100):
        for n, hh, ll in ((10, x.hh10, x.ll10), (20, x.hh20, x.ll20), (55, x.hh55, x.ll55)):
            assert hh[t] == h4.h[t - n:t].max() and ll[t] == h4.l[t - n:t].min()
        assert x.mid55[t] == (h4.h[t - 55:t].max() + h4.l[t - 55:t].min()) / 2
        assert x.chan_end[t] == t - 1


# --- ADX ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("pair", bars.PAIRS)
def test_adx_matches_talib(pair):
    h4 = bars.load_4h(pair)
    ours = ind.adx(h4.h, h4.l, h4.c, 14)
    ref = talib.ADX(h4.h, h4.l, h4.c, timeperiod=14)
    assert np.max(np.abs(ours[300:] - ref[300:])) < 1e-9
    # Same first valid index as TA-Lib.
    assert np.isnan(ours[26]) and not np.isnan(ours[27]) and np.isnan(ref[26]) and not np.isnan(ref[27])


def test_adx_not_span_based(eurusd):
    """Exponential smoothing with span 14 (alpha = 2/15) fails the reference test."""
    h4, _, _ = eurusd
    span = ind.adx(h4.h, h4.l, h4.c, 14, 2.0 / 15.0)
    ref = talib.ADX(h4.h, h4.l, h4.c, timeperiod=14)
    assert np.max(np.abs(span[300:] - ref[300:])) > 1e-3


def test_adx_read_at_t_minus_1(eurusd):
    h4, _, x = eurusd
    a = ind.adx(h4.h, h4.l, h4.c, 14)
    assert x.adx1[1000] == a[999] and x.adx_end[1000] == 999


# --- N -----------------------------------------------------------------------------------------

def _toy_daily():
    rng = np.random.default_rng(7)
    c = 100 + np.cumsum(rng.normal(0, 1, 25))
    h = c + rng.uniform(0.2, 1.5, 25)
    l = c - rng.uniform(0.2, 1.5, 25)
    return h, l, c


def test_n_toy_series():
    """N on days 21..25 of a 25-day series equals a plain hand computation to 1e-12."""
    h, l, c = _toy_daily()
    tr = [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, 25)]
    hand = [sum(tr[:20]) / 20]                     # TR of days 2..21, so N on day 21 (index 20)
    for x in tr[20:]:
        hand.append((19 * hand[-1] + x) / 20)
    got = ind.turtle_n(h, l, c, 20)
    assert np.isnan(got[:20]).all()
    assert np.max(np.abs(got[20:] - np.array(hand))) < 1e-12


def test_n_by_daily_uses_a_fixed_150_bar_window():
    rng = np.random.default_rng(3)
    c = 1 + np.cumsum(rng.normal(0, 0.01, 400))
    h, l = c + 0.005, c - 0.005
    n = ind.n_by_daily(h, l, c, 150, 20)
    assert np.isnan(n[148]) and not np.isnan(n[149])
    d = 333
    assert n[d] == ind.turtle_n(h[d - 149:d + 1], l[d - 149:d + 1], c[d - 149:d + 1], 20)[-1]


def test_daily_bar_still_open(eurusd):
    """A signal bar opening before the current daily bar closes does not see that daily bar."""
    h4, d, x = eurusd
    t = int(np.where(h4.t == bars.ms("2024-03-06 06:00"))[0][0])   # Wednesday, inside the bar opened Tue 22:00
    k = x.didx[t]
    assert d.t_close[k] <= h4.t[t]
    assert d.t_open[k + 1] < h4.t[t] < d.t_close[k + 1]               # the open daily bar is excluded
    # At the daily bar's close, the 4h bar opening there sees it.
    t2 = int(np.where(h4.t == d.t_close[k + 1])[0][0])
    assert x.didx[t2] == k + 1


# --- Lookahead ---------------------------------------------------------------------------------

def _signals(t4, fill_t):
    return pd.DataFrame({"t": [5], "chan_end": [4], "adx_end": [4], "close_idx": [5], "daily_last": [-1],
                         "fill_t": [fill_t]})


def test_lookahead_passes_on_next_open():
    t4 = np.arange(10, dtype="int64") * H4_MS
    ind.check_lookahead(_signals(t4, int(t4[6])), t4, np.array([], dtype="int64"))


def test_fill_on_the_signal_bar_stops_the_run():
    t4 = np.arange(10, dtype="int64") * H4_MS
    with pytest.raises(ind.LookaheadError, match="fill comes before the close"):
        ind.check_lookahead(_signals(t4, int(t4[5])), t4, np.array([], dtype="int64"))


def test_lookahead_catches_unshifted_channels_and_late_daily_bars():
    t4 = np.arange(10, dtype="int64") * H4_MS
    s = _signals(t4, int(t4[6])).assign(chan_end=[5], daily_last=[0])
    with pytest.raises(ind.LookaheadError, match="channels do not end at t-1.*daily bar closed after"):
        ind.check_lookahead(s, t4, np.array([t4[7]], dtype="int64"))
