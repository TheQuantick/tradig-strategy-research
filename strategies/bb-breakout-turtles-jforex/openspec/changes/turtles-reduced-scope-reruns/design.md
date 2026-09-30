## Context

See proposal.md for why the scope changes. This section covers only the state the design works from.

- **Strategy:** `src/BbTurtleBreakout.java` and its `.jfx` at `main` `fadd977` are final for this change. Its behaviour is specified in `openspec/specs/` (squeeze-breakout-signal, turtle-position-management, run-diagnostics). It writes a `RUN_HEADER`, `RUN_SUMMARY` with the observed `rangeStart`/`rangeEnd`, `MATCHED_SIZE` in R1, and `ASSERTIONS PASS|FAIL`. The header does not identify the strategy build.
- **Run record:** `docs/run-sheet.md` holds the 60-row TSR-4 plan and results. The committed TSR-4 notebook reads it and must keep rebuilding to the same numbers.
- **Analysis:** `analysis/tester_logs.py` and `analysis/plots.py` hard-code the TSR-4 study:
  - the 4 × 5 grid (`INSTRUMENTS`, `TIMEFRAMES`);
  - `M_COMBINATIONS = 20`;
  - `RUN_SHEET = docs/run-sheet.md`;
  - the window `2025-09-01 → 2026-09-28`, in the `rangeStart` check, the daily equity grid, the P&L curve origin and a figure caption.
- **Existing six-year logs:** nine TSR-4 logs in `outputs/messages/` already cover `rangeStart=2020-09-01`. They are EUR/USD 1d R0/R1/R2, USD/JPY 1d R0/R1/R2, USD/JPY 4h R0/R1/R2, and USD/JPY 1h R2. Their `rangeEnd` is 2026-09-23 or 2026-09-24.

## Goals / Non-Goals

**Goals:**
- 27 runs that differ only in instrument, host period and mode, and are therefore comparable.
- One analysis codebase that serves both the TSR-4 and the reduced-scope study, with the TSR-4 notebook unchanged in its results.
- A single open OpenSpec change owning the evaluation.

**Non-Goals:**
- Adding a build identifier to the run header. That would be a run-diagnostics requirement change; it is recorded as a risk here instead.
- Automating the runs.

## Decisions

### D1. Window: 2020-09-01 00:00 → 2026-09-22 23:59 (TSR-3's)

Host signals are then bar-for-bar comparable with TSR-3, and six years is what the scope asks for.

*Alternative:* six years ending 2026-09-28, the end of the TSR-4 one-year runs. Rejected: it adds six days and loses TSR-3 comparability.

*Acceptance:* `RUN_SUMMARY rangeStart` is 2020-09-01, and `rangeEnd` is on or before 2026-09-22 and within the last host bar of the window. 1d and 4h runs end on the last completed bar, not at 23:59.

### D2. No reuse of existing logs; all 27 runs are new

Two reasons:
- None of the one-year TSR-4 runs covers the window.
- The nine six-year logs end on 2026-09-23/24, not 2026-09-22. They were also written before TSR-4 finished, and the run header carries no build identifier, so nothing proves they came from the final `.jfx`.

Reusing them would mix two windows, and possibly two builds, into one comparison.

*Alternative:* reuse the nine logs and run only the other 18. Rejected for the reasons above; it saves little time, because those are the fast 1d/4h runs.

### D3. A new run sheet, `docs/run-sheet-reduced-scope.md`

It has the same table format as `docs/run-sheet.md`, so `load_run_sheet` parses it unchanged: 10 columns, the same run-order rules and the same header check. Rows are ordered 1d → 4h → 1h (fast first), and within each combination R1 → R0 → R2. `docs/run-sheet.md` stays as the TSR-4 record.

*Alternative:* rewrite `docs/run-sheet.md` in place. Rejected: the TSR-4 notebook reads it, and the 45 PASS results would disappear from the working tree.

### D4. Parameterise the analysis by a `Study` value

A frozen dataclass `Study` holds:
- `name`, `run_sheet`, `start`, `end`;
- `instruments`, `timeframes`, `m`, `min_positions`.

Two instances are defined: `TSR4` (today's values, unchanged) and `REDUCED` (3 × 3 grid, TSR-3 window, m = 9). Functions that currently read the module constants take a `study` argument instead. That covers `load_run_sheet`, the validation range check, `daily_equity`, `falsification_table`, `consistency_table`, and the plots that lay out the grid or the time axis. The TSR-4 builder passes `TSR4`; a new builder passes `REDUCED`.

*Alternative:* override the module constants before each notebook runs. Rejected: it is hidden global state, and a notebook cell run out of order would silently mix the two studies.

*Check:* the TSR-4 notebook rebuilt after the refactor produces a `run_metrics.csv` identical to the committed one, and the same config hash.

### D5. m = 9 and the consistency rule on a 1d/4h/1h grid

The family is the 9 instrument × timeframe combinations, so the Bonferroni per-combination level is 0.05/9 ≈ 0.0056. As in TSR-4, the spec defines no test statistic for it, so only the consistency rule is scored.

The consistency rule has two parts, reported separately:
- **Adjacent timeframes**, as TSR-4 did: 1d–4h and 4h–1h.
- **Related instruments on the same timeframe.** This part is new; TSR-4 omitted it. EUR/USD and GBP/USD count as related: both are XXX/USD majors quoted in USD. USD/JPY has no related instrument in the grid, so its cross-instrument cell is `n/a`.

*Alternative:* treat all three pairs as related. Rejected: USD/JPY is quoted the other way round and is driven by different rate differentials.

### D6. Execution in the GUI tester

Settings are the same as TSR-4's, apart from the window. The run sheet is the record; each log path is filled in when its run finishes, and the analysis reads that path. The headless runner is not used, because its login is unresolved.

### D7. Superseding TSR-4 tasks 3.5 and 3.6

In `openspec/changes/bb-breakout-turtles-jforex/tasks.md`, both tasks are ticked with an explicit note: "Superseded by `turtles-reduced-scope-reruns`; not executed as written." TSR-4 is then archived without a spec sync; its specs are already in `openspec/specs/`.

*Alternative:* leave them unticked and archive with a warning. Rejected: the archive would then read as if the work was forgotten rather than moved.

## Risks / Trade-offs

- **[1d still below 30 positions]** TSR-4 saw about 4 positions a year on 1d, so six years may give about 25. → The strategy's `INSUFFICIENT_DATA` flag and the notebook report it. It is a result, not a failure, and is not fixed by widening the window again.
- **[1h Every-tick runs are slow over six years]** → Run 1d and 4h first (D3 ordering) so results arrive early. The window and tick mode must not change mid-grid.
- **[Daily history before the window]** N needs 150 daily bars ending before the first signal, which reaches back to about January 2020. → The first run of each instrument is checked for `WARMUP_DAILY` skips beyond the first few bars before continuing.
- **[Build drift between runs]** The header cannot prove all 27 runs used one build. → The `.jfx` is not recompiled during the grid. Its sha256 is recorded in the run sheet before run 1, and `git status` must show `src/` clean before each run.
- **[Analysis refactor changes TSR-4 numbers]** → D4's check: an identical `run_metrics.csv` and config hash before and after.
- **[Cross-instrument consistency reads more into 3 instruments than they support]** → It is reported separately from the adjacent-timeframe part, with `n/a` for USD/JPY, and neither part is described as confirmatory.

## Migration Plan

Not applicable: no deployed system. The TSR-4 change is archived as described in D7. Rollback is `git revert` of this change's commits; the TSR-4 notebook and run sheet are untouched by design.
