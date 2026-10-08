## Purpose

Defines the pre-registered statistical tests and the rule that turns them into a GO or NO-GO for S1-modified on each of the four timeframes, plus the secondary results that are reported but never decide.

## ADDED Requirements

### Requirement: Confirmatory sample

The GO decision for a timeframe SHALL use only the trades of S1-modified and S3 on the ten pooled pairs (all eleven except USDJPY) entered from 2014-01-01 to the end date, computed by the frozen engine after the freeze (spec `reference-validation`). USDJPY SHALL never enter the pooled tests.

#### Scenario: USDJPY excluded
- **WHEN** the pooled tests for 4h are computed
- **THEN** no USDJPY trade or daily return is in them

### Requirement: Random-direction test (method B)

p_rd SHALL come from 10,000 re-simulations with a fixed seed. In each replication, at the entry bar of every S1-modified trade on every pooled pair, the direction SHALL be drawn long or short with probability 1/2. The replicated trade SHALL fill at its own side's open, with its stop at the same distance from its fill as the S1-modified trade's stop from its fill, and SHALL exit by the trade-execution rules for its direction: its stop, the first opposite turning point confirmed after entry, or the 60-bar time stop. A replication SHALL skip an entry while its own previous trade is still open, with the same-bar rule of spec `trade-execution`. Costs and swaps SHALL be as for real trades. The statistic SHALL be the pooled net mean return per trade. p_rd = (1 + the number of replications whose statistic is ≥ the observed one) / 10,001, one-sided.

#### Scenario: Reproducible
- **WHEN** the test is run twice with the same seed and data
- **THEN** p_rd is identical

#### Scenario: Stop mirrored
- **WHEN** an S1-modified long filled at 1.0925 with its stop at 1.0812, and a replication draws short at that bar and fills at a bid of 1.0924
- **THEN** the replicated short's stop is 1.0924 + 0.0113 = 1.1037

### Requirement: Sign-flip cross-check (method A)

A sign-flip test SHALL be computed and reported, but SHALL NOT enter the decision. In each of 10,000 replications with a fixed seed, every S1-modified trade's gross log return (before commission and swaps) SHALL have its sign flipped with probability 1/2, and commission and swaps SHALL be charged unchanged. p_A SHALL be computed as p_rd is. The report SHALL say when p_A is below the timeframe's Holm threshold and p_rd is not, since that points to the exits, not the patterns, as the source of the edge.

#### Scenario: Reported only
- **WHEN** p_A is 0.001 and p_rd is 0.30 on a timeframe
- **THEN** the timeframe's GO rule uses p_rd only, and the report flags the gap

### Requirement: Comparison with S3

S1-modified SHALL be compared with S3 by a paired stationary bootstrap (Politis & Romano 1994) over trading days of the confirmatory window, with 10,000 resamples and a fixed seed. The mean block length SHALL be max(20 trading days, 60 bars of the timeframe expressed in trading days). Each resample SHALL draw the same days for both strategies and all ten pairs. Per resample:
- the Sharpe difference SHALL be computed on the pooled daily series (the sum over pairs of the daily marked-to-market returns of spec `market-data`), each Sharpe being mean ÷ standard deviation × √(average trading days per year in the window);
- the mean-per-trade difference SHALL use the trades whose entry days are in the resample, each counted as many times as its entry day is drawn.

p_S3sharpe and p_S3mean SHALL be the shares of resamples whose difference (S1-modified − S3) is ≤ 0.

#### Scenario: Same days for both
- **WHEN** a resample draws a block of days from March 2020
- **THEN** that block contributes both strategies' returns on all ten pairs for exactly those days

#### Scenario: Block length on 1d
- **WHEN** the timeframe is 1d
- **THEN** the mean block length is 60 trading days

### Requirement: GO rule with Holm across timeframes

For each timeframe, p_TF SHALL be max(p_rd, p_S3mean, p_S3sharpe). The four p_TF values SHALL be sorted ascending, and the k-th smallest compared with 0.05 / (4 − k + 1), that is 0.0125, 0.0167, 0.025 and 0.05, stopping at the first that is not below its threshold. A timeframe SHALL be GO if and only if its p_TF passed this step-down and its pooled net mean return per trade is greater than 0. Every other timeframe SHALL be NO-GO. All four timeframes SHALL count in the family whether or not they are reported.

#### Scenario: Step-down stops
- **WHEN** p_TF is 0.004 for 4h, 0.020 for 1d, 0.030 for 1h and 0.200 for 15m, and every mean is positive
- **THEN** 4h is GO (0.004 < 0.0125) and 1d, 1h and 15m are NO-GO (0.020 is not below 0.0167)

#### Scenario: Negative mean
- **WHEN** a timeframe's p_TF passes its threshold but its pooled net mean per trade is −0.01%
- **THEN** that timeframe is NO-GO

### Requirement: Power statement

For each timeframe the report SHALL state the minimum detectable net mean per trade: (z(1 − α_k) + z(0.80)) × SD ÷ √n, where n and SD are the number and standard deviation of S1-modified's pooled trade returns and α_k is that timeframe's Holm threshold. The report SHALL also give the value at the strictest threshold, 0.0125.

#### Scenario: NO-GO with low power
- **WHEN** 1d has 70 trades and its minimum detectable mean is larger than the reference note's +1.50% per trade
- **THEN** the report states that the 1d NO-GO cannot rule out an edge of that size

### Requirement: Secondary reporting

The report SHALL include, without p-values entering the GO rule: long and short trades separately per timeframe; per-pair results with p-values from the same random-direction method and Holm step-down across the ten pairs (the best pair must be below 0.05 / 10); USDJPY on its own, marked as the development pair; the TICKS-mode fill gap from spec `reference-validation`; and the number of trades closed at end of data.

#### Scenario: Per-pair Holm
- **WHEN** the best pair's p is 0.008
- **THEN** it is not reported as significant, because 0.008 is not below 0.005
