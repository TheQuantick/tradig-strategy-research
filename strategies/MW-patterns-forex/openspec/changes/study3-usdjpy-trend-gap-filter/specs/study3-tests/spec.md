## Purpose

Defines how study 3 judges its two ideas on USDJPY 2014-2026: the timing test for S2-0, the filter test for S2-0G, the Holm correction, what a pass means for an exploratory study, the power statement, and the results it must report.

## ADDED Requirements

### Requirement: Test family

The study SHALL run exactly three tests, each on all trades in the window:

| Test | Strategy | Timeframe | p-value |
|---|---|---|---|
| H1-15m | S2-0 | 15m | p_rd |
| H1-1h | S2-0 | 1h | p_rd |
| H2 | S2-0G vs S2-0 | 1h | p_rf |

No other test SHALL count towards a pass.

#### Scenario: An extra result does not count
- **WHEN** H2 on trades from 2021-03-01 has a p-value of 0.001
- **THEN** it is reported, but it is not part of the family and does not change any pass or fail

### Requirement: H1 checks

H1 SHALL pass on a timeframe only if:
1. S2-0's net mean return per trade, after all costs, is above zero; and
2. its p_rd passes its Holm step.

#### Scenario: Positive but not significant
- **WHEN** S2-0 1h has a net mean per trade of +0.02% and p_rd = 0.09
- **THEN** H1-1h fails

### Requirement: Random-direction test

p_rd SHALL come from 10,000 replications with a fixed seed. For every counted crossover that opens an S2-0 trade, both a long and a short outcome SHALL be computed once:
- The outcome in S2-0's own direction SHALL be S2-0's real trade.
- The outcome in the other direction SHALL enter on the same bar at its own side's open: the ask for a long, the bid for a short.
- Its stop SHALL be 3 × the same ATR(14) from its own fill, and SHALL trigger and fill by the rules of spec `s2-trade-execution` for its direction.
- It SHALL exit at its stop or at the open after the next counted crossover, whichever comes first, or at the end of data.
- Costs and swaps SHALL be as for real trades.

In each replication, each crossover's direction SHALL be drawn long or short with probability 1/2, independently, and the replication's statistic SHALL be the mean net return per trade over the chosen outcomes. p_rd = (1 + the number of replications whose statistic is ≥ S2-0's) / 10,001, one-sided.

#### Scenario: Mirrored short
- **WHEN** S2-0 goes long at an ask of 150.020 with ATR(14) = 0.400, and the bid at that open is 150.010
- **THEN** the opposite outcome is a short filled at 150.010, with its stop at 150.010 + 1.200 = 151.210, triggered when the ask trades strictly above it

#### Scenario: Outcomes are independent of other draws
- **WHEN** two replications draw the same direction for crossover k but different directions for crossover k−1
- **THEN** crossover k's outcome is the same in both

#### Scenario: Reproducible
- **WHEN** the test is run twice with the same seed and data
- **THEN** p_rd is identical

### Requirement: H2 checks

H2 SHALL pass only if all of these hold, on 1h:
1. S2-0G's net mean return per trade is above zero;
2. S2-0G's net mean return per trade is above S2-0's;
3. p_rf passes its Holm step.

#### Scenario: Filter only reduces losses
- **WHEN** S2-0 1h has a net mean per trade of −0.010% and S2-0G has −0.002%, with p_rf = 0.001
- **THEN** H2 fails on check 1

### Requirement: Random-filter test

p_rf SHALL come from 10,000 replications with a fixed seed. Each replication SHALL keep a random set of S2-0 1h trades, drawn without replacement, with the same number of longs and the same number of shorts that S2-0G kept. The statistic SHALL be the Sharpe ratio of the kept trades' daily mark-to-market series, annualised as in S2. p_rf = (1 + the number of replications whose Sharpe is ≥ S2-0G's) / 10,001.

#### Scenario: Counts kept
- **WHEN** S2-0G kept 640 longs and 610 shorts
- **THEN** every replication keeps exactly 640 longs and 610 shorts from S2-0's trades

#### Scenario: Reproducible
- **WHEN** the test is run twice with the same seed and data
- **THEN** p_rf is identical

### Requirement: Holm correction

The three p-values SHALL be sorted from smallest to largest and compared with 0.05 / 3, 0.05 / 2 and 0.05 in turn. At the first one that is not below its threshold, that test and all later ones SHALL fail the Holm step. A test SHALL pass only if its own checks hold and its p-value passes its Holm step.

#### Scenario: All steps pass
- **WHEN** the p-values are H1-1h 0.010, H1-15m 0.020 and H2 0.030
- **THEN** all three pass their steps: 0.010 < 0.0167, 0.020 < 0.025 and 0.030 < 0.05

#### Scenario: Stop at the first failure
- **WHEN** the p-values are H2 0.001, H1-1h 0.030 and H1-15m 0.040
- **THEN** H2 passes its step (0.001 < 0.0167), H1-1h fails (0.030 is not below 0.025), and H1-15m fails too, although 0.040 < 0.05

#### Scenario: Smallest fails
- **WHEN** the p-values are 0.020, 0.030 and 0.040
- **THEN** all three fail, because 0.020 is not below 0.0167

### Requirement: What a pass means

The findings SHALL open by stating that the study is exploratory: the hypotheses came from USDJPY 2014-2026, the only data used, and the 0.042 cut-off was chosen on part of it. They SHALL state that a pass is not evidence of an edge, only that the idea is worth a confirmatory study on new data (USDJPY before 2013-07, or a period after 2026-09-30) under its own directive, and that a fail drops the idea without re-tuning on this data.

#### Scenario: Pass wording
- **WHEN** H1-1h passes
- **THEN** the findings call it a candidate for a confirmatory study, and do not call it an edge

### Requirement: Power statement

For each test, the report SHALL give the smallest effect the test would detect 80% of the time: (2.128 + 0.842) × SE, where 2.128 is the one-sided standard normal quantile at 0.05 / 3 and 0.842 the quantile at 0.80. SE SHALL be the standard deviation of the test statistic across its 10,000 replications. For a failed test, the report SHALL say whether the observed effect was below this size ("too little data to tell") or the test had enough power ("no effect of that size").

#### Scenario: Value
- **WHEN** the replications of p_rd on 1h have a standard deviation of 0.010% per trade
- **THEN** the smallest detectable effect is 2.970 × 0.010% = 0.0297% per trade above the null mean

### Requirement: Buy-and-hold

For the window and for each stability period, the report SHALL give long USD 100,000 of USDJPY held from the period's first bar to its last, with commission and historical swaps, and the same figure multiplied by S2-0's share of time in the market on that timeframe and period. Buy-and-hold SHALL NOT be part of any test.

#### Scenario: Scaled figure
- **WHEN** buy-and-hold made +20.0% over P2 and S2-0 1h was in the market 95% of P2's 15-minute bars
- **THEN** the scaled figure is +19.0%

### Requirement: Reported results

For S2-0 15m, S2-0 1h and S2-0G 1h, for the whole window and for P1, P2 and P3, the report SHALL give:
- number of trades, net mean return per trade, Sharpe, maximum drawdown, win rate and time in the market;
- longs and shorts separately;
- P&L per calendar year, from the daily mark-to-market series;
- the share of P&L from swaps.

For the gap filter it SHALL give:
- the counts of crossovers kept and skipped, and the share of S2-0's P&L kept;
- the skipped trades' own net mean per trade and total.

For each test it SHALL give the p-value, the Holm step, the pass or fail, and the power statement.

#### Scenario: Skipped trades
- **WHEN** S2-0G skipped 700 of S2-0's 1h trades
- **THEN** the report gives those 700 trades' net mean per trade and their total as a separate row

### Requirement: Years where USDJPY fell

A falling year SHALL be a calendar year, in New York time, in which USDJPY's bid close on the last 1h bar of the year (or of the window, for 2026) is below its bid close on the first 1h bar of the year (or of the window, for 2014). For each falling year, the report SHALL give S2-0's daily marked-to-market P&L on 15m and 1h for that year, split into longs and shorts.

#### Scenario: Falling year
- **WHEN** USDJPY's first 1h bid close of 2019 is 109.60 and its last is 108.70
- **THEN** 2019 is a falling year, and S2-0's 2019 P&L appears in that table

### Requirement: H2 after the cut-off was chosen

As an extra result, the report SHALL give H2's three checks and p_rf on S2-0 1h trades whose entry bar opens on or after 2021-03-01 00:00 New York, with no Holm correction and its own fixed seed.

#### Scenario: Boundary
- **WHEN** a trade's entry bar opens at 2021-02-28 23:00 New York
- **THEN** it is not in the extra H2 test
