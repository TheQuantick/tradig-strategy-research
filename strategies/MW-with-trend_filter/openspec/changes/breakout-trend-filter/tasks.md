## 1. Project setup and engine copy


- [x] 1.1 Create `engine/`, `tests/`, `java/jforex/`, `java/tester/`, `notebooks/`, `outputs/` and `data/` under `strategies/MW-with-trend_filter/`, and verify that `pytest` runs from the project root, with zero tests collected.
- [x] 1.2 Copy `swings.py`, `setups.py`, `costs.py` and `tests/vectors/*` verbatim with `git show mw-s1-freeze:<path>`. Write `engine/PROVENANCE.md` with the tag, commit `68f9e78` and each file's sha256 at the tag. Verify that the hashes of the copied files equal those listed.
- [x] 1.3 Add a provenance test that re-hashes every verbatim file against `PROVENANCE.md`, and verify that it fails when one byte of `swings.py` is changed and passes once the change is reverted.
- [x] 1.4 Copy study 1's swap table files verbatim into `data/swaps/`, with their sha256 in `data/manifest.json`, and verify that `costs.SwapTable` loads USDJPY and returns the same total swap as study 1 for one known trade.

## 2. Market data (spec `market-data`)

- [x] 2.1 Convert study 1's 15m export (`/media/mchiuminatto/sdisk/dukascopy`, 22 CSVs) into 15m, 1h and 4h bar files, with 1h/4h aggregated on UTC boundaries from the valid 15m candles. Verify that the source hashes equal study 1's manifest and that 33 bar files are listed in the manifest.
- [x] 2.7 Check the aggregation against JForex's own 1h and 4h candles on a sample of pairs (headless `CandleExporter`, a window spanning a daylight-saving change), and verify that every price matches and the result, or a not-checked status with its reason, is recorded in the manifest for every pair.
- [x] 2.2 Write the converter (CSV → parquet per pair and timeframe) and the adapted `bars.py` (loads per-timeframe bars, drops invalid bars, logs weekday ones, keeps `NY` and `sha256`). Verify with tests for the "Complete export", "Other bar sources rejected", "Weekend flat bar" and "Weekday bar with no ticks" scenarios.
- [x] 2.3 Adapt `quality.py` to per-timeframe bars, and verify that a crossed-quote fixture fails the check with the pair, timeframe and bar time named.
- [x] 2.4 Run the data-quality checks on all 33 pair and timeframe series, and verify that `outputs/data-quality/` has one report per series, with every failure resolved or recorded.
- [x] 2.5 Implement position size (floor to 1,000 units, conversion pair at the signal bar), and verify with the "EUR-base pair" scenario (92,000 units).
- [x] 2.6 Verify the rollover rule on UTC bars with tests for the "Rollover on UTC bars" and "Entry at the rollover time" scenarios.

## 3. Detector regression (spec `swing-pattern-detection`)

- [x] 3.1 Run study 1's copied test vectors against the copied detector on synthetic bars, and verify that every turning point and setup matches the vector's expected output.
- [x] 3.2 Add vectors for the "Tolerance boundary" and "Breakout on the 60th bar" scenarios, and verify that they pass.

## 4. Trade execution (spec `trade-execution`)

- [x] 4.1 Implement the indicators (SMA20, SMA50, Wilder ATR14, MA gap) on valid bid bars, and verify the "Gap value" scenario and an ATR seed test against a hand computation.
- [x] 4.2 Implement `execution.py` with the step order of design D2 and the filter modes `none`, `trend` and `trend+gap` (design D3). Verify with tests for the "Trend agrees", "Trend disagrees", "Equal averages", "Gap at the cut-off" and "Gap below the cut-off" scenarios.
- [x] 4.3 Verify the exits and position rules with tests for the "Gap through the stop", "Stop exactly touched", "Time stop", "Setup during a trade", "Reversal at one open", "Trend flips during a trade" and "Warm-up breakout" scenarios.
- [x] 4.4 Implement the always-in swing-following benchmark (adapted `s3.py`, UTC start), and verify that the unfiltered rule opens a trade on a breakout the trend filter rejected.
- [x] 4.5 Implement the trade log (every breakout outcome, the gap at every breakout, exit reason, fills, g, swaps, r), and verify that `g − r` = 0.000036 − Σ s within 1e-12 for every trade of a USDJPY run.
- [x] 4.6 Implement the look-ahead assertion, and verify that a fixture with the entry bar equal to the signal bar stops the run.

## 5. Native JForex strategy (spec `reference-validation`)

- [x] 5.1 Write `java/jforex/MwBreakoutTrend.java` as a single module (design D6), and verify that it compiles alone against the JForex jars.
- [x] 5.2 Add `java/tester/run-breakout-trend.sh` (headless, ALL_TICKS), and verify a smoke run on USDJPY 1h for one month that writes an event log with turning points, breakouts and trades.
- [x] 5.3 Start the same compiled strategy in the JForex platform on USDJPY 1h, and verify that it runs without code changes and logs the same events as the headless run for the same period.

## 6. Validation on USDJPY (spec `reference-validation`)

- [x] 6.1 Add the new shared vectors (trend accept and reject, equal averages, gap reject, gap equal to the cut-off, same-bar reversal, triple-swap rollover), and verify that the Python engine reproduces each one exactly.
- [x] 6.2 Choose the USDJPY sample by the design's rule, and verify that it contains every required edge case on 15m, 1h and 4h.
- [x] 6.3 Run Python and JForex on the sample, gap off and on (with a fixed test `min_gap`), and compare. Verify the same breakouts, trades, bars and reasons, bar-model fills within 0.1 pip, and g within 1e-8. Any near-tie must be logged as allowed.
- [x] 6.4 Write the tick-fill report (real vs bar-model g, tester vs table swaps) to `outputs/validation/`, and verify that it covers each timeframe in the sample.

## 7. Calibration and freeze (specs `gap-calibration`, `decision`)

- [x] 7.1 Implement the IS/OOS split and the type 7 percentile, and verify the "Trade straddling the split", "Entry exactly at the split", "Interpolated value" and "Between two values" scenarios.
- [x] 7.2 Run the gap-off version on all pairs and timeframes, writing only IS gaps and trade counts (design D5). Verify that no OOS metric file exists afterwards.
- [x] 7.3 Write `min_gap.json` with the pair, timeframe, n and warnings, and verify that every pair and timeframe with n < 93 carries a warning.
- [x] 7.4 Record the freeze commit (specs, engine, swap table, `min_gap.json`, validation evidence), and verify that the OOS run refuses to start from a dirty tree ("Dirty tree" scenario).

## 8. OOS run, controls and decision (spec `decision`)

- [x] 8.1 Run the unfiltered, gap-off and gap-on versions on all pairs and timeframes from the freeze commit, and verify that every output records the commit.
- [x] 8.2 Implement the random-direction control (seed 20261015, overlap skip), and verify the "Overlap skipped" and "Determinism" scenarios.
- [x] 8.3 Implement the random-filter control (seed 20261016, pools from the unfiltered and gap-off OOS trades), and verify the "Pool larger than K" and "K above the pool size" scenarios and the count of trades outside the pool.
- [x] 8.4 Implement the member p-value, the Holm step per pair and the pass rule, and verify the "Step-down stops", "Positive p-value but negative mean" and "Too few trades" scenarios.

## 9. Report

- [x] 9.1 Build the report notebook: per pair and member results, labels (pass/lead, fail, `INSUFFICIENT`), diagnostics, benchmarks and the gap-off full-window extra section. Verify that it renders from the outputs without recomputing any trade.
- [x] 9.2 Write `docs/findings.md` in plain language: exploratory status, the 43% chance of a false pass, the 4h power caveat and every deviation. Verify that each member's numbers in it match the report.

