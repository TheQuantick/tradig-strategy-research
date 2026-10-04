# Holdout run sheet: regime filter, 2014-09 → 2020-08

12 headless runs for the OpenSpec change `add-regime-filter-holdout` (TSR-9): EUR/USD, USD/JPY and GBP/USD × 4h and 1h × `regimeFilter` off and on, all R1 (`UNITS_ONLY`) with the middle-band exit, plus one regression run. Claude launches them one at a time through `tester/run.sh` and fills in the last three columns of the runs table as each run finishes. Results are not read until all 12 logs pass validation (design D6).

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
| mode                                                | **UNITS_ONLY** in every row                   |
| exitMode                                            | **MIDDLE_BAND** in every row                  |
| regimeFilter                                        | **false** in OFF rows, **true** in ON rows    |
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

- **Logs go to `outputs/messages-holdout/`**, the regression run's to `outputs/messages-holdout/regression/`.
- **Before each run:** `git status src/ tester/` is clean, `sha256sum src/BbTurtleBreakout.java` matches the build above, and no other `java … HeadlessRunner` process is running. Nothing is compiled into `tester/build/` while a run is going.
- **Header check before accepting a run:** `RUN_HEADER … mode=UNITS_ONLY riskPerN=0.01 fixedUnits=0 exitMode=MIDDLE_BAND regimeFilter=<false|true> instrument=<instrument> period=<period> accountCurrency=USD startingEquity=50000.0 accountEquity=0.0`, with no `TEST_RUN`; then `ACCOUNT_READY … accountEquity=50000.0`; `RUN_PARAMS … volWindow=500 volThreshold=0.6667 dailySma=50 atrPeriod=14`; the self-check line lists `volPct,trendSign`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS` (which includes `REGIME_AVAILABLE`), the runner printed `HEADLESS_DONE complete=true`, `RUN_SUMMARY rangeStart` is 2014-09-01 and `rangeEnd` is no later than 2020-08-31. OFF rows must have `regimeRejected=0`.
- **Order:** the regression run first; then rows 1–6 (OFF) before any of rows 7–12 (ON). Within each half, 4h before 1h.

## Regression run (before the grid, design D3)

The new build with `regimeFilter=false`, EUR/USD 4h R1 `MIDDLE_BAND` on TSR-7's window.

| Instrument | TF | regimeFilter | Log file (`outputs/messages-holdout/regression/…log`) | ASSERTIONS | (a) vs headless baseline `50967bd` | (b) vs TSR-7 row 10 (GUI) | 1.3 / 1.4 checks |
| ---------- | -- | ------------ | ------------------------------------------------------ | ---------- | ---------------------------------- | ------------------------- | ---------------- |
| EUR/USD    | 4h | false        | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/regression/EURUSD_FOUR_HOURS_UNITS_ONLY_regression_20261002_151324.log | PASS | **Identical**: 146/146 `POSITION_CLOSED`, every shared `RUN_SUMMARY` field | **Pass**: no differences in side, cause, units, N, unit size, commission or exit time; P&L differs only on position 146 (exit fill 1 pipette, the accepted difference) | Combined decision vs exploration: EUR/USD 4h 140/146 (96%); USD/JPY 4h 148/152 (97.4%), 1h 668/670 (99.7%, `volPct` median diff 0.000: 1h grids coincide), from the D7 in-sample logs. No daily bar ends after its signal close; no Sunday daily bar used; 23:00 1h bars use their own day, except Sunday 23:00 (Friday, by the Sunday merge) |

## Runs

| # | Instrument | TF | Run | mode | fixedUnits | Strategy instrument / period | Log file (`outputs/messages-holdout/…log`) | ASSERTIONS | Notes |
| - | ---------- | -- | --- | ---- | ---------- | ---------------------------- | ------------------------------------------ | ---------- | ----- |
| 1 | EUR/USD | 4h | **OFF** | UNITS_ONLY | 0 | EURUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/EURUSD_FOUR_HOURS_UNITS_ONLY_row1-OFF_20261003_161751.log | PASS | 1 position open at end (excluded, D5); first attempt stalled after a data connection reset at 12:34, restarted 16:17 |
| 2 | USD/JPY | 4h | **OFF** | UNITS_ONLY | 0 | USDJPY / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/USDJPY_FOUR_HOURS_UNITS_ONLY_row2-OFF_20261003_170619.log | PASS |  |
| 3 | GBP/USD | 4h | **OFF** | UNITS_ONLY | 0 | GBPUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/GBPUSD_FOUR_HOURS_UNITS_ONLY_row3-OFF_20261004_005617.log | PASS | 1 position open at end (excluded, D5); first attempt stalled after a connection reset at 00:36, watchdog restarted it at 00:56 |
| 4 | EUR/USD | 1h | **OFF** | UNITS_ONLY | 0 | EURUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/EURUSD_ONE_HOUR_UNITS_ONLY_row4-OFF_20261004_021819.log | PASS |  |
| 5 | USD/JPY | 1h | **OFF** | UNITS_ONLY | 0 | USDJPY / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/USDJPY_ONE_HOUR_UNITS_ONLY_row5-OFF_20261004_022657.log | PASS |  |
| 6 | GBP/USD | 1h | **OFF** | UNITS_ONLY | 0 | GBPUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/GBPUSD_ONE_HOUR_UNITS_ONLY_row6-OFF_20261004_023417.log | PASS |  |
| 7 | EUR/USD | 4h | **ON** | UNITS_ONLY | 0 | EURUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/EURUSD_FOUR_HOURS_UNITS_ONLY_row7-ON_20261004_024252.log | PASS | 1 position open at end (excluded, D5) |
| 8 | USD/JPY | 4h | **ON** | UNITS_ONLY | 0 | USDJPY / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/USDJPY_FOUR_HOURS_UNITS_ONLY_row8-ON_20261004_025153.log | PASS |  |
| 9 | GBP/USD | 4h | **ON** | UNITS_ONLY | 0 | GBPUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/GBPUSD_FOUR_HOURS_UNITS_ONLY_row9-ON_20261004_025836.log | PASS |  |
| 10 | EUR/USD | 1h | **ON** | UNITS_ONLY | 0 | EURUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/EURUSD_ONE_HOUR_UNITS_ONLY_row10-ON_20261004_030548.log | PASS |  |
| 11 | USD/JPY | 1h | **ON** | UNITS_ONLY | 0 | USDJPY / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/USDJPY_ONE_HOUR_UNITS_ONLY_row11-ON_20261004_031406.log | PASS |  |
| 12 | GBP/USD | 1h | **ON** | UNITS_ONLY | 0 | GBPUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/GBPUSD_ONE_HOUR_UNITS_ONLY_row12-ON_20261004_032118.log | PASS |  |

## Commands

| # | `tester/run.sh` command (run from `strategies/bb-breakout-turtles-jforex/`) |
| - | ---------------------------------------------------------------------------- |
| 1 | `tester/run.sh instrument=EURUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row1-OFF` |
| 2 | `tester/run.sh instrument=USDJPY period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row2-OFF` |
| 3 | `tester/run.sh instrument=GBPUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row3-OFF` |
| 4 | `tester/run.sh instrument=EURUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row4-OFF` |
| 5 | `tester/run.sh instrument=USDJPY period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row5-OFF` |
| 6 | `tester/run.sh instrument=GBPUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row6-OFF` |
| 7 | `tester/run.sh instrument=EURUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row7-ON` |
| 8 | `tester/run.sh instrument=USDJPY period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row8-ON` |
| 9 | `tester/run.sh instrument=GBPUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row9-ON` |
| 10 | `tester/run.sh instrument=EURUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row10-ON` |
| 11 | `tester/run.sh instrument=USDJPY period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row11-ON` |
| 12 | `tester/run.sh instrument=GBPUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout tag=row12-ON` |
