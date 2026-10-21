# Data quality: EURGBP 4h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURGBP_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURGBP_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (10)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 4h | bid | 2024-10-14 09:00 | low>min(open,close) |
| 4h | bid | 2024-10-15 17:00 | low>min(open,close) |
| 4h | bid | 2024-10-16 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-17 09:00 | low>min(open,close) |
| 4h | bid | 2024-10-17 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-18 17:00 | low>min(open,close) |
| 4h | bid | 2024-10-20 21:00 | low>min(open,close) |
| 4h | bid | 2024-10-25 17:00 | low>min(open,close) |
| 4h | bid | 2024-10-30 09:00 | low>min(open,close) |
| 4h | bid | 2024-10-31 09:00 | low>min(open,close) |

## Bars with high = low or zero volume

0 bars (either side). Kept in the backtest.

