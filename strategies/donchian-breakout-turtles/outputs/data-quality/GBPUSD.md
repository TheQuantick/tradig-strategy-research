# Data quality: GBPUSD

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| GBPUSD_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| GBPUSD_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| GBPUSD_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| GBPUSD_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| GBPUSD_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (110)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-10 00:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 00:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 07:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 09:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 10:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 10:45 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 12:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 12:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 12:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 12:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 14:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 14:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 15:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 15:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:35 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 01:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 01:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 01:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 02:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 02:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 03:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 03:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 05:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 07:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 07:40 | low>min(open,close) |
| 5m | bid | 2024-10-10 08:40 | low>min(open,close) |
| 5m | bid | 2024-10-10 09:40 | low>min(open,close) |
| 5m | bid | 2024-10-10 09:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 10:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 10:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 10:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 11:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 11:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 12:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 12:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 12:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 12:35 | low>min(open,close) |
| 5m | bid | 2024-10-10 14:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 15:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 16:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 17:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 17:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 17:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 18:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 18:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 18:40 | low>min(open,close) |
| 5m | bid | 2024-10-10 19:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 20:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 20:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 20:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:35 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:40 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:35 | low>min(open,close) |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
