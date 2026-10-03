## 1. Strategy: regime filter (specs: regime-filter, run-diagnostics; design D1–D4)

- [x] 1.1 Add `@Configurable("regimeFilter") public boolean regimeFilter = false;` after `exitMode` in `src/BbTurtleBreakout.java`, and the constants `VOL_WINDOW = 500`, `VOL_THRESHOLD = 2.0 / 3.0`, `ATR_PERIOD = 14`, `DAILY_SMA = 50`, `DAILY_RAW_BARS = 80`. Verify: `tester/run.sh`'s `javac` line compiles the file with no errors.
- [x] 1.2 Add the pure helpers `TurtleMath.volPct(double[] a)` and `TurtleMath.trendSign(double[] close)` (design D1, D2), and start-up self-checks for both beside the existing ones, named in `SELF_CHECK_NAMES`. They cover a tie with the newest value counting as ≤, exactly 2/3 not passing, and close above, below and equal to the average. Verify: the self-check line lists both. Temporarily flipping `>` to `>=` in the volatility test makes the run stop with a message naming the check (revert afterwards).
- [x] 1.3 Implement the volatility measure (design D1): one `indicators.atr` call and one `history.getBars` call over 500 bid bars ending at `t`, with `FILTER`; check lengths and the newest bar time; compute `volPct` and `volPass`. Verify: with `analysis/regime_crosscheck.py`, the combined filter decision (`volPass AND trendPass`) agrees with the exploration's definition on at least 90% of signals, on a 4h log and on a 1h log (design D1). `volPct` values are not expected to match on 4h (bar grid offset).
- [x] 1.4 Implement the daily trend (design D2): take the daily bar starting at `history.getPreviousBarStart(DAILY, signalClose)`, fetch 80 raw daily bid bars ending there, `TurtleMath.mergeSundays(...).last(50)`, then `trendSign`. Verify: a trace over one weekend shows no Sunday bar among the 50, `dailyBarTime + 1 day ≤ signalClose` on every line, and the 23:00 1h bar uses the day closing at its own close.
- [x] 1.5 Gate entries in `onBar` (design D3, D4): after the warm-up check and before `onEntrySignal`, compute the regime, log `REGIME` (and `REGIME_UNAVAILABLE` when applicable), and with `regimeFilter=true` return when `pass` is false. Verify: a code read shows that with `regimeFilter=false` the path reaches `onEntrySignal` with unchanged arguments, and that no state other than the regime counters changes.
- [x] 1.6 Add `regimeFilter=` to `RUN_HEADER` (after `exitMode`) and `RUN_SUMMARY`; the constants to `RUN_PARAMS`; `regimeEvaluated`, `regimeRejected`, `regimeUnavailable` to `RUN_SUMMARY` (reset in `onStart`); and `ASSERT REGIME_AVAILABLE` to `reportDiagnostics`, folded into the `ASSERTIONS` verdict. Verify: field names and order match `specs/run-diagnostics/spec.md`.
- [x] 1.7 Record the build: the git commit and the sha256 of `src/BbTurtleBreakout.java` (design D6). Verify: `tester/run.sh`'s `javac` line compiles it with no errors, and `git status src/ tester/` is clean at that commit.

## 2. Analysis support (design D5, D6)

- [x] 2.1 In `analysis/tester_logs.py`, read `regimeFilter` from `RUN_HEADER` (missing → `false`) and parse `REGIME` lines, attaching `volPct`, `volPass`, `trendPass`, `pass` and `action` to the position opened from that signal. Also parse headless logs, which have no `timestamp,` prefix: take a position's exit time from its last `UNIT_CLOSED t=`. Verify: `validation_table(REDUCED)` and `validation_table(EXIT_INSIDE)` are unchanged (compare to copies taken first), and their positions carry no regime fields; the headless baseline log (design D3) parses to the same positions as TSR-7 row 10, apart from position 146's P&L. _Done: 146/146 positions; `pnl`, `net`, `z`, `pnl_n` differ only on position 146. The `POSITION_CLOSED equity=` snapshot also differs on 73 positions (±9 USD, median 0), since the account is read at a slightly different moment headless; `equityAtEntry` and sizing are identical, and no analysis reads that field._
- [x] 2.2 Define `HOLDOUT = Study(name="Regime filter holdout", run_sheet=docs/run-sheet-holdout.md, start="2014-09-01", end="2020-08-31", instruments=(EUR/USD, USD/JPY, GBP/USD), timeframes=(4h, 1h), m=6, messages=outputs/messages-holdout)`, and include `regimeFilter` in its header-vs-sheet validation. Verify: it imports, and the TSR-7 and TSR-8 config hashes are unchanged.

## 3. Regression (design D3)

- [x] 3.1 Run EUR/USD 4h R1 `MIDDLE_BAND` with `regimeFilter=false` headless on TSR-7's window and settings, and save the log to `outputs/messages-holdout/regression/`. Verify both tiers of design D3: (a) identical to the headless baseline log on every `POSITION_CLOSED` and shared `RUN_SUMMARY` field; (b) against TSR-7 row 10, differences only in fill-driven P&L within 1 pipette, each listed. Also `ASSERTIONS PASS`, and `regimeEvaluated` equals the post-warm-up signal count. If not, stop and diagnose before section 4.
- [x] 3.2 Run `analysis/regime_crosscheck.py` on the regression log (4h) and on the first 1h holdout log (row 4). Verify: combined decision agreement ≥ 90% on each, trend sign agreement reported, and both recorded in the run sheet's regression table. _Done: 4h 140/146 (96%), trend 146/146; 1h from the D7 USD/JPY in-sample log (row 4 not yet run): 668/670 (99.7%), trend 664/670._

## 4. Run sheet (design D6)

- [x] 4.1 Create `docs/run-sheet-holdout.md` in the TSR-7 10-column format with:
  - TSR-7's tester settings and the 2014-09-01 → 2020-08-31 window;
  - the strategy parameters (`mode=UNITS_ONLY`, `exitMode=MIDDLE_BAND`, `riskPerN=0.01`, `fixedUnits=0`, `startingEquity=50000`, `stopNTest=2.0`, traces off);
  - the build identity from 1.7 (commit and `.java` sha256);
  - each row's `tester/run.sh` command;
  - the log folder `outputs/messages-holdout/`;
  - the header check (including `accountEquity=0.0` then `ACCOUNT_READY accountEquity=50000.0`) and the `RUN_PARAMS` check;
  - the regression run in its own table;
  - 12 rows (run column `OFF` / `ON`), all `OFF` rows before any `ON` row.

  Verify: `load_run_sheet(HOLDOUT)` returns 12 rows.

## 4A. In-sample check on 2020–2026 (design D7, descriptive)

- [x] 4A.1 Run USD/JPY 4h and 1h with `regimeFilter=true` on TSR-7's window and settings, headless, logs to `outputs/messages-insample/`. Verify: `ASSERTIONS PASS`, header and `RUN_PARAMS` as the run sheet's check (with `regimeFilter=true`), `rangeStart=2020-09-01`, `rangeEnd` ≤ 2026-09-22.
- [x] 4A.2 Compare each USD/JPY run with its TSR-7 R1 run (positions, mean `pnl_n`, net USD, max drawdown, rejected signals), and run `analysis/regime_crosscheck.py` on the 1h log. Verify: every number traces to a log; no p-values; results reviewed with the user before 4A.3.
- [ ] 4A.3 Run the other 4 filter-on cells (EUR/USD, GBP/USD × 4h, 1h) and repeat 4A.2 for all 6. Verify: as 4A.1 and 4A.2.

## 5. Holdout runs (headless, one at a time)

- [ ] 5.1 Run the 6 `regimeFilter=false` cells. Verify: each has `ASSERTIONS PASS` (including `REGIME_AVAILABLE`), a header matching its row, `rangeStart` = 2014-09-01 and `rangeEnd` ≤ 2020-08-31, and `regimeRejected=0`.
- [ ] 5.2 Run the 6 `regimeFilter=true` cells. Verify: as 5.1, except that `regimeRejected` equals the count of `REGIME` lines with `pass=false`.
- [ ] 5.3 Validate all 12 logs with `validation_table(HOLDOUT)`. Verify: every row passes. Do not compute any result metric before this passes.

## 6. Analysis and findings (design D5)

- [ ] 6.1 Implement `analysis/regime_holdout.py`: the primary test exactly as in D5, with pooled mean `pnl_n` over the 6 filter-on runs and a one-sided bootstrap stratified by cell, 10,000 resamples, seed 20261002, α = 0.05. Verify: rerunning gives the same p, the statistic matches the pooled mean computed by hand, and position counts equal `positionsClosed` on every run.
- [ ] 6.2 Produce secondaries a–d from D5 as descriptive tables and figures. Verify: no secondary is labelled significant.
- [ ] 6.3 Build the notebook from `notebooks/build_notebook_holdout.py`, then write `notebooks/findings_holdout.md`. It must include the decision per D5, the power statement, and the disclosures listed in design D5 (benchmark-derived filter, base signal studied 2015–2022, 4h bar-grid offset with its measured agreement). Verify: every number in findings appears in a notebook table.
