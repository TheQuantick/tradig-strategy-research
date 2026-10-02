## 1. Close out TSR-4

- [x] 1.1 In `openspec/changes/bb-breakout-turtles-jforex/tasks.md`, tick 3.5 and 3.6 and append to each: "Superseded by `turtles-reduced-scope-reruns`; not executed as written." (design D7). Verify: the file has no `- [ ]` lines, and both tasks carry the note.
- [x] 1.2 Archive `bb-breakout-turtles-jforex` without a spec sync; its specs are already in `openspec/specs/`. Verify: it is under `openspec/changes/archive/<date>-bb-breakout-turtles-jforex/`, `openspec list` shows only `turtles-reduced-scope-reruns` as active, and `openspec validate --specs` still passes.

## 2. Parameterise the analysis (design D4, D5)

- [x] 2.1 Before any edit, copy the current (gitignored) `outputs/metrics/run_metrics.csv` and `consistency.csv` and note the TSR-4 notebook's config hash (`8b03a1b9c1ad`). Verify: the copy exists in the scratchpad.
- [x] 2.2 Add a frozen `Study` dataclass to `analysis/tester_logs.py` with `name`, `run_sheet`, `start`, `end`, `instruments`, `timeframes`, `m`, `min_positions`. Define `TSR4` with today's values and `REDUCED` with EUR/USD, USD/JPY, GBP/USD × 1d, 4h, 1h, 2020-09-01 → 2026-09-22 and m = 9. Verify: both import, and `TSR4` reproduces every current module constant.
- [x] 2.3 Replace the hard-coded grid, window, run sheet and m in `analysis/tester_logs.py` and `analysis/plots.py` with a `study` argument. This covers the `rangeStart` check, `daily_equity`, the P&L curve origin, captions and grid layouts. Verify: `grep -n "2025-09\|2026-09-28\|M_COMBINATIONS" analysis/` returns nothing outside the `TSR4` definition.
- [x] 2.4 Add the related-instrument part of the consistency rule: EUR/USD ↔ GBP/USD on the same timeframe, `n/a` for USD/JPY. Report it separately from the adjacent-timeframe part. Verify: on the TSR-4 study, the adjacent-timeframe columns equal the `consistency.csv` copied in 2.1, and the new columns are `n/a` wherever a sign is missing.
- [x] 2.5 Pass `TSR4` from `notebooks/build_notebook.py`, then rebuild and execute the TSR-4 notebook. Verify: the regenerated `run_metrics.csv` is identical to the copy from 2.1, the config hash is unchanged, and the notebook has 8 figures and no errors.

## 3. Run sheet (design D1, D3, D6)

- [x] 3.1 Create `docs/run-sheet-reduced-scope.md`, following `docs/run-sheet.md`'s format and fixed-settings tables with the window 2020-09-01 00:00 → 2026-09-22 23:59. It has 27 rows, ordered 1d → 4h → 1h, and R1 → R0 → R2 within each combination. Verify: `load_run_sheet(REDUCED.run_sheet)` returns 27 rows covering every instrument × timeframe × run exactly once.
- [x] 3.2 Record the sha256 of `src/BbTurtleBreakout.jfx` in the run sheet, above the runs table. Verify: it matches `sha256sum src/BbTurtleBreakout.jfx` at `main` `fadd977`.

## 4. Runs (27, GUI Historical Tester)

- [x] 4.1 Before run 1, confirm the tester settings (window, Every tick, USD, 50,000, leverage above 20x) and that `git status src/` is clean. Verify: the first run's `RUN_HEADER` and `RUN_SUMMARY rangeStart=2020-09-01` match the sheet.
- [x] 4.2 Run the 9 **1d** runs. After the first run of each instrument, check that `WARMUP_DAILY` skips occur only at the start. Verify: 9 logs are recorded in the sheet, each with `ASSERTIONS PASS`, a header matching its row, and each R0's `fixedUnits` equal to its R1's `MATCHED_SIZE`.
- [x] 4.3 Run the 9 **4h** runs under the same rules. Verify: as 4.2.
- [x] 4.4 Run the 9 **1h** runs under the same rules. Verify: as 4.2.
- [x] 4.5 Validate all 27 logs with the analysis. Verify: `validation_table(REDUCED)` shows every header matching its row, every `rangeStart` 2020-09-01, and `rangeEnd` no later than 2026-09-22. Every R0's `fixedUnits` equals its R1's `MATCHED_SIZE`. `sum(net)` reconciles with `netPnl` on every run. Any issue is either fixed by a rerun or recorded in the sheet's Notes.

## 5. Results

- [ ] 5.1 Add `notebooks/build_notebook_reduced_scope.py`, producing `notebooks/reduced_scope_analysis.ipynb` with the `REDUCED` study. It has the same sections as the TSR-4 notebook, and its figures and tables go under `outputs/figures/reduced-scope/` and `outputs/metrics/reduced-scope/`. Verify: Restart-and-Run-All completes with no errors and every figure embedded.
- [ ] 5.2 Deliver the per-combination results table (the successor to TSR-4 task 3.6). It covers:
  - R1 − R0 (A: loss dispersion);
  - R2 − R1 (B: summed P&L of added Units);
  - R2 vs R0 net P&L;
  - binding rates and `INSUFFICIENT_DATA` flags;
  - m = 9;
  - both parts of the consistency rule.

  Verify: every cell traces to three run rows in the sheet via `falsification.csv`.
- [ ] 5.3 Write `notebooks/findings_reduced_scope.md` from the tables. State what could not be determined, and do not claim a Bonferroni result. Verify: every number in the findings appears in a notebook table or figure.
