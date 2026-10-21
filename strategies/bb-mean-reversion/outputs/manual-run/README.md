# Manual run in the JForex Historical Tester (task 6.3)

The user loaded `java/src/BbMeanReversionAdx.java` unchanged in the JForex Historical Tester (GUI) on 2026-10-21
and exported the strategy's console messages:

| Export | Instrument, period | Window | Bars | Positions |
| --- | --- | --- | --- | --- |
| `BbMeanReversionAdx_21102026_012356.csv` | USDJPY 1h | 2020-07-01 → 2020-07-06 | 89 | 6 |
| `BbMeanReversionAdx_21102026_012503.csv` | USDJPY 1h | 2020-07-01 → 2021-03-03 | 4,171 | 202 |

Both end with `RUN_SUMMARY`. Each was compared with a headless run of the same file over the same window
(`java/tester/run.sh ... tag=headless_compare` and `tag=headless_compare_long`, logs in this folder), event by event:
every BAR, SIGNAL, SKIP, SIGNAL_IGNORED, ORDER, FILL, TARGET_UPDATE, TARGET_CROSSED, HALF_CLOSED, EXIT and EXIT_SIGNAL
line, leaving out only the fields that depend on the account or the wall clock (equity, commission and P&L in USD,
tick time of a crossed level).

- Short run: 227 of 227 events identical, in the same order.
- Long run: 8,247 of 8,247 events identical, in the same order.

So the strategy runs in the GUI without code changes and logs the same events as a headless run (spec
jforex-validation, scenario "Manual run").
