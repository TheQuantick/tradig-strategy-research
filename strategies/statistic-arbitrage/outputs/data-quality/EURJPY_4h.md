# Data quality: EURJPY 4h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| EURJPY_4 Hours_Bid_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |
| EURJPY_4 Hours_Ask_2014.08.31_2026.09.01.parquet | 18712 | 2014-09-01 01:00 | 2026-09-02 01:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (0)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

None.

## Bars with high = low or zero volume

0 bars (either side). Kept in the backtest.

