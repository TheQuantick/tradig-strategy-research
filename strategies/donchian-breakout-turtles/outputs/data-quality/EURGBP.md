# Data quality: EURGBP

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURGBP_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURGBP_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURGBP_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| EURGBP_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| EURGBP_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (107)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 1d | bid | 2024-10-20 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-14 09:00 | low>min(open,close) |
| 4h | bid | 2024-10-15 17:00 | low>min(open,close) |
| 4h | bid | 2024-10-16 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-17 09:00 | low>min(open,close) |
| 4h | bid | 2024-10-17 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-18 17:00 | low>min(open,close) |
| 4h | bid | 2024-10-20 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-25 17:00 | low>min(open,close) |
| 4h | bid | 2024-10-30 09:00 | low>min(open,close) |
| 4h | bid | 2024-10-31 09:00 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:45 | low>min(open,close) |
| 5m | ask | 2024-10-10 01:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 02:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 02:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 07:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 08:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 10:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 14:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 15:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 15:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 16:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 18:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 18:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 19:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:55 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 00:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 02:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 07:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:40 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 13:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 14:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:50 | max(open,close)>high |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
