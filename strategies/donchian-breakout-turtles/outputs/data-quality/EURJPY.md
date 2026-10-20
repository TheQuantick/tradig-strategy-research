# Data quality: EURJPY

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURJPY_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURJPY_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURJPY_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| EURJPY_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| EURJPY_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (39)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-10 03:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 09:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 15:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 19:35 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:30 | max(open,close)>high |
| 5m | bid | 2024-10-09 23:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 03:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 05:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 05:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 10:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 10:40 | low>min(open,close) |
| 5m | bid | 2024-10-10 12:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 16:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 16:35 | low>min(open,close) |
| 5m | bid | 2024-10-10 17:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 18:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 18:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 19:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 19:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 20:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:35 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:55 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:30 | low>min(open,close) |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
