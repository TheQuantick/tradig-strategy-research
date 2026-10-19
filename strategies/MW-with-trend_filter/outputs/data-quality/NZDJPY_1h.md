# Data quality: NZDJPY 1h

- **Bars:** 82594 1h bars, 2013-07-01 00:00 UTC to 2026-09-30 23:00 UTC
- **Result:** pass
- **Holiday windows (New York):** Christmas 12-24 17:00 to 12-25 17:00; New Year 12-31 17:00 to 01-01 17:00

## Failures

None.

## Accepted exceptions

3 bar-level failures listed in `docs/data-quality-exceptions.csv` and accepted (bars kept as exported), largest 0.6 pips.

## Notes

- 706 gaps longer than one bar, within the weekend and holiday windows or under 4 h outside them
- 0 bars with zero volume on a side (dropped as invalid), 0 of them on weekdays
- gap 2022-10-07 21:00 UTC to 2022-10-09 22:00 UTC: 1.00 h outside weekends and holidays
- gap 2022-12-23 22:00 UTC to 2022-12-25 23:00 UTC: 1.00 h outside weekends and holidays
- gap 2022-12-30 22:00 UTC to 2023-01-02 00:00 UTC: 2.00 h outside weekends and holidays
- gap 2023-01-02 01:00 UTC to 2023-01-02 03:00 UTC: 2.00 h outside weekends and holidays
- gap 2024-12-25 08:00 UTC to 2024-12-25 23:00 UTC: 1.00 h outside weekends and holidays
