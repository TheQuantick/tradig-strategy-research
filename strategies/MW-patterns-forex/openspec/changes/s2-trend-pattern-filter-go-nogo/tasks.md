All paths are under `strategies/MW-patterns-forex/` unless stated. Before every commit, two things must hold:
- `git status` of every other folder under `strategies/` is empty;
- `git diff mw-s1-freeze -- engine/bars.py engine/costs.py engine/swaps.py engine/swings.py engine/setups.py engine/execution.py engine/s3.py analysis/bootstrap.py analysis/controls.py analysis/decision.py analysis/study.py analysis/confirmatory.py java/src/MwS1Reference.java` is empty.

No S2 result on the ten pooled pairs (all except USDJPY) may exist before task 8.2.

## 1. Setup (design D1)

- [x] 1.1 Commit `docs/directive-s2.md`, the two S2 idea notes and this change on a new branch, so the directive has a hash before any S2 code. Verify: `git log -1 -- docs/directive-s2.md` shows the commit.
- [x] 1.2 Create the empty S2 files and folders of D1 (`tests/vectors/s2/`, `outputs/s2/`, `docs/run-sheet-s2.md`, `docs/deviations-s2.md`). Verify: the paths exist, and the frozen-file diff in the header is empty.

## 2. Test vectors (spec s2-reference-validation; design D7, D8)

- [x] 2.1 Write the S2 vectors in `tests/vectors/s2/`, derived by hand from the specs: one or more per case in the "Shared test vectors" requirement, each with its bars (or given breakouts) and the expected crossovers, filter decisions per version and trades. Verify: every case in the requirement is covered by a named vector, and each expected value is checked by hand against `docs/directive-s2.md`.

## 3. Python breakouts (spec s2-pattern-signals; design D2)

- [x] 3.1 `engine/s2_signals.py`: run the frozen `run_s1`, keep its signal events, reduce them to one entry per bar and direction, and apply the two guard assertions. Verify: tests for twin setups on one bar, a warm-up breakout kept, and each assertion tripping on a doctored event list.
- [x] 3.2 Check the breakout list against the frozen S1 run on USDJPY, all four timeframes, whole window. Verify: it equals S1's signal events reduced per bar, with zero "position_open" discards; the counts are recorded in `docs/run-sheet-s2.md`.

## 4. Python engine (spec s2-trade-execution; design D3, D4, D8)

- [x] 4.1 `engine/s2.py`, signals pass: integer closes, the 50 × S20 vs 20 × S50 comparison, counted crossovers and re-crosses, and Wilder's ATR with the bar-14 seed. Verify: the tie, re-cross and ATR vectors pass.
- [x] 4.2 `engine/s2.py`, filters: the 20-bar window and the S2-0, S2-A and S2-B decisions. Verify: the window-edge, crossover-bar breakout and S2-B veto vectors pass.
- [x] 4.3 `engine/s2.py`, trade pass: one trade per counted crossover in the study window, with entry fill, fixed stop, stop trigger and fill, exit at the next counted crossover's open, and the end-of-data close; versions as masks. Verify: all trade vectors pass for all three versions.
- [x] 4.4 A test-only bar-by-bar state machine for one version at a time. Verify: on every vector and on USDJPY 15m, 1h and 4h (2014-2026), it gives exactly the same trades as the mask approach of 4.3 for S2-0, S2-A and S2-B.
- [x] 4.5 Per-trade daily triples (D4) from the frozen `engine/costs.py` helpers, and a pooled daily series for any mask. Verify: each trade's daily values sum to its trade return within 1e-12, and the series for the all-true mask equals `daily_series` on S2-0's trades.

## 5. Java reference (spec s2-reference-validation; design D6)

- [x] 5.1 Write `java/src/MwS2Reference.java` from the specs, independently of the Python S2 code, reusing the frozen `MwS1Reference` classes for bars, θ and breakouts. It has its own bar-by-bar ledger for the three versions and logs in the shared format. Verify: a self-check reading `tests/vectors/s2/` passes every vector at start-up, and `git diff mw-s1-freeze -- java/src/MwS1Reference.java` is empty.
- [x] 5.2 Add TICKS mode: market orders at the next open and stop-loss orders at the stop level. Verify: on one USDJPY week, the tester's orders match the reference's own trade log in count and direction for each version.

## 6. Validation (spec s2-reference-validation; design D7)

- [x] 6.1 Run Python and Java in BARS mode on USDJPY 15m, 1h and 4h, 2015-2020, and compare. Verify: the same breakouts, counted crossovers, re-crosses, filter decisions and trades for all three versions; fills within 0.1 pip and returns within 1e-8; every listed edge case present, extending the sample a year earlier at a time if not. Results go to `outputs/s2/validation/`.
- [x] 6.2 Run the Java reference in TICKS mode on the same sample, 4h and 1h. Verify: the per-trade return gap against BARS mode is recorded per timeframe in `outputs/s2/validation/`.

## 7. Controls, statistics and the USDJPY run (spec s2-go-decision; design D5)

- [x] 7.1 `analysis/s2_controls.py`: the random-filter control, with the same long and short counts per pair, and the matched momentum control, with its score, top-k per direction and the earlier-first tie rule. Verify: tests that every replication keeps the counts; a direct re-simulation of five replications gives the same Sharpe as the mask version; the momentum tie vector picks the earlier crossover.
- [x] 7.2 `analysis/s2_decision.py`: the paired bootstrap Sharpe difference with the frozen `stationary_indices`, p = max(p_sharpe, p_rf), Holm over three timeframes, the power statement, and the per-pair tests. Verify: the Holm scenarios of the spec give the stated GO/NO-GO; results are identical on a rerun with the same seed; on a synthetic case where S2-A equals S2-0, p_sharpe is near 0.5.
- [x] 7.3 `analysis/s2_study.py`: one pair × timeframe end to end, with the pre-freeze guard. Run S2-0, S2-A, S2-B, the controls and the statistics on USDJPY, all four timeframes. Verify: the outputs in `outputs/s2/usdjpy/` are complete and readable by the report builder; pointing the script at EURUSD refuses to run.

## 8. Freeze and confirmatory run (spec s2-reference-validation, s2-go-decision; design D9)

- [ ] 8.1 Freeze: write the end date 2026-09-30 into `docs/run-sheet-s2.md`, commit everything listed in D9, tag `mw-s2-freeze`, and record the hash. Verify: `git status` is clean, the tag exists, the data manifest matches the files on disk, and the frozen-S1 diff is empty.
- [ ] 8.2 `analysis/s2_confirmatory.py`: refuse a dirty tree, record the freeze hash in every output, run the three versions on the ten pooled pairs × four timeframes, then the controls, the bootstrap, the decision for S2-A on 15m, 1h and 4h, and the extra results. Run it once. Verify: on a dirty tree it stops before reading pooled bars (test with a scratch change, then revert); every output carries the freeze hash; a rerun with the same seeds gives identical p-values; any problem is logged in `docs/deviations-s2.md` before anything is re-run.

## 9. Report (design D10)

- [ ] 9.1 Build `notebooks/s2_report.ipynb` with `notebooks/build_notebook_s2.py` from the confirmatory outputs. It must show the GO table, p_sharpe, p_rf and p, the power statement, the matched momentum control, every extra result of the spec, USDJPY, the TICKS gap, trades closed at end of data, and every deviation. Verify: the notebook runs top to bottom from the outputs alone, and each GO/NO-GO matches `analysis/s2_decision.py`.
- [ ] 9.2 Write `docs/findings-s2.md`: the verdict per timeframe, what it does and does not support (the directive's naming), the power caveat, the momentum-control reading, the data-honesty statement and the deviations. Verify: every number in it appears in the notebook.
