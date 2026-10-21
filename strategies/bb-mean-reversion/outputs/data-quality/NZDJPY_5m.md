# Data quality: NZDJPY 5m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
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

## Bars with high = low or zero volume

1507 bars (either side). Kept in the backtest.

