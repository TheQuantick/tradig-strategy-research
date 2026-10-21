## Purpose

Defines how the study's runs and controls turn into the pre-registered verdict per pair and timeframe. It covers the IS/OOS windows, runs F, U and R, the bootstrap test, Holm over 48 trials, the LEAD/FAIL/INSUFFICIENT rule and its robustness label, the H2 filter test, and the diagnostics every run must report.

## ADDED Requirements

### Requirement: Frozen parameters

The study SHALL run with exactly the frozen values of spec Section 9 and no parameter search:

- timeframes 5m, 15m, 1h, 4h, as four separate runs;
- Bollinger Bands SMA(20) of bid close ± 2 population SD;
- ADX(14), entry below 25, exit above 30 (both strict);
- Wilder ATR(14) on bid, frozen at entry;
- stop 1.5 ATR from the entry fill, fixed;
- targets: half A at the middle band, half B at the opposite band, from the last closed bar;
- risk 1% of the starting equity (50,000 USD) at the stop, not compounded (user decision, 2026-10-20);
- leverage cap 20× by reducing size;
- lot step 2,000 units (1,000 per half);
- starting equity 50,000 USD per pair and timeframe;
- commission 0.0035% of notional per fill;
- warm-up 300 bars of the traded timeframe;
- 5-minute intrabar resolution, stop → target 1 → target 2.

Every output SHALL record these values and the commit it was produced from.

#### Scenario: Output provenance
- **WHEN** a result file is written
- **THEN** it contains the parameter set, the timeframe and the git commit

### Requirement: Windows

A position SHALL belong to the window that contains its entry signal bar's open time:

- **IS:** from bar 300 of the timeframe → 2022-07-31 23:59 UTC;
- **OOS:** 2022-08-01 00:00 UTC → the last bar used.

The same OOS start SHALL apply to all four timeframes. One continuous run per pair and timeframe SHALL cover both windows, so equity carries over. The accept/reject decision SHALL use OOS positions only. IS SHALL be used only for implementation checks, cost re-measurement, the JForex validation and descriptive statistics.

#### Scenario: Straddling position
- **WHEN** a position's signal bar opens on 2022-07-31 23:00 UTC and it exits in August 2022
- **THEN** it is an IS position

#### Scenario: First OOS signal
- **WHEN** a signal bar opens at or after 2022-08-01 00:00 UTC
- **THEN** its position is an OOS position

### Requirement: Runs F, U and R

For every pair and timeframe there SHALL be three runs:

- **F:** the model as specified. Only F can give a verdict.
- **U:** identical, except the ADX entry condition is always true and E4 never fires. U is a control used for H2.
- **R:** the random-entry control.

U and R SHALL NOT count as trials. The trial count SHALL be 48: 12 pairs × 4 timeframes.

#### Scenario: U is not a result
- **WHEN** the verdict table is produced
- **THEN** it reports run F only, with U and R shown as controls

### Requirement: Bootstrap p-value

For each pair and timeframe, the p-value SHALL be one-sided: the share of 10,000 bootstrap resamples of run F's OOS positions, with a fixed seed, whose net mean R is at or below 0.

#### Scenario: Determinism
- **WHEN** the bootstrap is run twice with the same seed
- **THEN** the p-value is identical

### Requirement: Random-entry control (run R)

For each pair and timeframe, there SHALL be 10,000 replays with a fixed seed. Each replay SHALL be one continuous run from bar 300 with its own 50,000 USD equity:

- At each close where the replay is FLAT and `ADX[t] < 25`, it enters with probability p_w, set separately for each window w (IS or OOS).
- p_w SHALL be calibrated so that the replays enter as often as run F (user decision, 2026-10-20, following the Donchian study). It starts at run F's entries ÷ run F's FLAT closes with `ADX[t] < 25` in window w. Pilot replays with their own fixed seed (the same draws at every step) then scale it by run F's entries ÷ the pilots' mean entries, per window, until both windows are within 1%. *Why:* a random fade starts closer to the middle band than a band touch does, so it is held for less time. With the uncalibrated p_w, replays have more FLAT closes and enter more often than run F, which the Donchian study measured at 11–16%.
- The direction SHALL be toward the middle band: long if `C[t] < MID[t]`, short if `C[t] > MID[t]`, no entry if equal.
- Everything after the entry SHALL be identical to run F: ATR stop, both targets, E4, E5, sizing, the leverage cap, 5-minute resolution, commission and swaps.

Only positions whose entry signal bar is in OOS SHALL be scored. The p-value SHALL be the share of replays whose OOS net mean R is at or above run F's.

#### Scenario: Determinism
- **WHEN** run R is repeated with the same seed
- **THEN** every replay and the p-value are identical

#### Scenario: Entry count
- **WHEN** the 10,000 replays finish
- **THEN** their mean number of OOS entries is within 5% of run F's

#### Scenario: Calibration
- **WHEN** p_w is calibrated for a pair and timeframe
- **THEN** the pilots' mean entries are within 1% of run F's in IS and in OOS, and the calibration seed, pilot count and steps are recorded in the output

#### Scenario: Direction toward the middle band
- **WHEN** a replay enters at a close above `MID[t]`
- **THEN** the position is a short

#### Scenario: Same management
- **WHEN** the control's entry bars and directions are forced to run F's
- **THEN** it reproduces run F's positions, fills and P&L exactly

### Requirement: Verdict per pair and timeframe

For each pair and timeframe, on OOS positions of run F, in this order:

1. **INSUFFICIENT**, with no verdict, if there are fewer than 100 closed positions.
2. **LEAD** if the net mean R is above 0 and the bootstrap p-value is below 0.05 after Holm adjustment over the 48 trials.
3. **FAIL** otherwise.

A LEAD SHALL be labelled **LEAD (robust)** if its random-entry p-value is also below 0.05 after Holm over the 48 trials. Otherwise it SHALL be labelled **LEAD (timing not confirmed)**. The label SHALL never change a FAIL into a LEAD, or a LEAD into a FAIL.

#### Scenario: Too few positions
- **WHEN** a pair and timeframe has 99 closed OOS positions
- **THEN** it is INSUFFICIENT whatever its p-values

#### Scenario: Holm over 48
- **WHEN** the smallest raw bootstrap p-value of the 48 trials is 0.0015
- **THEN** its Holm-adjusted p-value is 0.072 and it is not a LEAD

#### Scenario: Robustness label only
- **WHEN** a trial is LEAD and its Holm-adjusted random-entry p-value is 0.20
- **THEN** it is reported as LEAD (timing not confirmed)

### Requirement: H2 filter value

For each pair, timeframe and window, in run U, the study SHALL compare the mean R of positions entered with `ADX[t] < 25` with those entered with `ADX[t] ≥ 25`. It SHALL report the difference with a bootstrap 95% interval using a fixed seed. H2 SHALL be supported only if the OOS interval is entirely above zero.

#### Scenario: Interval touching zero
- **WHEN** the OOS interval is [−0.01, 0.30]
- **THEN** H2 is not supported for that pair and timeframe

### Requirement: Diagnostics

Every run SHALL report all of the following, per pair, per timeframe, per run (F and U) and per window (IS and OOS), plus a summary across timeframes for the binding rates, costs and mean R:

- exit binding rates: the share of halves closed by E1, E2, E3, E4 and E5, for half A and half B separately, and the share of positions where half A hit target 1 before the stop;
- **the outcome of each exit reason: the mean R and the share of halves with R < 0, for E1 to E5 and for half A and half B separately** (user decision, 2026-10-20). *Why:* the targets move toward price, so a half can close at its target below its entry, and a target exit is not always a win;
- filter binding rate: of the band re-entries while FLAT in run U, the share with `ADX[t] ≥ 25`;
- same-bar events: 5-minute bars where the stop and a target were both reachable, and bars resolved without 5-minute bars;
- turnover, and spread, commission and swap cost per year as a share of equity, with swaps split by direction;
- spread actually paid: the median and 90th percentile entry half-spread, and entries by UTC hour;
- the zero-cost counterfactual: OOS mean R with spread, commission and swaps set to zero;
- time in market and holding period (count, median, 90th percentile, maximum, in bars and hours), for half A and half B separately;
- the R distribution: mean, median, win rate, average win and loss, the share of positions losing more than 1R, and the share of total R from the top 5 positions;
- sizing: size-zero skips, positions reduced by the leverage cap with their mean realised risk, and the mean and maximum quantisation drag;
- cross-pair overlap: the share of OOS entries within 2 bars of a same-direction entry on another pair sharing a currency;
- cross-timeframe overlap: for each pair, the share of OOS 1h and 4h positions whose holding window overlaps a same-direction position on a faster timeframe;
- the bootstrap and random-entry p-values, raw and Holm-adjusted, with the replays' mean-R and entry-count distributions;
- buy-and-hold for reference;
- the cost-to-volatility and cost-to-risk ratios re-measured on IS.

#### Scenario: Complete diagnostics
- **WHEN** the report is built
- **THEN** every diagnostic above is present for each of the 12 pairs × 4 timeframes × 2 runs × 2 windows, or marked empty with a reason

#### Scenario: Losing target exits are visible
- **WHEN** some half A positions close at target 1 below their entry fill
- **THEN** the E2 row shows a share of halves with R < 0 above zero

### Requirement: Deterministic pipeline

Two runs on identical inputs SHALL produce byte-identical logs and identical p-values.

#### Scenario: Re-run
- **WHEN** run F is run twice on one pair and timeframe
- **THEN** the trade logs are byte-identical
