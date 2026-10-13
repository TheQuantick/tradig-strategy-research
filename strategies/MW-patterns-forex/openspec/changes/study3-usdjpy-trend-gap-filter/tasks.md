All paths are under `strategies/MW-patterns-forex/` unless stated. Before every commit, two things must hold:
- `git status` of every other folder under `strategies/` is empty;
- `git diff mw-s2-freeze --stat -- engine analysis java/src/MwS1Reference.java java/src/MwS2Reference.java tests/vectors/s2` lists only new study 3 files.

No test statistic and no performance figure on the study window may exist before task 7.2.

## 1. Setup (design D1)

- [x] 1.1 Commit `docs/directive-s3.md` and this change on a new branch, so the directive has a hash before any study 3 code. Verify: `git log -1 -- docs/directive-s3.md` shows the commit.
- [x] 1.2 Create the empty study 3 files and folders of D1 (`tests/vectors/study3/`, `outputs/study3/`, `docs/run-sheet-s3.md`, `docs/deviations-s3.md`). Verify: the paths exist, and the frozen-file diff in the header lists only new files.

## 2. Test vectors (spec study3-validation; design D8)

- [x] 2.1 Write the vectors in `tests/vectors/study3/`, worked out by hand from the directive: one or more per case in the "Shared test vectors" requirement, each with its bars and the expected gaps, decisions, trades and opposite-direction outcomes. Verify: every listed case has a named vector, and each expected value is checked by hand against `docs/directive-s3.md`.

## 3. Python strategies (spec study3-strategies; design D2, D6)

- [x] 3.1 `engine/study3.py`: run the frozen `run_s2` with an all-zero breakout array, compute the MA gap at each traded crossover, and build the S2-0G mask (`gap >= 0.042`). Verify: the gap and cut-off vectors pass, including the exact-0.042 case.
- [x] 3.2 Add the stability periods and the 2021-03-01 boundary, assigned from the entry time in New York. Verify: the boundary vectors pass, including a trade spanning P1 and P2.
- [x] 3.3 A test-only bar-by-bar state machine for S2-0G, adapted from `tests/s2_state_machine.py`. Verify: on every vector and on USDJPY 1h, the whole window, it gives exactly the same trades as the mask approach (trade lists compared only, no summaries).
- [x] 3.4 Check S2-0 against the frozen S2 run. Verify: S2-0's 15m and 1h trades equal those in `outputs/s2/usdjpy/` field by field; record the trade counts (counts only) in `docs/run-sheet-s3.md`.

## 4. Opposite-direction outcomes (spec study3-tests; design D3)

- [x] 4.1 `engine/study3.py`: compute the opposite-direction trade for each S2-0 crossover (own-side fill, stop at 3 × the same ATR, the stop scan, the exit at the next counted crossover's open, the end-of-data close, and swaps), giving `ret_long` and `ret_short` per crossover. Verify: the opposite-direction vectors pass (mirrored short, gap stop, end of data).
- [x] 4.2 Verify: for every USDJPY 15m and 1h crossover, the outcome in S2-0's own direction equals S2-0's real trade return within 1e-12. This is a per-trade equality check; no mean or total is computed.

## 5. Statistics (spec study3-tests; design D4, D5, D6)

- [x] 5.1 `analysis/study3_tests.py`, p_rd: 10,000 coin-flip replications over `ret_long` and `ret_short`, in chunks, with the seeds of D5. Verify on synthetic data: a rerun with the same seed gives the same p_rd; with `ret_long = −ret_short` and an observed statistic equal to the null mean, p_rd is near 0.5; the formula (1 + count) / 10,001 is checked on a hand-made case.
- [x] 5.2 p_rf via the frozen `random_filter` on a one-pair `Pool` with masks S2-0 and S2-0G. Verify on synthetic data: every replication keeps S2-0G's long and short counts; a rerun with the same seed gives the same p_rf.
- [x] 5.3 Holm, the H1 and H2 checks, and the power statement, with (2.128 + 0.842) × SE. Verify: the spec's Holm scenarios ("All steps pass", "Stop at the first failure", "Smallest fails") and the H2 "Filter only reduces losses" scenario give the stated results; the power value scenario gives 0.0297%.
- [x] 5.4 The reported results: per strategy, period and direction; P&L per year; the swap share; the gap-filter rows (kept, skipped, the skipped trades on their own); buy-and-hold (copied per D6) and its scaled figure; falling years. Verify on synthetic data only: the scaled buy-and-hold scenario (+20.0% × 95% = +19.0%) and the falling-year rule (a year whose last close is below its first) give the stated results.

## 6. Java strategy (spec study3-validation; design D7)

- [x] 6.1 Write `java/jforex/MwStudy3Strategy.java` from the directive and specs, independently of the Python study 3 code, as one self-contained file that compiles alone in the JForex platform. It takes 1h bid and ask candles from JForex (`onBar`, `IHistory` for the warm-up), uses JForex's built-in SMA(20), SMA(50) and ATR(14) through `IIndicators`, compares SMA20 > SMA50 as doubles, and has the MA gap, the S2-0G decision (`version` parameter), BARS-mode fills at the next candle's open, and `MW_EVENT` and `GAP` console lines. Verify: with `vectorDir` set, the self-check passes every vector in `tests/vectors/study3/` at start-up through JForex's SMA and ATR indicators; the file compiles on its own (`javac` with only the JForex jars on the classpath).
- [x] 6.2 Add TICKS mode (real orders, tick-by-tick fills) on the same signals, and `java/tester/ref-study3.sh`, which runs the strategy through `HeadlessRunner` with the warm-up from 2013-07-01. Verify: on one USDJPY week in the tester, the TICKS trades match the BARS trades in count, direction and entry bar for each version.

## 7. Validation and freeze (spec study3-validation; design D9)

- [x] 7.1 `analysis/study3_run.py check --java <BARS log with p.logBars=true>`: run Python and Java in BARS mode on USDJPY 1h, 2015-01-01 to 2020-12-31, and compare. Verify, on the same candles (Python's engine on Java's candles): every counted crossover and gap within 1e-9, every skip-or-take decision, and every S2-0G trade (bars, reasons, fills within 0.1 pip, returns within 1e-8) agree; crossovers within 1e-6 of 0.042 are listed. On the exported bars: every decision on a common crossover agrees, and every other difference traces to a differing candle. A crossover disagreement is allowed only under the tie rule of spec `study3-validation`. Tie cases and candle differences are logged in `docs/deviations-s3.md`. Results go to `outputs/study3/validation/`. The check mode computes no summaries.
- [x] 7.2 Freeze: add the guard to `analysis/study3_run.py run` (tag present, `HEAD` at or after it, clean `engine/`, `analysis/` and `tests/vectors/study3/`). Write the run sheet with the window and seeds, commit everything listed in spec "Freeze before measuring", tag `mw-s3-freeze`, and record the hash. Verify: before tagging, `run` refuses to start; after tagging, it refuses on a scratch change to `analysis/` (then revert); the tag exists and `git status` is clean.

## 8. Study run (spec study3-tests; design D9)

- [ ] 8.1 Run `analysis/study3_run.py run` once: S2-0 15m and 1h, S2-0G 1h, p_rd, p_rf, Holm, power, every reported result and the extra H2 from 2021-03-01, into `outputs/study3/run/`. Verify: every output carries the freeze hash; a rerun with the same seeds gives identical p-values; any problem is logged in `docs/deviations-s3.md` before anything is re-run.
- [ ] 8.2 Run `MwStudy3Strategy` in TICKS mode in the tester on USDJPY 1h, the whole window, for S2-0 and S2-0G. Re-price each trade with the historical swap table into `outputs/study3/ticks/`. Verify: the trade counts are recorded next to Python's, and a tester failure, if any, is logged as a deviation.

## 9. Report (design D10)

- [ ] 9.1 Build `notebooks/study3_report.ipynb` with `notebooks/build_notebook_study3.py` from `outputs/study3/run/` and `outputs/study3/ticks/` alone. It must show the test table (p-values, Holm steps, pass or fail), the power statements, every reported result of spec `study3-tests`, the TICKS comparison and every deviation. Verify: the notebook runs top to bottom from the outputs alone, and each pass or fail matches `outputs/study3/run/`.
- [ ] 9.2 Write `docs/findings-s3.md`. It opens with the exploratory statement, then gives the result of each test and what a pass or fail means, the power caveat, the H2-from-2021 result, the TICKS sign check and the deviations. Verify: every number in it appears in the notebook, and no pass is called an edge.
