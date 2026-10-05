# Holdout run sheet: regime filter on new pairs, 2014-09 → 2020-08

24 headless runs for the OpenSpec change `add-regime-filter-holdout-new-pairs`: AUD/USD, NZD/USD and USD/CAD × 4h and 1h × `regimeFilter` off/on × `mode` `UNITS_ONLY` (R1) / `FULL`, all with the middle-band exit, plus three smoke runs outside the holdout. Settings are TSR-9's (`docs/run-sheet-holdout.md`). Claude launches them one at a time with `HOLDOUT_SHEET=docs/run-sheet-holdout-new-pairs.md HOLDOUT_OUT=outputs/messages-holdout-new-pairs tester/run-holdout.sh` under `tester/holdout-watchdog.sh`, and fills in the last three columns of the runs table as each run finishes. Results are not read until all 24 logs pass validation (design D1).

## Fixed for every run (do not change between runs)

| Tester setting      | Value                                                                                   |
| ------------------- | --------------------------------------------------------------------------------------- |
| Date range          | **2014-09-01 00:00 → 2020-08-31 23:59** (smoke runs: 2020-09-01 → 2020-11-30)          |
| Engine              | Headless JForex tester (`tester/run.sh` → `HeadlessRunner`), demo login                 |
| Data / tick mode    | Every tick (`ALL_TICKS`)                                                                |
| Data cache          | `~/JForex4/.cache-headless`, AUDUSD / NZDUSD / USDCAD 2013–2020 seeded from the GUI cache with `tester/seed-cache.sh` |
| Account currency    | USD                                                                                     |
| Initial deposit     | 50,000 (`deposit=50000`)                                                                |
| Leverage            | 1:30 (`leverage=30`; the strategy's 20x cap applies)                                    |
| Commission / spread | Engine defaults                                                                         |


| Strategy parameter                                  | Value                                                    |
| --------------------------------------------------- | -------------------------------------------------------- |
| mode                                                | **UNITS_ONLY** in rows 1–12, **FULL** in rows 13–24       |
| exitMode                                            | **MIDDLE_BAND** in every row                             |
| regimeFilter                                        | **false** in OFF rows, **true** in ON rows               |
| riskPerN                                            | 0.01                                                     |
| fixedUnits                                          | 0                                                        |
| startingEquity                                      | 50000                                                    |
| stopNTest                                           | 2.0                                                      |
| traceEveryBar / dumpSqueezeWindow / dumpDailyWindow | false (the runner sets them)                             |


| Strategy build | Value                                                                                         |
| -------------- | --------------------------------------------------------------------------------------------- |
| Source         | `src/BbTurtleBreakout.java` at commit `876bbe1`; `tester/run.sh` compiles it at the start of each run |
| sha256         | `c52ff11ec5e13f555f85cee3eef1f65b45f3b27790cf8bc1c21eeff198e1b5a9`                            |

## Per-run rules

- **Logs go to `outputs/messages-holdout-new-pairs/`**, the smoke runs' to `outputs/messages-holdout-new-pairs/smoke/`.
- **Before each run:** `git status src/ tester/` is clean, `sha256sum src/BbTurtleBreakout.java` matches the build above, and no other `java … HeadlessRunner` process is running. Nothing is compiled into `tester/build/` while a run is going.
- **Header check before accepting a run:** `RUN_HEADER … mode=<row mode> riskPerN=0.01 fixedUnits=0 exitMode=MIDDLE_BAND regimeFilter=<false|true> instrument=<instrument> period=<period> accountCurrency=USD startingEquity=50000.0 accountEquity=0.0`, with no `TEST_RUN`; then `ACCOUNT_READY … accountEquity=50000.0`; `RUN_PARAMS … volWindow=500 volThreshold=0.6667 dailySma=50 atrPeriod=14`; the self-check line lists `volPct,trendSign`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS` (which includes `REGIME_AVAILABLE`, and `FULL_FILL` on FULL rows), the runner printed `HEADLESS_DONE complete=true`, `RUN_SUMMARY rangeStart` is 2014-09-01 and `rangeEnd` is no later than 2020-08-31, and `regimeRejected` equals the number of `REGIME` lines with `pass=false` on ON rows and is 0 on OFF rows. Adds skipped by the leverage cap (`skipLeverage`) are allowed and reported in findings.
- **Order:** the smoke runs first; then rows 1–24 in sheet order (R1 off, R1 on, FULL off, FULL on; within each block 4h before 1h; AUD/USD, NZD/USD, USD/CAD).

## Smoke runs (before the grid, design D2)

R1, filter off, 4h, 2020-09-01 → 2020-11-30: outside the holdout, not in any result.

| Instrument | TF | mode | regimeFilter | Log file (`outputs/messages-holdout-new-pairs/smoke/…log`) | ASSERTIONS | ENTER `dv` finite and > 0 | USD/CAD `dv` = N / price |
| ---------- | -- | ---- | ------------ | ---------------------------------------------------------- | ---------- | ------------------------- | ------------------------ |
| AUD/USD | 4h | UNITS_ONLY | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/smoke/AUDUSD_FOUR_HOURS_UNITS_ONLY_smoke_20261004_100019.log | PASS (`REGIME_AVAILABLE` PASS, `HEADLESS_DONE complete=true`) | 8 entries, all finite > 0 (rate 1.0) | n/a (USD-quoted) |
| NZD/USD | 4h | UNITS_ONLY | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/smoke/NZDUSD_FOUR_HOURS_UNITS_ONLY_smoke_20261004_100053.log | PASS (`REGIME_AVAILABLE` PASS, `HEADLESS_DONE complete=true`) | 4 entries, all finite > 0 (rate 1.0) | n/a (USD-quoted) |
| USD/CAD | 4h | UNITS_ONLY | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/smoke/USDCAD_FOUR_HOURS_UNITS_ONLY_smoke_20261004_101156.log | PASS (`REGIME_AVAILABLE` PASS, `HEADLESS_DONE complete=true`) | 7 entries, all finite > 0 (rate 1/price) | **Pass**: equal to N / signal close on all 7 entries (0.0% difference) |

## Runs

| # | Instrument | TF | Run | mode | fixedUnits | Strategy instrument / period | Log file (`outputs/messages-holdout-new-pairs/…log`) | ASSERTIONS | Notes |
| - | ---------- | -- | --- | ---- | ---------- | ---------------------------- | ---------------------------------------------------- | ---------- | ----- |
| 1 | AUD/USD | 4h | **OFF** | UNITS_ONLY | 0 | AUDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_FOUR_HOURS_UNITS_ONLY_row1-OFF_20261004_194937.log | PASS |  |
| 2 | NZD/USD | 4h | **OFF** | UNITS_ONLY | 0 | NZDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_FOUR_HOURS_UNITS_ONLY_row2-OFF_20261005_005957.log | PASS | 1 position open at end (excluded, D3); first attempt stalled after a lost data connection; watchdog restarted it at 00:59 |
| 3 | USD/CAD | 4h | **OFF** | UNITS_ONLY | 0 | USDCAD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_FOUR_HOURS_UNITS_ONLY_row3-OFF_20261005_043356.log | PASS |  |
| 4 | AUD/USD | 1h | **OFF** | UNITS_ONLY | 0 | AUDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_ONE_HOUR_UNITS_ONLY_row4-OFF_20261005_085812.log | PASS | 1 position open at end (excluded, D3) |
| 5 | NZD/USD | 1h | **OFF** | UNITS_ONLY | 0 | NZDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_ONE_HOUR_UNITS_ONLY_row5-OFF_20261005_090342.log | PASS |  |
| 6 | USD/CAD | 1h | **OFF** | UNITS_ONLY | 0 | USDCAD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_ONE_HOUR_UNITS_ONLY_row6-OFF_20261005_090823.log | PASS | 1 position open at end (excluded, D3) |
| 7 | AUD/USD | 4h | **ON** | UNITS_ONLY | 0 | AUDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_FOUR_HOURS_UNITS_ONLY_row7-ON_20261005_091454.log | PASS |  |
| 8 | NZD/USD | 4h | **ON** | UNITS_ONLY | 0 | NZDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_FOUR_HOURS_UNITS_ONLY_row8-ON_20261005_092008.log | PASS |  |
| 9 | USD/CAD | 4h | **ON** | UNITS_ONLY | 0 | USDCAD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_FOUR_HOURS_UNITS_ONLY_row9-ON_20261005_092439.log | PASS |  |
| 10 | AUD/USD | 1h | **ON** | UNITS_ONLY | 0 | AUDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_ONE_HOUR_UNITS_ONLY_row10-ON_20261005_093049.log | PASS | 1 position open at end (excluded, D3) |
| 11 | NZD/USD | 1h | **ON** | UNITS_ONLY | 0 | NZDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_ONE_HOUR_UNITS_ONLY_row11-ON_20261005_093630.log | PASS |  |
| 12 | USD/CAD | 1h | **ON** | UNITS_ONLY | 0 | USDCAD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_ONE_HOUR_UNITS_ONLY_row12-ON_20261005_094110.log | PASS |  |
| 13 | AUD/USD | 4h | **OFF** | FULL | 0 | AUDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_FOUR_HOURS_FULL_row13-OFF_20261005_094736.log | PASS |  |
| 14 | NZD/USD | 4h | **OFF** | FULL | 0 | NZDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_FOUR_HOURS_FULL_row14-OFF_20261005_100019.log | PASS | 1 position open at end (excluded, D3); first attempt cut off by a system crash at ~09:56 on 2026-10-05; resumed from row 14 at 10:00 |
| 15 | USD/CAD | 4h | **OFF** | FULL | 0 | USDCAD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_FOUR_HOURS_FULL_row15-OFF_20261005_100510.log | PASS |  |
| 16 | AUD/USD | 1h | **OFF** | FULL | 0 | AUDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_ONE_HOUR_FULL_row16-OFF_20261005_101137.log | PASS | 1 position open at end (excluded, D3) |
| 17 | NZD/USD | 1h | **OFF** | FULL | 0 | NZDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_ONE_HOUR_FULL_row17-OFF_20261005_101720.log | PASS |  |
| 18 | USD/CAD | 1h | **OFF** | FULL | 0 | USDCAD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_ONE_HOUR_FULL_row18-OFF_20261005_102208.log | PASS | 1 position open at end (excluded, D3) |
| 19 | AUD/USD | 4h | **ON** | FULL | 0 | AUDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_FOUR_HOURS_FULL_row19-ON_20261005_102842.log | PASS |  |
| 20 | NZD/USD | 4h | **ON** | FULL | 0 | NZDUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_FOUR_HOURS_FULL_row20-ON_20261005_103405.log | PASS |  |
| 21 | USD/CAD | 4h | **ON** | FULL | 0 | USDCAD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_FOUR_HOURS_FULL_row21-ON_20261005_103842.log | PASS |  |
| 22 | AUD/USD | 1h | **ON** | FULL | 0 | AUDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/AUDUSD_ONE_HOUR_FULL_row22-ON_20261005_104437.log | PASS | 1 position open at end (excluded, D3) |
| 23 | NZD/USD | 1h | **ON** | FULL | 0 | NZDUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/NZDUSD_ONE_HOUR_FULL_row23-ON_20261005_104952.log | PASS |  |
| 24 | USD/CAD | 1h | **ON** | FULL | 0 | USDCAD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-new-pairs/USDCAD_ONE_HOUR_FULL_row24-ON_20261005_105424.log | PASS |  |

## Commands

| # | `tester/run.sh` command (run from `strategies/bb-breakout-turtles-jforex/`) |
| - | ---------------------------------------------------------------------------- |
| 1 | `tester/run.sh instrument=AUDUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row1-OFF` |
| 2 | `tester/run.sh instrument=NZDUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row2-OFF` |
| 3 | `tester/run.sh instrument=USDCAD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row3-OFF` |
| 4 | `tester/run.sh instrument=AUDUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row4-OFF` |
| 5 | `tester/run.sh instrument=NZDUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row5-OFF` |
| 6 | `tester/run.sh instrument=USDCAD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row6-OFF` |
| 7 | `tester/run.sh instrument=AUDUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row7-ON` |
| 8 | `tester/run.sh instrument=NZDUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row8-ON` |
| 9 | `tester/run.sh instrument=USDCAD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row9-ON` |
| 10 | `tester/run.sh instrument=AUDUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row10-ON` |
| 11 | `tester/run.sh instrument=NZDUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row11-ON` |
| 12 | `tester/run.sh instrument=USDCAD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row12-ON` |
| 13 | `tester/run.sh instrument=AUDUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row13-OFF` |
| 14 | `tester/run.sh instrument=NZDUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row14-OFF` |
| 15 | `tester/run.sh instrument=USDCAD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row15-OFF` |
| 16 | `tester/run.sh instrument=AUDUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row16-OFF` |
| 17 | `tester/run.sh instrument=NZDUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row17-OFF` |
| 18 | `tester/run.sh instrument=USDCAD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row18-OFF` |
| 19 | `tester/run.sh instrument=AUDUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row19-ON` |
| 20 | `tester/run.sh instrument=NZDUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row20-ON` |
| 21 | `tester/run.sh instrument=USDCAD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row21-ON` |
| 22 | `tester/run.sh instrument=AUDUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row22-ON` |
| 23 | `tester/run.sh instrument=NZDUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row23-ON` |
| 24 | `tester/run.sh instrument=USDCAD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=50000 stopNTest=2.0 deposit=50000 leverage=30 from='2014-09-01 00:00' to='2020-08-31 23:59' out=outputs/messages-holdout-new-pairs tag=row24-ON` |
