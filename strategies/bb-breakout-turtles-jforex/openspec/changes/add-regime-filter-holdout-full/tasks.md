## 1. Tooling (design D1, D3)

- [x] 1.1 Make `tester/run-holdout.sh` and `tester/holdout-watchdog.sh` read the run sheet and log folder from `HOLDOUT_SHEET` and `HOLDOUT_OUT`, defaulting to `docs/run-sheet-holdout.md` and `outputs/messages-holdout`. Verify: `bash -n` passes on both; with no variables set, the driver's command extraction for TSR-9 rows 1 and 12 prints the same commands as before.
- [x] 1.2 In `analysis/tester_logs.py`, add a study-level expected mode (default `UNITS_ONLY` for regime studies) used by `validation_table`, and define `HOLDOUT_FULL` (sheet `docs/run-sheet-holdout-full.md`, window 2014-09-01 → 2020-08-31, the 3 instruments, 4h/1h, `messages=outputs/messages-holdout-full`, mode `FULL`). Verify: `validation_table(HOLDOUT)` and the TSR-7/TSR-8 config hashes are unchanged.
- [x] 1.3 In `analysis/regime_holdout.py`, let `load_runs` and `primary_test` take the study and α (defaults: TSR-9's), and add the D4 pairing of FULL with the TSR-9 R1 filter-on positions. Verify: the TSR-9 primary result (n 382, mean +0.0004 N, p 0.5059) is reproduced with the defaults.

## 2. Regression (design D2)

- [x] 2.1 Run EUR/USD 4h headless with `mode=FULL`, `regimeFilter=false` on TSR-7's window and settings, logging to `outputs/messages-holdout-full/regression/`. Verify against TSR-7 row 12: identical position count, and per position the side, cause, Unit count, N, Unit size, commission and exit time; identical `addsFilled`, `addsSubmitted`, `fullPyramids` and `stopMoves`; P&L differences only through fills within 1 pipette, each listed. If not, stop and diagnose before section 4.

## 3. Run sheet (design D1)

- [x] 3.1 Create `docs/run-sheet-holdout-full.md` in the TSR-9 format: fixed settings with `mode=FULL`, the build (`876bbe1`, `.java` sha256), the log folder, the header check (`mode=FULL … regimeFilter=true`), the regression table, 6 runs rows (run column `ON`, 4h before 1h), and the commands table. Verify: `load_run_sheet(HOLDOUT_FULL)` returns 6 rows, and the driver extracts 6 commands with `HOLDOUT_SHEET` set.

## 4. Holdout runs (headless, one at a time)

- [ ] 4.1 Run the 6 rows with the driver under the watchdog (`HOLDOUT_SHEET`, `HOLDOUT_OUT` set). Verify: each row's `ASSERTIONS PASS` (including `REGIME_AVAILABLE` and `FULL_FILL`), header `mode=FULL regimeFilter=true` matching its row, the full window, and `regimeRejected` equal to the `pass=false` `REGIME` lines.
- [ ] 4.2 Validate all 6 logs with `validation_table(HOLDOUT_FULL)` and record them in the run sheet. Verify: no blocking issue. Do not compute any result metric before this passes.

## 5. Test and findings (design D3, D4)

- [ ] 5.1 Run the D3 test on the 6 FULL filter-on runs at α = 0.025. Verify: a rerun gives the same p; the statistic matches the pooled mean computed by hand from the logs; position counts equal `positionsClosed`.
- [ ] 5.2 Produce the D4 tables: the FULL-vs-R1 pairing (per cell and pooled), per cell and year with the top-5-removed mean, costs, and adds and leverage skips per run. Verify: no table carries a p-value.
- [ ] 5.3 Build the notebook from `notebooks/build_notebook_holdout_full.py` and write `notebooks/findings_holdout_full.md`. They must include the decision per D3, the power statement, and the disclosures (the R1 result on the same entries was known, α = 0.025 for the second test, plus TSR-9's disclosures). Verify: every number in findings appears in a notebook table.
