# TSR-4 run sheet (task 3.5)

60 Historical Tester runs: 4 instruments x 5 timeframes x 3 runs. Fill in the last three columns as each run finishes.

## Fixed for every run (do not change between runs)

| Tester setting | Value |
|---|---|
| Date range | **2020-09-01 00:00 → 2026-09-22 23:59** (TSR-3's range, so signals are comparable) |
| Data / tick mode | Every tick |
| Account currency | USD |
| Initial deposit | 50,000 |
| Leverage | 1:30 (the tester does not enforce it; the strategy's 20x cap applies) |
| Commission / spread | Tester defaults |

| Strategy parameter | Value |
|---|---|
| riskPerN | **0.01** in every run (R0, R1 and R2 of a combination must share it) |
| startingEquity | 50000 |
| stopNTest | 2.0 |
| traceEveryBar / dumpSqueezeWindow / dumpDailyWindow | false |

## Per-run rules

- **Order within a combination:** R1 first, then R0, then R2. R0's `fixedUnits` is the number in R1's line `MATCHED_SIZE fixedUnits=NNNNNN`.
- **The tester chart and the strategy must name the same instrument and period.** TSR-3 lost runs to a chart instrument that differed from the `instrument` parameter.
- **Header check before accepting a run:** `RUN_HEADER … mode=<mode> riskPerN=0.01 fixedUnits=<value> instrument=<instrument> period=<period> accountCurrency=USD startingEquity=50000.0 accountEquity=50000.0`, with no `TEST_RUN`.
- **Accept a run only if** the log ends with `ASSERTIONS PASS` and `RUN_SUMMARY rangeStart/rangeEnd` cover the date range above. `flag=INSUFFICIENT_DATA` (fewer than 30 positions) is expected on 1d and possibly 4h; it is a result, not a failure.
- Rows are ordered slowest-last: 1d runs finish in minutes, 5m runs over six years of ticks take much longer.

## Runs

| # | Instrument | TF | Run | mode | fixedUnits | Strategy instrument / period | Log file (`outputs/messages/…csv`) | ASSERTIONS | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | EUR/USD | 1d | **R1** | UNITS_ONLY | 0 | EURUSD / DAILY | | | |
| 2 | EUR/USD | 1d | **R0** | FIXED | ← R1 `MATCHED_SIZE` | EURUSD / DAILY | | | |
| 3 | EUR/USD | 1d | **R2** | FULL | 0 | EURUSD / DAILY | | | |
| 4 | USD/JPY | 1d | **R1** | UNITS_ONLY | 0 | USDJPY / DAILY | | | |
| 5 | USD/JPY | 1d | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDJPY / DAILY | | | |
| 6 | USD/JPY | 1d | **R2** | FULL | 0 | USDJPY / DAILY | | | |
| 7 | GBP/USD | 1d | **R1** | UNITS_ONLY | 0 | GBPUSD / DAILY | | | |
| 8 | GBP/USD | 1d | **R0** | FIXED | ← R1 `MATCHED_SIZE` | GBPUSD / DAILY | | | |
| 9 | GBP/USD | 1d | **R2** | FULL | 0 | GBPUSD / DAILY | | | |
| 10 | USD/CHF | 1d | **R1** | UNITS_ONLY | 0 | USDCHF / DAILY | | | |
| 11 | USD/CHF | 1d | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDCHF / DAILY | | | |
| 12 | USD/CHF | 1d | **R2** | FULL | 0 | USDCHF / DAILY | | | |
| 13 | EUR/USD | 4h | **R1** | UNITS_ONLY | 0 | EURUSD / FOUR_HOURS | | | |
| 14 | EUR/USD | 4h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | EURUSD / FOUR_HOURS | | | |
| 15 | EUR/USD | 4h | **R2** | FULL | 0 | EURUSD / FOUR_HOURS | | | |
| 16 | USD/JPY | 4h | **R1** | UNITS_ONLY | 0 | USDJPY / FOUR_HOURS | | | |
| 17 | USD/JPY | 4h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDJPY / FOUR_HOURS | | | |
| 18 | USD/JPY | 4h | **R2** | FULL | 0 | USDJPY / FOUR_HOURS | | | |
| 19 | GBP/USD | 4h | **R1** | UNITS_ONLY | 0 | GBPUSD / FOUR_HOURS | | | |
| 20 | GBP/USD | 4h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | GBPUSD / FOUR_HOURS | | | |
| 21 | GBP/USD | 4h | **R2** | FULL | 0 | GBPUSD / FOUR_HOURS | | | |
| 22 | USD/CHF | 4h | **R1** | UNITS_ONLY | 0 | USDCHF / FOUR_HOURS | | | |
| 23 | USD/CHF | 4h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDCHF / FOUR_HOURS | | | |
| 24 | USD/CHF | 4h | **R2** | FULL | 0 | USDCHF / FOUR_HOURS | | | |
| 25 | EUR/USD | 1h | **R1** | UNITS_ONLY | 0 | EURUSD / ONE_HOUR | | | |
| 26 | EUR/USD | 1h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | EURUSD / ONE_HOUR | | | |
| 27 | EUR/USD | 1h | **R2** | FULL | 0 | EURUSD / ONE_HOUR | | | |
| 28 | USD/JPY | 1h | **R1** | UNITS_ONLY | 0 | USDJPY / ONE_HOUR | | | |
| 29 | USD/JPY | 1h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDJPY / ONE_HOUR | | | |
| 30 | USD/JPY | 1h | **R2** | FULL | 0 | USDJPY / ONE_HOUR | | | |
| 31 | GBP/USD | 1h | **R1** | UNITS_ONLY | 0 | GBPUSD / ONE_HOUR | | | |
| 32 | GBP/USD | 1h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | GBPUSD / ONE_HOUR | | | |
| 33 | GBP/USD | 1h | **R2** | FULL | 0 | GBPUSD / ONE_HOUR | | | |
| 34 | USD/CHF | 1h | **R1** | UNITS_ONLY | 0 | USDCHF / ONE_HOUR | | | |
| 35 | USD/CHF | 1h | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDCHF / ONE_HOUR | | | |
| 36 | USD/CHF | 1h | **R2** | FULL | 0 | USDCHF / ONE_HOUR | | | |
| 37 | EUR/USD | 15m | **R1** | UNITS_ONLY | 0 | EURUSD / FIFTEEN_MINS | | | |
| 38 | EUR/USD | 15m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | EURUSD / FIFTEEN_MINS | | | |
| 39 | EUR/USD | 15m | **R2** | FULL | 0 | EURUSD / FIFTEEN_MINS | | | |
| 40 | USD/JPY | 15m | **R1** | UNITS_ONLY | 0 | USDJPY / FIFTEEN_MINS | | | |
| 41 | USD/JPY | 15m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDJPY / FIFTEEN_MINS | | | |
| 42 | USD/JPY | 15m | **R2** | FULL | 0 | USDJPY / FIFTEEN_MINS | | | |
| 43 | GBP/USD | 15m | **R1** | UNITS_ONLY | 0 | GBPUSD / FIFTEEN_MINS | | | |
| 44 | GBP/USD | 15m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | GBPUSD / FIFTEEN_MINS | | | |
| 45 | GBP/USD | 15m | **R2** | FULL | 0 | GBPUSD / FIFTEEN_MINS | | | |
| 46 | USD/CHF | 15m | **R1** | UNITS_ONLY | 0 | USDCHF / FIFTEEN_MINS | | | |
| 47 | USD/CHF | 15m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDCHF / FIFTEEN_MINS | | | |
| 48 | USD/CHF | 15m | **R2** | FULL | 0 | USDCHF / FIFTEEN_MINS | | | |
| 49 | EUR/USD | 5m | **R1** | UNITS_ONLY | 0 | EURUSD / FIVE_MINS | | | |
| 50 | EUR/USD | 5m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | EURUSD / FIVE_MINS | | | |
| 51 | EUR/USD | 5m | **R2** | FULL | 0 | EURUSD / FIVE_MINS | | | |
| 52 | USD/JPY | 5m | **R1** | UNITS_ONLY | 0 | USDJPY / FIVE_MINS | | | |
| 53 | USD/JPY | 5m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDJPY / FIVE_MINS | | | |
| 54 | USD/JPY | 5m | **R2** | FULL | 0 | USDJPY / FIVE_MINS | | | |
| 55 | GBP/USD | 5m | **R1** | UNITS_ONLY | 0 | GBPUSD / FIVE_MINS | | | |
| 56 | GBP/USD | 5m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | GBPUSD / FIVE_MINS | | | |
| 57 | GBP/USD | 5m | **R2** | FULL | 0 | GBPUSD / FIVE_MINS | | | |
| 58 | USD/CHF | 5m | **R1** | UNITS_ONLY | 0 | USDCHF / FIVE_MINS | | | |
| 59 | USD/CHF | 5m | **R0** | FIXED | ← R1 `MATCHED_SIZE` | USDCHF / FIVE_MINS | | | |
| 60 | USD/CHF | 5m | **R2** | FULL | 0 | USDCHF / FIVE_MINS | | | |
