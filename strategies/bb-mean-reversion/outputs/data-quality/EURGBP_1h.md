# Data quality: EURGBP 1h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURGBP_Hourly_Bid_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |
| EURGBP_Hourly_Ask_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (46)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 1h | bid | 2024-10-10 06:00 | low>min(open,close) |
| 1h | bid | 2024-10-10 08:00 | low>min(open,close) |
| 1h | bid | 2024-10-10 23:00 | low>min(open,close) |
| 1h | bid | 2024-10-11 03:00 | low>min(open,close) |
| 1h | bid | 2024-10-11 18:00 | low>min(open,close) |
| 1h | bid | 2024-10-14 01:00 | low>min(open,close) |
| 1h | bid | 2024-10-14 09:00 | low>min(open,close) |
| 1h | bid | 2024-10-14 23:00 | low>min(open,close) |
| 1h | bid | 2024-10-15 05:00 | low>min(open,close) |
| 1h | bid | 2024-10-15 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-16 05:00 | low>min(open,close) |
| 1h | bid | 2024-10-16 06:00 | low>min(open,close) |
| 1h | bid | 2024-10-16 16:00 | low>min(open,close) |
| 1h | bid | 2024-10-16 19:00 | low>min(open,close) |
| 1h | bid | 2024-10-16 21:00 | low>min(open,close) |
| 1h | bid | 2024-10-16 23:00 | low>min(open,close) |
| 1h | bid | 2024-10-17 03:00 | low>min(open,close) |
| 1h | bid | 2024-10-17 12:00 | low>min(open,close) |
| 1h | bid | 2024-10-17 18:00 | low>min(open,close) |
| 1h | bid | 2024-10-17 21:00 | low>min(open,close) |
| 1h | bid | 2024-10-18 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-20 21:00 | low>min(open,close) |
| 1h | bid | 2024-10-21 14:00 | low>min(open,close) |
| 1h | bid | 2024-10-21 22:00 | low>min(open,close) |
| 1h | bid | 2024-10-23 04:00 | low>min(open,close) |
| 1h | bid | 2024-10-24 02:00 | low>min(open,close) |
| 1h | bid | 2024-10-24 04:00 | low>min(open,close) |
| 1h | bid | 2024-10-25 02:00 | low>min(open,close) |
| 1h | bid | 2024-10-25 11:00 | low>min(open,close) |
| 1h | bid | 2024-10-25 17:00 | low>min(open,close) |
| 1h | bid | 2024-10-25 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-28 13:00 | low>min(open,close) |
| 1h | bid | 2024-10-28 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-29 09:00 | low>min(open,close) |
| 1h | bid | 2024-10-29 16:00 | low>min(open,close) |
| 1h | bid | 2024-10-29 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-30 04:00 | low>min(open,close) |
| 1h | bid | 2024-10-30 08:00 | low>min(open,close) |
| 1h | bid | 2024-10-30 09:00 | low>min(open,close) |
| 1h | bid | 2024-10-30 11:00 | low>min(open,close) |
| 1h | bid | 2024-10-30 22:00 | low>min(open,close) |
| 1h | bid | 2024-10-31 09:00 | low>min(open,close) |
| 1h | bid | 2024-10-31 14:00 | low>min(open,close) |
| 1h | bid/ask | 2024-12-31 11:00 | ask close < bid close |
| 1h | bid/ask | 2025-01-16 23:00 | ask close < bid close |
| 1h | bid/ask | 2025-03-03 10:00 | ask close < bid close |

## Bars with high = low or zero volume

7 bars (either side). Kept in the backtest.

