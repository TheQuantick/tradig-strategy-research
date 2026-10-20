# Data quality: AUDJPY

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| AUDJPY_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| AUDJPY_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| AUDJPY_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| AUDJPY_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| AUDJPY_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (11)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-09 23:20 | max(open,close)>high |
| 5m | ask | 2024-10-09 23:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 02:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 11:40 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:15 | max(open,close)>high |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
