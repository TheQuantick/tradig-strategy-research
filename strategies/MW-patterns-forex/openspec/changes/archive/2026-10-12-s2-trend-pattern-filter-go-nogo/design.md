## Context

- **Motivation and scope:** see `proposal.md`. The rules are in `docs/directive-s2.md` and the four S2 specs; this design covers how to build and run them.
- **What already exists (S1, frozen at `mw-s1-freeze`):**
  - `engine/bars.py`, `costs.py`, `swaps.py`, `swings.py`, `setups.py`, `execution.py` and `s3.py`;
  - `analysis/bootstrap.py`, `controls.py`, `decision.py`, `study.py` and `confirmatory.py`;
  - `java/src/MwS1Reference.java`, the headless tester in `java/tester/`, and the shared vectors in `tests/vectors/`;
  - the exported bars (`data/`, with its checksum manifest), the swap table, and the USDJPY validation logs in `outputs/validation/`.
- **The S1 change** (`openspec/changes/s1-modified-go-nogo`) is complete but not archived, so its specs are not in `openspec/specs/`. The S2 specs reference them by name.
- **Exploration facts** (USDJPY 2014-2026, counts only, no returns): S2-A accepts about 10% of crossovers on every timeframe, and S2-B vetoes about 1%. Same-direction re-crosses happen (3 on 15m). The S1 event logs show zero "position_open" discards.
- **Python environment:** the root `pyproject.toml` (numpy, pandas, pyarrow; no scipy), run with `uv`. Tests run with `uv run --with pytest pytest`, as for S1.

## Goals / Non-Goals

**Goals:**
- Reuse S1's validated code for bars, costs, swaps and the pattern detector by importing it, so S2 adds only what is new.
- Two independent S2 implementations (Python and Java) that agree exactly in BARS mode.
- A confirmatory run that cannot touch the ten pairs before `mw-s2-freeze`, and that finishes in under an hour on one machine. That run covers three versions × ten pairs × four timeframes, 10,000 random filters and 10,000 bootstrap resamples per timeframe.

**Non-Goals:**
- Any edit to S1 files, including fixes. A bug found in frozen S1 code is logged in the S2 deviations file, with its effect, and handled in new S2 code.
- A general crossover-strategy library: the code implements these specs only.

## Decisions

### D1. Layout: new S2 files beside S1's

```
engine/     s2_signals.py   breakout list from run_s1, the two guard assertions
            s2.py           integer SMAs, counted crossovers, ATR, filters, trades
analysis/   s2_controls.py  random-filter and matched momentum controls
            s2_decision.py  p = max(p_sharpe, p_rf), Holm over 3, power
            s2_study.py     one pair x timeframe end to end; USDJPY development run
            s2_confirmatory.py   the one-shot confirmatory run
java/src/   MwS2Reference.java
tests/      test_s2_*.py, vectors/s2/*.json
docs/       run-sheet-s2.md, deviations-s2.md, findings-s2.md
outputs/    s2/usdjpy/, s2/validation/, s2/confirmatory/
notebooks/  build_notebook_s2.py, s2_report.ipynb
```

- *Why new files rather than extending S1's:* S1's files are frozen evidence for S1's verdict. Editing them, even to add a function, would make `mw-s1-freeze` and the S1 findings harder to reproduce.

### D2. Breakouts: call the frozen `run_s1`, keep only its signal events

`engine/s2_signals.py` runs `engine.execution.run_s1` on the S2 bars and θ, with no swap table, since returns are not used. It keeps the setup events of kind "signal", whatever their cause (none, "before_study", "end_of_data"), and maps DB/IHS to +1 and DT/HS to −1. It reduces them to one entry per bar and checks the two guard assertions of spec `s2-pattern-signals`.

- *Why not a new detector without the trade coupling:* the exploration showed the coupling never fires. Reusing the frozen engine keeps the detector literally identical to the one that was validated, and the assertions catch the day it isn't.
- *Alternative considered:* reading breakouts from saved S1 outputs. Rejected because the full-window USDJPY outputs hold only trades, and the pooled-pair event logs were never saved. Recomputing is cheap: seconds per pair and timeframe.

### D3. Python engine: one trade per counted crossover, versions as selections

`engine/s2.py` works in two passes per pair and timeframe:

1. **Signals pass** (vectorised): integer closes and rolling sums, the sign of 50 × S20 − 20 × S50, counted crossovers and re-crosses, and Wilder's ATR.
2. **Trade pass** (a loop over counted crossovers in the study window): for crossover c, the trade enters at the next open and walks bar by bar until its stop triggers or the next counted crossover's exit open. This is its only possible exit, by spec `s2-trade-execution`.

Each counted crossover therefore has one fixed trade. S2-0 is all of them. S2-A, S2-B, every random filter and the momentum control are subsets, picked by a boolean mask.

- *Why:* a trade's entry, stop and exit depend only on its own crossover and the next counted one, never on which earlier crossovers were taken. The random-filter control (spec `s2-go-decision`) relies on this property, and building the engine around it makes the property true by construction.
- *Check against a direct simulation:* a simple bar-by-bar state machine for one version (used in tests only) must give the same trades as the mask approach on every vector and on USDJPY.
- *Alternative considered:* a bar-by-bar state machine as in S1's D6, run once per version and per replication. Rejected because 10,000 replications × ten pairs would mean re-simulating about 10^9 bars per timeframe.

### D4. Daily series for many selections

Each trade's daily marked-to-market returns are computed once with the frozen `engine/costs.py` helpers and stored as (trade, day, value) triples. A selection's pooled daily series is then `np.bincount(day[mask[trade]], value[mask[trade]], n_days)`.

The 10,000 random filters and the bootstrap work from these per-trade arrays. Estimated sizes: about 70,000 trades on 15m across ten pairs, and a few hundred thousand triples.

- *Why not a dense trades × days matrix:* on 15m that is about 70,000 × 3,300 floats, about 1.8 GB. The triples are a few MB, and scipy is not a dependency.

### D5. Statistics reuse S1's bootstrap indices

`analysis/s2_decision.py` imports `stationary_indices` and `mean_block_length` from the frozen `analysis/bootstrap.py`. Per resample it computes the Sharpe difference between S2-A and S2-0 on the same drawn days. The same resamples give the standard error for the power statement.

- **Seeds:** base `20261009`. Timeframe k of (15m, 1h, 4h, 1d) uses base + 100 k for the bootstrap, + 1 for the random filters, and + 2 for S2-B's random filters. The momentum control needs no seed.
- **Per-pair p-values** (extra results): the same two tests on one pair's daily series, with seed + 10 + the pair's index.

### D6. Java reference: S2 logic new, S1 detector reused

`MwS2Reference.java` is written from the S2 specs, not from the Python code. For bars, θ and the breakouts, it calls the frozen classes inside `MwS1Reference.java`: `Bars`, `Theta`, `Detector` and `Engine.run`, which are package-private and in the same package. It has its own bar-by-bar ledger for the three versions, so it does not use the crossover decomposition of D3. It uses the same BARS/TICKS switch and log format as S1, extended with breakout and crossover lines.

- *Why reuse the Java S1 detector:* it was already matched trade for trade with the Python one. Writing a second Java detector adds work and risk, but no independence, since the Python side reuses its S1 detector too.
- *Why a bar-by-bar ledger in Java:* it checks D3's decomposition with a structurally different method. If the two disagree, either the decomposition or a rule reading is wrong.
- *Independence limit:* `MwS1Reference.java` is not edited. If S2 needs something it doesn't expose, the code is copied into `MwS2Reference.java`, not changed in place.

### D7. Validation sample and vectors

- **Vectors:** the S2 vectors live in `tests/vectors/s2/`, in the S1 JSON style. They hold bars in, and the expected breakouts, crossovers, decisions and trades out. Python tests and a Java self-check at start-up read the same files. Vectors that only test crossovers and the filter may give breakouts directly instead of deriving them from bars.
- **BARS match:** USDJPY 15m, 1h and 4h, 2015-2020, as in spec `s2-reference-validation`, extended a year earlier at a time if an edge case is missing.
- **Breakout check:** Python S2 breakouts against the frozen S1 signals on USDJPY, all four timeframes and the whole window.
- **TICKS mode:** 4h and 1h on the same sample.

### D8. ATR seed

The directive says ATR starts as "the plain average of the first 14 true ranges". The specs read this as the true ranges of bars 1 to 14 of the data, so the first ATR is on bar 14. Bar 0 is skipped because it has no previous close. This only affects the first bars of 2013-07, months before any trade, but both implementations must agree, so it's fixed here and covered by a vector.

### D9. Freeze and the confirmatory run

- **Guard before the freeze:** `analysis/s2_study.py` refuses any pair other than USDJPY unless the tag `mw-s2-freeze` exists.
- **Freeze commit:** the directive, the S2 specs, the S2 code, the vectors, the validation evidence and `docs/run-sheet-s2.md` with the end date 2026-09-30 and the commit hash, tagged `mw-s2-freeze`.
- **Confirmatory script:** checks that `engine/` and `analysis/` are clean, writes the hash into every output, and runs the three versions on the ten pairs × four timeframes. It then runs the controls, the bootstrap and the decision for S2-A on 15m, 1h and 4h, and the extra results.
- *Why reuse the end date 2026-09-30:* it is S1's, so both studies cover the same window and no new data is needed.

### D10. Report

`notebooks/build_notebook_s2.py` builds `s2_report.ipynb` from the confirmatory outputs. It shows:
- the GO table;
- p_sharpe, p_rf and p per timeframe;
- the power statement;
- the matched momentum control;
- the extra results listed in spec `s2-go-decision`;
- USDJPY, the TICKS gap and every deviation.

`docs/findings-s2.md` summarises it in the style of the S1 findings, including the data-honesty statement.

## Risks / Trade-offs

- **[The decomposition of D3 is wrong in some corner case]** → The Java ledger (D6) and the test-only state machine both simulate bar by bar. Any disagreement stops validation.
- **[Python and Java read a spec sentence the same wrong way]** → Two implementations can't catch a shared misreading. The vectors are derived by hand from the specs, and each is checked against the directive.
- **[Float stop levels at exact ties]** → As in S1, the stop is compared in floating point. A tie between bid low and stop is possible but rare, and the 0.1 pip tolerance plus identical exit bars catch any divergence.
- **[S2-A is thin on 4h: about 440 trades over ten pairs]** → The power statement says what a NO-GO can and can't rule out.
- **[S2-A may be momentum rather than patterns]** → The matched momentum control reports it. It doesn't change the verdict, but it changes how a GO would be read.
- **[The pooled pairs are not fresh for the patterns]** → Stated in the report. The freeze still prevents any S2 result from shaping the rules.
- **[Run time of 10,000 random filters on 15m]** → Estimated at seconds per timeframe with D4. If it's slower, it is vectorised further, which doesn't change the method.
- **[Frozen S1 code has a bug that matters for S2]** → Logged in `docs/deviations-s2.md` and worked around in S2 code. The S1 verdict is not reopened by this change.

## Migration Plan

Nothing migrates. All new files are under `strategies/MW-patterns-forex/`. Rollback is deleting them and reverting the change's commits. Before each commit, `git status` of the other strategy folders, and of the frozen S1 files, must show no changes.
