# Data quality: EURUSD 1h

- **Bars:** 82497 1h bars, 2013-07-01 00:00 UTC to 2026-09-30 23:00 UTC
- **Result:** pass
- **Holiday windows (New York):** Christmas 12-24 17:00 to 12-25 17:00; New Year 12-31 17:00 to 01-01 17:00

## Failures

None.

## Accepted exceptions

7 bar-level failures listed in `docs/data-quality-exceptions.csv` and accepted (bars kept as exported), largest 0.7 pips.

## Notes

- 705 gaps longer than one bar, within the weekend and holiday windows or under 4 h outside them
- 0 bars with zero volume on a side (dropped as invalid), 0 of them on weekdays
- accepted data hole (listed in docs/data-quality-gap-exceptions.csv): gap 2024-12-02 00:00 UTC to 2024-12-02 19:00 UTC, 19.00 h outside weekends and holidays
- accepted data hole (listed in docs/data-quality-gap-exceptions.csv): gap 2024-12-02 20:00 UTC to 2024-12-03 04:00 UTC, 8.00 h outside weekends and holidays
- accepted data hole (listed in docs/data-quality-gap-exceptions.csv): gap 2024-12-03 05:00 UTC to 2024-12-04 03:00 UTC, 22.00 h outside weekends and holidays
- accepted data hole (listed in docs/data-quality-gap-exceptions.csv): gap 2024-12-04 04:00 UTC to 2024-12-05 16:00 UTC, 36.00 h outside weekends and holidays
- accepted data hole (listed in docs/data-quality-gap-exceptions.csv): gap 2024-12-05 17:00 UTC to 2024-12-06 21:00 UTC, 28.00 h outside weekends and holidays
