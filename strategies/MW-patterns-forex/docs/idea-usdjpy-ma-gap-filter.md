# Idea: skip weak crossovers on USDJPY 1h (minimum MA gap)

Status: idea only, a hypothesis to test. Not adopted. Raised on 2026-10-12 from the bar-by-bar regime analysis of the manual JForex run (`docs/findings-manual-run-usdjpy.md`). It is meant to be tested alongside the S2-0 1h test in `docs/idea-usdjpy-trend-following.md`.

## The idea

Some crossovers happen when SMA20 and SMA50 are barely separating. These are often whipsaws: the averages touch, cross, and cross back soon after. The idea is to skip a crossover when the two averages are still very close together at the moment of the signal.

**The rule, fixed now:**

- Take the S2-0 rule exactly as frozen in `mw-s2-freeze`: 20/50 SMA crossover on bid closes, entry at the next open, fixed 3 × ATR(14) stop, exit at the opposite crossover.
- At the close of the crossover bar, compute the **MA gap** = |SMA20 − SMA50| ÷ ATR(14). ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar.
- **If the MA gap is below 0.042, skip the entry.** Otherwise enter as usual.
- Exits are unchanged. A skipped entry means the strategy stays flat until the next crossover, which is then judged by the same rule.
- Timeframe: **1h only.** USDJPY only.

The cut-off of 0.042 ATR is fixed and must not be re-tuned on the new data.

## Where it came from

From the manual JForex run on USDJPY, 2015-09-01 to 2026-09-22:

- **Trade level.** On S2-0 1h, the MA gap at the crossover bar was positively correlated with the trade result in units of risk: +0.064 in 2015–2021 and +0.075 in 2021–2026. It was the only regime measure that pointed the same way in both halves. Trades in the bottom fifth of MA gap averaged −0.22 R; trades in the top fifth averaged +0.85 R.
- **Out of sample.** The cut-off was chosen on the first half (before 2021-03-01) as the 40th percentile of the MA gap, which is 0.042 ATR. On the second half:
  - All 724 trades made +36.1%.
  - The 449 trades kept by the filter made +34.5%. The filter dropped 38% of the trades and gave up only 1.6 points.
  - The mean per trade rose from 0.050% to 0.077%.
  - Random sets of 449 trades averaged +22.7%. 11% of them did at least as well as the filter.
- **Bar level.** The same theme showed up bar by bar: when the trend is already strong in the position's direction, the next bar earns slightly more.

## Why it is not an edge yet

- **It is not significant.** 11% of random subsets did as well, far from the 5% level. With 12 filter tests run (4 runs × 3 measures), the corrected threshold was 0.004.
- **It was picked after looking at many measures.** Six regime measures, four runs, two targets. The best-looking one will look good partly by luck.
- **The S2-A 1h result does not back it up independently.** The same filter also helped S2-A 1h (+3.0% to +8.4%), but S2-A's trades are a subset of S2-0's, and only 57 trades were kept.
- **It did not carry over to other timeframes.** On 4h the MA-gap filter hurt badly (−1.0% to −18.2%). On 15m it did not help.
- **The analysis used mid prices for the SMAs.** The rule above uses bid closes, to match S2-0. A constant spread cancels in SMA20 − SMA50, so the difference should be negligible, but it is not exactly the same number.

## How to test it

- **New data only.** The 2015–2026 USDJPY data has been seen, so it cannot confirm the idea. Use the same new window as the S2-0 1h test: earlier data (for example 2004–2013) or a forward period.
- **Judge it against S2-0 1h without the filter,** on the same data. The question is whether skipping weak crossovers improves the net mean per trade and the Sharpe ratio.
- **Control:** random subsets of the S2-0 1h trades with the same number of trades as the filter keeps. The filter should beat at least 95% of them.
- **Count it in the multiple-testing family** with the S2-0 test, so two tests on 1h with a Holm correction.
- **Freeze before the first run** on the new data, with a deviations log, as in S1 and S2.

## What to report

- Number of trades kept and skipped, and the share of the unfiltered P&L kept.
- Net mean per trade, Sharpe and maximum drawdown, filtered against unfiltered.
- The skipped trades on their own: they should lose money on average if the idea is right.
- Longs and shorts separately, and P&L per year.
