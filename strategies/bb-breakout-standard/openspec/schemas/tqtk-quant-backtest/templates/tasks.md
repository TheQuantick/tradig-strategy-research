<!-- Stage-ordered. Each stage's acceptance tests live in that stage's section. -->

## 0. Preconditions

- [ ] PROJECT_ROOT confirmed
- [ ] No escalation item is OPEN and blocking
- [ ] frozen_params.yaml committed and hashed

## 1. Data quality

- [ ] Loader, normaliser, Parquet writer
- [ ] Gap classification against the market calendar
- [ ] Warm-up drawn from history before the IS start
- [ ] Test: pipeline halts on a defect-class gap

## 2. Feature calculation

- [ ] Indicators, recording the tier used for each
- [ ] Test: every Tier 2 indicator agrees with a Tier 1 reference on a fixture

## 3. Signal generation

- [ ] Ungated event series and direction
- [ ] Test: direction legs mutually exclusive; boundary operators exact

## 4. Execution

- [ ] Fill archetype as determined in intake
- [ ] Sizing with currency conversion joined by timestamp
- [ ] Test: sizing round trip; gap-fill correctness; level provenance

## 5. Position management

- [ ] Position record and immutability guards
- [ ] Test: mutating a stop level mid-position raises; absent mechanisms assert absent

## 6. Exit resolution

- [ ] First-touch across barriers; precedence and ambiguity flagging
- [ ] Test: cadence precedence; trade-log schema

## 7. State machine

- [ ] Gated loop over the sparse event index
- [ ] Test: state legality; warm-up; determinism across two fresh processes

## 8. Portfolio aggregation

- [ ] Two-pass architecture, if a constraint couples combinations
- [ ] Test: a forced binding produces exactly the expected skipped entries

## 9. Metrics and diagnostics

- [ ] Metrics module with conventions pinned
- [ ] Specification-mandated diagnostics
- [ ] Test: look-ahead injection; degenerate inputs

## 10. Notebook

- [ ] Sections 0 to 9 plus tearsheet appendix
- [ ] Restart Kernel and Run All produces the archived figures
