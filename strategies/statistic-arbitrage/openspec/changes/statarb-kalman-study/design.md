## Context

See `proposal.md` for why this study exists. The model itself is fixed by `docs/statarb-kalman-spec.md` (rev. 3), and the requirements are in `specs/`. This document only says how to build it.

What exists today:

- `research/statarb.py` is the discovery code (TMR-50, TMR-51). It holds `kalman_beta` (a numba loop), `indicators` (pandas rolling windows) and `simulate` (a Python loop with `iat` lookups). It has no commission, no swaps, no USD account and no controls. Its outputs, `outputs/kalman_horizons.csv` among them, are the reproduction target.
- `strategies/bb-mean-reversion/engine/` at tag `bb-mr-freeze` already has the parts this study needs around the model:
  - the data-quality gate with its known-defect exceptions (`quality.py`);
  - the USD conversion and pip sizes (`bars.py`);
  - the swap tables, as cumulative sums with the `t_in < R ≤ t_out` window (`swaps.py`);
  - the i.i.d. bootstrap p-value (`controls.py`);
  - Holm, and the cross-pair and cross-timeframe overlap (`decision.py`).
  Those modules are written for a single-instrument, two-half model, with 48 trials and an IS/OOS split.
- The `data/raw` files for the 10 instruments on 15m, 1h and 4h are present (60 files). The swap tables exist for all 9 traded legs plus AUDUSD.

The main constraints:

- **The confirmation pairs must stay blind until the freeze tag.** No indicator, signal or P&L may be computed on them before `statarb-freeze`.
- **Phase 0 comes first, and a failed gate stops the change** (user decision, 2026-10-23).
- **Run R has to be fast.** The 15m pair frame has about 299,000 bars, and run R needs 10,000 replays per cell, plus pilots.

## Goals / Non-Goals

**Goals:**

- Reproduce the discovery run exactly, then add the costs as separate layers on top.
- Use one simulation core for runs F, S, R and D, so that "managed exactly as run F" is true by construction.
- Make leakage onto the confirmation pairs hard to do by accident, not just forbidden on paper.
- Build only what Phase 0 needs before the gate. Runs S, R and D wait until the gate has passed.

**Non-Goals:**

- No JForex code. Spec Section 12.2 is Phase 5 material.
- No 2004–2014 data (directive Phase 2).
- No portfolio of the 12 accounts.
- No edits to `research/statarb.py`, the BB study or any other strategy folder.

## Decisions

### D1. Copy the BB modules, do not import them

`quality.py`, `swaps.py`, the conversion parts of `bars.py`, `bootstrap_p` from `controls.py`, and `holm`, `cross_pair_overlap` and `cross_timeframe_overlap` from `decision.py` are copied from tag `bb-mr-freeze` with `git show`. They are then adapted here: 10 pairs × 3 timeframes, legs instead of halves, and Holm over 12. `engine/README.md` records the source tag and commit, as the BB study did with the Donchian engine.

*Alternative:* import from `strategies/bb-mean-reversion/engine`. Rejected. Any later edit there would silently change a frozen study's dependency, and the spec reference to "reuse" is about the method, not a shared package. The copy keeps this folder self-contained.

### D2. Leave the discovery code untouched and test against it

`research/statarb.py` stays as it is. The new `engine/` is a separate package, and the reproduction tests import `research.statarb` as the oracle. They compare trade for trade with `simulate`, and the counts and means with `outputs/kalman_horizons.csv`.

*Alternative:* extend `research/statarb.py` with costs. Rejected. It would mix the frozen engine with exploratory code, and the reproduction test would then compare the code with itself.

### D3. Indicators stay in pandas, with the same expressions as the discovery code

`engine/indicators.py` computes α, σ, z and β^O with the same pandas rolling expressions as `research/statarb.py: indicators` (population variance, `.shift()`). β comes from a copy of `kalman_beta`.

*Why:* the pandas rolling variance uses an online algorithm. A fresh numba sum would differ around 1e−12, and that is enough to move a z-score across 2.0 or 3.5 on a rare bar and break the "trade for trade" test. Indicators are cheap, since they are computed once per run. Only the event loop needs speed. A test checks that the new indicators equal the discovery ones bit for bit on AUDUSD/USDCAD.

### D4. One numba event loop with four modes

`engine/core.py` holds one `@njit` loop over plain arrays. It has four modes:

- `RULE` serves runs F and S. They differ only by the β array passed in, so run S is "β^O everywhere" with no separate code.
- `RANDOM` serves run R. At each FLAT close it decides entry with a uniform draw against p, then takes the direction toward the mean.
- `FIXED` serves run D. It takes run F's entry signal bars and exit bars as input, together with the drawn sides. Costs are recomputed for each drawn side.
- `TRACE` is `RULE` that also writes the state-transition log and the indices used by each indicator, for the legality and lookahead checks.

Exits, fills and costs are one shared function inside the loop, in every mode. Run R's "same management" therefore needs no separate test of the exit code, only a check that the modes call it.

*Alternative:* port `simulate` line by line with `iat`. Rejected, because run R at 10,000 replays would take days.

### D5. Costs inside the loop, from precomputed arrays

Before the loop, for each leg and side, the swap table is turned into a cumulative-pips array. A per-bar array then holds `searchsorted(rollover_times, bar_open_ms, 'right')`. A trade's swap pips are `cum[idx[x]] − cum[idx[e]]`, which is exactly the `t_in < R ≤ t_out` window.

Commission is 0.00007·(1 + |β̂|) per trade. The spread cost is the gross term minus the fills term. Each trade row stores gross, spread, commission, swap A, swap B and net, all in leg-A units.

The **cost layers** of Phase 0 are two boolean switches, commission on/off and swaps on/off, passed to the loop. That gives the three layers and the zero-cost reproduction from the same code.

### D6. The USD account is computed after the run

The loop returns trade rows in bp only. `engine/account.py` then builds the USD account from the trade list and the pair frame: units with the floor, the 20x cap, conversion, the equity curve and the hedge-ratio error. Replays never compute it.

*Why:* it is reporting only, and keeping it out of the loop keeps run R's inner loop small.

### D7. Phase 0 uses the same engine, with parameters

A frozen `Params(h_days, m_mult, z_entry)` dataclass is passed to the indicator and core functions. The base setting is `(21, 8, 2.0)`. The neighbours change one field each, and `T_max = 4H` always follows H.

The common scoring window is a filter applied after the run: keep trades with signal bar ≥ 16·21·bars-per-day. Each setting still runs from bar 0. `engine/phase0.py` writes `outputs/phase0/` (one table of settings × timeframes × cost layers, plus the A/B/C gate result), and the outcome goes into a short note in `docs/`.

### D8. A guard that keeps the confirmation data blind

`engine/run.py` keeps a list of the confirmation pairs. It refuses to load any of them unless both of these hold:

- HEAD is at the commit tagged `statarb-freeze`;
- the working tree under `strategies/statistic-arbitrage/` is clean.

The quality gate is the only exception. It reads the files but computes no indicator, as the spec allows before the freeze. Tests use the development pair and synthetic frames only.

*Alternative:* rely on discipline. Rejected. One stray notebook cell would end the study.

### D9. Seeds and resampling

| Use | Seed | Draws |
| --- | --- | --- |
| H1 bootstrap | 20261022 | 10,000 |
| Run R scored replays | 20261023 | 10,000 |
| Run R pilots | 20261024 | 1,000 per step |
| H2 month bootstrap | 20261025 | 10,000 |
| Run D | 20261026 | 10,000 |

Every generator is `numpy.random.Generator(PCG64(seed))`. For run R and run D, each replay gets its own child of `SeedSequence(seed).spawn(n)`, and its draws are made before the parallel loop. A replay's result therefore does not depend on thread scheduling. Run R's pilots reuse the same draws at every calibration step, as in the BB study, so that p converges smoothly.

The H2 bootstrap draws month indices once per resample. Then it takes the per-month sums and counts of both runs, so that `d̄ = ΣF/nF − ΣS/nS` per resample. This is vectorised over months, not over trades.

### D10. Outputs and manifests

Each run writes its outputs under `outputs/runs/<pair>/<tf>/<run>/`:

- `trades.parquet`;
- `manifest.json`, with the commit, the tag (if any), the parameters, the seeds, the file sha256s, the swap table sha256s and the row counts.

The controls go under `outputs/controls/`, and the decision tables and diagnostics under `outputs/report/`. The report notebook is built by a `build_report.py` script, as in `notebooks/build_research_2.py`, and reads only the frozen outputs.

### D11. A gap in the spec: conversion when USDJPY has no bar

The spec does not say what to do when USDJPY lacks a bar that a JPY cross has. The engine uses the last earlier USDJPY bar and counts the cases (spec `market-data`). This touches only the USD account, never the statistic, so it cannot change a verdict.

### D12. Spec review 002 before the freeze

J-001 to J-007 only change wording, references, a terminology entry, a revision log and the seed table. The user decided (2026-10-23) to settle and apply them as a task before the tag. The engine is built from rev. 2 as it stands. If any decision in review 002 did change a rule, the task would stop and this change would be updated first.

### D13. Run R calibration: at most 25 steps (rev. 3)

On the development pair, the pre-registered calibration needed 8, 6 and 7 of its 10 steps on 15m, 1h and 4h (task 6.4). Each step closes only about a third of the gap, because entries rise less than in proportion to p: more time in trades leaves fewer FLAT bars to enter from. A confirmation cell that starts further off could run out of steps, and run R would then give no p-value for it, so a CONFIRMED cell would get no robustness label.

The user decided (2026-10-23), before the freeze and before any indicator touched a confirmation pair, to allow **at most 25 steps**. The update rule (scale p by run F's entries over the pilots' mean entries), the 1% tolerance, the pilot count and the seeds are unchanged. The spec becomes rev. 3. The change can only affect the run R label, never a verdict. It costs about 1,000 pilot replays per extra step, a few seconds per cell.

## Risks / Trade-offs

- **[The reproduction fails on a few trades]** → D3 keeps the discovery expressions. If a mismatch remains, the test reports the first differing trade and its z-score, and the cause is fixed before Phase 0. The tolerance is not loosened.
- **[The Phase 0 gate fails]** → this is a valid result, not a defect. Sections after Phase 0 stay unchecked. The outcome is recorded, TMR-12 is closed, and the change is archived with a note on which tasks were not run.
- **[Run R is too slow on 15m]** → a timing task projects the full run from 100 replays per timeframe before the frozen run. Above about 2 hours, it stops and asks the user.
- **[Run R calibration does not converge on a cell]** → the spec says the run stops and the case goes to the originator. The driver reports it and does not invent a p.
- **[A swap table does not cover the window]** → a check at load time asserts rollovers from at least the first signal bar to 2026-09-02 for every leg, and stops otherwise.
- **[Low power]** → accepted by the originator (spec Section 13, Q1). The positive-cell count and the replication trigger are reported exactly as pre-registered.
- **[NZDUSD/USDCAD partly repeats the discovery pair]** → it is measured (the overlap diagnostic) and reported, not corrected.
- **[Both legs fill at the same open]** → this is optimistic for a real two-order execution. It is stated as a limitation in the report. Phase 5 would measure it in JForex.

## Migration Plan

There is nothing to migrate. All code is new and lives in this folder. Rollback means deleting `engine/` and the new outputs. The freeze tag is created once and never moved.

## Open Questions

None that change the specs or the tasks. The decisions in review 002 are wording only (D12).
