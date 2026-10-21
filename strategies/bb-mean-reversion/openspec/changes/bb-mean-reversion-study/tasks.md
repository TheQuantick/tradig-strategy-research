## 1. Project setup

- [x] 1.1 Create `engine/`, `tests/`, `notebooks/` and the `outputs/` subfolders (`data-quality/`, `runs/`, `controls/`, `validation/`, `report/`) under `strategies/bb-mean-reversion/`, with a `pytest.ini` as in the Donchian folder. Verify that `pytest` runs from this folder and collects zero tests.
- [x] 1.2 Copy the Donchian engine modules into `engine/` and the tester tooling into `java/tester/` (design D1), recording the source commit (`donchian-freeze`) in `engine/README.md`. Verify that `git status` shows no change under `strategies/donchian-breakout-turtles/`.

## 2. Market data (spec `market-data`)

- [x] 2.1 Adapt `engine/quality.py` to all four timeframes and run the gate on all 96 files (12 pairs × 4 timeframes × bid/ask). Verify the "Known defect excused" and "New defect" scenarios on fixtures, and that `outputs/data-quality/` has one report per pair and timeframe. If any unexcused defect remains, stop and list it for the user before task 2.2.
- [x] 2.2 Adapt `engine/bars.py`: load one pair and timeframe, join bid and ask, apply the last-bar rule, and build the `m5_start/m5_end` ranges (identity on 5m, design D2). Verify the "Files of one timeframe are aligned", "Start of the files", "Missing file", "Last bar on 4h" and "Intrabar mapping" scenarios.
- [x] 2.3 Build the USD conversion arrays (V at the close, at the open and at rollovers, from the conversion pair's mid on the same timeframe). Verify the "JPY-quoted pair" scenario and one hand case each for CAD, CHF and GBP quotes.
- [x] 2.4 Adapt `engine/swaps.py` to charge each half separately (design D4), with each table's sha256 in the manifest. Verify the "Wednesday triple", "Fill at the rollover instant" and "Halves charged separately" scenarios.

## 3. Indicators (spec `indicators`)

- [x] 3.1 Implement the Bollinger Bands with the population standard deviation. Verify the "Matches the reference" scenario against TA-Lib `BBANDS` on all 12 pairs and 4 timeframes, and the "Sample standard deviation rejected" check.
- [x] 3.2 Implement Wilder ADX(14) and ATR(14) at `t`. Verify both "Matches the reference" scenarios (1e-9 from bar 300, all pairs and timeframes), the "Not span-based smoothing" check, and the "Per-timeframe ATR" scenario.
- [x] 3.3 Implement the lookahead assertion over the logged input indices. Verify the "Fill on the signal bar" and "Target from the current bar" scenarios: both fixture runs stop.

## 4. Simulation core (specs `signal-state-machine`, `position-management`)

- [x] 4.1 Rewrite `engine/core.py` in mode `RULE` (design D3): entry signals, sizing with the leverage cap and the 2,000-unit floor, the two halves, the fixed stop, E4 and E5. Verify the "Touch on the signal bar", "Close on the band is not inside", "Close on the middle band", "ADX exactly 25", "Trigger on the previous bar", "Mirror of the long", "ADX exactly 30", "ADX between the thresholds", "First E4 check", "Unfiltered entry", "Worked example on 1h", "Capped size on 5m" and "Size zero" scenarios.
- [x] 4.2 Add the moving targets and 5-minute intrabar resolution with its precedence and gap fills. Verify the "Bid high exactly at target 1", "Bid low exactly at the stop", "Stop after half A", "Target 2 reached with half A open", "Stop and target 1 in the same 5-minute bar", "Gap through the stop", "Middle band below the stop", "5-minute run resolves on itself", "Bar with no 5-minute bars" and "Open at the end" scenarios.
- [x] 4.3 Add re-entry after an exit and the no-reversal rule. Verify the "Re-entry at the close of the stop bar" and "No reversal" scenarios.
- [x] 4.4 Add the P&L, R, commission and swap accounting per half and per position. Verify the "Cost identity" (1e-9 USD), "Total commission" and "Conversion per quote currency" scenarios.
- [x] 4.5 Verify the "Toy series" scenario: the six toy bars of spec test 13 give exactly the expected fills, exits and R = +0.0356.

## 5. Per-pair runner and diagnostics (specs `signal-state-machine`, `study-decision`)

- [x] 5.1 Adapt `engine/run.py` to run F or U for one pair and timeframe and write the position, half, fill, target-level, skip and event logs plus the equity curve, with the commit, timeframe and parameters in the manifest. Verify the "Output provenance" and "Re-run" (byte-identical logs) scenarios on EURUSD 1h.
- [x] 5.2 Add the state-legality check over the transition log. Verify the "State legality over a full run" scenario on run F for all 12 pairs and 4 timeframes over the IS window only.
- [x] 5.3 Adapt `engine/diagnostics.py` to every Section 10 diagnostic plus the exit-outcome table (mean R and share of halves with R < 0 per exit reason). Verify on run U of EURUSD 1h over IS that each diagnostic has a value or a stated reason for being empty, and the "Losing target exits are visible" scenario.

## 6. Native JForex strategy (spec `jforex-validation`)

- [x] 6.1 Write `java/src/BbMeanReversionAdx.java` (design D8): feed indicators, two orders per position, the fixed stop, moving take-profits with the crossed-level close, sizing, `@Configurable` parameters and the structured console log. Verify the "Compiles alone" scenario.
- [x] 6.2 Run a headless smoke run on EURUSD 1h for 2019-01 → 2019-03, every tick, filter on. Verify the "Complete run" scenario, that the log has bars, signals, fills and target updates, and the "Target moved at the close", "Level already crossed" and "Stop unchanged after half A" scenarios from the log.
- [x] 6.3 Ask the user to load the same file in the JForex Historical Tester on the same window. Verify the "Manual run" scenario: the user confirms it runs unchanged and the event log matches the headless one.

## 7. Validation against Python (spec `jforex-validation`)

- [x] 7.1 Adapt `engine/jforex_grid.py` to rebuild 4h bars only (design D9). Verify bar parity of at least 99% against a 4h smoke-run log on EURUSD, with every mismatch listed.
- [x] 7.2 Adapt `engine/validate.py` to parse the new log, run the four parity checks per half (ADX against TA-Lib seeded k = 125–155 candles back and ATR k = 100–150, reporting k and the gap to full history), and report the 5-minute stop-first bias. Verify it on the 1h smoke run: it reports bars, indicators, signals and trades, and lists the first divergence if there is one.
- [x] 7.3 Run the 12 validation runs headless (EURUSD, USDJPY, EURGBP × 4 timeframes, on the windows in the spec, every tick, run F, sized from 50,000 USD with a 1,000,000 USD deposit). Verify that every log ends with `RUN_SUMMARY` and that the bar counts equal the Python run's (grid mode on 4h).
- [x] 7.4 Write `outputs/validation/report.md` with the four criteria per pair and timeframe, swaps and commission side by side, the take-profit timing and rejection counts, and the "Bias reported" scenario for 5m. Verify the "Parity pass" scenario per timeframe. If any criterion fails, verify instead that a deviations note explains it (the "Parity fail" scenario) before going on.

## 8. Controls (spec `study-decision`)

- [x] 8.1 Add modes `RANDOM` and `FORCED` to the core and adapt the run R driver: ADX < 25 gate, direction toward the middle band, `prange` over replays, spawned seeds (seed 20261024), and p_w calibrated on pilot replays (seed 20261025, design D5). Verify the "Same management", "Determinism" (run R), "Direction toward the middle band" and "Calibration" scenarios.
- [x] 8.2 Time one 5m pair × 100 replays, and one pair × 100 replays on each other timeframe. Verify that the projected full run R (12 pairs × 4 timeframes × 10,000) is under 2 hours. If not, stop and ask the user (design, risks).
- [x] 8.3 Implement the bootstrap p-value (seed 20261023) and the H2 bootstrap (seed 20261026). Verify the bootstrap "Determinism" and the "Interval touching zero" scenarios.

## 9. Freeze, full runs and decision (spec `study-decision`)

- [x] 9.1 Adapt `engine/decision.py`: windows, Holm over 48, the verdict and the robustness label. Verify the "Straddling position", "First OOS signal", "Too few positions", "Holm over 48", "Robustness label only" and "U is not a result" scenarios.
- [x] 9.2 Commit and tag `bb-mr-freeze` (specs, engine, strategy, validation report). Verify that the full-run driver refuses to start from a dirty tree and records the tag's commit.
- [ ] 9.3 Run F and U on all 12 pairs and 4 timeframes, then the bootstrap, run R and H2. Verify that every output records the freeze commit and seeds, and that the "Entry count" scenario holds (R's mean OOS entries within 5% of F's) for every pair and timeframe.
- [ ] 9.4 Produce the verdict table (LEAD / FAIL / INSUFFICIENT, with labels and H2, per pair and timeframe). Verify the "Complete diagnostics" scenario for 12 pairs × 4 timeframes × 2 runs × 2 windows.

## 10. Report

- [ ] 10.1 Build `notebooks/report.ipynb` (via `build_report.py`) and the written findings in `outputs/report/`. They cover the verdict table, the diagnostics with the exit-outcome table, the zero-cost counterfactual, the controls, the validation summary with the 5m stop-first bias, and the method notes (the three deviations from rev. 3: the run R calibration, the seeded-k ADX/ATR parity criterion, and sizing from the starting equity). Verify that the notebook runs top to bottom from the frozen outputs with no recomputation of results.
