## 1. Project setup

- [x] 1.1 Create `engine/`, `tests/`, `notebooks/` and the `outputs/` subfolders (`data-quality/`, `runs/`, `controls/`, `validation/`, `report/`) under `strategies/donchian-breakout-turtles/`. Verify that `pytest` runs from this folder and collects zero tests.
- [x] 1.2 Add `numba`, `TA-Lib` and `pytest` to the repository's `pyproject.toml` (design D10) and install them. Verify that `python -c "import numba, talib"` succeeds. If the TA-Lib wheel will not install, record the fallback reference in `engine/README.md`.

## 2. Market data (spec `market-data`)

- [x] 2.1 Implement `engine/bars.py`. It loads the 4h, daily and 5-minute bid/ask files for one pair, joins bid and ask on exact timestamps, drops the last 4h row, and builds the daily close times and the 5m→4h index ranges. Verify with tests for the "4h files are aligned", "Missing file", "Last bar" and "Friday daily bar" scenarios.
- [x] 2.2 Implement `engine/quality.py` with the four checks and the exact-match exceptions from the two defect CSVs. Verify with the "Known defect excused" and "New defect" scenarios on fixtures.
- [x] 2.3 Run the quality gate on all 12 pairs (60 files). Verify that `outputs/data-quality/` has one report per pair, that no unexcused defect remains, and that the five flat or zero-volume 4h bars are listed.
- [x] 2.4 Implement the USD conversion arrays (`V` at the close, at the open and at rollovers, from the conversion pair's mid). Verify the "JPY-quoted pair" scenario and one hand case each for CAD, CHF and GBP quotes.
- [x] 2.5 Implement `engine/swaps.py` (design D4: per-rollover USD per unit, by side, with cumulative sums and the `fill < R ≤ exit` rule), reading the 11 M/W tables and this folder's GBPJPY table, with each table's sha256 in the run manifest. Verify the "Wednesday triple" and "Fill at the rollover instant" scenarios, and that one EURUSD Unit's pips equal `MW-with-trend_filter`'s `costs.SwapTable.total`.

## 3. Indicators (spec `indicators`)

- [x] 3.1 Implement the channels (`HH/LL` 10, 20, 55, `MID55`) with `shift(1)`. Verify the "Signal bar excluded" scenario and the 100-random-bar hand recomputation.
- [x] 3.2 Implement Wilder ADX(14). Verify the "Matches the reference" scenario (within 1e-9 from bar 300, on all 12 pairs) and the "Not span-based smoothing" check.
- [x] 3.3 Implement N per daily index over the 150-bar window, and the `didx[t]` lookup of the last daily bar closed at or before the open of `t`. Verify the "Toy series" (1e-12) and "Daily bar still open" scenarios.
- [x] 3.4 Implement the lookahead assertion over the logged input indices. Verify the "Fill on the signal bar" scenario: the fixture run stops.

## 4. Simulation core (specs `signal-state-machine`, `position-management`)

- [x] 4.1 Write `engine/core.py` as the numba event loop in mode `RULE` (design D3). It covers breakouts, failsafes, the E2 exit, E3, sizing with drawdown scaling and the leverage cap, and the fixed-size output arrays. Verify the "Worked example" (U = 64,000), "Step boundary", "Just below the step", "Equality is no breakout", "Equality is no failsafe", "Equality does not exit", "No reversal", "Filter turns off" and "Open at the end" scenarios.
- [x] 4.2 Add pyramiding, the shared stop and 5-minute intrabar resolution, with the 4h fallback and the add re-arm after a cap rejection. Verify the "Turtle ladder", "Add filled above its level", "Stop and add on the same bar", "Bid low exactly at the stop", "Ask high exactly at the add level", "Gap through the stop" and "Add rejected and re-armed" scenarios.
- [x] 4.3 Add skip-after-winner, shadows and the `lastWinner` updates. Verify the "First breakout taken", "Breakout after a winner", "Skipped bar is also a failsafe", "Failsafe while a shadow is open", "Sizing skip", "Shadow stopped", "Breakout at the shadow's exit close", "Failsafe at the shadow's exit close" and "Net loser, gross winner" scenarios, and the full scripted sequence (a)–(g).
- [x] 4.4 Add the P&L, R, commission and swap accounting per Unit and per position. Verify the "Cost identity" (1e-9 USD), "Total commission" and "Conversion per quote currency" scenarios.
- [x] 4.5 Verify the "Toy replay" scenario: the 7-bar toy of spec test 15 gives exactly the expected fills, stops, R and the short entry.

## 5. Per-pair runner and diagnostics (specs `signal-state-machine`, `study-decision`)

- [x] 5.1 Write `engine/run.py`. It runs F or U for one pair and writes the position, unit, fill, shadow, skip and event logs plus the equity curve, with the commit and parameters in the manifest. Verify the "Output provenance" and "Re-run" (byte-identical logs) scenarios on EURUSD.
- [x] 5.2 Add the state-legality check over the transition log. Verify the "State legality over a full run" scenario on run F for all 12 pairs over the IS window only.
- [x] 5.3 Write `engine/diagnostics.py` with every Section 10 diagnostic. Verify on a run U of EURUSD over IS that each diagnostic has a value or a stated reason for being empty.

## 6. Native JForex strategy (spec `jforex-validation`)

- [x] 6.1 Write `java/src/DonchianTurtle.java` (design D8): feed indicators, N from `getBars`, Unit sizing, adds in `onTick`, SL updates on every Unit, shadows, `lastWinner`, `@Configurable` parameters and the structured console log. Verify the "Compiles alone" scenario.
- [x] 6.2 Run a headless smoke run on EURUSD 4h for 2019-01 → 2019-03, every tick, filters on. Verify the "Complete run" scenario (header first, `RUN_SUMMARY` last), and that the log has bars, daily windows, signals and fills.
- [x] 6.3 Ask the user to load the same file in the JForex Historical Tester on the same window. Verify the "Manual run" scenario: the user confirms it runs unchanged and the event log matches the headless one.

## 7. Validation against Python (spec `jforex-validation`)

- [x] 7.1 Write `engine/jforex_grid.py` (4h from 5-minute bars on 00:00 UTC boundaries, daily bars on the boundary read from the JForex log, design D9). Verify bar parity of at least 99% against the smoke-run log, with every mismatch listed. This also settles the design's open question.
- [x] 7.2 Write `engine/validate.py` to parse the JForex log and run the four parity checks in order. Verify it on the smoke run: it reports bars, indicators, signals and trades, and lists the first divergence if there is one.
- [x] 7.3 Run the three validation runs headless (EURUSD, USDJPY, EURGBP, 2019-01-01 → 2021-12-31, every tick, run F, 50,000 USD). Verify that every log ends with `RUN_SUMMARY` and that the 4h bar counts equal grid mode's.
- [x] 7.4 Write `outputs/validation/report.md` with the four criteria per pair, plus swaps and commission side by side. Verify the "Parity pass" scenario. If any criterion fails, verify instead that a deviations note explains it (the "Parity fail" scenario) before going on.

## 8. Controls (spec `study-decision`)

- [x] 8.1 Implement the random-direction flips (design D6, seed 20261019). Verify the "Determinism" and "Swaps follow the flipped side" scenarios.
- [x] 8.2 Add modes `RANDOM` and `FORCED` to the core, and the run R driver with `prange` over replays and spawned seeds (seed 20261020), with p_w calibrated on pilot replays (seed 20261022, design D5). Verify the "Same management" scenario (forced F entries reproduce run F exactly), the "Determinism" scenario for run R, and the "Calibration" scenario.
- [x] 8.3 Time one pair × 100 replays. Verify that the projected full run R (12 × 10,000) is under 2 hours. If not, stop and ask the user (design, risks).
- [x] 8.4 Implement the H2 bootstrap (seed 20261021). Verify the "Interval touching zero" scenario.

## 9. Freeze, full runs and decision (spec `study-decision`)

- [x] 9.1 Implement `engine/decision.py`: windows, Holm over 12, the verdict and the robustness label. Verify the "Straddling position", "First OOS signal", "Too few positions", "Significant but negative", "Robustness label only" and "U is not a result" scenarios.
- [x] 9.2 Commit and tag `donchian-freeze` (specs, engine, strategy, validation report). Verify that the full-run driver refuses to start from a dirty tree and records the tag's commit.
- [x] 9.3 Run F and U on all 12 pairs, then the flips, run R and the bootstrap. Verify that every output records the freeze commit and seeds, and that the "Entry count" scenario holds (R's mean OOS entries within 5% of F's) for every pair.
- [x] 9.4 Produce the verdict table (LEAD / FAIL / INSUFFICIENT, with labels and H2 per pair). Verify the "Complete diagnostics" scenario for 12 pairs × 2 runs × 2 windows.

## 10. Report

- [x] 10.1 Build `notebooks/report.ipynb` (via `build_report.py`) and the written findings in `outputs/report/`. They cover the verdict table, the diagnostics, the controls, the validation summary, the D6 approximation size and the idea's own performance table for comparison only. Verify that the notebook runs top to bottom from the frozen outputs with no recomputation of results.
