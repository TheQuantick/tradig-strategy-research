## Why

TSR-9 (`2026-10-04-add-regime-filter-holdout`) tested the frozen regime filter on the 2014-09-01 → 2020-08-31 holdout with R1 (`UNITS_ONLY`: one Unit per position, no adds). H0 was not rejected: the 382 filter-on positions averaged +0.0004 N, p = 0.5059. That result stands. R1 left out the Turtle pyramid, which adds up to three Units as a trade moves in its favour, so it cannot say whether the filter's trades pay off once winners are pyramided. This change runs the same test with pyramiding on (`mode=FULL`, R2), on the same holdout, under a test rule fixed before the runs.

## What Changes

- **Runs:** 6 headless filter-on runs, EUR/USD, USD/JPY and GBP/USD × 4h and 1h, `mode=FULL`, `exitMode=MIDDLE_BAND`, `regimeFilter=true`, 2014-09-01 → 2020-08-31, every other setting as TSR-9. No filter-off runs.
- **Regression first:** one headless `mode=FULL`, filter-off run of EUR/USD 4h over TSR-7's window, compared with TSR-7 row 12 (the GUI R2 run). Headless runs have not yet been checked with adds, which are placed tick by tick.
- **Pre-registered test (design D3):**
  - H0: μ ≤ 0, where μ is the mean P&L in N per position over the 6 FULL filter-on runs pooled. H1: μ > 0.
  - Same bootstrap as TSR-9 D5 (stratified by cell, 10,000 resamples, seed 20261002, p = share of resampled means ≤ 0).
  - **α = 0.025**: Bonferroni over the two tests run on this holdout (R1 and FULL).
- **Descriptive comparison with R1:** FULL opens the same positions as R1 and differs only by its added Units, so each FULL filter-on run is set against the TSR-9 R1 filter-on run of the same cell.
- **Tooling:** the holdout driver and watchdog take the run sheet and log folder as parameters; the analysis takes the study, its mode and α as parameters.

**Non-goals:**
- Changing the filter or its thresholds, the exit rule, or the holdout window.
- Filter-off FULL runs on the holdout. So TSR-9's secondaries a (filter on minus off) and b (per-measure replication) are not repeated here.
- Revisiting the TSR-9 R1 decision.
- Any strategy code change: `mode=FULL` and the filter already exist.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The strategy's behaviour does not change; this change is a run grid, a test and its tooling. `.openspec.yaml` sets `skip_specs: true`.

## Impact

- **Strategy:** none. Build `876bbe1` (`src/BbTurtleBreakout.java` sha256 `c52ff11e…`), as TSR-9.
- **Tooling:** `tester/run-holdout.sh` and `tester/holdout-watchdog.sh` read the sheet path and log folder from the environment, with TSR-9's as defaults.
- **Analysis:** `analysis/tester_logs.py` gains a `HOLDOUT_FULL` study and a study-level expected mode; `analysis/regime_holdout.py` takes the study and α; a new notebook builder and findings file for the FULL test.
- **Docs:** new `docs/run-sheet-holdout-full.md`.
- **Run time:** 7 headless runs on cached data, about 10 minutes each.
