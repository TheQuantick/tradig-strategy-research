# Data quality: USDCHF 1h

Result: **PASS**. Checks: no duplicate timestamps; identical bid and ask timestamps; low <= min(open, close) and max(open, close) <= high; ask close >= bid close.

## Files

| File | Rows | First bar (UTC) | Last bar (UTC) |
| --- | --- | --- | --- |
| USDCHF_Hourly_Bid_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |
| USDCHF_Hourly_Ask_2014.09.01_2026.09.01.parquet | 74825 | 2014-09-01 03:00 | 2026-09-02 02:00 |

## Unexcused failures (0)

None.

## Accepted exceptions (14)

Known defects matched exactly against the bb-breakout-standard defect CSVs. These bars stay in the backtest.

| Timeframe | Side | Bar open (UTC) | Check |
| --- | --- | --- | --- |
| 1h | bid | 2024-10-10 17:00 | max(open,close)>high |
| 1h | bid | 2024-10-11 16:00 | max(open,close)>high |
| 1h | bid | 2024-10-15 08:00 | max(open,close)>high |
| 1h | bid | 2024-10-16 09:00 | max(open,close)>high |
| 1h | bid | 2024-10-16 21:00 | max(open,close)>high |
| 1h | bid | 2024-10-23 10:00 | max(open,close)>high |
| 1h | bid | 2024-10-23 18:00 | max(open,close)>high |
| 1h | bid | 2024-10-23 19:00 | max(open,close)>high |
| 1h | bid | 2024-10-24 04:00 | max(open,close)>high |
| 1h | bid | 2024-10-28 02:00 | max(open,close)>high |
| 1h | bid | 2024-10-28 10:00 | max(open,close)>high |
| 1h | bid | 2024-10-29 14:00 | max(open,close)>high |
| 1h | bid | 2024-10-30 21:00 | max(open,close)>high |
| 1h | bid | 2024-10-31 03:00 | max(open,close)>high |

## Bars with high = low or zero volume

11 bars (either side). Kept in the backtest.

