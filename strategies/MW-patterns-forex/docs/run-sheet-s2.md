# Run sheet: S2, trend with pattern filter (directive-s2 v1)

Record of the runs, checks and decisions of OpenSpec change `s2-trend-pattern-filter-go-nogo`, in the order they happen. Times are UTC unless stated.

## Breakouts from the frozen S1 engine (tasks 3.1, 3.2)

### 3.2 Check against the frozen S1 run, USDJPY (2026-10-09)

- **Run:** `uv run python -m analysis.s2_breakout_check`. Whole USDJPY window, up to 2026-09-30 17:00 New York. Outputs: `outputs/s2/validation/breakouts_USDJPY_<tf>.jsonl` and `breakouts_USDJPY_summary.json`.
- **Checks, all passed on 15m, 1h, 4h and 1d:**
  - the breakout list equals the frozen engine's "signal" events, one per bar;
  - zero "position_open" discards, and no bar with breakouts in both directions;
  - each breakout whose next bar opens on or after 2014-01-01 matches one trade in the frozen `outputs/usdjpy/<tf>/s1_trades.csv`, by signal bar and direction, in order.

| Timeframe | Bars | Breakouts | Long | Short | Before 2014 | Matched S1 trades |
|---|---|---|---|---|---|---|
| 15m | 330,403 | 2,047 | 1,032 | 1,015 | 77 | 1,970 |
| 1h | 82,606 | 520 | 272 | 248 | 19 | 501 |
| 4h | 20,658 | 131 | 76 | 55 | 5 | 126 |
| 1d | 3,448 | 28 | 16 | 12 | 0 | 28 |

No timeframe has a breakout on the last bar.
