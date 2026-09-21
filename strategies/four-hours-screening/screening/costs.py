"""Cost model and the pre-grid cost-feasibility gate (Operating principle 5).

Round-trip cost in pips, house Eq. (27) per side:

    c_one_way = 0.5 * spread_empirical + commission + slippage_assumed

Measured per instrument over the Discovery window only -- the Confirmation window
is not touched here.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg


def cost_components_pips(instrument: str, ask: pd.DataFrame, bid: pd.DataFrame,
                         end_ts) -> dict:
    """Measured on bars strictly before `end_ts` (the Discovery window)."""
    pip = cfg.PIP_SIZE[instrument]
    m = ask.merge(bid, on="timestamp", suffixes=("_ask", "_bid"))
    m = m.loc[m["timestamp"] < end_ts]
    spread_pips = ((m["close_ask"] - m["close_bid"]) / pip)
    price_level = float(m["close_ask"].median())
    commission_pips = cfg.COMMISSION_PER_SIDE_OF_NOTIONAL * price_level / pip
    half_spread = float(spread_pips.median()) / 2.0
    c_one_way = half_spread + commission_pips + cfg.SLIPPAGE_ASSUMED_PIPS_PER_SIDE
    return {
        "instrument": instrument,
        "price_level_median": price_level,
        "spread_pips_median": float(spread_pips.median()),
        "spread_pips_mean": float(spread_pips.mean()),
        "spread_pips_p90": float(spread_pips.quantile(0.90)),
        "half_spread_pips": half_spread,
        "commission_pips_per_side": commission_pips,
        "slippage_pips_per_side": cfg.SLIPPAGE_ASSUMED_PIPS_PER_SIDE,
        "c_one_way_pips": c_one_way,
        "round_trip_cost_pips": 2.0 * c_one_way,
    }


def feasibility(instrument: str, ask4h: pd.DataFrame, end_ts,
                c_one_way_pips: float, hold_bars: int) -> dict:
    """C/sigma(T) = c_one_way / (sigma_bar * sqrt(T)), all in return units
    (house Eq. 26).  sigma_bar is the std of 4H close-to-close log returns."""
    pip = cfg.PIP_SIZE[instrument]
    close = ask4h.loc[ask4h["timestamp"] < end_ts, "close"]
    r = np.log(close).diff().dropna()
    sigma_bar_ret = float(r.std(ddof=0))
    price_level = float(close.median())
    sigma_bar_pips = sigma_bar_ret * price_level / pip
    c_ret = c_one_way_pips * pip / price_level
    ratio = c_ret / (sigma_bar_ret * np.sqrt(hold_bars))
    tp = cfg.TAKE_PROFIT_PIPS
    rt = 2.0 * c_one_way_pips
    # Symmetric barriers -> random-walk first-touch probability 0.5.  Break-even
    # hit rate once the round trip is charged:  p*(tp-rt) - (1-p)*(tp+rt) = 0.
    breakeven_hit_rate = 0.5 * (1.0 + rt / tp)
    return {
        "instrument": instrument,
        "sigma_bar_ret": sigma_bar_ret,
        "sigma_bar_pips": sigma_bar_pips,
        "hold_bars_T": hold_bars,
        "sigma_T_pips": sigma_bar_pips * np.sqrt(hold_bars),
        "c_one_way_ret": c_ret,
        "cost_to_vol_ratio": float(ratio),
        "regime": ("first-order (>0.20)" if ratio > 0.20
                   else "intermediate (0.05-0.20)" if ratio > 0.05
                   else "second-order (<0.05)"),
        "tp_pips": tp,
        "round_trip_cost_pips": rt,
        "rw_hit_rate": 0.5,
        "breakeven_hit_rate": breakeven_hit_rate,
        "required_hit_rate_excess": breakeven_hit_rate - 0.5,
        # Strict-expectancy reading of the brief: E[net pips/trade] = 12.
        "expectancy_reading_required_drift_over_sigmaT":
            (tp + rt) / (sigma_bar_pips * np.sqrt(hold_bars)),
    }
