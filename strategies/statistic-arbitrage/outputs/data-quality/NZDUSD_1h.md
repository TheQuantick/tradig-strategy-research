# Data quality: NZDUSD 1h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| NZDUSD_Hourly_Bid_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |
| NZDUSD_Hourly_Ask_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (3)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 1h | bid | 2024-10-11 10:00 | max(open,close)>high |
| 1h | bid | 2024-10-23 01:00 | max(open,close)>high |
| 1h | bid | 2024-10-31 11:00 | max(open,close)>high |

## Bars with high = low or zero volume

14 bars (either side). Kept in the backtest.

