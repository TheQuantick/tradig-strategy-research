# Holdout run sheet: regime filter with pyramiding (FULL), 2014-09 → 2020-08

6 headless runs for the OpenSpec change `add-regime-filter-holdout-full`: EUR/USD, USD/JPY and GBP/USD × 4h and 1h, all `mode=FULL` (R2, pyramiding on) with the middle-band exit and `regimeFilter=true`, plus one regression run. Settings are TSR-9's (`docs/run-sheet-holdout.md`) except `mode`. Claude launches them one at a time with `HOLDOUT_SHEET=docs/run-sheet-holdout-full.md HOLDOUT_OUT=outputs/messages-holdout-full tester/run-holdout.sh` under `tester/holdout-watchdog.sh`, and fills in the last three columns of the runs table as each run finishes. Results are not read until all 6 logs pass validation (design D1).

## Fixed for every run (do not change between runs)

| Tester setting      | Value                                                                                   |
| ------------------- | --------------------------------------------------------------------------------------- |
| Date range          | **2014-09-01 00:00 → 2020-08-31 23:59** (regression run: TSR-7's 2020-09-01 → 2026-09-22) |
| Engine              | Headless JForex tester (`tester/run.sh` → `HeadlessRunner`), demo login                 |
| Data / tick mode    | Every tick (`ALL_TICKS`)                                                                |
| Account currency    | USD                                                                                     |
| Initial deposit     | 50,000 (`deposit=50000`)                                                                |
| Leverage            | 1:30 (`leverage=30`; the strategy's 20x cap applies)                                    |
| Commission / spread | Engine defaults (equal to the GUI's in the accepted 2026-10-02 regression)              |


| Strategy parameter                                  | Value                                         |
| --------------------------------------------------- | --------------------------------------------- |
| mode                                                | **FULL** in every row                         |
| exitMode                                            | **MIDDLE_BAND** in every row                  |
| regimeFilter                                        | **true** in every row (regression run: false) |
| riskPerN                                            | 0.01                                          |
| fixedUnits                                          | 0                                             |
| startingEquity                                      | 50000                                         |
| stopNTest                                           | 2.0                                           |
| traceEveryBar / dumpSqueezeWindow / dumpDailyWindow | false (the runner sets them)                  |


| Strategy build | Value                                                                                         |
| -------------- | --------------------------------------------------------------------------------------------- |
| Source         | `src/BbTurtleBreakout.java` at commit `876bbe1`; `tester/run.sh` compiles it at the start of each run |
| sha256         | `c52ff11ec5e13f555f85cee3eef1f65b45f3b27790cf8bc1c21eeff198e1b5a9`                            |

## Per-run rules

- **Logs go to `outputs/messages-holdout-full/`**, the regression run's to `outputs/messages-holdout-full/regression/`.
- **Before each run:** `git status src/ tester/` is clean, `sha256sum src/BbTurtleBreakout.java` matches the build above, and no other `java … HeadlessRunner` process is running. Nothing is compiled into `tester/build/` while a run is going.
- **Header check before accepting a run:** `RUN_HEADER … mode=FULL riskPerN=0.01 fixedUnits=0 exitMode=MIDDLE_BAND regimeFilter=true instrument=<instrument> period=<period> accountCurrency=USD startingEquity=50000.0 accountEquity=0.0`, with no `TEST_RUN`; then `ACCOUNT_READY … accountEquity=50000.0`; `RUN_PARAMS … volWindow=500 volThreshold=0.6667 dailySma=50 atrPeriod=14`; the self-check line lists `volPct,trendSign`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS` (which includes `REGIME_AVAILABLE` and `FULL_FILL`), the runner printed `HEADLESS_DONE complete=true`, `RUN_SUMMARY rangeStart` is 2014-09-01 and `rangeEnd` is no later than 2020-08-31, and `regimeRejected` equals the number of `REGIME` lines with `pass=false`. Adds skipped by the leverage cap (`skipLeverage`) are allowed and reported in findings.
- **Order:** the regression run first; then rows 1–6, 4h before 1h.

## Regression run (before the grid, design D2)

The build with `mode=FULL`, `regimeFilter=false`, EUR/USD 4h `MIDDLE_BAND` on TSR-7's window, against TSR-7 row 12 (GUI R2, `outputs/messages/BbTurtleBreakout_30092026_223212.csv`).

| Instrument | TF | regimeFilter | Log file (`outputs/messages-holdout-full/regression/…log`) | ASSERTIONS | vs TSR-7 row 12 (GUI): identical fields | vs TSR-7 row 12: P&L differences |
| ---------- | -- | ------------ | ----------------------------------------------------------- | ---------- | --------------------------------------- | -------------------------------- |
| EUR/USD    | 4h | false        | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/regression/EURUSD_FOUR_HOURS_FULL_regression_20261004_070329.log | PASS | **Pass**: 146/146 positions with identical side, cause, Unit count, N, Unit size, commission, entry and exit time; all 132 `ADD_FILL` identical in tick time and price, all 132 `STOP_MOVED` identical; `addsFilled` 132, `addsSubmitted` 132, `fullPyramids` 22, `stopMoves` 132 on both | Position 146 only: exit fill 1.15967 vs 1.15966 on all 3 Units (1 pipette, the difference accepted in TSR-9's R1 regression), net 319.30 vs 320.86 USD |

## Runs

| # | Instrument | TF | Run | mode | fixedUnits | Strategy instrument / period | Log file (`outputs/messages-holdout-full/…log`) | ASSERTIONS | Notes |
| - | ---------- | -- | --- | ---- | ---------- | ---------------------------- | ----------------------------------------------- | ---------- | ----- |
| 1 | EUR/USD | 4h | **ON** | FULL | 0 | EURUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/EURUSD_FOUR_HOURS_FULL_row1-ON_20261004_071222.log | PASS | 1 position open at end (excluded, D3) |
| 2 | USD/JPY | 4h | **ON** | FULL | 0 | USDJPY / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/USDJPY_FOUR_HOURS_FULL_row2-ON_20261004_072048.log | PASS |  |
| 3 | GBP/USD | 4h | **ON** | FULL | 0 | GBPUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/GBPUSD_FOUR_HOURS_FULL_row3-ON_20261004_072815.log | PASS |  |
| 4 | EUR/USD | 1h | **ON** | FULL | 0 | EURUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/EURUSD_ONE_HOUR_FULL_row4-ON_20261004_073702.log | PASS |  |
| 5 | USD/JPY | 1h | **ON** | FULL | 0 | USDJPY / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/USDJPY_ONE_HOUR_FULL_row5-ON_20261004_080733.log | PASS | first attempt stalled after a data connection reset at 07:47, watchdog restarted it at 08:07 |
| 6 | GBP/USD | 1h | **ON** | FULL | 0 | GBPUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/GBPUSD_ONE_HOUR_FULL_row6-ON_20261004_081510.log | PASS |  |

## Commands

| # | `tester/run.sh` command (run from `strategies/bb-breakout-turtles-jforex/`) |
| - | ---------------------------------------------------------------------------- |
| 1 | `tester/run.sh instrument=EURUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-full tag=row1-ON` |
| 2 | `tester/run.sh instrument=USDJPY period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-full tag=row2-ON` |
| 3 | `tester/run.sh instrument=GBPUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-full tag=row3-ON` |
| 4 | `tester/run.sh instrument=EURUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-full tag=row4-ON` |
| 5 | `tester/run.sh instrument=USDJPY period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-full tag=row5-ON` |
| 6 | `tester/run.sh instrument=GBPUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-full tag=row6-ON` |
