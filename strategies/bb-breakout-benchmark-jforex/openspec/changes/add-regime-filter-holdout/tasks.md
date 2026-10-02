## 1. Strategy: regime filter (specs: regime-filter, benchmark-run-report; design D1–D4)

- [ ] 1.1 Add `@Configurable("regimeFilter") public boolean regimeFilter = false;` and the constants `VOL_WINDOW = 500`, `VOL_THRESHOLD = 2.0 / 3.0`, `DAILY_SMA = 50`, `DAILY_RAW_BARS = 80`. Verify: the file compiles in the JForex editor.
- [ ] 1.2 Implement the volatility measure (design D1): one `indicators.atr` call and one `history.getBars` call over 500 bid bars ending at `t`, with `Filter.WEEKENDS`; check that the lengths and last bar times match; compute `volPct` and `volPass`. Verify: on 3 logged signals, `volPct` agrees with `analysis/regime_exploration.py`'s value for the same bar to within 0.02.
- [ ] 1.3 Implement the daily trend (design D2): fetch 80 raw daily bid bars ending at the last daily bar completed at or before `t`'s close; merge each Sunday bar into the following Monday (as in `TurtleMath.mergeSundays`); keep the newest 50; compute the SMA and `trendSign`. Verify: a trace over one weekend shows no Sunday bar among the 50, and `dailyBarTime` is never the day in progress.
- [ ] 1.4 Gate entries (design D3): after the warm-up check and before `openPosition`, compute the regime, log `REGIME`, and with `regimeFilter=true` log `REGIME_REJECTED` and return when `pass` is false. Handle unavailable data per D4. Verify: a code read shows that the path with `regimeFilter=false` reaches `openPosition` with unchanged arguments.
- [ ] 1.5 Add `commissionUsd` and `rNet` to `POSITION_CLOSED`, the regime fields to `RUN start`, and the counters and `regimeAvailabilityAssertion` to `RUN_SUMMARY`. Verify: the field names match `specs/benchmark-run-report/spec.md`.
- [ ] 1.6 Compile `src/BbSqueezeBreakout.jfx` and record its sha256. Verify: `git status src/` shows only the `.java` and `.jfx` changed.

## 2. Regression (design D3)

- [ ] 2.1 Run EUR/USD 4h with `regimeFilter=false` on the TSR-3 window and settings, and save the log to `outputs/messages-holdout/regression/`. Verify: the `POSITION_OPENED` and `POSITION_CLOSED` lines match the TSR-3 canonical EUR/USD 4h log, apart from the new fields. If they don't, stop and diagnose.
- [ ] 2.2 On that log, check the commission reconciliation (design D5). Verify: `Σ(pnl − commission)` equals `endingEquity − startingEquity` to within 1 USD per position. If commission turns out to be already inside `pnlAccountCcy`, fix `rNet` before any holdout run.

## 3. Run sheet (design D6)

- [ ] 3.1 Create `docs/run-sheet-holdout.md` with:
  - the fixed tester settings (2014-09-01 → 2020-08-31, 100,000 USD, TSR-3 leverage and commission);
  - the `.jfx` sha256;
  - the log folder;
  - the header check;
  - 24 rows ordered so that all `regimeFilter=false` rows come before any `true` row.

  Verify: the sheet parses into 24 rows.

## 4. Holdout runs (GUI Historical Tester)

- [ ] 4.1 Run the 12 `regimeFilter=false` cells. Verify: each passes every assertion including `regimeAvailabilityAssertion`, its header matches its row, and `rangeStart` and `rangeEnd` fall inside the window.
- [ ] 4.2 Run the 12 `regimeFilter=true` cells. Verify: as 4.1, and every `REGIME` line with `pass=false` has `action=REJECTED`.
- [ ] 4.3 Validate all 24 logs. Verify: the reconciliation in 2.2 holds on every run. Do not compute any result metric before this passes.

## 5. Analysis and findings (design D5)

- [ ] 5.1 Implement the log parser for `REGIME`, `REGIME_REJECTED`, `POSITION_CLOSED` (with `rNet`) and `RUN_SUMMARY`, plus the run-sheet validation. Verify: the position counts equal `positionsOpened` on every run.
- [ ] 5.2 Implement the primary test exactly as in D5: pooled mean `rNet` over the 12 filter-on runs, a one-sided bootstrap stratified by cell, 10,000 resamples, seed 20261002, α = 0.05. Verify: rerunning gives the same p, and the statistic matches the pooled mean computed by hand.
- [ ] 5.3 Produce secondaries a–d from D5 as descriptive tables and figures. Verify: no secondary is labelled significant.
- [ ] 5.4 Build the notebook from a builder script, then write `notebooks/findings_holdout.md`. It must include the decision per D5, the power statement, and the disclosure that the base signal was already studied on 2015–2022 by bb-breakout-standard. Verify: every number in findings appears in a notebook table.
