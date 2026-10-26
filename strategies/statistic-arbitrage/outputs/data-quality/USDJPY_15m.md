# Data quality: USDJPY 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| USDJPY_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| USDJPY_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (11)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | ask | 2024-10-09 23:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 01:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 03:15 | max(open,close)>high |
| 15m | bid | 2024-10-10 04:15 | max(open,close)>high |
| 15m | bid | 2024-10-10 06:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 10:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 17:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 19:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 21:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 22:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 22:45 | max(open,close)>high |

## Bars with high = low or zero volume

59 bars (either side). Kept in the backtest.

