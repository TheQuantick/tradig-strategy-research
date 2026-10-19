## Why

Study 1 showed that the M/W neckline breakout loses money on its own on all timeframes (NO-GO, 2014-2026). The idea tested here is that the breakouts which agree with the SMA20/SMA50 trend may still carry an edge, and that a minimum gap between the two averages may sharpen that further. The rules are fully settled in `docs/breakout-trend-filter-spec.md`, so the study can now be built: first in Python for a fast exploratory test, then natively in JForex to validate the Python results.

## What Changes

- New Python research engine in this project. It reuses study 1's pattern detector, copied from the frozen tag `mw-s1-freeze` (commit `68f9e78`) with no change to its logic.
- Entries on a neckline breakout, taken only when SMA20 vs SMA50 (bid close) agrees with the breakout direction. Exits are the pattern exits (fixed stop at P4/P5, first opposite confirmed turning point, 60-bar time stop).
- An optional minimum-gap filter, |SMA20 − SMA50| ÷ ATR(14). Its cut-off is calibrated per pair and timeframe as the 40th percentile on in-sample trades. It warns when there are fewer than 93 in-sample trades.
- In-sample / out-of-sample split by calendar time. IS is entries before 2021-08-25T00:00Z and OOS is entries from then on. Every pass/fail decision uses OOS only.
- Bars: JForex's own 15m bid/ask candles (study 1's export); 1h and 4h are built from them on UTC boundaries, which is how the JForex feed delivers its 1h and 4h candles, and checked against JForex's own candles for every pair. Study 1 aggregated at 17:00 New York instead.
- Two controls per pair, timeframe and version: random direction (p_rd) and random filter (p_rf). Each member's p-value is max(p_rd, p_rf). Holm correction runs within each pair over 6 members (3 timeframes × gap off/on). Results are per pair and descriptive; nothing is pooled across pairs.
- A native, single-module JForex strategy that runs in the headless tester and in the platform. It is validated trade by trade against the Python engine on a USDJPY sample.
- The study is **exploratory**: the 2014-2026 window has already been seen through study 1. A pass is a lead to confirm on fresh data, not a GO.

## Capabilities

### New Capabilities

- `market-data`: JForex 15m bid/ask candles for eleven FX pairs, 1h and 4h built on UTC boundaries and checked against JForex, bar validity, UTC time handling, and the swap table and rollover clock.
- `swing-pattern-detection`: σ, θ, confirmed turning points and the four setups (DB, DT, HS, IHS), restated from study 1's frozen detector.
- `trade-execution`: bar-by-bar trading with the trend filter, the optional gap filter, fills, the pattern exits, costs, sizing and the step order within a bar.
- `gap-calibration`: the IS/OOS split, how `min_gap` is calculated per pair and timeframe, and the minimum-sample warning.
- `decision`: the random-direction and random-filter controls, the per-member p-value, Holm within each pair, the pass rule and the reported diagnostics and benchmarks.
- `reference-validation`: the native JForex strategy and the trade-by-trade comparison with the Python engine.

### Modified Capabilities

None. This project has no existing specs. Study 1's specs in `strategies/MW-patterns-forex` are not changed.

## Impact

- New code only, all under `strategies/MW-with-trend_filter/`: `engine/`, `tests/`, `java/jforex/`, `notebooks/`, `outputs/`.
- Engine files are copied from `mw-s1-freeze`. `strategies/MW-patterns-forex` is read and never modified.
- Data needed before any run: the 15m bid/ask export for the eleven pairs, 2013-07-01 to 2026-09-30 (study 1's files), and one month of JForex 1h and 4h candles per pair for the aggregation check. Study 1's reconstructed swap table is copied in.
- JForex: one new strategy class, run with the existing headless tester (`java/tester/HeadlessRunner.java` pattern).
