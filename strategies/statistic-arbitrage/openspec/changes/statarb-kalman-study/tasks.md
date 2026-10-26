## 1. Project setup

- [x] 1.1 Create the `engine/` package and the `outputs/` subfolders (`data-quality/`, `phase0/`, `runs/`, `controls/`, `report/`). Verify that `pytest` still runs from this folder and that the existing `tests/test_statarb.py` passes unchanged.
- [x] 1.2 Copy `quality.py`, `swaps.py`, the conversion and pip-size parts of `bars.py`, `bootstrap_p` from `controls.py`, and `holm`, `cross_pair_overlap` and `cross_timeframe_overlap` from `decision.py` out of tag `bb-mr-freeze` with `git show` (design D1). Record the tag and commit in `engine/README.md`. Verify that `git status` shows no change under `strategies/bb-mean-reversion/` and none in `research/statarb.py`.
- [x] 1.3 Add the confirmation-pair guard to the run driver (design D8). Verify by test that loading NZDUSD, EURUSD, AUDJPY or EURJPY bars for a run raises unless HEAD is at `statarb-freeze` with a clean tree, and that the quality gate is exempt.

## 2. Market data (spec `market-data`)

- [x] 2.1 Adapt `engine/quality.py` to the 10 instruments on 15m, 1h and 4h, and run the gate on all 60 files. Verify the "Known defect excused", "New defect" and "Coverage of the confirmation set" scenarios, with one report per pair and timeframe in `outputs/data-quality/`. If any unexcused defect remains, stop and list it for the user.
- [x] 2.2 Implement the pair frame (inner join of both legs' bid and ask, mid open and close). Verify the "Bar missing in one leg" and "Missing or duplicate file" scenarios on fixtures, and that the AUDUSD/USDCAD frame has the same rows as `research/statarb.py: load_pair` on all three timeframes. Do not build a confirmation pair's frame (its row-count scenario is checked in task 9.1).
- [x] 2.3 Implement the USD conversion with the last-earlier-bar fallback and its counter (design D11). Verify the "JPY-quoted leg" and "Conversion bar missing" scenarios on fixtures, and one hand case for the CAD quote.
- [x] 2.4 Adapt `engine/swaps.py` to per-leg, per-side pips with the per-bar rollover index (design D5), and assert that each table covers the test window. Verify the "One rollover crossed", "No rollover crossed", "Wednesday triple" and "Fill exactly at the rollover" scenarios (spec test 9, on real 4h timestamps in summer and winter time), and that all 9 traded legs' tables pass the coverage check.

## 3. Indicators (spec `spread-indicators`)

- [x] 3.1 Implement `Params` (h_days, m_mult, z_entry) and the window lengths. Verify the "4h windows" scenario and the "Horizon neighbour windows" scenario of `phase0-gate`.
- [x] 3.2 Copy `kalman_beta` and implement β^O, α, σ and z with the discovery expressions (design D3), plus the diagnostic correlation. Verify the "Hand-computed filter" (M = 3, five steps, 1e−12), "Warm-up", "Same first bar" and "Zero sigma" scenarios, and that every series equals `research/statarb.py: indicators` bit for bit on AUDUSD/USDCAD on 15m, 1h and 4h for both hedges.
- [x] 3.3 Implement the lookahead log and assertion. Verify the "Changing the signal bar's close", "Changing a later bar", "Changing the fill bar's open" and "Lookahead fixture" scenarios.

## 4. Simulation core and accounting (specs `signal-state-machine`, `trade-accounting`)

- [x] 4.1 Write the numba core in modes `RULE` and `TRACE` (design D4): entry, legs, frozen-z exits in their order, end of data, re-entry, and the state checks. Verify the "Entry boundaries", "No signal before warm-up", "Negative hedge ratio", "Positive hedge ratio", "Exit boundaries", "Live indicators ignored", "Open at the end of data", "Earliest re-entry", "Gap between positions" and "Illegal transition" scenarios.
- [x] 4.2 Add the cost terms with the commission and swap switches (design D5). Verify the "Gross on mid opens", "Swap scaled by the entry price", "Cost identity" and "Cost layers" scenarios, and the three run-level identities of spec test 8.
- [x] 4.3 Run the reproduction with costs off. Verify the "Run F reproduction" and "Run S reproduction" scenarios trade for trade against `research/statarb.py: simulate` (relative tolerance 1e−9), and the "Five-bar toy replay" scenario. If any trade differs, stop and report the first differing trade before section 5.
- [x] 4.4 Run the state-legality check in `TRACE` mode. Verify the "Legality over full runs" scenario on AUDUSD/USDCAD on 15m, 1h and 4h, and the "Determinism" scenario (two identical runs give identical trade files).
- [x] 4.5 Write the per-run driver with trades and manifests (design D10). Verify that a re-run on AUDUSD/USDCAD 1h gives byte-identical trade files and a manifest with the commit, parameters and file hashes.

## 5. Phase 0 gate (spec `phase0-gate`)

- [x] 5.1 Score the base setting in its three cost layers, on its full window and on the common window, for AUDUSD/USDCAD on 15m, 1h and 4h. Verify the "Bid/ask layer equals the discovery" scenario.
- [x] 5.2 Score the six neighbours on the common window, with all costs. Verify the "Same calendar" and "Confirmation data untouched" scenarios.
- [x] 5.3 Apply rules A, B and C, and write `outputs/phase0/` plus a short outcome note in `docs/`. Verify the "Gate fails", "Gate passes" and "Spike on one axis" scenarios on hand-made tables first. Then show the user the real result. **If the gate fails, stop here:** record the NO-GO, leave sections 6 to 10 unchecked, and ask the user before closing TMR-12.

## 6. Controls (spec `study-decision`)

- [x] 6.1 Wire run S as mode `RULE` with β^O everywhere. Verify the "Run S equals run F when the hedges agree" scenario (the trade list part).
- [x] 6.2 Add mode `RANDOM` with spawned per-replay seeds and the pilot calibration (seeds 20261024 for the pilots, 20261023 for the scored replays). Verify the "Calibration" and "Calibration does not converge" scenarios on AUDUSD/USDCAD, and that run R's replays use the same exit and cost code as run F.
- [x] 6.3 Add mode `FIXED` for run D (seed 20261026). Verify on AUDUSD/USDCAD that each replay keeps run F's entry and exit bars, and that the costs change with the drawn side.
- [x] 6.4 Time 100 replays of run R and run D on AUDUSD/USDCAD on each timeframe, and project the full frozen run (12 cells × 10,000 replays, plus the pilots). Verify that the projection is under 2 hours. If it is not, stop and ask the user.
- [x] 6.5 Implement the H1 bootstrap (seed 20261022) and the H2 joint month bootstrap (seed 20261025). Verify the "Month drawn twice" scenario, the d̄ = 0 part of the run S scenario, and that both bootstraps are deterministic.

## 7. Decision, diagnostics and USD account (specs `study-decision`, `trade-accounting`)

- [x] 7.1 Implement the verdict, Holm over 12 for H1, run R and H2, the labels, the positive-cell count and the study verdict. Verify the "Too few trades", "Holm over 12", "Label only", "Seven positive cells, none confirmed" and "INSUFFICIENT does not count" scenarios on hand-made inputs.
- [x] 7.2 Implement the USD account after the run (design D6). Verify the "Worked example" and "Leg B rounds to zero" scenarios, and the 20x cap on a fixture with |β̂| > 19.
- [x] 7.3 Implement every Section 10 diagnostic. Verify on AUDUSD/USDCAD, runs F and S on all three timeframes, that each diagnostic has a value or a stated reason for being empty.

## 8. Spec review 002 and freeze

- [x] 8.1 Settle J-001 to J-007 of `docs/reviews/review-002.md` with the user, record each decision in the review file, and apply the fixes to `docs/statarb-kalman-spec.md`. Verify that no decision changes a rule, parameter or seed (design D12). If one does, stop and update this change first.
- [x] 8.2 Run the full test suite, and check that the spec's frozen-parameter table matches the engine's constants (windows, thresholds, commission, seeds). Verify that all tests pass and that a script printing both sides shows no difference.
- [x] 8.3 Commit, and ask the user before tagging `statarb-freeze` and pushing. Verify the "Dirty tree" scenario: the full-run driver refuses to start from an uncommitted tree, and records the tag's commit when it starts from the clean tag.

## 9. Frozen run and verdict (spec `study-decision`)

- [x] 9.1 From the tag, build the 12 pair frames and run F and S on all 12 cells. Verify the "Row counts of the confirmation pairs" and "First signal bar" scenarios, and that every manifest records the freeze commit.
- [x] 9.2 Run the H1 bootstrap, run R, run D and the H2 bootstrap on all 12 cells. Verify that every output records its seed, and that the "Calibration" scenario holds on every cell (or that the non-converging cells are reported).
- [x] 9.3 Produce the verdict table (CONFIRMED with its label, FAIL or INSUFFICIENT, plus H2 per cell) and the study verdict with the positive-cell count. Verify the "Complete diagnostics" scenario for 12 cells and runs F and S, with the development pair shown alongside.

## 10. Report and outcome

- [x] 10.1 Build `notebooks/report.ipynb` from a `build_report.py` script. It covers the Phase 0 result, the verdict table, H2, the controls, the diagnostics, the cost split, the positive-cell count with the replication trigger, and the limitations (same-open fills of both legs, NZDUSD/USDCAD overlap, low power). Verify that it runs top to bottom from the frozen outputs with no recomputation of results.
- [x] 10.2 Write the outcome memo in `docs/` with the verdict and the next step it triggers (GO to Phase 5, replication study, or closing TMR-12). Verify that every number in it matches the verdict table.
