# Data quality: EURGBP 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURGBP_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| EURGBP_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (15)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | ask | 2024-10-10 04:15 | low>min(open,close) |
| 15m | ask | 2024-10-10 08:30 | max(open,close)>high |
| 15m | ask | 2024-10-10 17:15 | max(open,close)>high |
| 15m | ask | 2024-10-10 18:45 | max(open,close)>high |
| 15m | ask | 2024-10-10 22:30 | max(open,close)>high |
| 15m | ask | 2024-10-10 23:15 | max(open,close)>high |
| 15m | ask | 2024-10-10 23:30 | max(open,close)>high |
| 15m | ask | 2024-10-10 23:45 | low>min(open,close) |
| 15m | bid | 2024-10-10 00:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 04:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 08:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 09:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 18:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 22:30 | max(open,close)>high |
| 15m | bid | 2024-10-10 23:30 | max(open,close)>high |

## Bars with high = low or zero volume

45 bars (either side). Kept in the backtest.

