# Data quality: GBPJPY

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| GBPJPY_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| GBPJPY_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| GBPJPY_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| GBPJPY_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| GBPJPY_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (60)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2019-02-28 12:00 | max(open,close)>high |
| 5m | ask | 2019-02-28 17:45 | max(open,close)>high |
| 5m | ask | 2019-02-28 19:35 | max(open,close)>high |
| 5m | ask | 2019-02-28 20:00 | max(open,close)>high |
| 5m | ask | 2019-02-28 21:25 | max(open,close)>high |
| 5m | ask | 2019-02-28 22:50 | max(open,close)>high |
| 5m | ask | 2019-02-28 23:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 02:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 06:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 06:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 07:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 08:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 09:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 12:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 13:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 13:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 14:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 14:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 15:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 15:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 18:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 18:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 19:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:40 | max(open,close)>high |
| 5m | bid | 2024-10-09 23:30 | low>min(open,close) |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
