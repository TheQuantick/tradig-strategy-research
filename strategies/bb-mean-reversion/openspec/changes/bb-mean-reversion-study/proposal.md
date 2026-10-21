## Why

The Bollinger Band mean-reversion idea is now a complete model specification: `docs/bb-mean-reversion-adx-spec.md`, rev. 3. The originator settled every item in its ambiguity register on 2026-10-20, so no questions are open. It describes a textbook band "re-entry" fade with a range filter:

- buy when a bar closes back inside the lower Bollinger Band (BB(20, 2), a 20-bar average ± 2 standard deviations) after touching it, and sell short on the mirror image at the upper band;
- only while ADX(14), a 0–100 measure of trend strength, is below 25;
- half the position closes at the middle band, the other half at the opposite band;
- a fixed stop 1.5 ATR(14) from entry (ATR is how much price normally moves per bar), and an exit of everything when ADX rises above 30.

Nothing has been built yet. This change builds the study: a Python research pipeline that gives the pre-registered verdict on 12 FX pairs and 4 timeframes (48 trials), and one native JForex strategy that is validated against it and can also be run by hand.

## What Changes

- New Python research pipeline under `strategies/bb-mean-reversion/`, run on the `data/raw` Dukascopy bid/ask bars for the 12 pairs on 5-minute, 15-minute, 1-hour and 4-hour bars. Each timeframe is a separate, complete run with its own indicators. Trading rules, from entry to exit:
  - **Entry:** at the close of bar `t`, with ADX[t] < 25, the close is back inside the band and on the near side of the middle band, and the band was touched on `t` or closed through on `t-1`. The fill is at the open of `t+1`.
  - **Sizing:** 1% of the starting 50,000 USD at the stop, capped at 20× that equity, rounded down to 2,000 units (two equal halves of 1,000-unit multiples). The size does not compound (user decision, 2026-10-20: compounding ruined every 5m and 15m account within IS).
  - **Exits:** a fixed stop 1.5 ATR from the fill (E1); half A at the middle band (E2); half B at the opposite band (E3); everything at the next open when ADX > 30 (E4); end of data (E5). Target levels come from the last closed bar.
  - **Intrabar order:** stops and targets are resolved on 5-minute bars, stop first. On the 5-minute run each bar is its own single step.
- Costs as in the spec:
  - spread through the bid/ask fills;
  - commission 0.0035% of notional per fill;
  - swaps from the reconstructed tables. Eleven pairs read the M/W trend-filter tables and GBPJPY reads the Donchian study's table, all read-only.
- Three research runs per pair and timeframe, each one continuous run from bar 300 to the last bar used:
  - **F:** the model as specified, and the only run that can give a verdict;
  - **U:** the same with both ADX rules off, a control used for H2 (does the ADX filter pick better entries?);
  - **R:** a random-entry control, 10,000 replays, entering toward the middle band at random FLAT closes with ADX < 25 and managed exactly like F. Its entry probability is calibrated on pilot replays so that the replays enter as often as run F (user decision, 2026-10-20, as in the Donchian study).
- Pre-registered decision, on OOS positions only (OOS = 2022-08-01 → the last bar used). Per pair and timeframe, the verdict is LEAD, FAIL or INSUFFICIENT:
  - a LEAD needs at least 100 OOS positions, a net mean R above 0, and a one-sided bootstrap p-value below 0.05 after Holm adjustment over the 48 trials;
  - the random-entry control then labels a LEAD as *robust* or *timing not confirmed*;
  - H2 is reported from run U with a bootstrap 95% interval.
- Every diagnostic listed in spec Section 10, per pair, timeframe, run and window. Two additions agreed on 2026-10-20 (user decision):
  - for every exit reason, the mean R and the share of halves with R < 0, because a moving target can close a half at a loss;
  - a synthetic test where a long's middle band has fallen below its stop, which must close half A at the bar's open.
- New native JForex strategy `java/src/BbMeanReversionAdx.java`, driven by `onBar` and feed-based `IIndicators`, with no candle arrays of its own. It runs through a copy of the Donchian headless tester in `java/tester/` and by hand in the JForex Historical Tester.
- Validation of JForex against Python on EURUSD, USDJPY and EURGBP on all four timeframes (12 runs, inside IS), with the spec's parity criteria for bars, indicators, signals and trades. On 4h the Python pipeline runs in a "JForex-grid mode" that rebuilds 4h bars on 00:00 UTC boundaries.
- A results report (notebook plus written findings) with the verdict per pair and timeframe.

## Capabilities

### New Capabilities

- `market-data`: loading the `data/raw` bid/ask bars on the four timeframes and the 5-minute intrabar bars; the data-quality gate with its known-defect exceptions (including the 5-minute and 15-minute files, never gated before); the warm-up and last-bar rules; 5-minute membership; conversion to USD; the swap tables and the rollover clock.
- `indicators`: Bollinger Bands with the population standard deviation, Wilder ADX(14) and ATR(14) as in TA-Lib, all on the traded timeframe and including the signal bar; ATR frozen at entry; the lookahead assertion.
- `signal-state-machine`: the long and short band re-entry signals with their equality rules, the ADX filter, the E4 exit, re-entry after an exit, and the legal state transitions.
- `position-management`: sizing with the leverage cap and the 2,000-unit floor, the two halves, the fixed stop, the moving targets, 5-minute intrabar resolution and its precedence, fills, end of data, and cost accounting.
- `study-decision`: the IS/OOS windows, runs F, U and R, the calibrated random-entry control, the bootstrap test, Holm over 48, the verdict and its label, H2, and the diagnostics.
- `jforex-validation`: the native `BbMeanReversionAdx` strategy, its orders and logs, the Python JForex-grid mode for 4h, the 12 validation runs, and the parity criteria.

### Modified Capabilities

None. This project has no existing specs.

## Impact

- New code only, all under `strategies/bb-mean-reversion/`: `engine/`, `tests/`, `java/src/BbMeanReversionAdx.java`, `java/tester/` (copied), `notebooks/`, `outputs/`.
- Read-only inputs from elsewhere in the repository:
  - `data/raw/` bars (5 Mins, 15 Mins, Hourly, 4 Hours);
  - `strategies/MW-with-trend_filter/data/swaps/*.parquet` (11 pairs) and `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet`;
  - `strategies/bb-breakout-standard/docs/raw-data-*.csv` (known data defects);
  - `strategies/donchian-breakout-turtles/engine/` and `java/tester/`, copied as a starting point.
  None of these is modified. The Donchian study stays frozen under its tag, and the FX strategies in other folders are not touched.
- Python dependencies: `numba`, `TA-Lib` and `pytest` are already installed and in `pyproject.toml`. Nothing new is needed.
- JForex: one new strategy class, run with the copied headless runner and the demo account credentials.
- Compute: run R on the 5-minute timeframe is about 10¹¹ bar steps. It is sized by a timing test before the full run.
