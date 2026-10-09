## Purpose

Defines the pre-registered tests that turn S2-A's results into a GO or NO-GO on 15m, 1h and 4h, and the extra results that are reported but never decide, including the controls that separate the pattern filter from trading less or from plain momentum.

## ADDED Requirements

### Requirement: Confirmatory sample

The decision SHALL use only S2-A and S2-0 on the ten pooled pairs (EURUSD, GBPUSD, EURGBP, EURJPY, AUDUSD, NZDUSD, AUDJPY, NZDJPY, USDCAD, USDCHF), on 15m, 1h and 4h, for trades whose crossover bar opens from 2014-01-01 00:00 New York to the end of the window in spec `s2-trade-execution`. They SHALL be computed once, by the frozen code, after the freeze of spec `s2-reference-validation`. USDJPY SHALL never enter the pooled tests. 1d and S2-B SHALL never enter the decision.

#### Scenario: 1d excluded
- **WHEN** the GO table is built
- **THEN** it has exactly three rows, 15m, 1h and 4h, and no S2-B or 1d p-value enters the Holm step

### Requirement: Paired bootstrap against S2-0

S2-A SHALL be compared with S2-0 by a paired stationary bootstrap (Politis & Romano 1994) over the trading days of the confirmatory window, set up as in the S1 change's spec `go-decision`:
- 10,000 resamples with a fixed seed;
- a mean block length of max(20 trading days, 60 bars of the timeframe expressed in trading days);
- each resample draws the same days for both versions and all ten pairs.

In each resample, each version's Sharpe SHALL be computed on its pooled daily series (the sum over pairs of the daily marked-to-market returns), as mean ÷ standard deviation (n − 1) × √(average trading days per year in the window). p_sharpe SHALL be the share of resamples in which Sharpe(S2-A) − Sharpe(S2-0) ≤ 0.

#### Scenario: Reproducible
- **WHEN** the bootstrap is run twice with the same seed and data
- **THEN** p_sharpe is identical

#### Scenario: Flat days count
- **WHEN** S2-A holds no position on a pair for a day
- **THEN** that pair contributes 0 to S2-A's pooled return for that day, and the day stays in the series

### Requirement: Random-filter control

On each pooled pair, let n_long and n_short be the number of long and short crossovers S2-A accepted that opened a trade. The candidates are the counted crossovers that open a trade in S2-0 on that pair. In each of 10,000 replications with a fixed seed, every pair SHALL draw, without replacement, n_long of its long candidates and n_short of its short candidates. Each drawn crossover SHALL be traded exactly as S2-0 trades it. This is valid because a trade's entry, stop and exit depend only on its own crossover, so each trade is identical in every version that takes that crossover. The replication's Sharpe SHALL be computed on its pooled daily series, as in the bootstrap. p_rf SHALL be (1 + the number of replications whose Sharpe is ≥ S2-A's) ÷ 10,001.

#### Scenario: Counts preserved
- **WHEN** S2-A took 30 longs and 22 shorts on EURUSD 4h
- **THEN** every replication takes exactly 30 long and 22 short EURUSD 4h crossovers

#### Scenario: Same trade in every version
- **WHEN** a crossover is taken by S2-0, S2-A and a random replication
- **THEN** the three trades have the same entry, stop, exit and return

### Requirement: GO rule with Holm across timeframes

For each verdict timeframe, p SHALL be max(p_sharpe, p_rf). The three p values SHALL be sorted ascending, and the k-th smallest compared with 0.05 ÷ (3 − k + 1), that is 0.0167, 0.025 and 0.05, stopping at the first that is not below its threshold. A timeframe SHALL be GO if and only if its p passed this step-down and S2-A's pooled net mean return per trade on it is greater than 0. Every other timeframe SHALL be NO-GO.

#### Scenario: Step-down stops
- **WHEN** p is 0.010 for 4h, 0.030 for 1h and 0.040 for 15m, and every mean is positive
- **THEN** 4h is GO (0.010 < 0.0167), and 1h and 15m are NO-GO (0.030 is not below 0.025)

#### Scenario: Negative mean
- **WHEN** a timeframe's p passes its threshold but S2-A's pooled net mean per trade is −0.002%
- **THEN** that timeframe is NO-GO

### Requirement: Power statement

For each verdict timeframe, the report SHALL state the minimum detectable Sharpe improvement over S2-0: (z(1 − 0.0167) + z(0.80)) × SE, where SE is the standard deviation of Sharpe(S2-A) − Sharpe(S2-0) across the bootstrap resamples. The report SHALL also give the same figure at the Holm threshold the timeframe was actually compared with.

#### Scenario: NO-GO with low power
- **WHEN** 4h is NO-GO and its minimum detectable improvement is 0.6 in Sharpe
- **THEN** the report states that the 4h NO-GO cannot rule out an improvement smaller than 0.6

### Requirement: Matched momentum control

As an extra result on each timeframe, a filter that ignores patterns SHALL be built and compared with S2-A:
1. Each candidate crossover on bar t gets a score from log bid closes over bars t − 19 to t, with σ the 100-bar volatility at t (the S1 detector's σ). For a long, the score is (ln close(t) − the lowest ln close in the window) ÷ σ. For a short, it is (the highest ln close in the window − ln close(t)) ÷ σ.
2. On each pair, the n_long highest-scoring long candidates and the n_short highest-scoring short candidates are kept, with n_long and n_short as in the random-filter control. On equal scores, the earlier crossover ranks first.
3. They are traded as S2-0 trades them.

The report SHALL give its Sharpe and net mean per trade beside S2-A's, and the share of crossovers the two filters have in common. If S2-A's Sharpe is not above the control's, the report SHALL say that S2-A's result cannot be told apart from momentum.

#### Scenario: Tie on score
- **WHEN** two long candidates on a pair have the same score and only one place is left
- **THEN** the earlier crossover is kept

### Requirement: Extra results

The report SHALL include, without any of it entering the decision:
- **S2-0 on its own:** net mean per trade, Sharpe, number of trades and share of time in the market.
- **S2-A and S2-B:** the share of crossovers accepted, the accepted against the rejected crossovers, time in the market, and net mean per trade against S2-0.
- **S2-B on 15m, 1h, 4h and 1d,** with its p_sharpe and p_rf computed as for S2-A, marked as not part of the verdict.
- **S2-0 and S2-A on 1d,** with the same figures, marked as not part of the verdict.
- **S2-A against S2-B.**
- **Longs and shorts separately.**
- **Each pooled pair on its own,** with p = max(p_sharpe, p_rf) computed on that pair's daily series alone, and a Holm step-down across the ten pairs (the best pair must be below 0.005).
- **USDJPY on its own,** marked as the development pair.
- **The tick-fill gap** of spec `s2-reference-validation`.
- **The number of trades closed at end of data.**
- **A plain statement about the data:** the ten pairs and dates were already used for S1, so the pattern signals are not fresh, while the trend strategy and its interaction with the filter are.

#### Scenario: Per-pair Holm
- **WHEN** the best pair's p is 0.008
- **THEN** it is not reported as significant, because 0.008 is not below 0.005
