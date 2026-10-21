# Data quality: EURUSD 1h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURUSD_Hourly_Bid_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |
| EURUSD_Hourly_Ask_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (41)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 1h | ask | 2024-10-10 21:00 | max(open,close)>high |
| 1h | ask | 2024-10-15 04:00 | max(open,close)>high |
| 1h | ask | 2024-10-15 05:00 | max(open,close)>high |
| 1h | ask | 2024-10-15 07:00 | max(open,close)>high |
| 1h | ask | 2024-10-15 20:00 | max(open,close)>high |
| 1h | ask | 2024-10-16 17:00 | max(open,close)>high |
| 1h | ask | 2024-10-17 20:00 | max(open,close)>high |
| 1h | ask | 2024-10-18 04:00 | max(open,close)>high |
| 1h | ask | 2024-10-18 07:00 | max(open,close)>high |
| 1h | ask | 2024-10-18 17:00 | max(open,close)>high |
| 1h | ask | 2024-10-21 06:00 | max(open,close)>high |
| 1h | ask | 2024-10-21 19:00 | max(open,close)>high |
| 1h | ask | 2024-10-22 03:00 | max(open,close)>high |
| 1h | ask | 2024-10-22 23:00 | max(open,close)>high |
| 1h | ask | 2024-10-23 05:00 | max(open,close)>high |
| 1h | ask | 2024-10-23 06:00 | max(open,close)>high |
| 1h | ask | 2024-10-23 07:00 | max(open,close)>high |
| 1h | ask | 2024-10-24 05:00 | max(open,close)>high |
| 1h | ask | 2024-10-25 03:00 | max(open,close)>high |
| 1h | ask | 2024-10-25 19:00 | max(open,close)>high |
| 1h | ask | 2024-10-28 22:00 | max(open,close)>high |
| 1h | ask | 2024-10-28 23:00 | max(open,close)>high |
| 1h | ask | 2024-10-29 20:00 | max(open,close)>high |
| 1h | ask | 2024-10-30 03:00 | max(open,close)>high |
| 1h | ask | 2024-10-30 19:00 | max(open,close)>high |
| 1h | ask | 2024-10-30 22:00 | max(open,close)>high |
| 1h | ask | 2024-10-31 04:00 | max(open,close)>high |
| 1h | ask | 2024-10-31 15:00 | max(open,close)>high |
| 1h | bid | 2024-10-10 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-11 19:00 | low>min(open,close) |
| 1h | bid | 2024-10-15 16:00 | low>min(open,close) |
| 1h | bid | 2024-10-17 22:00 | low>min(open,close) |
| 1h | bid | 2024-10-21 15:00 | low>min(open,close) |
| 1h | bid | 2024-10-22 05:00 | low>min(open,close) |
| 1h | bid | 2024-10-22 23:00 | low>min(open,close) |
| 1h | bid | 2024-10-23 06:00 | low>min(open,close) |
| 1h | bid | 2024-10-23 10:00 | low>min(open,close) |
| 1h | bid | 2024-10-23 20:00 | low>min(open,close) |
| 1h | bid | 2024-10-24 22:00 | low>min(open,close) |
| 1h | bid | 2024-10-25 11:00 | low>min(open,close) |
| 1h | bid | 2024-10-25 20:00 | low>min(open,close) |

## Bars with high = low or zero volume

2 bars (either side). Kept in the backtest.

