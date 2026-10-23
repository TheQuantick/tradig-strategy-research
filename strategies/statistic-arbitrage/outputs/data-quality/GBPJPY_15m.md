# Data quality: GBPJPY 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| GBPJPY_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| GBPJPY_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (11)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | ask | 2019-02-28 12:00 | max(open,close)>high |
| 15m | ask | 2019-02-28 20:00 | max(open,close)>high |
| 15m | ask | 2024-10-10 02:00 | low>min(open,close) |
| 15m | ask | 2024-10-10 04:00 | low>min(open,close) |
| 15m | ask | 2024-10-10 04:45 | low>min(open,close) |
| 15m | ask | 2024-10-10 06:00 | max(open,close)>high |
| 15m | ask | 2024-10-10 11:45 | low>min(open,close) |
| 15m | ask | 2024-10-10 12:15 | max(open,close)>high |
| 15m | ask | 2024-10-10 14:45 | low>min(open,close) |
| 15m | ask | 2024-10-10 19:00 | max(open,close)>high |
| 15m | ask | 2024-10-10 22:15 | max(open,close)>high |

## Bars with high = low or zero volume

83 bars (either side). Kept in the backtest.

