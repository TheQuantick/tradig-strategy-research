# Exit-inside run sheet: first close back inside the band

9 Historical Tester runs for the OpenSpec change `add-configurable-exit-mode`: 3 instruments x 3 timeframes, all R1 (`UNITS_ONLY`) with `exitMode=FIRST_CLOSE_INSIDE`, plus one regression run. Each row is compared with the TSR-7 R1 run of the same instrument and timeframe in `docs/run-sheet-reduced-scope.md` (rows 1, 4, 7, 10, 13, 16, 19, 22, 25). Fill in the last three columns as each run finishes.

## Fixed for every run (do not change between runs)

The tester settings are TSR-7's, so the only difference from the baseline is the exit rule.

| Tester setting      | Value                                                                                                           |
| ------------------- | --------------------------------------------------------------------------------------------------------------- |
| Date range          | **2020-09-01 00:00 → 2026-09-22 23:59** (TSR-7's window)                                                        |
| Data / tick mode    | Every tick                                                                                                      |
| Account currency    | USD                                                                                                             |
| Initial deposit     | 50,000                                                                                                          |
| Leverage            | 1:30 (the tester does not enforce it; the strategy's 20x cap applies)                                           |
| Commission / spread | Tester defaults                                                                                                 |


| Strategy parameter                                  | Value                                                    |
| --------------------------------------------------- | -------------------------------------------------------- |
| mode                                                | **UNITS_ONLY** in every row                              |
| exitMode                                            | **FIRST_CLOSE_INSIDE** in every row (regression: MIDDLE_BAND) |
| riskPerN                                            | 0.01                                                     |
| fixedUnits                                          | 0                                                        |
| startingEquity                                      | 50000                                                    |
| stopNTest                                           | 2.0                                                      |
| traceEveryBar / dumpSqueezeWindow / dumpDailyWindow | false                                                    |


| Strategy build | Value                                                                                  |
| -------------- | -------------------------------------------------------------------------------------- |
| File           | `src/BbTurtleBreakout.jfx` compiled from the `add-configurable-exit-mode` source; do not recompile during the grid |
| sha256         | `3dce8cce385ffb1aaef5f48f39bf594c14849be060bb17f90386639b1dba092d`                       |

## Per-run rules

- **Logs go to `outputs/messages-exit-inside/`**, never `outputs/messages/`. That folder holds only the TSR-4 and TSR-7 logs.
- **Before each run:** `git status src/` is clean and `sha256sum src/BbTurtleBreakout.jfx` matches the build above.
- **The tester chart and the strategy must name the same instrument and period.**
- **Header check before accepting a run:** `RUN_HEADER … mode=UNITS_ONLY riskPerN=0.01 fixedUnits=0 exitMode=FIRST_CLOSE_INSIDE instrument=<instrument> period=<period> accountCurrency=USD startingEquity=50000.0 accountEquity=50000.0`, with no `TEST_RUN`. The self-check line must list `exitInside`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS`, `RUN_SUMMARY rangeStart` is 2020-09-01, and `rangeEnd` is no later than 2026-09-22. `flag=INSUFFICIENT_DATA` (fewer than 30 positions) is a result, not a failure.
- **Do the regression run first.** Run the grid only once it matches.
- Rows are ordered fastest-first: 1d, then 4h, then 1h.

## Regression run (before the grid)

The new build with the default exit must reproduce TSR-7 row 10 (EUR/USD 4h R1). Its `POSITION_CLOSED` lines (side, cause, net, z, exit time) and `RUN_SUMMARY` must be identical to that log's.

| Instrument | TF | mode       | exitMode    | Log file (`outputs/messages-exit-inside/…csv`) | ASSERTIONS | Matches TSR-7 row 10 |
| ---------- | -- | ---------- | ----------- | ---------------------------------------------- | ---------- | -------------------- |
| EUR/USD    | 4h | UNITS_ONLY | MIDDLE_BAND | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_020058.csv | PASS | **Yes**: 146/146 positions, every `POSITION_CLOSED` field and `RUN_DIAGNOSTICS` identical. Only `fixedUnits=80000` differs (leftover, ignored in UNITS_ONLY). |

## Runs


| # | Instrument | TF | Run    | mode       | fixedUnits | Strategy instrument / period | Log file (`outputs/messages-exit-inside/…csv`) | ASSERTIONS | Notes |
| - | ---------- | -- | ------ | ---------- | ---------- | ---------------------------- | ---------------------------------------------- | ---------- | ----- |
| 1 | EUR/USD | 1d | **R1** | UNITS_ONLY | 0 | EURUSD / DAILY | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_031540.csv | PASS |  |
| 2 | USD/JPY | 1d | **R1** | UNITS_ONLY | 0 | USDJPY / DAILY | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_083532.csv | PASS |  |
| 3 | GBP/USD | 1d | **R1** | UNITS_ONLY | 0 | GBPUSD / DAILY | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_130209.csv | PASS | first save (10:13) ended at 2024-02-28, mid-run; replaced by the complete rerun log (10:21) |
| 4 | EUR/USD | 4h | **R1** | UNITS_ONLY | 0 | EURUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_024946.csv | PASS |  |
| 5 | USD/JPY | 4h | **R1** | UNITS_ONLY | 0 | USDJPY / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_095640.csv | PASS |  |
| 6 | GBP/USD | 4h | **R1** | UNITS_ONLY | 0 | GBPUSD / FOUR_HOURS | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_122150.csv | PASS |  |
| 7 | EUR/USD | 1h | **R1** | UNITS_ONLY | 0 | EURUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_023009.csv | PASS | fixedUnits=80000 left set (ignored in UNITS_ONLY) |
| 8 | USD/JPY | 1h | **R1** | UNITS_ONLY | 0 | USDJPY / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_101524.csv | PASS |  |
| 9 | GBP/USD | 1h | **R1** | UNITS_ONLY | 0 | GBPUSD / ONE_HOUR | /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-turtles-jforex/outputs/messages-exit-inside/BbTurtleBreakout_02102026_120117.csv | PASS |  |
