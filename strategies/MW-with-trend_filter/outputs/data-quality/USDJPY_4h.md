# Data quality: USDJPY 4h

- **Bars:** 21353 4h bars, 2013-07-01 00:00 UTC to 2026-09-30 20:00 UTC
- **Result:** pass
- **Holiday windows (New York):** Christmas 12-24 17:00 to 12-25 17:00; New Year 12-31 17:00 to 01-01 17:00

## Failures

None.

## Accepted exceptions

1 bar-level failures listed in `docs/data-quality-exceptions.csv` and accepted (bars kept as exported), largest 1.4 pips.

## Notes

- 705 gaps longer than one bar, within the weekend and holiday windows or under 4 h outside them
- 0 bars with zero volume on a side (dropped as invalid), 0 of them on weekdays
