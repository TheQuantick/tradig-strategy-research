## Purpose

Defines the controls, p-values, multiple-testing correction and pass rule that turn each pair's OOS trades into a descriptive pass or fail per timeframe and version, together with the diagnostics every run must report.

## ADDED Requirements

### Requirement: Members and families

For each pair, the study SHALL have six members: the timeframes 15m, 1h and 4h, each with the gap filter off and on. Each pair SHALL be its own family. Results SHALL NOT be pooled across pairs, and there SHALL be no correction across pairs. All six members SHALL count in the family even if some are not reported.

#### Scenario: Family size
- **WHEN** the Holm step is run for EURUSD
- **THEN** it uses exactly the six EURUSD p-values and no other pair's

### Requirement: Random-direction control

For each member, p_rd SHALL come from 10,000 replications with fixed seed 20261015, on that member's OOS trades:

1. Walk the member's actual entry bars in time order.
2. At each one, draw long or short with probability 1/2.
3. Place the stop at the same distance as the real stop, entry ± abs(entry − stop).
4. Manage the trade with the same exits, fill model and costs as spec `trade-execution`. The opposite turning point is taken relative to the drawn direction.
5. If the previous replicated trade is still open at an entry bar, skip that entry.

p_rd = (1 + number of replications whose net mean per trade ≥ the observed one) / (1 + 10,000), one-sided.

#### Scenario: Overlap skipped
- **WHEN** a replicated short is still open at the next actual entry bar
- **THEN** that entry is skipped in that replication

#### Scenario: Determinism
- **WHEN** the control is run twice on the same trades
- **THEN** p_rd is identical

### Requirement: Random-filter control

For each member, p_rf SHALL come from 10,000 replications with fixed seed 20261016:

1. **Pool for the gap-off member:** the OOS trades of the unfiltered breakout rule on the same pair and timeframe.
2. **Pool for the gap-on member:** the OOS trades of the gap-off version on the same pair and timeframe.
3. **Each replication:** draw exactly K trades from the pool without replacement, where K is the member's OOS trade count, and compute their net mean per trade.

p_rf = (1 + number of replications whose net mean ≥ the member's observed OOS net mean per trade) / (1 + 10,000), one-sided.

The report SHALL state, per member, how many of its trades are not in its pool, because the pool's rule was still in an earlier trade.

#### Scenario: Pool larger than K
- **WHEN** the gap-off 1h member has 140 OOS trades and the unfiltered rule has 200
- **THEN** each replication draws 140 of the 200 without replacement

#### Scenario: K above the pool size
- **WHEN** a member has more OOS trades than its pool
- **THEN** p_rf is not computed, the member fails, and the report states why

### Requirement: Member p-value and Holm step

Each member's p-value SHALL be p = max(p_rd, p_rf), so both controls must reject together. There SHALL be no further correction inside a member. Within each pair, the six p-values SHALL be sorted ascending, and the k-th smallest SHALL be compared with 0.05 / (6 − k + 1): 0.00833, 0.01, 0.0125, 0.0167, 0.025, 0.05. At the first failure, that member and all later ones fail.

#### Scenario: Step-down stops
- **WHEN** a pair's sorted p-values start 0.004, 0.011, 0.012
- **THEN** the first member passes its step (0.004 < 0.00833), the second fails (0.011 ≥ 0.01), and all remaining members fail

### Requirement: Pass rule

A member SHALL pass only if all three hold:

1. it has at least 30 OOS trades;
2. its OOS net mean per trade is greater than 0;
3. its p-value passes the Holm step.

A member with fewer than 30 OOS trades SHALL be labelled `INSUFFICIENT` and fail, and it still counts in the family. A pass SHALL be labelled a lead to confirm on fresh data, never a GO. The report SHALL state that the study is exploratory, and that with eleven pairs each corrected on its own, the chance of at least one false pass is about 43% if no edge exists.

#### Scenario: Positive p-value but negative mean
- **WHEN** a member passes its Holm step but its OOS net mean per trade is −0.001%
- **THEN** it fails

#### Scenario: Too few trades
- **WHEN** a 4h gap-on member has 23 OOS trades
- **THEN** it is labelled `INSUFFICIENT` and fails

### Requirement: Diagnostics

For each member, on OOS, and for the gap-off version on the full window as well, the report SHALL show:

- **Exits:** the share of exits by `stop`, `opposite_tp`, `time` and `end_of_data`.
- **Filters:** the share of breakouts logged `rejected_trend` and `rejected_gap`.
- **Activity:** trades per year, time in market, and holding period in bars (median, p90, max).
- **Costs:** spread, commission and swaps per year, as % of notional.
- **Gap calibration:** `min_gap`, IS n and the small-sample warning.
- **Benchmarks:** the results of the benchmarks in spec `trade-execution`.

#### Scenario: Binding rate shown
- **WHEN** a member's report is produced
- **THEN** it lists the four exit-reason shares, summing to 100%

### Requirement: Look-ahead assertion

Every run SHALL assert, for every trade, that:

- the signal bar is earlier than the entry bar;
- every indicator and turning point used was available at the close of the signal bar;
- every turning point used has an extreme bar no later than its confirmation bar.

A failed assertion SHALL stop the run.

#### Scenario: Assertion fails
- **WHEN** a trade's entry bar equals its signal bar
- **THEN** the run stops with the trade identified

### Requirement: Freeze before the OOS run

Before the first OOS result exists on any pair other than USDJPY, a freeze SHALL be recorded as one git commit. It SHALL contain these specs, the Python engine, the copied swap table, the `min_gap` calibration file and the validation evidence. Every output SHALL record that commit, and the run SHALL refuse to start from a working tree with uncommitted engine changes. Any change after the freeze SHALL be logged in a deviations file with its reason and effect.

#### Scenario: Dirty tree
- **WHEN** the OOS run is started with an uncommitted change in the engine
- **THEN** it stops before reading any non-USDJPY pair's bars
