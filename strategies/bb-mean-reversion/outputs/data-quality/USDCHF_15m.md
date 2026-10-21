# Data quality: USDCHF 15m

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| USDCHF_15 Mins_Bid_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |
| USDCHF_15 Mins_Ask_2014.09.01_2026.09.01.parquet | 299300 | 2014-09-01 03:00 | 2026-09-02 02:45 |

## Unexcused failures (0)

None.

## Accepted exceptions (6)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 15m | ask | 2024-10-10 00:30 | low>min(open,close) |
| 15m | ask | 2024-10-10 04:30 | low>min(open,close) |
| 15m | ask | 2024-10-10 07:15 | low>min(open,close) |
| 15m | ask | 2024-10-10 08:00 | low>min(open,close) |
| 15m | ask | 2024-10-10 09:45 | low>min(open,close) |
| 15m | ask | 2024-10-10 20:30 | low>min(open,close) |

## Bars with high = low or zero volume

238 bars (either side). Kept in the backtest.

