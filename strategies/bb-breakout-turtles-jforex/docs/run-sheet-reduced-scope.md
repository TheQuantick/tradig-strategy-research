# TSR-7 run sheet: reduced-scope reruns

27 Historical Tester runs for the OpenSpec change `turtles-reduced-scope-reruns`: 3 instruments x 3 timeframes x 3 runs. Fill in the last three columns as each run finishes. The TSR-4 one-year runs stay recorded in `docs/run-sheet.md`.

## Fixed for every run (do not change between runs)

| Tester setting      | Value                                                                                                          |
| ------------------- | -------------------------------------------------------------------------------------------------------------- |
| Date range          | **2020-09-01 00:00 → 2026-09-22 23:59** (six years; TSR-3's window, so host signals are comparable with TSR-3) |
| Data / tick mode    | Every tick                                                                                                     |
| Account currency    | USD                                                                                                            |
| Initial deposit     | 50,000                                                                                                         |
| Leverage            | 1:30 (the tester does not enforce it; the strategy's 20x cap applies)                                          |
| Commission / spread | Tester defaults                                                                                                |

| Strategy parameter                                  | Value                                                                |
| --------------------------------------------------- | -------------------------------------------------------------------- |
| riskPerN                                            | **0.01** in every run (R0, R1 and R2 of a combination must share it) |
| startingEquity                                      | 50000                                                                |
| stopNTest                                           | 2.0                                                                  |
| traceEveryBar / dumpSqueezeWindow / dumpDailyWindow | false                                                                |

| Strategy build | Value                                                                            |
| -------------- | -------------------------------------------------------------------------------- |
| File           | `src/BbTurtleBreakout.jfx` at `main` `fadd977`; do not recompile during the grid |
| sha256         | `3e048aa06ad270d45271e9b219c688189dfa282544c325509bcc987d1a7ccd6e`               |

## Per-run rules

- **Before each run:** `git status src/` is clean and `sha256sum src/BbTurtleBreakout.jfx` matches the build above.
- **Order within a combination:** R1 first, then R0, then R2. R0's `fixedUnits` is the number in R1's line `MATCHED_SIZE fixedUnits=NNNNNN`.
- **The tester chart and the strategy must name the same instrument and period.** TSR-3 lost runs to a chart instrument that differed from the `instrument` parameter.
- **Header check before accepting a run:** `RUN_HEADER … mode=<mode> riskPerN=0.01 fixedUnits=<value> instrument=<instrument> period=<period> accountCurrency=USD startingEquity=50000.0 accountEquity=50000.0`, with no `TEST_RUN`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS`, `RUN_SUMMARY rangeStart` is 2020-09-01, and `rangeEnd` is no later than 2026-09-22. 1d and 4h runs end on the last completed bar. `flag=INSUFFICIENT_DATA` (fewer than 30 positions) is possible on 1d; it is a result, not a failure.
- **After the first run of each instrument:** `SKIP reason=WARMUP_DAILY` lines appear only at the start of the log. Later ones mean daily history before 2020-09-01 is missing.
- Rows are ordered fastest-first: 1d, then 4h, then 1h (six years of 1h ticks take longest).

## Runs

| #  | Instrument | TF | Run    | mode       | fixedUnits          | Strategy instrument / period | Log file (`outputs/messages/…csv`) | ASSERTIONS | Notes |
| -- | ---------- | -- | ------ | ---------- | ------------------- | ---------------------------- | ---------------------------------- | ---------- | ----- |
| 1  | EUR/USD    | 1d | **R1** | UNITS_ONLY | 0                   | EURUSD / DAILY               |                                    |            |       |
| 2  | EUR/USD    | 1d | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | EURUSD / DAILY               |                                    |            |       |
| 3  | EUR/USD    | 1d | **R2** | FULL       | 0                   | EURUSD / DAILY               |                                    |            |       |
| 4  | USD/JPY    | 1d | **R1** | UNITS_ONLY | 0                   | USDJPY / DAILY               |                                    |            |       |
| 5  | USD/JPY    | 1d | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | USDJPY / DAILY               |                                    |            |       |
| 6  | USD/JPY    | 1d | **R2** | FULL       | 0                   | USDJPY / DAILY               |                                    |            |       |
| 7  | GBP/USD    | 1d | **R1** | UNITS_ONLY | 0                   | GBPUSD / DAILY               |                                    |            |       |
| 8  | GBP/USD    | 1d | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | GBPUSD / DAILY               |                                    |            |       |
| 9  | GBP/USD    | 1d | **R2** | FULL       | 0                   | GBPUSD / DAILY               |                                    |            |       |
| 10 | EUR/USD    | 4h | **R1** | UNITS_ONLY | 0                   | EURUSD / FOUR_HOURS          |                                    |            |       |
| 11 | EUR/USD    | 4h | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | EURUSD / FOUR_HOURS          |                                    |            |       |
| 12 | EUR/USD    | 4h | **R2** | FULL       | 0                   | EURUSD / FOUR_HOURS          |                                    |            |       |
| 13 | USD/JPY    | 4h | **R1** | UNITS_ONLY | 0                   | USDJPY / FOUR_HOURS          |                                    |            |       |
| 14 | USD/JPY    | 4h | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | USDJPY / FOUR_HOURS          |                                    |            |       |
| 15 | USD/JPY    | 4h | **R2** | FULL       | 0                   | USDJPY / FOUR_HOURS          |                                    |            |       |
| 16 | GBP/USD    | 4h | **R1** | UNITS_ONLY | 0                   | GBPUSD / FOUR_HOURS          |                                    |            |       |
| 17 | GBP/USD    | 4h | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | GBPUSD / FOUR_HOURS          |                                    |            |       |
| 18 | GBP/USD    | 4h | **R2** | FULL       | 0                   | GBPUSD / FOUR_HOURS          |                                    |            |       |
| 19 | EUR/USD    | 1h | **R1** | UNITS_ONLY | 0                   | EURUSD / ONE_HOUR            |                                    |            |       |
| 20 | EUR/USD    | 1h | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | EURUSD / ONE_HOUR            |                                    |            |       |
| 21 | EUR/USD    | 1h | **R2** | FULL       | 0                   | EURUSD / ONE_HOUR            |                                    |            |       |
| 22 | USD/JPY    | 1h | **R1** | UNITS_ONLY | 0                   | USDJPY / ONE_HOUR            |                                    |            |       |
| 23 | USD/JPY    | 1h | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | USDJPY / ONE_HOUR            |                                    |            |       |
| 24 | USD/JPY    | 1h | **R2** | FULL       | 0                   | USDJPY / ONE_HOUR            |                                    |            |       |
| 25 | GBP/USD    | 1h | **R1** | UNITS_ONLY | 0                   | GBPUSD / ONE_HOUR            |                                    |            |       |
| 26 | GBP/USD    | 1h | **R0** | FIXED      | ← R1 `MATCHED_SIZE` | GBPUSD / ONE_HOUR            |                                    |            |       |
| 27 | GBP/USD    | 1h | **R2** | FULL       | 0                   | GBPUSD / ONE_HOUR            |                                    |            |       |
