# Data quality: NZDJPY 1h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| NZDJPY_Hourly_Bid_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |
| NZDJPY_Hourly_Ask_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (0)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

None.

## Bars with high = low or zero volume

22 bars (either side). Kept in the backtest.

