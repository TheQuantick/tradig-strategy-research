# Data quality: EURUSD 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURUSD_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| EURUSD_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (25)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | ask | 2024-10-10 02:45 | low>min(open,close) |
| 15m | ask | 2024-10-10 04:15 | low>min(open,close) |
| 15m | ask | 2024-10-10 16:30 | low>min(open,close) |
| 15m | ask | 2024-10-10 20:45 | low>min(open,close) |
| 15m | bid | 2024-10-09 23:45 | low>min(open,close) |
| 15m | bid | 2024-10-10 04:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 05:15 | max(open,close)>high |
| 15m | bid | 2024-10-10 05:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 06:15 | max(open,close)>high |
| 15m | bid | 2024-10-10 09:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 10:15 | max(open,close)>high |
| 15m | bid | 2024-10-10 16:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 19:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 23:30 | max(open,close)>high |
| 15m | bid/ask | 2024-10-10 03:00 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 04:15 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 05:45 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 06:00 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 07:15 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 07:45 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 11:30 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 12:00 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 13:30 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 17:00 | ask close < bid close |
| 15m | bid/ask | 2024-10-10 19:45 | ask close < bid close |

## Bars with high = low or zero volume

560 bars (either side). Kept in the backtest.

