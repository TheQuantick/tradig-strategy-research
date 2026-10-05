## 1. Strategy: exitMode (specs: squeeze-breakout-signal, turtle-position-management, run-diagnostics; design D1–D3)

- [x] 1.1 Add an `ExitMode { MIDDLE_BAND, FIRST_CLOSE_INSIDE }` enum and a `@Configurable("exitMode")` field, default `MIDDLE_BAND`, next to `mode` in `src/BbTurtleBreakout.java`. Verify: `tester/run.sh`'s `javac` line compiles the file with no errors (no run needed).
- [x] 1.2 In `signal()`, keep the `MIDDLE_BAND` exit expression byte-identical. For `FIRST_CLOSE_INSIDE`, exit a long on `close <= upper` and a short on `close >= lower` (bands at `PREV`), with a per-position latch that keeps returning `EXIT` once set (design D1). Pass the active band to the `EXIT` log line as today. Verify: a code read shows the `MIDDLE_BAND` branch unchanged from `fadd977`, and the latch is set on the position object, so it resets on the next entry.
- [x] 1.3 Add ` exitMode=` + `exitMode` to the `RUN_HEADER` line, after `fixedUnits`. Verify: compiles. The header string matches the run-diagnostics delta field order.
- [x] 1.4 Add a start-up self-check for the exit rule, beside the existing ones, on a fixed 5-bar long series. It covers: an exit on the bar after entry; no exit while the close stays outside; an exit on a close exactly on the band; an exit under band expansion (`upper[t-1] > close[t-1]`); and the latch re-firing on the next bar. Verify: the self-check line lists it as passed. Temporarily flipping `<=` to `<` makes the run stop with a message naming the check (revert afterwards).
- [x] 1.5 Compile `src/BbTurtleBreakout.jfx` in JForex from the new source, and record its sha256. Verify: `sha256sum src/BbTurtleBreakout.jfx` differs from `3e048aa0…`, and `git status src/` shows only `.java` and `.jfx` changed.

## 2. Analysis support (design D4–D6)

- [x] 2.1 Add a `messages: Path = MESSAGES` field to `Study`, and use it as the fallback folder in `load_run_sheet`. Verify: `TSR4` and `REDUCED` keep the default, and `load_run_sheet(REDUCED)` returns the same frame as before (compare to a copy taken first).
- [x] 2.2 Read `exitMode` from `RUN_HEADER`, defaulting to `MIDDLE_BAND` when absent. Include it in the header-vs-sheet validation for the new study only. Verify: `validation_table(REDUCED)` is unchanged, and every TSR-7 run reads as `MIDDLE_BAND`.
- [x] 2.3 Parse `n`, `dv` and `units` from each `ENTER` line and attach them to the next position's Unit 1 `FILL`. Add `pnl_n = net / (units × dv)` to the positions frame. Verify: on one TSR-7 R1 log, every position has a finite `pnl_n`, and `pnl_n` correlates with `z` above 0.95 (`z` excludes commission).
- [x] 2.4 Define `EXIT_INSIDE = Study(name="Exit first close inside", run_sheet=docs/run-sheet-exit-inside.md, start="2020-09-01", end="2026-09-22", instruments=(EUR/USD, USD/JPY, GBP/USD), timeframes=(1d, 4h, 1h), m=9, messages=outputs/messages-exit-inside)`. Verify: it imports, and the TSR-4 and TSR-7 notebooks rebuild with an identical `run_metrics.csv` and config hash. _Done: the TSR-7 sheet, validation, metrics and config hash (`fe86a2ee917f`) are identical to a pre-change snapshot. TSR-4 logs are not on disk (archived in `outputs.tar.gz`), so only its run-sheet parse was verified._

## 3. Run sheet (design D3, D4)

- [x] 3.1 Create `docs/run-sheet-exit-inside.md` in the TSR-7 format. Include:
  - TSR-7's fixed-settings tables, plus `mode` and `exitMode` in the parameter table;
  - the new `.jfx` sha256 from 1.5;
  - the log folder `outputs/messages-exit-inside/`;
  - a header check expecting `mode=UNITS_ONLY riskPerN=0.01 fixedUnits=0 exitMode=FIRST_CLOSE_INSIDE`.

  The regression run (EUR/USD 4h R1 `MIDDLE_BAND`) gets its own table, so it is neither parsed as a grid row nor confused with the EUR/USD 4h cell. The runs table has 9 R1 rows ordered 1d → 4h → 1h, each compared with its TSR-7 R1 row (1, 4, 7, 10, 13, 16, 19, 22, 25). Verify: `load_run_sheet(EXIT_INSIDE)` returns 9 rows, and the sha256 matches 1.5.

## 4. Runs (GUI Historical Tester)

- [x] 4.1 Regression run: EUR/USD 4h R1 with `exitMode=MIDDLE_BAND` on the new build, log saved to `outputs/messages-exit-inside/`. Verify: its `POSITION_CLOSED` lines (side, cause, net, z, exit time) and `RUN_SUMMARY` equal those of TSR-7 row 10, with `ASSERTIONS PASS`. If they don't match, stop and diagnose before 4.2. _Done: `BbTurtleBreakout_02102026_020058.csv` matches row 10 on all 146 positions and on `RUN_DIAGNOSTICS`. The only `RUN_SUMMARY` difference is the leftover `fixedUnits=80000`, which UNITS_ONLY ignores._
- [x] 4.2 Run the 3 **1d** cells with `exitMode=FIRST_CLOSE_INSIDE`. Verify: each has `ASSERTIONS PASS`, a header matching its row, `rangeStart=2020-09-01`, `rangeEnd` ≤ 2026-09-22, and `exitStop` well below the TSR-7 baseline's. _Done: all 3 PASS. The first GBP/USD 1d save was mid-run, so it was replaced by the complete rerun log._
- [x] 4.3 Run the 3 **4h** cells. Verify: as 4.2.
- [x] 4.4 Run the 3 **1h** cells. Verify: as 4.2.
- [x] 4.5 Validate all 10 logs with the analysis. Verify: `validation_table(EXIT_INSIDE)` passes every row, and `sum(net)` reconciles with `netPnl` on every run.

## 5. Results (design D5–D6)

- [x] 5.1 Implement the paired comparison in `analysis/`:
  - match positions on `entry_time` per cell;
  - report unmatched positions (count, net) per side;
  - compute `d_i` in N, and Δ per cell and pooled;
  - one-sided paired bootstrap, 10,000 resamples, stratified by cell, fixed seed;
  - per-cell 95% CI and Holm-adjusted p-values;
  - a 9-cell sign test as a robustness line.

  Verify: on synthetic cells with known `d` (all +0.1N), Δ equals 0.1 × n and p < 0.01. Under `d` ~ N(0,1), and with skewed `d` of mean 0, the pooled test rejects at about 5% (2,000 simulations). Pairing a TSR-7 R1 log with itself gives Δ = 0 and no unmatched positions. `regression_check` on a log against itself is empty. _Done: Δ = 15.0 exactly, p = 0. Null rejection 0.052 (normal) and 0.040 (skewed) at n = 60 per cell, 0.047 and 0.042 at the TSR-7 1d sizes. Self-pair: 2,508 matched, 0 unmatched, Δ = 0. Self-regression: 0 rows._
- [x] 5.2 Add `notebooks/build_notebook_exit_inside.py`, producing `notebooks/exit_inside_analysis.ipynb`. It includes: the validation table; per-cell matched and unmatched counts; Δ with CI; the pooled test; per-exit SD, P5/P95 of `pnl_n`, max drawdown, win rate, mean hold; and the equity curves of both exits per cell. Figures and tables go under `outputs/figures/exit-inside/` and `outputs/metrics/exit-inside/`. Verify: Restart-and-Run-All completes with no errors and every figure embedded. _Status: the builder and its figures (`plots.exit_pair_curves`, `plots.delta_forest`) are written. They were smoke-tested end to end in the scratchpad with TSR-7 as both sides: no errors, 2 figures, 6 tables, Δ = 0. Executed on the 18 logs (config `7dcff7a6f643`): no errors, 2 figures._
- [x] 5.3 Write `notebooks/findings_exit_inside.md`. State the decision on H0 from the pooled test only, the per-cell results as descriptive, whether variance fell, and the unmatched-entry caveat. Verify: every number appears in a notebook table or figure.
