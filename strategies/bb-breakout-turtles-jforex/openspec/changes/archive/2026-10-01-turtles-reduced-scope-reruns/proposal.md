## Why

The TSR-4 evaluation stopped at 45 of 60 runs over a one-year window. That window was chosen only to keep the 5m runs tractable, and at 5m and 15m most of the loss is cost. The one-year sample left every 1d and 4h combination below the 30-position minimum. This change drops the fine timeframes and USD/CHF, and reruns the rest over six years. The remaining combinations then have enough positions to judge hypotheses (A) and (B), and their signals line up with the TSR-3 benchmark again.

## What Changes

- **Reduced grid:** 3 instruments (EUR/USD, USD/JPY, GBP/USD) × 3 host timeframes (1d, 4h, 1h) × 3 modes (R0 `FIXED`, R1 `UNITS_ONLY`, R2 `FULL`) = 27 Historical Tester runs. USD/CHF and the 15m and 5m timeframes are dropped.
- **Six-year window:** every run uses **2020-09-01 00:00 → 2026-09-22 23:59**, the TSR-3 window, so host signals are comparable with TSR-3.
- **All 27 runs are new.** None of the TSR-4 one-year runs is reused. The older six-year logs are not reused either, because their end dates differ and their strategy build cannot be verified (see design.md).
- **Other settings unchanged:** every tester setting and strategy parameter stays as in TSR-4 (Every tick, USD, 50,000, riskPerN 0.01, stopNTest 2.0, diagnostic dumps off). Run order per combination stays R1, then R0 with R1's `MATCHED_SIZE`, then R2.
- **New run sheet:** `docs/run-sheet-reduced-scope.md` records the 27 runs. `docs/run-sheet.md` is kept unchanged as the record of the TSR-4 one-year runs.
- **Analysis:** the analysis module is parameterised by run sheet, window, grid and m. A second notebook reports the 27 runs with the same checks as the TSR-4 notebook. The multiple-comparison family becomes **m = 9** (Bonferroni 0.05/9 ≈ 0.0056), and the consistency rule uses the 1d/4h/1h adjacency.
- **Execution:** manual runs in the JForex Historical Tester GUI, as in TSR-4. The headless runner in `tester/` is not used.
- **TSR-4 supersession:** TSR-4 tasks 3.5 (60 runs) and 3.6 (results table) are superseded by this change. They are marked as such and the `bb-breakout-turtles-jforex` change is archived, so one open change owns the evaluation.

**Non-goals:**
- Any change to the strategy source, its signal, its position management or its diagnostics.
- Reinstating USD/CHF, 15m or 5m.
- Fixing or using the headless tester runner.
- Comparison against the TSR-3 benchmark's own P&L.
- Defining a test statistic for the Bonferroni route (still open from TSR-4).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. No strategy behaviour changes; the change is a run plan, a run sheet and analysis. The change sets `skip_specs: true`.

## Impact

- **Docs:** new `docs/run-sheet-reduced-scope.md`. `docs/run-sheet.md` is unchanged.
- **Analysis code:** `analysis/tester_logs.py` and `analysis/plots.py` lose their hard-coded TSR-4 grid, window and m. The TSR-4 notebook must still rebuild to the same results. A new notebook and builder are added under `notebooks/`.
- **Strategy:** none. `src/BbTurtleBreakout.java` and the compiled `.jfx` are used as they are at `main` `fadd977`.
- **Platform and data:** the JForex Historical Tester in Every-tick mode over six years. Daily BID history must reach 150 trading days before 2020-09-01 (about January 2020). 1h Every-tick runs over six years take much longer than the one-year runs did.
- **Operator workload:** 27 manual runs, ordered by combination (R1 → R0 → R2). R0 depends on R1's printed `MATCHED_SIZE`.
- **OpenSpec:** the `bb-breakout-turtles-jforex` change is archived once its tasks 3.5 and 3.6 are marked superseded. Its delta specs are already in the main specs.
