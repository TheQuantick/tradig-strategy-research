# Data quality: USDCAD 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| USDCAD_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| USDCAD_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (7)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | ask | 2024-10-09 23:30 | low>min(open,close) |
| 15m | ask | 2024-10-10 14:00 | max(open,close)>high |
| 15m | ask | 2024-10-10 17:30 | max(open,close)>high |
| 15m | ask | 2024-10-10 19:15 | max(open,close)>high |
| 15m | ask | 2024-10-10 19:30 | max(open,close)>high |
| 15m | ask | 2024-10-10 21:15 | low>min(open,close) |
| 15m | bid | 2024-10-09 23:30 | low>min(open,close) |

## Bars with high = low or zero volume

97 bars (either side). Kept in the backtest.

