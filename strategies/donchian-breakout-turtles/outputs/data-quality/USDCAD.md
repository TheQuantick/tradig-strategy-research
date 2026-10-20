# Data quality: USDCAD

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| USDCAD_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| USDCAD_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| USDCAD_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| USDCAD_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| USDCAD_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (45)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-09 23:30 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:40 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:45 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:50 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 00:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 02:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 07:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 10:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 12:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 13:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 13:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 14:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 14:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 17:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 17:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 18:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 19:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 19:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:30 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:20 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:25 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:40 | low>min(open,close) |

## 4h bars with high = low or zero volume (0)

Kept in the backtest.

None.
