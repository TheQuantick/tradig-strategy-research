# Data quality: AUDUSD 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| AUDUSD_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| AUDUSD_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (7)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | bid | 2024-10-10 03:45 | max(open,close)>high |
| 15m | bid | 2024-10-10 06:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 07:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 11:15 | max(open,close)>high |
| 15m | bid | 2024-10-10 15:00 | max(open,close)>high |
| 15m | bid | 2024-10-10 16:30 | max(open,close)>high |
| 15m | bid/ask | 2026-07-30 23:45 | ask close < bid close |

## Bars with high = low or zero volume

73 bars (either side). Kept in the backtest.

