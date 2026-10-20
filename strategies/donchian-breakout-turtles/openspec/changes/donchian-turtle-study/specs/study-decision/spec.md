## Purpose

Defines how the study's runs and controls turn into the pre-registered verdict per pair. It covers the IS/OOS windows, runs F, U and R, the random-direction and random-entry tests, Holm over 12 pairs, the LEAD/FAIL/INSUFFICIENT rule and its robustness label, the H2 filter test, and the diagnostics every run must report.

## ADDED Requirements

### Requirement: Frozen parameters

The study SHALL run with exactly the frozen values of spec Section 9 and no parameter search:

- channels 20/10/55;
- ADX 14 with threshold 20;
- N = 20-day Wilder ATR over 150 daily bars;
- stop 2N, add step ½N, 4 Units maximum;
- ρ = 0.01;
- drawdown step 10% with a 20% cut;
- leverage cap 20×;
- lot step and minimum 1,000 units;
- starting equity 50,000 USD;
- commission 0.0035%;
- warm-up 300 4h bars and 150 daily bars;
- 5-minute intrabar resolution.

Every output SHALL record these values and the commit it was produced from.

#### Scenario: Output provenance
- **WHEN** a result file is written
- **THEN** it contains the parameter set and the git commit

### Requirement: Windows

A position SHALL belong to the window that contains its entry signal bar's open time:

- **IS:** 2014-11-10 02:00 UTC → 2022-07-31 23:59 UTC;
- **OOS:** 2022-08-01 00:00 UTC → 2026-09-01 21:00 UTC.

The accept/reject decision SHALL use OOS positions only. IS SHALL be used only for implementation checks, cost re-measurement, the JForex validation and descriptive statistics.

#### Scenario: Straddling position
- **WHEN** a position's signal bar is on 2022-07-31 20:00 UTC and it exits in August 2022
- **THEN** it is an IS position

#### Scenario: First OOS signal
- **WHEN** a signal bar opens at or after 2022-08-01 00:00 UTC
- **THEN** its position is an OOS position

### Requirement: Runs F, U and R

For every pair there SHALL be three runs:

- **F:** the model as specified. Only F can give a verdict.
- **U:** identical, except the ADX and `MID55` conditions are always true, in breakouts and in the failsafe. U is a control used for H2.
- **R:** the random-entry control.

U and R SHALL NOT count as trials. The trial count SHALL be 12, one per pair.

#### Scenario: U is not a result
- **WHEN** the verdict table is produced
- **THEN** it reports run F only, with U and R shown as controls

### Requirement: Random-direction p-value

For each pair, the study SHALL keep every OOS position of run F with its Unit fill times, Unit sizes and exit time. It SHALL then repeat 10,000 times, with a fixed seed:

1. flip each whole position's direction with a fair coin;
2. redo every fill at the same instant on the opposite side of the bid/ask;
3. recompute commission and the matching swaps.

The p-value SHALL be the share of draws whose net mean R is at or above the observed one.

#### Scenario: Determinism
- **WHEN** the test is run twice with the same seed
- **THEN** the p-value is identical

#### Scenario: Swaps follow the flipped side
- **WHEN** a long Unit is flipped to a short
- **THEN** it is charged the table's short swap for the same rollovers

### Requirement: Random-entry control (run R)

For each pair, there SHALL be 10,000 replays with a fixed seed. Each replay SHALL be one continuous run from bar 300 with its own 50,000 USD equity:

- At each 4h close where the replay is FLAT, it enters with probability p_w, set separately for each window w (IS or OOS).
- p_w SHALL be calibrated so that the replays enter as often as run F (user decision, 2026-10-20). It starts at run F's entries ÷ run F's FLAT closes in window w. Pilot replays with their own fixed seed (the same draws at every step) then scale it by run F's entries ÷ the pilots' mean entries, per window, until both windows are within 1%. *Why:* random entries are not at a breakout, so they reach the opposite 10-bar channel sooner and are held for less time. With the uncalibrated p_w, replays have more FLAT closes and about 11–16% more entries than run F (measured on IS, all 12 pairs).
- The direction is a fair coin.
- Everything after the entry is identical to run F: N, sizing, drawdown scaling, leverage cap, adds, stops, E2, E3, 5-minute resolution, commission and swaps.
- There are no filters and no skip rule.

Only positions whose entry signal bar is in OOS SHALL be scored. The p-value SHALL be the share of replays whose OOS net mean R is at or above run F's.

#### Scenario: Determinism
- **WHEN** run R is repeated with the same seed
- **THEN** every replay and the p-value are identical

#### Scenario: Entry count
- **WHEN** the 10,000 replays finish
- **THEN** their mean number of OOS entries is within 5% of run F's

#### Scenario: Calibration
- **WHEN** p_w is calibrated for a pair
- **THEN** the pilots' mean entries are within 1% of run F's in IS and in OOS, and the calibration seed, pilot count and steps are recorded in the output

#### Scenario: Same management
- **WHEN** the control's entry bars and directions are forced to run F's
- **THEN** it reproduces run F's positions, fills and P&L exactly

### Requirement: Verdict per pair

For each pair, on OOS positions of run F, in this order:

1. **INSUFFICIENT**, with no verdict, if there are fewer than 30 closed positions.
2. **LEAD** if the net mean R is above 0 and the random-direction p-value is below 0.05 after Holm adjustment over the 12 pairs.
3. **FAIL** otherwise.

A LEAD SHALL be labelled **LEAD (robust)** if its random-entry p-value is also below 0.05 after Holm over the 12 pairs. Otherwise it SHALL be labelled **LEAD (timing not confirmed)**. The label SHALL never change a FAIL into a LEAD, or a LEAD into a FAIL. The idea's own performance table SHALL be reported for comparison only and SHALL NOT be a criterion.

#### Scenario: Too few positions
- **WHEN** a pair has 29 closed OOS positions
- **THEN** it is INSUFFICIENT whatever its p-values

#### Scenario: Significant but negative
- **WHEN** a pair's adjusted p-value is below 0.05 but its net mean R is −0.02
- **THEN** it is FAIL

#### Scenario: Robustness label only
- **WHEN** a pair is LEAD and its Holm-adjusted random-entry p-value is 0.20
- **THEN** it is reported as LEAD (timing not confirmed)

### Requirement: H2 filter value

For each pair and each window, in run U, the study SHALL compare the mean R of positions whose entry passed both filters with those that failed at least one. It SHALL report the difference with a bootstrap 95% interval using a fixed seed. H2 SHALL be supported only if the OOS interval is entirely above zero.

#### Scenario: Interval touching zero
- **WHEN** the OOS interval is [−0.01, 0.30]
- **THEN** H2 is not supported for that pair

### Requirement: Diagnostics

Every run SHALL report all of the following, per pair, per run (F and U) and per window (IS and OOS):

- exit binding rates (E1, E2, E3);
- filter binding rates (ADX only, `MID55` only, both, passed);
- skip-rule binding and shadow outcomes, and the mean R of shadows against taken first-Unit trades;
- pyramiding: share of positions by Units reached, P&L and R by Units at exit, P&L of added Units, skipped adds by reason;
- turnover; spread, commission and swap cost per year as a share of equity; swaps split by direction; cost per Unit index;
- time in market and holding period (count, median, 90th percentile, maximum, in bars and hours);
- the R distribution: mean, median, win rate, average win and loss, and the share of total R from the top 5 positions;
- sizing: size-zero and leverage skips, the drawdown step k over time, and the mean and maximum quantisation drag;
- intrabar data: 4h bars without 5-minute bars, and 5m/4h extreme mismatches, with how many had an open position;
- cross-pair overlap of OOS entries (same direction, within 24 h, on a pair sharing a currency);
- the random-direction and random-entry p-values, raw and Holm-adjusted, with the replays' mean-R and entry-count distributions;
- buy-and-hold for reference;
- the cost-to-volatility ratio re-measured on IS.

#### Scenario: Complete diagnostics
- **WHEN** the report is built
- **THEN** every diagnostic above is present for each of the 12 pairs × 2 runs × 2 windows, or marked empty with a reason

### Requirement: Deterministic pipeline

Two runs on identical inputs SHALL produce byte-identical logs and identical p-values.

#### Scenario: Re-run
- **WHEN** run F is run twice on one pair
- **THEN** the trade logs are byte-identical
