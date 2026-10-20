# Data quality: NZDUSD

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| NZDUSD_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| NZDUSD_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| NZDUSD_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| NZDUSD_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| NZDUSD_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (125)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 5m | ask | 2024-10-09 23:25 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:35 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:45 | low>min(open,close) |
| 5m | ask | 2024-10-09 23:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 00:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 01:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 02:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 03:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 04:45 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 05:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 05:55 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 06:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 06:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 07:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 07:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 07:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 08:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 09:40 | low>min(open,close) |
| 5m | ask | 2024-10-10 10:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 11:05 | low>min(open,close) |
| 5m | ask | 2024-10-10 11:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 12:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 12:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 13:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 13:10 | max(open,close)>high |
| 5m | ask | 2024-10-10 15:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 16:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 16:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:15 | max(open,close)>high |
| 5m | ask | 2024-10-10 17:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 18:55 | low>min(open,close) |
| 5m | ask | 2024-10-10 19:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:25 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:30 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:35 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 20:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:00 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 21:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:05 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:25 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:40 | max(open,close)>high |
| 5m | ask | 2024-10-10 22:50 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:20 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:45 | max(open,close)>high |
| 5m | ask | 2024-10-10 23:55 | max(open,close)>high |
| 5m | bid | 2024-10-09 23:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 00:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 01:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 02:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 03:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 04:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 05:55 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 06:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 07:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 07:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 08:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 09:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 10:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 11:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 13:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 13:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 13:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:10 | max(open,close)>high |
| 5m | bid | 2024-10-10 15:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 17:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 18:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 19:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:30 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 20:45 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:00 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:05 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 21:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:15 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:25 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:40 | max(open,close)>high |
| 5m | bid | 2024-10-10 22:50 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:20 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:35 | max(open,close)>high |
| 5m | bid | 2024-10-10 23:45 | max(open,close)>high |

## 4h bars with high = low or zero volume (1)

Kept in the backtest.

| Side | Bar open (UTC) | O | H | L | C | Volume |
| --- | --- | --- | --- | --- | --- | --- |
| bid | 2023-12-24 22:00 | 0.62789 | 0.62789 | 0.62789 | 0.62789 | 1.2 |
| ask | 2023-12-24 22:00 | 0.63136 | 0.63136 | 0.63136 | 0.63136 | 0.9 |
