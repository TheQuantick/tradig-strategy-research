# Study 3 directive: trend following on USDJPY, with a minimum-gap filter

## What we want to find out

Two ideas came out of the S2 study and the manual JForex runs on USDJPY:

- `docs/idea-usdjpy-trend-following.md`: the plain 20/50 moving-average crossover (S2-0) made money on USDJPY 1h and 15m, and lost on almost every other pair.
- `docs/idea-usdjpy-ma-gap-filter.md`: on USDJPY 1h, crossovers taken while the two averages were still very close together did worse than the rest.

The two questions are:

1. **H1, timing.** Does S2-0 on USDJPY pick the direction of the market better than chance, after all costs?
2. **H2, the gap filter.** On 1h, does skipping crossovers where the averages are still close together improve S2-0?

**This study is exploratory, not confirmatory.** Both ideas came from looking at USDJPY 2014-2026, and that is the only data this study uses. No test on that data can confirm an idea it suggested, however strict the test. What the study can do is measure both ideas properly, with exact tests and every rule fixed in advance, and decide whether they are worth a confirmatory test on new data (see "What a pass means").

We don't split the data into an in-sample and an out-of-sample part. A split protects a test from choices made by looking at the results. Here nothing is chosen: S2-0 is frozen and the gap cut-off is fixed. And every part of 2014-2026 has already been looked at, so no part of it could serve as out-of-sample. A split would only cut the data the tests can use to a quarter.

**Naming.** In S1's directive, "S3" is the reference note's always-in swing strategy. This study has nothing to do with it. Here the study is called **"study 3 (directive-s3 v1)"**, and the two strategies are **S2-0** and **S2-0G** (G for gap filter). Neither is ever called "S3".

## The two strategies

### S2-0, the plain trend strategy

Exactly the S2-0 rule as frozen at git tag `mw-s2-freeze`, with no code or parameter change. In short, from entry to exit:

- **Averages.** SMA20 and SMA50, the 20-bar and 50-bar simple moving averages of the bid close. They are compared in integer points (price × 1,000 for USDJPY): "SMA20 above SMA50" means `50 × sum of the last 20 closes > 20 × sum of the last 50 closes`.
- **Crossover.** A long crossover on bar t is SMA20 above SMA50 at t but not at t−1; a short crossover is the mirror. A crossover counts only if it points the opposite way from the previous counted one. Same-direction re-crosses are logged and ignored.
- **Entry.** At the open of bar t+1. Buys fill at the ask, sells at the bid.
- **Stop.** 3 × ATR(14) from the entry price, fixed for the life of the trade. ATR(14) is Wilder's 14-bar average true range on bid bars, a measure of how much price normally moves per bar, read on the crossover bar. A long's stop triggers when the bid trades strictly below it and fills at the bid; a short's triggers when the ask trades strictly above it and fills at the ask. A gap past the stop fills at the bar's open.
- **Exit.** At the next counted crossover (close at the open of t+1, then reverse), or at the stop, whichever comes first. After a stop-out the strategy waits for the next crossover. No take-profit, no time limit.

The full rules are in `docs/directive-s2.md` ("The trading rules, step by step") and the main spec `s2-trade-execution`. If this summary and those disagree, they win.

### S2-0G, S2-0 with the minimum-gap filter (1h only)

The same as S2-0, with one extra check on each counted crossover:

1. At the close of the crossover bar t, compute the **MA gap** = |SMA20 − SMA50| ÷ ATR(14). Both averages and ATR are in price units, on bid bars, and the gap is computed in double precision.
2. **If the MA gap is below 0.042, skip the entry.** If it is 0.042 or more, enter as S2-0 does.
3. Skipping a crossover does not change the exits. The previous trade, if still open, still closes at the open of t+1, as in S2's "close and reverse" rule. The strategy then stays flat until the next counted crossover, which is judged by the same check.

So S2-0G's trades are exactly a subset of S2-0's trades: the same entries, stops and exits, minus the skipped crossovers. This is the same structure as S2-A in the S2 study.

**The cut-off is fixed at 0.042.** It must not be re-tuned. It was chosen in the manual-run analysis as the 40th percentile of the MA gap on S2-0 1h trades from 2015-09-01 to 2021-03-01. That period is inside this study's window, so the H2 test runs partly on the data the cut-off was chosen on. This favours the filter. To show how much, the report also gives H2 on trades entered from 2021-03-01 on, the only part of the window the cut-off was not chosen on (see "Extra results").

One small difference from that analysis: it used mid prices for the averages, and this rule uses bid closes, to match S2-0. A constant spread cancels in SMA20 − SMA50, so the difference should be negligible, but it is not exactly the same number.

## Data

- **USDJPY only.** The same 15-minute bid/ask bars exported from JForex for S1 and S2, from 2013-07-01 to 2026-09-30, with the same cleaning, data-quality exceptions and checksums (`data/manifest.json`).
- **Timeframes.** 1h bars are built from the 15-minute bars, with days starting at 17:00 New York time, as in S1 and S2. 15m uses the exported bars directly.
- **Window.** Trades entered from 2014-01-01 to 2026-09-30, about 12.75 years.
- **Warm-up.** All indicators start from the first bar, 2013-07-01. No trades open before 2014-01-01. The first trade is the first counted crossover on or after that date.
- **End of data.** A trade still open at the last bar is closed at that bar's close (bid for longs, ask for shorts) and marked as closed by the end of the data.

### Stability periods (reported, not tested)

To show whether a result is spread over the window or comes from one stretch, every result is also reported for three periods of equal length, fixed now:

| Period | Trades entered |
|---|---|
| P1 | 2014-01-01 to 2018-03-31 |
| P2 | 2018-04-01 to 2022-06-30 |
| P3 | 2022-07-01 to 2026-09-30 |

Each trade belongs to the period where it was entered. The strategies run once over the whole window, and results are grouped afterwards.

## Costs and position size

Exactly as in S1 and S2:

- **Spread:** paid inside the fills (buy at the ask, sell at the bid).
- **Commission:** 18 USD per million USD traded, on both the open and the close.
- **Swaps:** from the project's historical swap table (`data/swaps`, built from central-bank policy rates plus the broker markup), charged on every 17:00 New York rollover a trade is held through. JForex's current-rate swaps are not used for the tests.
- **Size:** USD 100,000 per trade. Results are reported as a percentage of that amount.
- **Trade return and the daily mark-to-market series** are computed as in S1 and S2.

## The tests

### The test family

| Test | Strategy | Timeframe | Question |
|---|---|---|---|
| H1-15m | S2-0 | 15m | Timing better than chance |
| H1-1h | S2-0 | 1h | Timing better than chance |
| H2 | S2-0G vs S2-0 | 1h | The filter improves S2-0 |

All three use all trades entered in the window.

### H1: timing better than chance

H1 passes on a timeframe only if both checks hold:

1. **It makes money on its own.** S2-0's net mean return per trade, after all costs, is above zero.
2. **Its direction beats a coin flip (p_rd).** This is the random-direction test of S1 (method B), applied to S2-0:
   - In each of 10,000 replications, with a fixed seed, the direction at every S2-0 entry is drawn long or short with probability 1/2.
   - The replicated trade fills at its own side's open. Its stop is 3 × ATR(14) from its own fill, with the same ATR as the real trade. It exits by S2-0's rules: its stop, or the open after the next counted crossover.
   - Because an S2-0 trade always ends at or before the next counted crossover, each crossover's long and short outcomes can be computed once. Every replication is a choice between the two at each crossover, so the null is exact, not approximate.
   - Costs and swaps are as for real trades.
   - The statistic is the net mean return per trade. p_rd = (1 + the number of replications whose statistic is ≥ the observed one) / 10,001, one-sided.

The p-value for H1 on a timeframe is p_rd.

**Buy-and-hold is reported, not tested.** S2-0 already did worse than holding USDJPY in the manual run (+37.4% against +45.3%), and holding is a statement about the pair's drift rather than about the rule's timing. The report gives, for the window and for each stability period:

- Long USD 100,000 of USDJPY held over the period, with commission and historical swaps.
- The same, scaled to S2-0's share of time in the market.

### H2: the filter improves S2-0 on 1h

H2 passes only if all three checks hold:

1. **S2-0G makes money on its own.** Its net mean return per trade is above zero. A filter that only makes a losing strategy lose less is not something we would trade.
2. **It improves on S2-0.** S2-0G's net mean return per trade is above S2-0 1h's.
3. **It beats skipping at random (p_rf).** This is the random-filter test of S2:
   - In each of 10,000 replications, with a fixed seed, keep a random set of S2-0 1h crossovers with the same number of longs and the same number of shorts that S2-0G kept, and trade them by S2-0's rules.
   - The statistic is the Sharpe ratio of the daily mark-to-market series.
   - p_rf = (1 + the number of replications whose Sharpe is ≥ S2-0G's) / 10,001.

The p-value for H2 is p_rf.

### Holm correction across the family

Three tests are run, so the Holm correction is applied at an overall 5%:

- Sort the three p-values from smallest to largest.
- The smallest must be below 0.05 / 3 = 0.0167, the next below 0.05 / 2 = 0.025, and the last below 0.05.
- At the first one that fails, that test and all the ones after it fail.

**Final rule.** A test passes only if its own checks hold and its p-value passes its Holm step.

### What a pass means

A pass is **not** evidence of an edge. The hypotheses came from this data, so the p-values are too optimistic, by an amount we can't measure. A pass means only that the idea survived exact tests with fixed rules on the data that suggested it, and is worth a confirmatory test on new data:

- USDJPY before 2013-07, which includes the 2007-2011 fall of USDJPY and so tests the short side; or
- a forward period after 2026-09-30.

That test would be a separate study, with its own directive, written before the new data is looked at. It would reuse this study's rules and tests unchanged.

A fail means the idea is dropped. It does not get re-tuned on this data.

### Could we even have seen an effect?

For S2-0 1h, about 1,750 trades are expected in the window. A Sharpe ratio of 0.4, the manual-run figure, sustained over 12.75 years is about 1.4 standard errors from zero. That gives roughly a 40% chance of passing at 5% one-sided even if the effect is real and the same size, and less after Holm.

So, as in S2, the report states for each test the smallest effect it would detect 80% of the time:

- It is computed as (z at the strictest Holm threshold, 0.0167, + z at 0.80) × the standard error of the test statistic, where z is the one-sided standard normal quantile.
- The standard error comes from the spread of the statistic across the 10,000 replications of each test.

A failed test with a large detectable effect means "too little data to tell", not "no effect". The report must say which applies.

## Checking the code (Python vs Java)

S2-0 was validated against `MwS2Strategy` before `mw-s2-freeze`, and that validation is not repeated. What is new must be checked:

- **The gap filter in Java.** An independent check of the gap filter is added to the JForex side, written from this directive. On USDJPY 1h, 2015 to 2020, Python and Java must agree on every counted crossover: the MA gap within 1e-9, and the same skip-or-take decision. Any crossover whose MA gap is within 1e-6 of 0.042 is listed in the report, with both implementations' values.
- **The stability periods.** A test checks that a trade entered on the last bar before a period boundary counts in the earlier period, and one entered on the first bar after it counts in the later one.
- **The random-direction test.** Hand-made test vectors check that a replicated short at a long entry fills at the bid, with its stop 3 × ATR above its own fill, and that its long and short outcomes are computed once per crossover.
- **Tick check.** The JForex tester runs S2-0 and S2-0G on 1h, in TICKS mode, over the whole window, with historical swaps applied afterwards as in the manual run. It is reported next to the Python result. If it changes the sign of the net mean per trade of any test, the report says so in its summary. It does not change the test results.

## Freeze and the order of work

1. Build the gap filter, the stability grouping and the random-direction test. Debug them on the 2015-2020 validation sample. Before the freeze, trade lists may be inspected for correctness, but no test statistics or performance summaries are computed.
2. Pass the Python vs Java check above.
3. **Freeze.** Tag the rules, the code and this directive as `mw-s3-freeze`.
4. Run once on the whole window and compute the tests.
5. Anything changed after the freeze is written in `docs/deviations-s3.md`, with the reason.

## What to report

The first section of the findings must say plainly that the study is exploratory, and why.

For S2-0 15m, S2-0 1h and S2-0G 1h, for the whole window and for P1, P2 and P3:

- Number of trades, net mean return per trade, Sharpe, maximum drawdown, win rate, time in the market.
- Buy-and-hold, in full and scaled to time in the market.
- Longs and shorts separately.
- P&L per year.
- The share of P&L from swaps.

For the tests:

- p_rd, p_rf, the Holm step, and pass or fail.
- The smallest detectable effect for each test.

For the gap filter:

- The number of crossovers kept and skipped, and the share of S2-0's P&L kept.
- The skipped trades on their own. If the idea is right, they should lose money on average.

And for timing:

- Whether S2-0 made money in the stretches of the window where USDJPY fell. This is the clearest sign of timing rather than drift.

## Extra results (reported, but not part of the tests)

- **H2 after the cut-off was chosen.** H2's three checks and p_rf, on trades entered from 2021-03-01 to 2026-09-30 only, with no Holm correction. This is the only part of the window the cut-off was not chosen on. The manual-run analysis already looked at it: random subsets did as well as the filter 11% of the time. It is repeated here with this study's exact rules and costs.

## Not in this study

- **Other pairs.** The other yen pairs may be reported as extra results, but never count in the tests.
- **A long-only version.** It was suggested by the in-sample longs, so testing it would test a rule fitted to the result.
- **4h and 1d.** S2-0 4h lost in the manual run, and the gap filter hurt on 4h.
- **S2-A 1h.** It looked best in the manual runs, but it was picked from a table of thirteen runs and was not named as a hypothesis in advance.
- **Higher-timeframe averages and a parametric or trailing stop** (`docs/idea-higher-timeframe-sma.md`, `docs/idea-s2-parametric-stop.md`). They are parked. They need a setting chosen on one part of the data and judged on another, so they would need their own design.

## Name

The study is **"study 3: S2-0 trend following on USDJPY, with a minimum-gap filter (directive-s3 v1)"**. It is exploratory. A result tells us about these exact rules, on USDJPY 2014-2026 only.
