## Why

The host exit is a close through the middle band. It gives back part of every winner and holds every loser until price has retraced to the mean. Exiting at the first close back inside the band, right after the breakout, should cut both tails. This change tests whether that raises cumulative P&L significantly (`docs/change-add-exit-condition.md`).

## What Changes

- **New strategy parameter `exitMode`:** `MIDDLE_BAND` (default, today's behaviour) or `FIRST_CLOSE_INSIDE`.
- **New exit rule `FIRST_CLOSE_INSIDE`:**
  - Long: `EXIT` at the close of bar `t` when `close[t-1] > upper[t-2]` and `close[t] <= upper[t-1]`.
  - Short: `EXIT` at the close of bar `t` when `close[t-1] < lower[t-2]` and `close[t] >= lower[t-1]`.

  It always fires on the same bar as the middle-band exit or earlier, so no middle-band backstop is kept in this mode (design D1–D2).
- **Run header:** `RUN_HEADER` gains `exitMode=`, so every log names its exit variant.
- **Comparison runs:** 9 new Historical Tester runs, all R1 `UNITS_ONLY` with `exitMode=FIRST_CLOSE_INSIDE`. They cover EUR/USD, USD/JPY and GBP/USD × 1d, 4h and 1h, over the TSR-7 window (2020-09-01 → 2026-09-22) with TSR-7's settings. The baseline is the 9 existing TSR-7 R1 runs, so the middle-band side is not rerun. One regression run checks that the new build with `MIDDLE_BAND` reproduces a TSR-7 R1 log.
- **Separate logs:** new-exit logs go to `outputs/messages-exit-inside/`, recorded in a new run sheet `docs/run-sheet-exit-inside.md`. `outputs/messages/` and the TSR-7 run sheet are left untouched.
- **Hypothesis test:**
  - H0: Δ = cumulative P&L(first close inside) − cumulative P&L(middle band) ≤ 0.
  - H1: Δ > 0.
  - Δ is tested as the sum of per-trade differences over entries matched by timestamp, using a one-sided paired bootstrap pooled across the 9 cells at α = 0.05. Per-cell results are descriptive.
  - Secondary, descriptive only: per-trade P&L dispersion, tails and max drawdown, for the variance-reduction claim (design D5).

**Non-goals:**
- R0 `FIXED` and R2 `FULL` runs with the new exit. R1 never adds Units, so the exit effect is isolated from pyramiding.
- Any other exit variant, a middle-band backstop, or changes to entry, squeeze, stop or sizing.
- Changing the default behaviour. With `exitMode=MIDDLE_BAND` the strategy is identical to the TSR-7 build (`fadd977`).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `squeeze-breakout-signal`: "Exit signals" becomes selectable by `exitMode`, adding the first-close-inside rule and its edge cases.
- `turtle-position-management`: "Evaluation modes and parameters" lists `exitMode` among the user-modifiable parameters.
- `run-diagnostics`: "Run header" includes `exitMode`.

## Impact

- **Strategy:** `src/BbTurtleBreakout.java`:
  - a new `@Configurable` `exitMode`;
  - the exit comparison in `signal()` (currently lines 693–694);
  - the `RUN_HEADER` line.

  The compiled `.jfx` is rebuilt, and its sha256 is recorded in the new run sheet.
- **Analysis:** `analysis/tester_logs.py` gains a `Study` for the exit-inside runs, with log lookup in `outputs/messages-exit-inside/`. The header check tolerates TSR-7 logs that have no `exitMode` (read as `MIDDLE_BAND`). A new notebook builder runs the paired comparison against the TSR-7 R1 logs. The TSR-4 and TSR-7 notebooks must rebuild unchanged.
- **Docs:** new `docs/run-sheet-exit-inside.md`.
- **Operator workload:** 10 manual GUI runs (9 + 1 regression). No R0/R1 ordering dependency.
