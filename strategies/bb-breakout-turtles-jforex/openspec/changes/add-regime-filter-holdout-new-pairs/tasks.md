## 1. Tooling (design D5)

- [x] 1.1 In `analysis/tester_logs.py`, allow `Study.mode = None` (expected mode taken from each run's sheet row), carry the sheet mode on each run and include it in the run label when the study mixes modes, and define `HOLDOUT_NEW_PAIRS` (sheet `docs/run-sheet-holdout-new-pairs.md`, window 2014-09-01 → 2020-08-31, AUD/USD, NZD/USD, USD/CAD, 4h/1h, `messages=outputs/messages-holdout-new-pairs`, `regime_runs=True`, `mode=None`). Verify: `validation_table` for `HOLDOUT` and `HOLDOUT_FULL` and the TSR-7/TSR-8/TSR-9/FULL config hashes are unchanged.
- [x] 1.2 In `analysis/regime_holdout.py`, add a `mode` argument to `load_runs` (no mode: current behaviour). Verify: the TSR-9 primary (n 382, mean +0.0004 N, p 0.5059) and the FULL primary (n 382, mean +0.066 N, p 0.2702 at α 0.025) are reproduced, and both earlier notebooks rebuild without changes to their outputs' numbers.

## 2. Data and conversion check (design D2)

- [x] 2.1 With no headless run going, seed `~/JForex4/.cache-headless` for AUDUSD, NZDUSD and USDCAD, years 2013–2020, with `tester/seed-cache.sh`. Verify: each instrument folder exists in the headless cache with those years.
- [x] 2.2 Run one R1, filter-off, 4h headless smoke run per pair over 2020-09-01 → 2020-11-30, logging to `outputs/messages-holdout-new-pairs/smoke/`. Verify: `ASSERTIONS PASS` with `REGIME_AVAILABLE`, `HEADLESS_DONE complete=true`, every `ENTER` has a finite `dv > 0`, and for USD/CAD `dv` = `N / price` within 0.5% at each entry. If any check fails, stop and diagnose before section 4.

## 3. Run sheet (design D1)

- [x] 3.1 Create `docs/run-sheet-holdout-new-pairs.md` in the TSR-9 format: fixed settings (mode per row), the build (`876bbe1`, `.java` sha256), the log folder, the header check, the smoke-run table, the 24 runs rows in the D1 order (R1 off, R1 on, FULL off, FULL on; 4h before 1h; AUD/USD, NZD/USD, USD/CAD), and the commands table. Verify: `load_run_sheet(HOLDOUT_NEW_PAIRS)` returns 24 rows with the right mode and run per row, and the driver extracts 24 commands with `HOLDOUT_SHEET` set.

## 4. Holdout runs (headless, one at a time)

- [ ] 4.1 Commit the tooling and sheet, then run the 24 rows with the driver under the watchdog (`HOLDOUT_SHEET`, `HOLDOUT_OUT` set). Verify per row: `ASSERTIONS PASS` (with `REGIME_AVAILABLE`, and `FULL_FILL` on FULL rows), `HEADLESS_DONE complete=true`, header `mode`/`regimeFilter`/`instrument`/`period` matching its row, the full window, `regimeRejected` equal to the `pass=false` `REGIME` lines on ON rows and 0 on OFF rows.
- [ ] 4.2 Validate all 24 logs with `validation_table(HOLDOUT_NEW_PAIRS)` and record them in the run sheet. Verify: no blocking issue. Do not compute any result metric before this passes.

## 5. Tests and findings (design D3, D4)

- [ ] 5.1 Run the two D3 tests at α = 0.025 each: R1 on rows 7–12, FULL on rows 19–24. Verify: a rerun gives the same p for each; each statistic matches the pooled mean computed by hand from the logs; position counts equal `positionsClosed`.
- [ ] 5.2 Produce the D4 tables a–f. Verify: no table carries a p-value, and each table's position counts reconcile with the validation table.
- [ ] 5.3 Build the notebook from `notebooks/build_notebook_holdout_new_pairs.py` and write `notebooks/findings_holdout_new_pairs.md`. They must include both decisions per D3, the power statement with realised MDEs, and the disclosures: the filter decision was closed and this is a replication on new pairs; the filter was found on 2020–2026 benchmark trades that included AUD/USD and USD/CAD; the base signal was studied on these pairs by `bb-breakout-standard` (2015–2022); this change is its own α family; any run restarts and positions open at the end. Verify: every number in findings appears in a notebook table, and the notebook runs top to bottom without errors.
