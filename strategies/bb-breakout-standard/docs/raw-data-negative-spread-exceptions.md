# Raw data negative-spread defects — ACCEPTED

**Status: accepted, 2026-09-14.** Same treatment as `raw-data-ohlc-defects.md`: rather than
re-exporting, the project owner accepted these specific, already-identified bars (`ask_close <
bid_close`) as a known raw-data limitation. This file is the authoritative exception list
`strategy/quality.py` loads (`Paths.known_negative_spread_exceptions`,
`load_known_negative_spread_exceptions`): each row is matched by **exact (timestamp, close_bid,
close_ask) value** and excluded from `bid_ask_check`'s `negative_spread_count` /
`row_passed` verdict, counted instead as `known_negative_spread_excluded_count`. If the underlying raw
file ever changes, the exact values stop matching and the exception silently stops applying — a *new*
negative spread at the same timestamp still fails loudly. Do not hand-edit the CSV; regenerate it if
the exception set needs to change.

## Summary

**47 negative-spread bars** across 3 instruments, 3 timeframes. Two distinct, unrelated patterns:

- **41 of 47 fall inside the already-accepted October 2024 window** (`2024-10-09`/`2024-10-10`):
  EURUSD 5m (29) and 15m (11), plus 2 of AUDUSD 5m's 3. Same root cause as
  `raw-data-ohlc-defects.md` — one bad export day, magnitude a consistent -0.00001 to -0.00002
  (a fraction of a pip).
- **6 unrelated to October 2024**, two separate new clusters:
  - **AUDUSD 5m + 15m, 2026-07-30** (1 bar each, same timestamp/values): a single isolated point
    near the end of the archive, magnitude -0.00003.
  - **EURGBP 1H, three separate days** (`2024-12-31`, `2025-01-16`, `2025-03-03`): scattered, not
    clustered together. Two are larger than anything else in this set (-0.00011 and -0.00009, ~1-1.1
    pips) — the only negative-spread defects here that are not a fraction-of-a-pip rounding-scale
    artifact.

Full itemized list: [`raw-data-negative-spread-exceptions.csv`](raw-data-negative-spread-exceptions.csv).
