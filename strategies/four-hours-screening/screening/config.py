"""Frozen configuration for the 4H pattern-discovery screen.

Every number in this module is a Setup Declaration decision.  Nothing here may be
changed after the Discovery grid has run; the Confirmation stage reads the same
constants.
"""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
# Bars are read from the Bollinger study's quality-gated interim layer, not from
# data/raw.  Both are bit-identical for every series this study reads (verified, see
# outputs/quality/provenance_manifest.json), but the interim layer is the one with a
# documented chain of custody: it carries its own quality report, config hash and
# pass/fail record, which data/raw does not.
INTERIM_DIR = REPO_ROOT / "strategies" / "bb-breakout-standard" / "data" / "interim"
QUALITY_DIR = REPO_ROOT / "strategies" / "bb-breakout-standard" / "outputs" / "quality"
RAW_DIR = REPO_ROOT / "data" / "raw"    # retained for the provenance cross-check only
STUDY_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = STUDY_ROOT / "outputs"

# --- Setup Declaration #1: instrument scope -------------------------------
# House convention starts at 1-2 pairs.  EURUSD is the tightest-cost major;
# USDJPY is the tightest-cost member of the JPY bloc and carries the other pip
# convention.  The remaining six of the 8-pair house set are replication-only
# and are never touched by the Discovery grid.
DISCOVERY_INSTRUMENTS = ("EURUSD", "USDJPY")
REPLICATION_INSTRUMENTS = (
    "GBPUSD",
    "AUDUSD",
    "NZDUSD",
    "USDCAD",
    "USDCHF",
    "EURJPY",
)
ALL_INSTRUMENTS = DISCOVERY_INSTRUMENTS + REPLICATION_INSTRUMENTS

PIP_SIZE = {
    "EURUSD": 1e-4,
    "GBPUSD": 1e-4,
    "AUDUSD": 1e-4,
    "NZDUSD": 1e-4,
    "USDCAD": 1e-4,
    "USDCHF": 1e-4,
    "EURGBP": 1e-4,
    "USDJPY": 1e-2,
    "EURJPY": 1e-2,
    "GBPJPY": 1e-2,
    "AUDJPY": 1e-2,
    "NZDJPY": 1e-2,
}

# --- Setup Declaration #2/#7: history span and the chronological split ----
# Discovery ends 2021-12-31; a 90-day purge gap (> the 240-bar = 40-day longest
# rolling window) separates it from Confirmation, which is locked until Step 8.
DISCOVERY_END = "2021-12-31"
PURGE_DAYS = 90
CONFIRM_START = "2022-04-01"

# --- Setup Declaration #3: price sides ------------------------------------
SIGNAL_SIDE = "Ask"      # signals, fills and barrier resolution
SPREAD_SIDE = "Bid"      # pulled only to measure the spread term of the cost model

# --- Setup Declaration #5: risk -------------------------------------------
RISK_PCT_PER_TRADE = 0.005   # 0.5% of equity risked at the stop, fixed-fractional

# --- Setup Declaration #6: time in market ---------------------------------
MAX_HOLD_BARS_4H = 6         # 24 hours; force-exit at the open of bar t+7

# --- Setup Declaration #4/#6: the barrier geometry ------------------------
# The brief fixes the target at 10-15 pips and the risk side at "low", so the
# geometry is a declared SEARCH AXIS, not a single choice: every signal cell is
# run against all nine (TP, SL) pairs and all nine are logged into N.
TAKE_PROFIT_PIPS = 12.0      # the reference geometry, midpoint of the brief
STOP_LOSS_PIPS = 12.0        # symmetric: random-walk first-touch probability = 0.50
TP_GRID_PIPS = (10.0, 12.0, 15.0)
SL_GRID_PIPS = (8.0, 12.0, 18.0)

# --- Pass 2: the pip anchor removed --------------------------------------
# The 10-15 pip target is dropped.  Barriers revert to the house ATR convention
# (Bollinger spec Eq. 20 sets its stop at 2.0 x ATR14) and the multiple becomes the
# search axis.  Holding is no longer capped at a fixed 24 h: the cap scales with the
# stop's own first-passage time so the time stop stays non-binding and the barriers,
# not the clock, decide the trade.
ATR_PERIOD = 14
ATR_TP_MULTIPLES = (0.5, 1.0, 1.5, 2.0, 3.0)
ATR_SL_MULTIPLES = (0.5, 1.0, 1.5, 2.0, 3.0)
HOLD_CAP_FACTOR = 10.0           # cap = factor x (SL / sigma_bar)^2 bars, floored at 6.
                                 # Calibrated on unconditional entries so the time stop binds on
                                 # <=0.5% of trades at every geometry (F=4 bound 6%; see report).
HOLD_CAP_FLOOR_BARS = 6

# Operating principle 2: the trial count never resets.  Pass 1 logged 3,240 trials
# and every correction in pass 2 is computed against the cumulative total.
PRIOR_TRIALS = 3240

# --- Cost model (house Eq. 25/27) -----------------------------------------
COMMISSION_PER_SIDE_OF_NOTIONAL = 35.0 / 1_000_000.0   # Dukascopy Self Trader entry tier
SLIPPAGE_ASSUMED_PIPS_PER_SIDE = 0.2                   # assumption, not a measurement

# --- Grid constants --------------------------------------------------------
TERCILE_LOOKBACK_BARS = 2000     # trailing window the gate statistic is ranked in
WARMUP_BARS = 2240               # common to every cell: 2000 tercile + 240 longest window
MIN_EVENTS_DISCOVERY = 200       # Step 5 adequate-trade-count floor
RADEMACHER_B = 2000
RANDOM_SEED = 20260920
