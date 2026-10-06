# Holdout run sheet: regime filter on crypto, 2019-07 → 2026-09

16 headless runs for the OpenSpec change `add-crypto-regime-holdout` (TSR-10): BTC/USD and ETH/USD × 4h and 1h × `regimeFilter` off/on × `mode` `UNITS_ONLY` (R1) / `FULL`, all with the middle-band exit, on the crypto strategy `BbTurtleBreakoutCrypto`. Claude launches them one at a time with this strategy's `tester/run-holdout.sh`, **by its absolute path**, under this strategy's watchdog. No result metric is computed until all 16 logs pass validation (design D5, D7).

## Fixed for every run (do not change between runs)

| Tester setting      | Value |
| ------------------- | ----- |
| Date range          | **2019-07-01 00:00 → 2026-09-22 23:59**: the 7-day era only, starting at the first month ≥ 150 days after both feeds began trading on weekends (design D4) |
| Engine              | Headless JForex tester (`tester/run.sh` → `HeadlessRunner` → `BbTurtleBreakoutCrypto`), demo login |
| Data / tick mode    | Every tick (`ALL_TICKS`) |
| Data cache          | `~/JForex4/.cache-headless`, shared with the FX strategy |
| Account currency    | USD |
| Initial deposit     | **100,000,000,000** (`deposit=100000000000`): the scaled account (design D7) |
| Leverage            | 1:30 (`leverage=30`; the strategy's 20x cap applies) |
| Commission / spread | Engine defaults |


| Strategy parameter                                  | Value |
| --------------------------------------------------- | ----- |
| mode                                                | **UNITS_ONLY** in rows 1–8, **FULL** in rows 9–16 |
| exitMode                                            | **MIDDLE_BAND** in every row |
| regimeFilter                                        | **false** in OFF rows, **true** in ON rows |
| riskPerN                                            | 0.01 |
| fixedUnits                                          | 0 |
| startingEquity                                      | **100000000000** |
| stopNTest                                           | 2.0 |
| traceEveryBar / dumpSqueezeWindow / dumpDailyWindow | false (the runner sets them) |


| Strategy build | Value |
| -------------- | ----- |
| Source         | `src/BbTurtleBreakoutCrypto.java` at commit `858f6b5`; `tester/run.sh` compiles it at the start of each run |
| sha256         | `3c5128594bb07ca269e59ed51f0567c61e32583d6f313000141db54071a19752` |
| Profile        | 7DAY, `amountStep=1000` coins (the tester's minimum), Units capped at `maxUnits=100000` coins (the tester's maximum), amounts in millions |

## Per-run rules

- **Logs go to `outputs/messages-holdout-crypto/`.**
- **Before each run:** `git status src/ tester/` is clean, `sha256sum src/BbTurtleBreakoutCrypto.java` matches the build above, and no other `java … HeadlessRunner` process is running (FX or crypto). Nothing is compiled into `tester/build/` while a run is going.
- **Header check before accepting a run:** `RUN_HEADER strategy=BbTurtleBreakoutCrypto mode=<row mode> riskPerN=0.01 fixedUnits=0 exitMode=MIDDLE_BAND regimeFilter=<false|true> instrument=<instrument> period=<period> accountCurrency=USD startingEquity=1.0E11 accountEquity=0.0`, with no `TEST_RUN`; then `ACCOUNT_READY … accountEquity=1.0E11`; `RUN_PARAMS … filter=NO_FILTER … calendar=7DAY amountStep=1000 … maxUnits=100000`; the self-check line lists `unitStep,sevenDayDaily,unitCap`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS` (which includes `REGIME_AVAILABLE`, and `FULL_FILL` on FULL rows), the runner printed `HEADLESS_DONE complete=true`, `RUN_SUMMARY rangeStart` is 2019-07-01 and `rangeEnd` is no later than 2026-09-22. OFF rows must have `regimeRejected=0`; on ON rows `regimeRejected` equals the `REGIME` lines with `pass=false`.
- **Order:** rows 1–16 in sheet order (R1 off, R1 on, FULL off, FULL on; within each block 4h before 1h; BTC/USD before ETH/USD).

## Data and window evidence (task 3.1)

| Probe | BTC/USD | ETH/USD |
| ----- | ------- | ------- |
| June 2016 / 2017 / 2018 | none / 128 bars (weekdays) / 130 bars (weekdays) | none / none / 130 bars (weekdays) |
| June 2019 / 2020 / 2021 | 179 / 167 / 179 bars (7-day) | 179 / 167 / 179 bars (7-day) |
| Week of 2018-12-24 | 25 bars, last bar Fri 20:00 | 25 bars, last bar Fri 20:00 |
| Week of 2018-12-31 | 35 bars, last bar Sun 2019-01-06 16:00 | 27 bars, last bar Sun 2019-01-06 16:00 |
| Weeks Jan–May 2019 | 40–41 bars (7-day) | 40–41 bars (7-day) |

Weekend trading starts with the weekend of 2019-01-05/06 for both pairs. 2019-01-05 + 150 days = 2019-06-04, so the window starts on 2019-07-01. Probe logs are in `outputs/data-probe/`.

## Port check (before the grid, design D6)

EUR/USD 4h, filter off, 2020-09-01 → 2026-09-22, deposit and starting equity 50,000, on the build above. It must match the FX strategy's TSR-9 logs on every `POSITION_CLOSED` line and every shared `RUN_SUMMARY` field except `strategy`.

| mode | Log file (`outputs/port-check/…log`) | ASSERTIONS | Matches FX log |
| ---- | ------------------------------------ | ---------- | -------------- |
| UNITS_ONLY | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/port-check/EURUSD_FOUR_HOURS_UNITS_ONLY_port-check_20261005_192609.log | PASS | **Yes**: 146/146 `POSITION_CLOSED` and all 48 shared `RUN_SUMMARY` fields identical; `RUN_PARAMS` adds only the 4 profile fields; every trade-path line identical |
| FULL | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/port-check/EURUSD_FOUR_HOURS_FULL_port-check_20261005_193236.log | PASS | **Yes**: 146/146 `POSITION_CLOSED` and all 48 shared `RUN_SUMMARY` fields identical; `RUN_PARAMS` adds only the 4 profile fields; every trade-path line identical; ADD_FILL, STOP_MOVED identical |

## Smoke runs (task 3.2)

Filter off, 4h, 2019-07-01 → 2019-09-30, scaled account, build above. Outside the grid; not in any result.

| Instrument | TF | mode | regimeFilter | Log file | ASSERTIONS | Positions closed | Weekend fills | netPnl = platform equityChange |
| ---------- | -- | ---- | ------------ | -------- | ---------- | ---------------- | ------------- | ------------------------------ |
| BTC/USD | 4h | UNITS_ONLY | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/smoke/BTCUSD_FOUR_HOURS_UNITS_ONLY_smoke-UNITS_ONLY_20261005_190846.log | PASS | 7 | 1 | exact |
| BTC/USD | 4h | FULL | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/smoke/BTCUSD_FOUR_HOURS_FULL_smoke-FULL_20261005_190930.log | PASS | 7 (12 adds) | 1 | exact |
| ETH/USD | 4h | UNITS_ONLY | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/smoke/ETHUSD_FOUR_HOURS_UNITS_ONLY_smoke-UNITS_ONLY_20261005_191015.log | PASS | 9 | 4 | exact |
| ETH/USD | 4h | FULL | false | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/smoke/ETHUSD_FOUR_HOURS_FULL_smoke-FULL_20261005_191036.log | PASS | 9 (7 adds) | 5 | exact |

## Runs

| # | Instrument | TF | Run | mode | fixedUnits | Strategy instrument / period | Log file (`outputs/messages-holdout-crypto/…log`) | ASSERTIONS | Notes |
| - | ---------- | -- | --- | ---- | ---------- | ---------------------------- | ------------------------------------------------- | ---------- | ----- |
| 1 | BTC/USD | 4h | **OFF** | UNITS_ONLY | 0 | BTCUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_FOUR_HOURS_UNITS_ONLY_row1-OFF_20261005_194433.log | PASS |  |
| 2 | ETH/USD | 4h | **OFF** | UNITS_ONLY | 0 | ETHUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_FOUR_HOURS_UNITS_ONLY_row2-OFF_20261006_045506.log | PASS | first attempt stalled after a lost data connection; watchdog restarted it at 04:55 |
| 3 | BTC/USD | 1h | **OFF** | UNITS_ONLY | 0 | BTCUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_ONE_HOUR_UNITS_ONLY_row3-OFF_20261006_053252.log | PASS |  |
| 4 | ETH/USD | 1h | **OFF** | UNITS_ONLY | 0 | ETHUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_ONE_HOUR_UNITS_ONLY_row4-OFF_20261006_054946.log | PASS |  |
| 5 | BTC/USD | 4h | **ON** | UNITS_ONLY | 0 | BTCUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_FOUR_HOURS_UNITS_ONLY_row5-ON_20261006_055918.log | PASS |  |
| 6 | ETH/USD | 4h | **ON** | UNITS_ONLY | 0 | ETHUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_FOUR_HOURS_UNITS_ONLY_row6-ON_20261006_061559.log | PASS |  |
| 7 | BTC/USD | 1h | **ON** | UNITS_ONLY | 0 | BTCUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_ONE_HOUR_UNITS_ONLY_row7-ON_20261006_071417.log | PASS | first attempt stalled after a lost data connection (session pings failed 06:38); watchdog restarted it at 07:14 |
| 8 | ETH/USD | 1h | **ON** | UNITS_ONLY | 0 | ETHUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_ONE_HOUR_UNITS_ONLY_row8-ON_20261006_073115.log | PASS |  |
| 9 | BTC/USD | 4h | **OFF** | FULL | 0 | BTCUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_FOUR_HOURS_FULL_row9-OFF_20261006_074117.log | PASS |  |
| 10 | ETH/USD | 4h | **OFF** | FULL | 0 | ETHUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_FOUR_HOURS_FULL_row10-OFF_20261006_080025.log | PASS |  |
| 11 | BTC/USD | 1h | **OFF** | FULL | 0 | BTCUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_ONE_HOUR_FULL_row11-OFF_20261006_081024.log | PASS |  |
| 12 | ETH/USD | 1h | **OFF** | FULL | 0 | ETHUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_ONE_HOUR_FULL_row12-OFF_20261006_082742.log | PASS |  |
| 13 | BTC/USD | 4h | **ON** | FULL | 0 | BTCUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_FOUR_HOURS_FULL_row13-ON_20261006_083736.log | PASS |  |
| 14 | ETH/USD | 4h | **ON** | FULL | 0 | ETHUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_FOUR_HOURS_FULL_row14-ON_20261006_085418.log | PASS |  |
| 15 | BTC/USD | 1h | **ON** | FULL | 0 | BTCUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/BTCUSD_ONE_HOUR_FULL_row15-ON_20261006_090349.log | PASS |  |
| 16 | ETH/USD | 1h | **ON** | FULL | 0 | ETHUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-crypto-jforex/outputs/messages-holdout-crypto/ETHUSD_ONE_HOUR_FULL_row16-ON_20261006_092040.log | PASS |  |

## Commands

| # | `tester/run.sh` command (run from `strategies/bb-breakout-turtles-crypto-jforex/`) |
| - | ---------------------------------------------------------------------------------- |
| 1 | `tester/run.sh instrument=BTCUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row1-OFF` |
| 2 | `tester/run.sh instrument=ETHUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row2-OFF` |
| 3 | `tester/run.sh instrument=BTCUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row3-OFF` |
| 4 | `tester/run.sh instrument=ETHUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row4-OFF` |
| 5 | `tester/run.sh instrument=BTCUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row5-ON` |
| 6 | `tester/run.sh instrument=ETHUSD period=FOUR_HOURS mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row6-ON` |
| 7 | `tester/run.sh instrument=BTCUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row7-ON` |
| 8 | `tester/run.sh instrument=ETHUSD period=ONE_HOUR mode=UNITS_ONLY exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row8-ON` |
| 9 | `tester/run.sh instrument=BTCUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row9-OFF` |
| 10 | `tester/run.sh instrument=ETHUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row10-OFF` |
| 11 | `tester/run.sh instrument=BTCUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row11-OFF` |
| 12 | `tester/run.sh instrument=ETHUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=false riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row12-OFF` |
| 13 | `tester/run.sh instrument=BTCUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row13-ON` |
| 14 | `tester/run.sh instrument=ETHUSD period=FOUR_HOURS mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row14-ON` |
| 15 | `tester/run.sh instrument=BTCUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row15-ON` |
| 16 | `tester/run.sh instrument=ETHUSD period=ONE_HOUR mode=FULL exitMode=MIDDLE_BAND regimeFilter=true riskPerN=0.01 fixedUnits=0 startingEquity=100000000000 stopNTest=2.0 deposit=100000000000 leverage=30 from='2019-07-01 00:00' to='2026-09-22 23:59' out=outputs/messages-holdout-crypto tag=row16-ON` |
