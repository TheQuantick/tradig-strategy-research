"""Pre-computed first-touch outcomes for the one uniform entry/exit rule.

Every grid cell shares the same execution machinery, so the machinery is solved
once per instrument and each cell simply indexes into the result:

  * signal forms on the close of 4H bar t;
  * fill at the OPEN of 4H bar t+1;
  * symmetric barriers TP / SL pips either side of the fill;
  * force-exit at the OPEN of 4H bar t+1+MAX_HOLD if neither barrier is touched;
  * barriers are resolved on the 5-minute Ask series of the same instrument -- the
    house intrabar proxy.  Fills take the worse of (barrier level, 5m bar open),
    so a bar that gaps through a level fills at the open, not the level;
  * if a single 5m bar's range spans BOTH barriers the stop is assumed to have
    triggered first (conservative); the affected fraction is returned, not hidden.

Because the barriers are symmetric and the direction is the only free variable,
the long and short outcome of every candidate entry can be tabulated in advance.
That is exactly what makes the Rademacher direction-randomisation control cheap.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg


class BarrierTable:
    """Per-4H-bar first-touch outcome for a long and for a short entry."""

    __slots__ = ("gross_long", "gross_short", "bars_long", "bars_short",
                 "reason_long", "reason_short", "valid", "ambiguous", "n_4h",
                 "tp_pips", "sl_pips", "max_hold", "exit_bar_long", "exit_bar_short")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)

    def as_frame(self) -> pd.DataFrame:
        return pd.DataFrame({
            "gross_long": self.gross_long, "gross_short": self.gross_short,
            "hold_hours_long": self.bars_long, "hold_hours_short": self.bars_short,
            "reason_long": self.reason_long, "reason_short": self.reason_short,
            "valid": self.valid, "ambiguous": self.ambiguous,
        })


_TARGET, _STOP, _TIME = 1, 2, 3


def build(instrument: str, bars4h: pd.DataFrame, bars5m: pd.DataFrame,
          tp_pips: float = None, sl_pips: float = None,
          max_hold: int = None) -> BarrierTable:
    tp_pips = cfg.TAKE_PROFIT_PIPS if tp_pips is None else tp_pips
    sl_pips = cfg.STOP_LOSS_PIPS if sl_pips is None else sl_pips
    max_hold = cfg.MAX_HOLD_BARS_4H if max_hold is None else max_hold
    pip = cfg.PIP_SIZE[instrument]
    # Scalars give the pass-1 fixed-pip geometry; arrays of length n_4h give a
    # per-bar geometry (e.g. a multiple of that bar's ATR).
    tp_pips = np.broadcast_to(np.asarray(tp_pips, dtype=float), (len(bars4h),)).copy()
    sl_pips = np.broadcast_to(np.asarray(sl_pips, dtype=float), (len(bars4h),)).copy()
    tp, sl = tp_pips * pip, sl_pips * pip

    t4 = bars4h["timestamp"].to_numpy()
    t5 = bars5m["timestamp"].to_numpy()
    o5 = bars5m["open"].to_numpy()
    h5 = bars5m["high"].to_numpy()
    l5 = bars5m["low"].to_numpy()
    n4, n5 = len(t4), len(t5)

    # 4H bar t -> index of the 5m bar that opens the same instant.
    map45 = np.searchsorted(t5, t4)
    exact = (map45 < n5) & (t5[np.minimum(map45, n5 - 1)] == t4)

    idx = np.arange(n4)
    i_entry_bar = idx + 1                      # fill on the open of bar t+1
    i_deadline_bar = idx + 1 + max_hold        # force-exit on the open of bar t+1+H
    ok = (i_deadline_bar < n4) & exact[np.minimum(i_entry_bar, n4 - 1)] \
        & exact[np.minimum(i_deadline_bar, n4 - 1)] \
        & np.isfinite(tp) & np.isfinite(sl) & (tp > 0) & (sl > 0)

    start = np.where(ok, map45[np.minimum(i_entry_bar, n4 - 1)], 0)
    end = np.where(ok, map45[np.minimum(i_deadline_bar, n4 - 1)], 0)   # exclusive

    entry_px = np.where(ok, o5[np.minimum(start, n5 - 1)], np.nan)
    max_steps = int(np.max(np.where(ok, end - start, 0)))

    gross = {}
    bars_held = {}
    reason = {}
    exit_bar = {}
    ambiguous = np.zeros(n4, dtype=bool)

    for side in (+1, -1):
        target_px = entry_px + side * tp
        stop_px = entry_px - side * sl
        done = ~ok
        exit_px = np.full(n4, np.nan)
        exit_i = np.full(n4, -1, dtype=np.int64)
        why = np.zeros(n4, dtype=np.int8)

        for k in range(max_steps):
            j = start + k
            live = ok & ~done & (j < end)
            if not live.any():
                break
            jj = np.minimum(j, n5 - 1)
            hi, lo, op = h5[jj], l5[jj], o5[jj]
            if side == +1:
                hit_t = live & (hi >= target_px)
                hit_s = live & (lo <= stop_px)
                # A gap through the target would fill BETTER than the level; we
                # refuse the windfall and book the level.  A gap through the stop
                # fills WORSE, and Eq. (21) takes the open.
                fill_t = target_px
                fill_s = np.minimum(stop_px, op)
            else:
                hit_t = live & (lo <= target_px)
                hit_s = live & (hi >= stop_px)
                fill_t = target_px
                fill_s = np.maximum(stop_px, op)

            both = hit_t & hit_s
            ambiguous |= both
            take_stop = hit_s                       # stop assumed first on ties
            take_target = hit_t & ~hit_s

            sel = take_stop & ~done
            exit_px[sel], exit_i[sel], why[sel], done[sel] = fill_s[sel], j[sel], _STOP, True
            sel = take_target & ~done
            exit_px[sel], exit_i[sel], why[sel], done[sel] = fill_t[sel], j[sel], _TARGET, True

        sel = ok & ~done
        exit_px[sel] = o5[np.minimum(end[sel], n5 - 1)]
        exit_i[sel] = end[sel]
        why[sel] = _TIME

        g = side * (exit_px - entry_px) / pip
        g[~ok] = np.nan
        gross[side] = g
        # holding time, fill to exit, in hours of 5m bars actually elapsed
        held5 = np.where(ok, exit_i - start, -1).astype(float)
        bars_held[side] = np.where(ok, held5 * 5.0 / 60.0, np.nan)
        # 4H bar on which the position is closed; the next entry may not precede it.
        exit_bar[side] = np.where(ok, i_entry_bar + np.ceil(held5 / 48.0), -1).astype(np.int64)
        reason[side] = why

    return BarrierTable(
        gross_long=gross[+1], gross_short=gross[-1],
        bars_long=bars_held[+1], bars_short=bars_held[-1],
        reason_long=reason[+1], reason_short=reason[-1],
        valid=ok, ambiguous=ambiguous & ok, n_4h=n4,
        tp_pips=tp_pips, sl_pips=sl_pips, max_hold=max_hold,
        exit_bar_long=exit_bar[+1], exit_bar_short=exit_bar[-1],
    )
