All paths are under `strategies/bb-breakout-turtles-crypto-jforex/` unless stated. Before every commit, `git status strategies/bb-breakout-turtles-jforex` must be empty: the FX strategy is never modified.

## 0. Port (design D0)

- [x] 0.1 Copy `strategies/bb-breakout-turtles-jforex/src/BbTurtleBreakout.java` at `876bbe1` to `src/BbTurtleBreakoutCrypto.java`, renaming only the class, its constructor and `STRATEGY_NAME`. Commit the copy alone. Verify: `diff` against the FX source shows only those renames; it compiles with the JForex libraries.
- [x] 0.2 Copy the tooling into `tester/`: `HeadlessRunner.java` (pointed at `BbTurtleBreakoutCrypto`), `run.sh`, `run-holdout.sh` and `holdout-watchdog.sh`, with this folder's default sheet and log folder. Make the watchdog's driver and JVM lookup match this folder's path. Verify: `bash -n` passes; `tester/run.sh` compiles the new class; with no grid running, the watchdog's lookups find nothing from the FX folder.
- [x] 0.3 Copy `analysis/tester_logs.py`, `regime_holdout.py`, `regime_crosscheck.py` and `plots.py` from the FX strategy into `analysis/`, unchanged. Verify: imports work from this folder.

## 1. Strategy: instrument profile and calendar (specs: instrument-profile, turtle-position-management, regime-filter, run-diagnostics; design D1–D3)

- [x] 1.1 Add the instrument profile to `src/BbTurtleBreakoutCrypto.java` (design D1): calendar from the explicit set `{BTCUSD, ETHUSD}`; amount step and minimum from the instrument after login, in base-currency units; order-amount unit `k` (FX `1,000,000`); stop at start if any value is missing or not finite; write `calendar=… amountStep=… minAmount=… amountUnit=…` to `RUN_PARAMS`. Verify: compiles; a short EUR/USD run logs `calendar=5DAY amountStep=1000` and the FX unit.
- [x] 1.2 Make sizes amounts (design D2): `TurtleMath.units` returns `S × floor(riskPerN × E_s / (S × DV))` as a `double`. Orders and fills go through `k`. Integral sizes are logged without a decimal part. Add self-checks: the EUR/USD worked example (153,000), the floor case, and a crypto case (step 0.001 → 0.400). Verify: the self-check line lists the new checks, and flipping `floor` to `round` fails them (revert afterwards).
- [x] 1.3 Make the bar filter and the Sunday merge follow the calendar (design D3): `Filter.NO_FILTER` and no merge for `7DAY`; unchanged for `5DAY`. Add a self-check that a `7DAY` daily series passes through unmerged. Verify: the self-check passes, and a code read shows every window (bands, ATR, host bars, daily bars) uses the profile's filter.
- [x] 1.4 Commit and record the build's commit and `.java` sha256. Verify: `git status src/ tester/` is clean here, and `git status strategies/bb-breakout-turtles-jforex` is empty. _Done: build `26b58ba`, `src/BbTurtleBreakoutCrypto.java` sha256 `9741706430a68047c96b1084d764c733ac88a4aeade8416eafc7fd578259e87a`._

## 2. Port check on EUR/USD (design D6)

- [x] 2.1 Run EUR/USD 4h R1, filter off, headless on TSR-7's window with the new strategy. Verify: every `POSITION_CLOSED` field and every shared `RUN_SUMMARY` field except `strategy` equals `strategies/bb-breakout-turtles-jforex/outputs/messages-holdout/regression/EURUSD_FOUR_HOURS_UNITS_ONLY_regression_20261002_151324.log`, byte for byte; only `strategy=` and the new `RUN_PARAMS` profile fields differ. If not, stop and fix. _Done: `outputs/port-check/EURUSD_FOUR_HOURS_UNITS_ONLY_port-check_20261005_162316.log` (build `26b58ba`): 146/146 `POSITION_CLOSED` identical, all 48 shared `RUN_SUMMARY` fields identical, `RUN_PARAMS` adds exactly the 4 profile fields; every ENTER, FILL, UNIT_CLOSED, EXIT, REGIME, SKIP, diagnostics and assertion line also identical._
- [x] 2.2 Same for FULL against `strategies/bb-breakout-turtles-jforex/outputs/messages-holdout-full/regression/EURUSD_FOUR_HOURS_FULL_regression_20261004_070329.log`. Verify: as 2.1, including `addsFilled`, `fullPyramids` and `stopMoves`. _Done: `outputs/port-check/EURUSD_FOUR_HOURS_FULL_port-check_20261005_163003.log`: as 2.1, and every ADD_SUBMITTED, ADD_FILL and STOP_MOVED line identical._

## 3. Crypto data, smoke runs and margin (design D4)

- [x] 3.1 Find the first available BTC/USD and ETH/USD data, and the month both feeds began trading 7 days a week (design D4): June probes per year from 2016, then one-week probes per month from July 2018 to May 2019. Fix the tester start at the first month starting at least 150 days after the 7-day switch, common to both pairs. Verify: recorded in the run sheet with the evidence (bars per probe). _Done: first data BTC/USD 2017 (none in June 2016), ETH/USD 2018 (none in June 2017); both weekdays-only through the week of 2018-12-24 (30 4h bars a week, last bar Friday 20:00), 7-day from the weekend of 2019-01-05/06 (week of 2018-12-31 runs to Sunday 16:00; 40–41 bars a week from January 2019). Switch taken as 2019-01-05; +150 days = 2019-06-04, so the tester window is **2019-07-01 00:00 → 2026-09-22 23:59** for both pairs. Probe logs in `outputs/data-probe/`._
- [ ] 3.1a Use the minimum trade amount as the crypto step (design D1): `amountStep = minAmount` for 7DAY; log the platform increment separately. Verify: the self-checks still pass; a short BTC/USD run logs `amountStep=0.01`; the EUR/USD port check is unaffected, because the change touches only the 7DAY branch.
- [ ] 3.2 Smoke runs: R1 and FULL, filter off, 4h, one month from the chosen start, per pair. Verify: `ASSERTIONS PASS` (with `FULL_FILL`); no `ORDER_REJECTED` or margin message; `RUN_PARAMS` shows `calendar=7DAY` and the platform's crypto step and minimum; on a closed position `pnl ≈ U × (exit − entry)` within commission; Saturday and Sunday bars present with volume. If margin rejects, raise only the tester leverage argument, record it, and rerun.

## 4. Analysis support and run sheet (design D7)

- [ ] 4.1 In this folder's `analysis/tester_logs.py`, read `unitSize` as a float, and define `HOLDOUT_CRYPTO` (sheet `docs/run-sheet-holdout-crypto.md`, window from 3.1 → 2026-09-22, BTC/USD and ETH/USD, 4h/1h, `messages=outputs/messages-holdout-crypto`, mode per sheet row). Verify: the port-check logs from section 2 parse to the same positions as the FX logs they reproduce.
- [ ] 4.2 Create `docs/run-sheet-holdout-crypto.md` in the new-pairs format: settings (including any leverage change from 3.2), the build from 1.4, the port-check and smoke tables, 16 rows ordered as design D7, and the commands. Verify: `load_run_sheet(HOLDOUT_CRYPTO)` returns 16 rows, and the driver extracts 16 commands.

## 5. Runs (headless, one at a time)

- [ ] 5.1 Run the 16 rows with this folder's driver under its watchdog. Verify per row: `ASSERTIONS PASS` (with `REGIME_AVAILABLE`, and `FULL_FILL` on FULL rows), `HEADLESS_DONE complete=true`, header mode, filter, instrument and period matching the row, the full window, and rejections equal to the `pass=false` `REGIME` lines on ON rows and 0 on OFF rows.
- [ ] 5.2 Validate all 16 logs with `validation_table(HOLDOUT_CRYPTO)` and record them in the run sheet. Verify: no blocking issue. Do not compute any result metric before this passes.

## 6. Tests and findings (design D5, D8)

- [ ] 6.1 Run the two D5 tests at α = 0.025 each, R1 and FULL filter-on. Verify: a rerun gives the same p; each statistic matches the pooled mean computed by hand from the logs; position counts equal `positionsClosed`.
- [ ] 6.2 Produce the D8 tables a–f. Verify: no table carries a p-value; position counts reconcile with the validation table. The FX context in table f is read from the FX strategy's logs, read-only.
- [ ] 6.3 Build the notebook from `notebooks/build_notebook_holdout_crypto.py` and write `notebooks/findings_holdout_crypto.md`. They must include both decisions per D5, the power statement with realised MDEs, and the disclosures: the filter was found on FX only; this is its own α family; the port and its check; the window and how it was chosen; any margin or leverage change; run restarts; positions open at the end. Verify: every number in findings appears in a notebook table, and the notebook runs top to bottom without errors.
