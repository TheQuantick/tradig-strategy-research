"""Position size (spec market-data, "Position size").

Constant USD 100,000 notional per trade, floored to the 1,000-unit step. Size affects only
the illustrative USD P&L, never the unit-free trade return.
"""

from __future__ import annotations

import numpy as np

NOTIONAL_USD = 100_000
STEP_UNITS = 1_000
CONVERSION = {"EUR": "EURUSD", "GBP": "GBPUSD", "AUD": "AUDUSD", "NZD": "NZDUSD"}


def conversion_pair(pair: str) -> str | None:
    """The pair giving the USD value of the base currency (None for USD-base pairs)."""
    base = pair[:3]
    if base == "USD":
        return None
    return CONVERSION[base]


def usd_per_base(pair: str, signal_t: int, conv_t: np.ndarray | None = None, conv_bid_close: np.ndarray | None = None) -> float:
    """USD value of one unit of the base currency at the signal bar's open time: 1 for USD-base pairs, else the
    conversion pair's bid close at that time, or its last valid bid close before it."""
    if conversion_pair(pair) is None:
        return 1.0
    k = int(np.searchsorted(conv_t, signal_t, side="right")) - 1
    if k < 0:
        raise ValueError(f"no {conversion_pair(pair)} bar at or before {signal_t}")
    return float(conv_bid_close[k])


def units(usd_value_of_base: float) -> int:
    """Trade size in units of the base currency, always rounded down to the step."""
    return int(np.floor(NOTIONAL_USD / usd_value_of_base / STEP_UNITS)) * STEP_UNITS


def jforex_amount(n_units: int) -> float:
    """JForex order amount, in millions of the base currency."""
    return n_units / 1_000_000
