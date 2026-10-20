## Why

The Donchian breakout idea is now a complete model specification. That is `docs/donchian-breakout-spec.md`, rev. 5, with every item in its ambiguity register settled by the originator on 2026-10-19. It describes Turtle System 1 with two extra entry filters:

- an ADX(14) gate, meaning trend strength above 20;
- a 55-bar midpoint bias, meaning the close must sit on the trade's side of the 55-bar channel middle.

Positions are managed with Turtle sizing, pyramiding (adding to winners) and 2N stops. Nothing has been built yet. This change builds the study: a Python research pipeline that gives the pre-registered verdict on 12 FX pairs, and one native JForex strategy that is validated against it and can also be run by hand.

## What Changes

- New Python research pipeline under `strategies/donchian-breakout-turtles/`, run on the `data/raw` 4h, daily and 5-minute Dukascopy bars for the 12 pairs. Trading rules:
  - **Entry:** a close beyond the 20-bar channel, filtered by ADX(14) > 20 at `t-1` and by the 55-bar midpoint.
  - **Skip rule:** Turtle skip-after-winner, with shadow trades (skipped breakouts tracked on paper) and the 55-bar failsafe entry.
  - **Sizing:** 1% of equity per 1N per Unit. N is the 20-day Wilder ATR on daily bars, frozen at entry.
  - **Adds and stops:** one more Unit every ½N up to 4 Units. All Units share a stop 2N from the last fill.
  - **Exit:** a close beyond the opposite 10-bar channel, filled at the next open.
  - **Intrabar order:** stops and adds inside a 4h bar are resolved on 5-minute bars, stop before add.
- Costs as in the spec:
  - spread through the bid/ask fills;
  - commission 0.0035% of notional per fill;
  - swaps from the reconstructed tables. Eleven pairs read the M/W trend-filter tables (read-only). GBPJPY uses this folder's table.
- Three research runs per pair over one continuous 2014-11-10 → 2026-09-01 run:
  - **F:** the model as specified, and the only run that can give a verdict;
  - **U:** the same run with the filters off, a control used for H2 (does a breakout that passes the filters do better than one that fails them?);
  - **R:** a random-entry control, 10,000 replays, with the same management on random entry bars.
- Pre-registered decision, on OOS positions only (OOS = 2022-08-01 → 2026-09-01). Per pair, the verdict is LEAD, FAIL or INSUFFICIENT:
  - a LEAD needs at least 30 OOS positions, a net mean R above 0, and a random-direction p-value below 0.05 after Holm adjustment over the 12 pairs;
  - the random-entry control then labels a LEAD as *robust* or *timing not confirmed*;
  - H2 is reported from run U with a bootstrap 95% interval.
- Every diagnostic listed in spec Section 10, per pair, run and window.
- New native JForex strategy `java/src/DonchianTurtle.java`, driven by `onBar`/`onTick` and feed-based `IIndicators`, with no candle arrays of its own. It runs through this folder's headless tester (`java/tester/run.sh`) and by hand in the JForex Historical Tester.
- Validation of JForex against Python in a "JForex-grid mode" of the Python pipeline. This mode rebuilds 4h bars on 00:00 UTC boundaries from the 5-minute bars. It is checked on EURUSD, USDJPY and EURGBP over 2019–2021 (inside IS), with the spec's parity criteria for bars, indicators, signals and trades.
- A results report (notebook plus written findings) with the verdict per pair.

## Capabilities

### New Capabilities

- `market-data`: loading the `data/raw` 4h, daily and 5-minute bid/ask bars; the data-quality gate with its known-defect exceptions; the warm-up and last-bar rules; conversion to USD; the swap tables and the rollover clock.
- `indicators`: the Donchian channels (20, 10 and 55 bars, ending at `t-1`), the 55-bar midpoint, Wilder ADX(14) as in TA-Lib, and N from the last 150 completed daily bars.
- `signal-state-machine`: filtered and failsafe breakouts, skip-after-winner, shadow trades, `lastWinner` updates, the E2 channel exit and the legal state transitions.
- `position-management`: Unit sizing, drawdown scaling, the leverage cap, pyramiding, Turtle stops, 5-minute intrabar resolution, fills, end of data, and cost accounting.
- `study-decision`: the IS/OOS windows, runs F, U and R, the random-direction and random-entry controls, Holm over 12, the verdict and its label, H2, and the diagnostics.
- `jforex-validation`: the native `DonchianTurtle` strategy, its logs, the Python JForex-grid mode, and the parity criteria.

### Modified Capabilities

None. This project has no existing specs.

## Impact

- New code only, all under `strategies/donchian-breakout-turtles/`: `engine/`, `tests/`, `java/src/DonchianTurtle.java`, `notebooks/`, `outputs/`. The existing `java/tester/` tooling and `SwapProbe.java` are reused as they are.
- Read-only inputs from elsewhere in the repository:
  - `data/raw/` bars;
  - `strategies/MW-with-trend_filter/data/swaps/*.parquet` (11 pairs);
  - `strategies/bb-breakout-standard/docs/raw-data-*.csv` (known data defects);
  - the Turtle module spec in `strategies/bb-breakout-turtles-jforex/docs/`.
  None of these is modified. The FX strategies in other folders are not touched.
- New Python dependencies: `numba` (needed for the 10,000 random-entry replays at 5-minute resolution) and a reference ADX for the parity test (`TA-Lib`). Neither is installed today.
- JForex: one new strategy class, run with the existing headless runner and the demo account credentials.
