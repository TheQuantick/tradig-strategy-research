## Purpose

Turns the frozen runs into the pre-registered verdict. It covers the four runs (F, S, R and D), the bootstrap tests, Holm over 12, the cell verdicts and labels, H2, the study verdict with its NO-GO trigger, the freeze, and the diagnostics of spec Section 10.

## ADDED Requirements

### Requirement: Confirmation set and windows
The trials SHALL be the 12 cells: NZDUSD/USDCAD, EURUSD/GBPUSD, AUDJPY/NZDJPY and EURJPY/GBPJPY, each on 15m, 1h and 4h. Each cell is one continuous run. Signals run from bar M (first legal signal bar 2015-04-24 17:00 UTC on 15m and 1h, 13:00 on 4h) to bar n−2. A trade belongs to the cell where its signal bar lies. There is no in-sample/out-of-sample split. AUDUSD/USDCAD is the development pair and SHALL never enter a verdict.

#### Scenario: First signal bar
- **WHEN** run F runs on any confirmation pair on 4h
- **THEN** no signal bar opens before 2015-04-24 13:00 UTC

### Requirement: Runs per cell
The system SHALL execute four runs per cell, all with the full cost model:
- **F**, the model. Only run F gives H1 trials.
- **S**, the model with β^O in place of β everywhere: α, σ, z, the frozen exit values, the legs, the commission and the swaps. Used for H2 only.
- **R**, the random-entry control (see "Random-entry control").
- **D**, the direction control. It keeps run F's entry instants and holding lengths, draws each direction as +1 or −1 with equal probability (10,000 replays, seed 20261026), and recomputes costs and swaps for the drawn side. It reports the share of replays at or above run F's mean and gives no label.

#### Scenario: Run S equals run F when the hedges agree
- **WHEN** run S is given a frame where β^O = β at every bar
- **THEN** its trade list equals run F's exactly, and d̄ = 0 on every H2 resample

### Requirement: Random-entry control
Run R SHALL, at each close t ≥ M where the replay is FLAT and z_t is finite with 0 < |z_t| < 3.5, enter with probability p, toward the mean (short if z_t > 0, long if z_t < 0). It then freezes α_t, β_t and σ_t and is managed exactly as run F, costs included. The steps are:
1. p starts at run F's entries divided by run F's FLAT closes that meet the condition.
2. 1,000 pilot replays (seed 20261024) are run, and p is scaled by run F's entries over the pilots' mean entries. This repeats until they are within 1%, for at most 10 steps. If they are not within 1% after 10 steps, the run stops and the case goes to the originator.
3. 10,000 scored replays are run (seed 20261023). The p-value is the share of replays whose net mean P&L per trade is at or above run F's.

#### Scenario: Calibration
- **WHEN** run R is calibrated on a cell
- **THEN** its scored replays' mean entry count is within 1% of run F's

#### Scenario: Calibration does not converge
- **WHEN** the pilots are not within 1% after 10 steps
- **THEN** run R stops for that cell and reports the case, with no p-value

### Requirement: H1 test and cell verdict
For each cell, the H1 p-value SHALL be a one-sided i.i.d. bootstrap of run F's net P&L per trade (10,000 resamples, seed 20261022): the share of resampled means at or below 0. Holm SHALL be applied over the 12 cells. The verdict SHALL be:
1. **INSUFFICIENT**, with no verdict, if the cell has fewer than 100 closed trades;
2. **CONFIRMED** if the net mean is above 0 and the Holm-adjusted p is below 0.05;
3. **FAIL** otherwise.

Run R's p-values SHALL get their own Holm over 12. A CONFIRMED cell is labelled **CONFIRMED (robust)** if its adjusted run R p is below 0.05, and **CONFIRMED (timing not confirmed)** otherwise. The label never changes a verdict.

#### Scenario: Too few trades
- **WHEN** a cell has 99 closed trades and a positive mean with a small p-value
- **THEN** its verdict is INSUFFICIENT

#### Scenario: Holm over 12
- **WHEN** the smallest raw H1 p-value among the 12 cells is 0.004
- **THEN** its adjusted p is 0.048, and that cell is CONFIRMED if its mean is above 0

#### Scenario: Label only
- **WHEN** a cell is FAIL and its run R p-value is small
- **THEN** it stays FAIL

### Requirement: H2 test
For each cell, d̄ = mean net P&L of run F − mean net P&L of run S. Its one-sided p-value SHALL come from a joint calendar-month bootstrap (10,000 resamples, seed 20261025):
1. List the UTC calendar months from the first legal signal bar to the last bar. Each trade belongs to the month of its signal bar.
2. Draw that many months with replacement. Each resample takes all of run F's and all of run S's trades in the drawn months, counting a month once per draw.
3. The p-value is the share of resampled d̄ at or below 0.

Holm SHALL be applied over its own 12 cells. H2 is **supported** on a cell if d̄ > 0 and the adjusted p is below 0.05. H2 SHALL NOT affect GO or NO-GO.

#### Scenario: Month drawn twice
- **WHEN** a resample draws the same month twice
- **THEN** that month's trades of both runs enter the resample twice

### Requirement: Study verdict and next step
The study SHALL report:
- **GO** to Phase 5 if at least one cell is CONFIRMED;
- **NO-GO, closed**, if no cell is CONFIRMED and 6 or fewer of the 12 cells have a positive run F net mean (an INSUFFICIENT cell counts as not positive). TMR-12 then closes;
- **NO-GO, replication**, if no cell is CONFIRMED and 7 or more cells are positive. TMR-12 then stays open for one replication study on 2004–2014 with the frozen rules.

The count of positive cells and the four pairs' trades pooled per timeframe SHALL be reported as descriptive results, with no verdict on H1.

#### Scenario: Seven positive cells, none confirmed
- **WHEN** no cell is CONFIRMED and 7 cells have a positive net mean
- **THEN** the study verdict is NO-GO with the replication trigger fired

#### Scenario: INSUFFICIENT does not count
- **WHEN** 7 cells have a positive mean but one of them is INSUFFICIENT
- **THEN** the positive count is 6 and TMR-12 closes

### Requirement: Freeze
The engine, the spec, the parameters and the seeds SHALL be committed and tagged `statarb-freeze` before any indicator is computed on a confirmation pair. The full-run driver SHALL refuse to start from a dirty working tree, and SHALL record the tag's commit and every seed in each output manifest. The frozen run SHALL be executed once. Any later change is a new study.

#### Scenario: Dirty tree
- **WHEN** the full-run driver starts with uncommitted changes under `strategies/statistic-arbitrage/`
- **THEN** it refuses to run

#### Scenario: Determinism
- **WHEN** a cell is run twice with identical inputs and seeds
- **THEN** the trade lists, p-values and control results are identical

### Requirement: Diagnostics
For every cell, and for run S where it applies, the system SHALL emit every diagnostic of spec Section 10. The development pair SHALL be shown next to them, labelled as such. The diagnostics are:
- exit binding rates;
- P&L by exit reason (count, mean gross, mean net, mean swap);
- the cost split per trade and per year, with swaps by side and leg;
- gross against net;
- turnover;
- time in market, trade counts, and holding median, 90th percentile and maximum;
- the P&L distribution checks (mean without the 5 best trades, share from the 5 best, positive years, the two halves of the trades);
- stop overshoot in units of σ̂;
- hedge-ratio sign flips and drift for β and β^O;
- correlation levels;
- the overlap of NZDUSD/USDCAD with AUDUSD/USDCAD trades;
- cross-pair and cross-timeframe overlap;
- the USD account outputs;
- runs R and D.

#### Scenario: Complete diagnostics
- **WHEN** the frozen run completes
- **THEN** every diagnostic has a value, or a stated reason for being empty, for each of the 12 cells and each applicable run
