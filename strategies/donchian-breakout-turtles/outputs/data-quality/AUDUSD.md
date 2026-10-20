# Data quality: AUDUSD

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| AUDUSD_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| AUDUSD_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| AUDUSD_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| AUDUSD_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| AUDUSD_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (37)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-09 23:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 00:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 07:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 11:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 13:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 13:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:40 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:50 | max(open,close)>high |
| 5m | bid/ask | 2024-10-09 23:15 | ask close < bid close |
| 5m | bid/ask | 2024-10-10 00:05 | ask close < bid close |
| 5m | bid/ask | 2026-07-30 23:55 | ask close < bid close |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
