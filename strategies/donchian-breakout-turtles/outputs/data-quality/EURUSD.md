# Data quality: EURUSD

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURUSD_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURUSD_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURUSD_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| EURUSD_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| EURUSD_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (132)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 4h | ask | 2024-10-10 21:00 | max(open,close)>high |
| 4h | ask | 2024-10-15 17:00 | max(open,close)>high |
| 4h | ask | 2024-10-16 17:00 | max(open,close)>high |
| 4h | ask | 2024-10-18 01:00 | max(open,close)>high |
| 4h | ask | 2024-10-29 17:00 | max(open,close)>high |
| 4h | bid | 2024-10-15 13:00 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 06:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 10:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 10:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 12:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 14:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 19:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:35 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:15 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:20 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:25 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:35 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:40 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:50 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 00:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 02:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 02:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:40 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 07:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 07:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 12:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 14:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 14:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:40 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:55 | max(open,close)>high |
| 5m | bid/ask | 2024-10-10 03:00 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 03:10 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 04:25 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 05:35 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 05:55 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 06:05 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 06:10 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 06:50 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 07:05 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 07:15 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 07:25 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 07:55 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 09:00 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 09:30 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 09:35 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 10:00 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 11:40 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 11:45 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 11:50 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 12:10 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 13:40 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 15:00 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 15:20 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 15:45 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 16:05 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 17:10 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 17:50 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 19:55 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 23:20 | ask close < bid close |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
