## Context

- **Strategy:** `src/BbTurtleBreakout.java` at `876bbe1`, unchanged. In `mode=FULL` a position adds a Unit each time price moves N/2 in its favour from the last fill, up to 4 Units. All Units share one stop at 2N from the last fill, moved after every add (specs `turtle-position-management`: Pyramiding, Common ratcheting stop). The entry signal, the regime filter and the middle-band exit are the same as in R1.
- **Same entries as R1.** In TSR-7 (2020–2026), R1 and R2 opened exactly the same positions in all 6 cells used here (2,424 of 2,424 matched on entry time). They exited at the same time on all but 6, where the moved-up stop closed the FULL position first. FULL added at least one Unit to 31–34% of 1h positions and 52–54% of 4h positions.
- **What is already known on this holdout.** TSR-9 tested the same filter on the same window and grid with R1: 382 filter-on positions, mean +0.0004 N, p = 0.5059, H0 not rejected. Its findings also show the filter-off base signal and the per-measure split. FULL takes the same entries, so this test asks whether **adding to winners** makes the filter's trades pay. The test rule below is fixed before any FULL holdout run, but the R1 answer on these entries is known; findings must say so.
- **Spread.** TSR-7's pooled per-position SD on this grid is 1.48 N for R2 and 0.63 N for R1: pyramiding widens it by a factor of about 2.35.
- **Headless runs** (`tester/run.sh`) were validated against the GUI for R1 only (TSR-9 D3). Adds are triggered tick by tick in `onTick`, a path the R1 regression did not exercise.

## Goals / Non-Goals

**Goals:**
- One confirmatory test, fully specified before the first FULL holdout run, at a significance level that accounts for the earlier R1 test on the same data.
- A headless FULL run shown to reproduce the GUI before its results are used.

**Non-Goals:**
- Filter-off FULL runs on the holdout, or repeating TSR-9's secondaries a and b.
- Any change to the filter, the strategy, the exit or the window.
- Revisiting the TSR-9 R1 decision, whatever this test shows.

## Decisions

### D1. Runs

- **6 filter-on runs:** EUR/USD, USD/JPY and GBP/USD × 4h and 1h, `mode=FULL`, `exitMode=MIDDLE_BAND`, `regimeFilter=true`, `riskPerN=0.01`, `fixedUnits=0`, `startingEquity=50000`, `stopNTest=2.0`, `deposit=50000`, `leverage=30`, 2014-09-01 00:00 → 2020-08-31 23:59. These are TSR-9's settings except `mode`.
- **Execution:** headless through `tester/run-holdout.sh`, one at a time, under `tester/holdout-watchdog.sh`, with the sheet `docs/run-sheet-holdout-full.md` and logs in `outputs/messages-holdout-full/`. Both scripts read the sheet path and log folder from `HOLDOUT_SHEET` and `HOLDOUT_OUT`, defaulting to TSR-9's, so TSR-9's reruns are unaffected.
- **Build check:** as TSR-9 D6. `src/` and `tester/` clean before each run, and the `.java` sha256 equal to the sheet's (`c52ff11e…`).
- **Acceptance per run:** as TSR-9, with `mode=FULL` in the header: `ASSERTIONS PASS` (including `REGIME_AVAILABLE` and `FULL_FILL`), `HEADLESS_DONE complete=true`, the full window, and `regimeRejected` equal to the `REGIME` lines with `pass=false`.

### D2. Regression first (headless FULL vs GUI)

One headless run with `mode=FULL`, `regimeFilter=false`, EUR/USD 4h, on TSR-7's window and settings. It is compared with TSR-7 row 12, the GUI R2 run. The tolerance is TSR-9 D3 tier (b), extended to adds:
- **Identical:** position count, and per position the side, cause, Unit count, N, Unit size, commission and exit time; also `RUN_SUMMARY` `addsFilled`, `addsSubmitted`, `fullPyramids` and `stopMoves`.
- **Allowed to differ:** P&L, net and z, only through fill prices within 1 pipette, with each such position listed.

If a Unit count or exit time differs, the add path does not reproduce headless. Then stop and diagnose before any holdout run.

*Why no exact tier (a):* no earlier headless FULL log exists. The R1 regression's exact match against a headless baseline already showed that the regime code leaves the filter-off path untouched.

### D3. Hypothesis test (pre-registered)

- **Unit:** `pnl_n = net / (unitSize × dv)` per closed position, as in TSR-9. Here `net` is the position's whole fill-to-fill P&L after commission, all Units included, and `unitSize × dv` is the value of a 1 N move for one Unit at entry. So `pnl_n` measures the position's P&L in "one-Unit N", directly comparable with R1's. Positions still open at the end of a run are not in the sample.
- **Sample:** all closed positions of the 6 FULL filter-on runs.
- **H0:** μ ≤ 0. **H1:** μ > 0.
- **Statistic:** pooled mean `pnl_n`.
- **p-value:** one-sided bootstrap of the mean, resampling each cell's positions with replacement at its own size, 10,000 resamples, seed `20261002`. p is the share of resampled pooled means ≤ 0. This is identical to TSR-9 D5.
- **α = 0.025.** This is the second test on this holdout. Bonferroni over the two tests keeps the family-wise false-positive rate at 5%. R1's p = 0.5059 is above both 0.05 and 0.025, so its decision does not change.

**Power, stated in advance.** If FULL opens about the same 382 positions as R1's filter-on runs, and its SD is between TSR-7's R2 SD (1.48 N) and R1's holdout SD scaled by the R2/R1 ratio (0.824 × 2.35 ≈ 1.94 N), then the smallest true mean detectable with 80% power at α = 0.025 is **about 0.21–0.28 N per position** (2.80 × SD / √382). That is two to three times R1's 0.105 N. Only a strong pyramiding effect would be detected.

**Decision.**
- **Reject H0:** pyramiding the filter's trades has a positive mean on the holdout. Since the R1 version of the same trades did not, the effect would come from the added Units. The next change would test pyramiding with and without the filter on a fresh holdout before anything moves to sizing or live trading.
- **H0 not rejected:** the regime filter stays closed for this signal, with or without pyramiding.

### D4. Descriptive comparison with R1 (no p-values)

- **Pairing.** Each FULL filter-on position is matched to the TSR-9 R1 filter-on position of the same cell with the same entry time. `d = pnl_n(FULL) − pnl_n(R1)` is what the added Units contributed. Report per cell and pooled: matched and unmatched counts, mean `pnl_n` for each mode, mean `d`, the share of positions with at least one add, and exits that differ in time.
- **Per cell and year** (FULL filter-on): positions, mean and total `pnl_n`, and the mean without each cell's 5 best positions, as TSR-9 secondary c.
- **Costs:** gross vs net and commission share, as TSR-9 secondary d.

## Risks / Trade-offs

- **[The R1 result on the same entries is known]** → Disclosed. The test rule, α and decision are fixed here before any FULL holdout run. Findings report the test against the R1 result, not as a fresh discovery.
- **[Low power: MDE about 0.21–0.28 N]** → Stated in advance (D3). A non-rejection does not rule out a smaller pyramiding effect.
- **[Two tests on one holdout]** → α = 0.025 (Bonferroni). A third test on this holdout would need its own correction. This change does not plan one.
- **[Headless adds differ from the GUI]** → The D2 regression, with Unit counts and add counters compared exactly, runs first.
- **[A data connection resets mid-run]** → The watchdog restarts a stalled row, as in TSR-9.
- **[Leverage cap binds with up to 4 Units]** → Skipped adds are logged (`skipLeverage`) and allowed by the assertions. Findings report their count per run.
