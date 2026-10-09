All paths are under `strategies/MW-patterns-forex/` unless stated. Before every commit, `git status` of every other folder under `strategies/` must be empty: other strategies are never modified. No strategy result on the ten pooled pairs (all except USDJPY) may exist before task 8.3.

## 1. Setup (design D1)

- [x] 1.1 Commit the folder as it stands (`docs/`, `openspec/`) on the TSR-12 branch, so the directive has a hash before any code. Verify: `git log -1 -- docs/directive.md` shows the commit.
- [x] 1.2 Create the D1 layout (`java/src`, `java/tester`, `engine`, `analysis`, `tests/vectors`, `data`, `outputs`, `notebooks`) and add `strategies/MW-patterns-forex/data/` to `.gitignore`. Verify: the folders exist and `git check-ignore` reports a file placed in `data/`.
- [x] 1.3 Copy `HeadlessRunner.java` and `run.sh` from `strategies/bb-breakout-turtles-jforex/tester/` into `java/tester/`, pointed at this folder's classes and outputs. Verify: `java/tester/run.sh` compiles a trivial strategy, and `git status strategies/bb-breakout-turtles-jforex` is empty.

## 2. Spikes on USDJPY (spec reference-validation; design D3–D5)

- [x] 2.1 Write `java/src/BarExporter.java` (D3) and export one month of USDJPY 15-minute bid and ask candles. Verify: both sides have identical open times; the month matches `data/raw/USDJPY_15 Mins_*_2014.09.01_2026.09.01.parquet` over the overlap, or every difference is listed.
- [x] 2.2 In the same month, log the 15-minute bars the tester delivers to a strategy and compare them with the exported candles. Verify: the comparison and any differences are recorded in `docs/run-sheet.md`.
- [x] 2.3 Write `java/src/SwapProbe.java` (D4) and run it on USDJPY, long and short, for one month in 2014 and one in 2023. Verify: the result (historical rates or not, and whether a 1,000-unit position shows rounding) is recorded with the pass condition from the spec. If rates are current-only, record the fallback markup; if rounding shows, raise the probe size and update the directive.
- [x] 2.4 Run one small TICKS-mode USDJPY trade and compare `getCommissionInUSD()` with 18 USD per million per side. Verify: equal to the cent, recorded in the run sheet. If not, stop and report before going further.

## 3. Data (spec market-data)

- [x] 3.1 Export 15-minute bid and ask candles for the eleven pairs from 2013-07-01 to the provisional end date (last complete month), convert to parquet, and write the checksum manifest. Verify: 22 series; the manifest lists every file with its sha256.
- [x] 3.2 Implement the data-quality checks and run them on all eleven pairs. Verify: a report per pair in `outputs/data-quality/`, with no strategy output; any failure is resolved and recorded before the pair is used.
- [x] 3.3 Run the swap probe on the eleven pairs, long and short (22 runs), over one cached month each, for each pair's markup and triple-swap weekday; download the BIS policy rates (WS_CBPOL) into the manifest; build the swap table per spec `market-data` (BIS rates with the JPY fill, markup, schedule, 17:00 New York rollovers for every pair). Verify: one row per rollover per pair; triple-swap rollovers visible; USDJPY markup equals the 2.3 value (0.47%/yr); the BIS file's sha256 is in the manifest.

## 4. Test vectors (spec reference-validation; design D2)

- [x] 4.1 Write the shared JSON vectors in `tests/vectors/`, derived by hand from the specs: one or more per edge case in the "Shared test vectors" requirement, each with its bars and the expected turning points, setup events and trades. Verify: every case in the requirement is covered by a named vector, and each vector's expected values are checked by hand against the directive.

## 5. Python engine (specs market-data, swing-pattern-detection, trade-execution; design D6)

- [x] 5.1 `engine/bars.py`: load the parquet bars, filter weekends and zero-volume bars on both sides, aggregate 1h, 4h and 1d anchored at 17:00 New York. Verify: tests for a normal Tuesday (six 4h bars), a daylight-saving day, a Sunday open and a holiday flat bar.
- [x] 5.2 `engine/costs.py`: trade return, commission, swaps (held through R when entry < R ≤ exit) and the daily marked-to-market series. Verify: tests that daily returns sum to the trade return within 1e-12, and the entry-at-rollover and exit-at-rollover cases.
- [x] 5.3 `engine/swings.py`: σ, θ and confirmed turning points. Verify: the swing vectors pass; no turning point is visible before its confirmation bar (a test that truncates the data at each bar and compares).
- [x] 5.4 `engine/setups.py`: the four setups, entry signals and cancellation. Verify: the setup vectors pass, including the activation-bar signal, each cancellation cause and the strict H&S head.
- [x] 5.5 `engine/execution.py`: fills, stop sides, exits, one position per pair, the same-bar exit and entry, the study window and the end-of-data close; event logs in the shared format. Verify: all trade vectors pass.
- [x] 5.6 `engine/s3.py`: S3 on the same turning points. Verify: a vector with alternating swings gives one reversal per turning point, each charged commission on both sides.

## 6. Java reference (spec reference-validation; design D5)

- [x] 6.1 Write `java/src/MwS1Reference.java` from the specs, independently of the Python code: candles via history, filter, aggregation, swings, setups and the BARS-mode ledger, with logs in the shared format. Verify: a self-check reading `tests/vectors/` passes every vector at start-up.
- [x] 6.2 Add TICKS mode: market orders at the next open and stop-loss orders at the stop level. Verify: on one USDJPY week, the tester's orders match the reference's own trade log in count and direction.

## 7. Validation (spec reference-validation; design D8)

- [x] 7.1 Compare the Python and Java aggregated 1h, 4h and 1d USDJPY bars over the whole window. Verify: identical, or the run stops.
- [x] 7.2 Run both implementations in BARS mode on USDJPY 15m, 1h and 4h, 2019-01-01 to 2020-12-31, and compare trade by trade. Verify: the same trades, bars and exit reasons, fills within 0.1 pip, returns within 1e-8; every edge case present, extending the sample a year earlier at a time if not (D8 rule).
- [x] 7.3 Run the Java reference in TICKS mode on the same sample, 4h and 1h. Verify: the per-trade return gap against BARS mode, the commission check and USD P&L to the cent are recorded in `outputs/validation/`.

## 8. Controls, statistics and freeze (spec go-decision; design D7, D9)

- [x] 8.1 `analysis/controls.py`: random-direction method B from pre-computed long and short outcomes, and sign-flip method A. Verify: a direct re-simulation of five replications gives the same statistics as the array version; on synthetic driftless data with random entries, p_rd is roughly uniform over 200 runs.
- [x] 8.2 `analysis/bootstrap.py` and `analysis/decision.py`: paired stationary bootstrap, p_TF, Holm across timeframes, power and secondaries. Verify: the Holm scenarios from the spec give the stated GO/NO-GO; the bootstrap is reproducible with a fixed seed; on a synthetic case where S1 equals S3, p_S3 is near 0.5.
- [x] 8.3 Run S1-modified, S3 and the controls on USDJPY, all four timeframes (development pair, reported on its own). Verify: the outputs are complete and readable by the report; no pooled pair has been run.
- [x] 8.4 Freeze (D9): set the end date, re-export or trim to it if needed, commit everything listed in D9, tag `mw-s1-freeze`, and record the end date and hash in `docs/run-sheet.md`. Verify: `git status` is clean, the tag exists, and the data manifest matches the files on disk.

## 9. Confirmatory run (spec go-decision; design D9)

- [x] 9.1 Write the confirmatory script: refuse a dirty tree, record the freeze hash in every output, run S1-modified and S3 on the ten pooled pairs × four timeframes, then the controls, the bootstrap and the decision. Verify: on a dirty tree it stops before reading pooled bars (test with a scratch change, then revert).
- [x] 9.2 Run it once. Verify: every output carries the freeze hash; a rerun with the same seed gives identical p-values; any problem is logged in `docs/deviations.md` before anything is re-run.

## 10. Report (design D10)

- [ ] 10.1 Build the report notebook from the confirmatory outputs: the GO table per timeframe, all p-values, the power statement, long/short and per-pair secondaries with Holm across pairs, USDJPY, the TICKS-mode gap, trades closed at end of data, and every deviation. Verify: the notebook runs top to bottom from the outputs alone, and each GO/NO-GO matches `analysis/decision.py`.
- [ ] 10.2 Write `docs/findings.md`: the verdict per timeframe, what it does and does not support (directive naming), the power caveat and the deviations. Verify: every number in it appears in the notebook.
