# Data quality: EURUSD

- **Bars:** 330444 15-minute bars, 2013-07-01 00:00 UTC to 2026-09-30 23:45 UTC
- **Result:** pass
- **Holiday windows (New York):** Christmas 12-24 17:00 to 12-25 17:00; New Year 12-31 17:00 to 01-01 17:00

## Failures

None.

## Accepted exceptions

28 bar-level failures listed in `docs/data-quality-exceptions.csv` and accepted (bars kept as exported), largest 0.7 pips.

## Notes

- 705 gaps longer than one bar, within the weekend and holiday windows or under 4 h outside them
- 495 bars with zero volume on a side (dropped by the filter); 0 bars opening in the weekend window
