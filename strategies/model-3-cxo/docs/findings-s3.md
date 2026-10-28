# Findings: study 3, S2-0 trend following on USDJPY with a minimum-gap filter (directive-s3 v1)

## Read this first: the study is exploratory

Both ideas tested here came from looking at USDJPY 2014-2026, and that is the only data the study uses. The 0.042 gap cut-off was also chosen on part of it (2015-09 to 2021-03). No test on this data can confirm an idea the data suggested, however strict the test. So the p-values below are too optimistic, by an amount we can't measure.

**A pass is not evidence of an edge.** It means only that the idea survived exact tests, with every rule fixed in advance, on the data that suggested it. That makes it a candidate for a confirmatory study on new data: USDJPY before 2013-07, or a period after 2026-09-30, under its own directive written before that data is looked at. A fail would have dropped the idea, with no re-tuning on this data.

Full figures are in `notebooks/study3_report.ipynb`, built from `outputs/study3/run/` (commit `c957ea4`, the freeze `mw-s3-freeze` = `1bb2a59` plus a run-sheet update).

## What was tested

- **S2-0** is the frozen S2 trend strategy: a 20/50 moving-average crossover on bid closes, entry at the next open, a fixed stop at 3 × ATR(14), exit at the next counted crossover or the stop. ATR(14) is Wilder's average true range, a measure of how much price normally moves per bar.
- **S2-0G** is S2-0 on 1h, minus the crossovers whose MA gap, |SMA20 − SMA50| ÷ ATR(14), is below 0.042: the averages are still too close together.
- **All trades entered from 2014-01-01 to 2026-09-30** count, with spread, commission and historical swaps, at USD 100,000 per trade.

## Results of the three tests

All three pass, after the Holm correction at 5% overall.

| Test | Question | p-value | Holm threshold | Own checks | Result |
|---|---|---|---|---|---|
| H1-15m | Does S2-0 on 15m time the direction better than a coin flip? | p_rd = 0.0004 | 0.0167 | net mean +0.0055% per trade (6,980 trades) | pass |
| H1-1h | The same on 1h | p_rd = 0.0148 | 0.025 | net mean +0.0264% per trade (1,752 trades) | pass |
| H2 | Does the gap filter improve S2-0 on 1h? | p_rf = 0.0345 | 0.05 | S2-0G +0.0528% per trade, above 0 and above S2-0's +0.0264% | pass |

What each pass means:

- **H1 (timing), both timeframes.** S2-0's choice of long or short at each crossover did better than choosing at random, with every other part of the trade unchanged. The random choice averages −0.0046% per trade on 15m and −0.0003% on 1h, because it still pays the costs. S2-0 made +0.0055% and +0.0264%. On 15m the p-value is far below its threshold. On 1h it passes with less room (0.0148 against 0.025).
- **H2 (the filter).** S2-0G's Sharpe ratio, 0.65, is above that of random subsets of S2-0's trades with the same numbers of longs and shorts (mean 0.35). So the filter did more than just trade less. It passes with little room: 0.0345 against 0.05.

Under the directive, all three ideas are therefore **candidates for a confirmatory study**. None of them is an edge.

## How much the tests could see

For each test, the smallest effect it would detect 80% of the time is (2.128 + 0.842) × SE, where SE is the spread of its statistic across the 10,000 replications.

| Test | Observed effect | Smallest detectable effect |
|---|---|---|
| H1-15m | +0.0101% per trade above the coin flip | 0.0089% |
| H1-1h | +0.0268% per trade | 0.0365% |
| H2 | +0.30 Sharpe above random subsets | 0.50 |

H1-1h and H2 passed with effects smaller than the size they could reliably see. They had well under 80% power for an effect as large as the one observed. This is the directive's warning about too little data. A real effect of this size would often fail a test like this one, and a lucky draw can pass it, so a confirmatory study needs more data than this one had.

## Things that weaken the passes

- **The filter on data the cut-off wasn't chosen on.** On trades entered from 2021-03-01, the only stretch the 0.042 cut-off was not picked on, S2-0G still beats S2-0 and makes money, but random subsets do as well 15% of the time (p_rf = 0.155). This extra result is not part of the tests. It agrees with the manual-run analysis (11%), and it is the closest thing to an honest check of the filter in this study. It doesn't support H2.
- **Drift.** USDJPY rose over the window, and S2-0's profit is mostly in its longs: on 1h, +0.078% per long against −0.025% per short. Buy-and-hold made +58.4% over the window. Scaled to S2-0's time in the market, that is +50.9% (15m) and +51.9% (1h), against S2-0's +38.1% and +46.3%. S2-0G made +56.4%, holding a position 59% of the time.
- **Falling years.** USDJPY fell in 2016, 2017, 2018, 2019, 2020 and 2025. In those years S2-0 15m made +26.1% in total, mostly 2016 (+21.4%). S2-0 1h made −1.0% in total, with losses in 2017 and 2019. So the 15m timing shows up in falling years, and the 1h timing doesn't clearly.
- **Stability.** S2-0 1h and S2-0G made money in each of the three periods. S2-0 15m lost in P2 (2018-04 to 2022-06): −0.0015% per trade, −3.6% in total.
- **The skipped trades.** The 684 crossovers S2-0G skipped lost −0.015% per trade on average (−10.1% in total), as the idea predicts. But they lost only in P1 and P2. In P3 they made +1.0%.

## Tick-by-tick check

The Java strategy (`java/jforex/MwStudy3Strategy.java`) traded S2-0 and S2-0G on 1h in the JForex tester, with real orders and tick-by-tick fills, over the whole window and on its own signals from JForex's candles. Each trade was re-priced with the study's commission and the historical swap table.

| Strategy | Python trades | Tick trades | Python net mean | Tick net mean | Python total | Tick total |
|---|---|---|---|---|---|---|
| S2-0 1h | 1,752 | 1,752 | +0.0264% | +0.0247% | +46.3% | +43.4% |
| S2-0G 1h | 1,068 | 1,067 | +0.0528% | +0.0520% | +56.4% | +55.5% |

**No sign changes.** Real tick fills cost S2-0 about 0.0017% per trade and S2-0G about 0.0008% per trade, against the bar-based fills. The missing S2-0G trade is the 2015-10-09 tie (D-2). This check changes no pass or fail.

One caveat: the first full S2-0 tick run lost 1,692 hours of candles in 2014, when ticks for those months failed to download. It was rerun once they were cached, and only the rerun is used (run sheet, task 8.2).

## Deviations

Every departure is in `docs/deviations-s3.md`:

- **D-1:** the validation rules were revised before the freeze, with the user's approval. The tie rule now also covers the bar before a tie, and Python vs Java agreement is judged on the same candles.
- **D-2:** on 2015-10-09, a tie in the averages moved the same crossover by one bar between Python and Java. It changes one S2-0G trade in the Java check only.
- **D-3:** JForex's 1h candles differ from the exported bars. Two candles are missing from the export, and four bid candles differ in the window. The tests use the exported bars.
- **D-4:** the tick-run re-pricing script and the report were written after the freeze. They read outputs only.

A native JForex version of the strategy, driven by the live candle feed and JForex's feed-based indicators, is a follow-up (`java/jforex/MwStudy3Native.java`). It is not part of the freeze or the tests.
