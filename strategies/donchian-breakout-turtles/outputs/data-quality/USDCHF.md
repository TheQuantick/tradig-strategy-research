# Data quality: USDCHF

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| USDCHF_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| USDCHF_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| USDCHF_Daily_Bid_2013.12.31_2026.09.01.parquet | 3296 | 2014-01-01 22:00 | 2026-09-01 21:00 |
| USDCHF_5 Mins_Bid_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |
| USDCHF_5 Mins_Ask_2014.09.01_2026.09.01.parquet | 897900 | 2014-09-01 03:00 | 2026-09-02 02:55 |

## Unexcused failures (0)

None.

## Accepted exceptions (31)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 1d | bid | 2024-10-30 21:00 | max(open,close)>high |
| 4h | bid | 2024-10-10 17:00 | max(open,close)>high |
| 4h | bid | 2024-10-30 21:00 | max(open,close)>high |
| 5m | ask | 2024-10-09 23:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 00:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 01:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 02:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 03:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 04:45 | low>min(open,close) |
| 5m | ask | 2024-10-10 07:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 08:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 09:45 | low>min(open,close) |
| 5m | ask | 2024-10-10 16:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 18:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 20:35 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:00 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:10 | low>min(open,close) |
| 5m | ask | 2024-10-10 21:15 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:20 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:30 | low>min(open,close) |
| 5m | ask | 2024-10-10 22:50 | low>min(open,close) |
| 5m | ask | 2024-10-10 23:55 | low>min(open,close) |
| 5m | bid | 2024-10-09 23:40 | low>min(open,close) |

## 4h bars with high = low or zero volume (2)

Kept in the backtest.

| Side | Bar open (UTC) | O | H | L | C | Volume |
| --- | --- | --- | --- | --- | --- | --- |
| bid | 2023-12-25 02:00 | 0.85595 | 0.85595 | 0.85595 | 0.85595 | 0.0 |
| ask | 2023-12-25 02:00 | 0.85938 | 0.85938 | 0.85938 | 0.85938 | 0.0 |
| bid | 2023-12-25 06:00 | 0.85595 | 0.85595 | 0.85595 | 0.85595 | 0.0 |
| ask | 2023-12-25 06:00 | 0.85938 | 0.85938 | 0.85938 | 0.85938 | 0.0 |
