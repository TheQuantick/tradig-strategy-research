# Data quality: NZDJPY

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| NZDJPY_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| NZDJPY_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| NZDJPY_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| NZDJPY_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| NZDJPY_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (67)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-10 00:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 08:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 10:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 11:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 14:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 15:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 15:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 15:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 00:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 01:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 01:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 02:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 03:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 03:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 04:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 05:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 05:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 06:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 06:35 | low>min(open,close) |
| 5m | bid | 2024-10-10 07:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 07:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 12:25 | low>min(open,close) |
| 5m | bid | 2024-10-10 14:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:15 | low>min(open,close) |
| 5m | bid | 2024-10-10 15:20 | low>min(open,close) |
| 5m | bid | 2024-10-10 17:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:30 | low>min(open,close) |
| 5m | bid | 2024-10-10 19:50 | low>min(open,close) |
| 5m | bid | 2024-10-10 20:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:00 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:05 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:35 | low>min(open,close) |
| 5m | bid | 2024-10-10 21:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:10 | low>min(open,close) |
| 5m | bid | 2024-10-10 22:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:45 | low>min(open,close) |
| 5m | bid | 2024-10-10 23:25 | low>min(open,close) |

## 4h bars with high = low or zero volume (2)

Kept in the backtest.

| Side | Bar open (UTC) | O | H | L | C | Volume |
| --- | --- | --- | --- | --- | --- | --- |
| bid | 2023-12-24 22:00 | 89.639 | 89.639 | 89.639 | 89.639 | 0.0 |
| ask | 2023-12-24 22:00 | 89.701 | 89.701 | 89.701 | 89.701 | 0.0 |
| bid | 2023-12-25 06:00 | 89.635 | 89.635 | 89.635 | 89.635 | 5.4 |
| ask | 2023-12-25 06:00 | 90.054 | 90.054 | 90.054 | 90.054 | 6.6 |
