# S2 directive: trend strategy with a pattern filter

## What we want to find out

The reference note (`docs/Merrill's M and W Patterns.html`, section 9) suggests a strategy called **S2: a trend-following strategy that uses M/W patterns as a filter**. We want a clear GO or NO-GO for it.

The idea behind S2 is simple. We already know the M/W pattern breakouts don't make money on their own: S1-modified lost on every timeframe (`docs/findings.md`). But the note argues that patterns might still help a trend strategy pick its moments. So the question is not "do patterns make money?" but **"does a trend strategy do better when it listens to the patterns?"**

We call this strategy **"S2, trend with pattern filter (directive-s2 v1)"**.

We build it the same way we built S1: a Python research engine that runs on the bid/ask bars exported from JForex, checked against an independent Java version running in JForex.

## The three strategies we compare

We run three versions of the same trend strategy side by side:

- **S2-0, the plain trend strategy (our yardstick).** A 20/50 moving-average crossover. It buys when the 20-bar average crosses above the 50-bar average, and sells short when it crosses below. It takes every crossover. We don't judge S2-0 itself: it's only there so we can see whether the filtered versions do better.
- **S2-A, "confirm".** The same strategy, but it only takes a crossover if a pattern breakout pointing the same way happened in the last 20 bars. No recent breakout means no trade.
- **S2-B, "veto".** The same strategy, but it skips a crossover if the most recent breakout in the last 20 bars pointed the other way. If there was no breakout at all, it still trades.

Only S2-A gets a GO or NO-GO. S2-B is reported as an extra result. On USDJPY (2014 to 2026, every timeframe), S2-B vetoed only about 1% of crossovers, so it is nearly the same strategy as S2-0. A test of it would have almost no chance of finding anything, and it would make the thresholds for S2-A stricter.

Why the veto is so rare: when a breakout falls in the window, it points the same way as the crossover about 91% of the time. A pattern breaking upwards is a sharp rise in price, and a sharp rise is what pushes the 20-bar average above the 50-bar one.

The note also mentions a Donchian channel as an alternative trend strategy. We leave it out: one yardstick is enough, and each extra version makes the statistics stricter.

## Where the pattern signals come from

The filter needs to know when a pattern broke out, and in which direction. We get that from the S1-modified rules we already built and validated.

- **Same detector, untouched.** We use S1-modified exactly as it was frozen (git tag `mw-s1-freeze`), with no code change. The swing size is 5 times the recent volatility (σ over the last 100 bars). The four patterns are double top, double bottom, head-and-shoulders and inverse head-and-shoulders. The necklines are the same: P3 for doubles, a flat line at P4 for head-and-shoulders. A pattern setup still expires after 60 bars, or when price closes past its stop level. Nothing gets re-tuned.
- **What counts as a breakout signal.** A breakout is the first bar whose close goes strictly past the neckline of a live pattern: above it for long patterns (double bottom, inverse head-and-shoulders), below it for short ones (double top, head-and-shoulders). Each pattern gives at most one signal.
- **The breakout list is every S1 signal, one per bar.** It includes the signals from before 2014-01-01 and on the last bar, which S1 could not trade. S1's stops, exits and profits play no part in S2.
- **S1 already reports every breakout, so nothing has to be added.** The S1 engine has two rules that could hide a breakout, but neither does in practice:
  - *A pattern completed while S1 holds a trade is discarded.* This never happens. Turning points always alternate (high, low, high...), so the first turning point after an S1 entry is always the opposite one, which triggers the S1 exit at that bar's close. On USDJPY 2015 to 2020 (15m, 1h and 4h) the count of such discards is zero.
  - *If several patterns break out on the same bar, S1 takes the first and drops the others.* The only patterns that can do this are a double bottom and an inverse head-and-shoulders completed by the same swing low (or a double top and a head-and-shoulders from the same swing high). These two share the same neckline and the same stop, so they are the same breakout. All 270 such cases on USDJPY 2015 to 2020 are twins of this kind.
- **Breakouts on one bar always point the same way.** Every new turning point cancels all live patterns, so the live patterns at any moment were all completed by the same turning point, and they all point the same way. Both implementations assert this, and stop with an error if it ever fails.
- **When a signal can be used.** A breakout belongs to the bar whose close crossed the neckline. S2 can use it from that bar's close onwards, never before. This prevents look-ahead.
- **Note for the report.** S2's filter uses S1's patterns, not S1's trade list. Each breakout whose next bar opens on or after 2014-01-01 matches one S1 trade, except a breakout on the last bar. The list also holds the breakouts before 2014, which S1 could not trade but which can fall in an early filter window.

## The trading rules, step by step

### Moving averages and the crossover

- The averages use the **bid close**, the same price side we use to find patterns.
- A **long crossover** happens on bar t when the 20-bar average is above the 50-bar average at t, but wasn't above it at t−1 (it was below or equal). A short crossover is the mirror. If the two averages are exactly equal, that is not a crossover.
- **A crossover counts only if it points the opposite way from the previous one.** Sometimes the averages touch exactly and then separate again in the same direction, which looks like a second crossover the same way. This happened 3 times on USDJPY 15m in 2014 to 2026. Such a re-cross is written to the log, but it does nothing: it doesn't close or open a trade, it doesn't re-enter after a stop-out, and the filter isn't checked.
- **The comparison is done in whole numbers.** Bid closes are converted to integer points (price × 1,000 for JPY pairs, × 100,000 for the others). "SMA20 above SMA50" is then tested as `50 × sum of the last 20 closes > 20 × sum of the last 50 closes`. This is the same rule, but without rounding, so exact ties are seen the same way by Python and Java.

### The filter window

- "The last 20 bars" means the crossover bar itself plus the 19 bars before it. A breakout on the crossover bar counts.
- The 20 bars are bars of the timeframe being tested. We don't rescale them: on 15-minute bars the window is 5 hours, on daily bars it is 20 trading days.

### Entering

The **crossover is the entry signal**. The pattern breakout is only a **filter**: it decides whether a crossover is taken, but it never opens a trade by itself. However many patterns break out, there is no trade without a crossover.

Each time a crossover happens on bar t, the strategy does this:

1. **Check the filter.** Look at the breakouts in the window (bar t and the 19 bars before it).
   - S2-0 skips this step: it takes every crossover. S2-0 is the plain trend strategy, our yardstick. It ignores the patterns completely and never looks at the window. Every crossover opens a trade, and that same crossover closes the previous trade in the other direction (if it is still open). So S2-0 is always in the market, except after a stop-out, when it waits for the next crossover.

     S2-0 uses exactly the same moving averages, stop, exits, costs and bars as S2-A and S2-B. The only difference is that it never rejects a crossover. That is what makes it a fair yardstick: any difference between S2-0 and a filtered version can only come from the crossovers the filter rejected.
   - S2-A accepts the crossover only if there is a breakout in the same direction in the window.
   - S2-B accepts the crossover unless the most recent breakout in the window points the other way.
2. **If the crossover is accepted, enter** at the open of the next bar, t+1. Buys fill at the ask, sells at the bid.
3. **If the filter rejects it, don't trade.**

So the breakout must come **before or on** the crossover bar. A breakout that comes after the crossover doesn't trigger anything:

- After a rejected crossover, the strategy stays out until the next crossover. It doesn't jump in later in the same trend if a breakout appears afterwards.

**Example (S2-A, long).** A double bottom closes above its neckline on bar 100. SMA20 crosses above SMA50 on bar 108. The breakout is inside the window (bars 89 to 108), so the crossover is accepted, and we buy at the open of bar 109. If the order had been reversed (crossover on bar 100, breakout on bar 108), the crossover would have been rejected, and the later breakout would not open a trade.

### The stop-loss

- The stop sits **3 × ATR(14)** away from the entry price and never moves. It's the same for all three versions. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar, read on the crossover bar.
- ATR is measured on bid bars. Its starting value is the plain average of the first 14 true ranges, as Wilder defined it.
- How the stop fills, same as in S1:
  - **Long:** stop = entry price (ask) − 3 × ATR. It triggers when the bid trades strictly below it, and fills at the bid.
  - **Short:** stop = entry price (bid) + 3 × ATR. It triggers when the ask trades strictly above it, and fills at the ask.
  - If price gaps past the stop, we fill at the bar's open, which is the worse price.

### Exiting

- No take-profit. The trend is allowed to run.
- A trade closes at the **opposite crossover**, at the next bar's open, or at the stop if that comes first.
- **Close and reverse at the opposite crossover.** When the opposite crossover happens on bar t, the steps are:
  1. The old trade, if it's still open, closes at the open of bar t+1, whatever the filter says.
  2. The filter checks the new crossover. S2-0 always accepts it. S2-A and S2-B apply their filter, as in "Entering".
  3. If the crossover is accepted, the new trade opens at the same open of t+1, right after the old one closes.
  4. If it's rejected, the strategy stays out until the next crossover.
- After a stop-out, the strategy waits for the next crossover. It doesn't re-enter the same trend.
- If the stop is hit during a bar and a crossover happens at that bar's close, both count: the stop fills during the bar, and the crossover is handled as usual. If the filter accepts it, the new trade opens at the next open.
- No time limit on trades.
- Each version holds at most one trade per currency pair at a time. The three versions run independently of each other and of S1.

## Data, test periods and the freeze

- **Instruments, bars and timeframes: exactly as in S1.** The same eleven currency pairs and the same 15-minute bid/ask bars exported from JForex, with the same cleaning and checksums. Hourly, 4-hour and daily bars are built from them, with days starting at 17:00 New York time. We run four timeframes: 15m, 1h, 4h and 1d. The verdict uses 15m, 1h and 4h. 1d is reported as an extra result only: on USDJPY, S2-A accepted 6 crossovers on 1d in 2014 to 2026, so the ten pairs would give about 60 trades, too few for a test.
- **USDJPY is the practice pair.** All building, debugging and checking happens on USDJPY. It is reported on its own and never counts in the verdict.
- **The verdict comes from the other ten pairs**, for trades entered from 2014-01-01 to 2026-09-30.
- **Being honest about the data.** These are the same ten pairs and dates we used to judge S1, so we already know how the pattern breakouts behaved there. The trend strategy and the filtered versions have never been run on them. The report will say this plainly: the data are fresh for the trend strategy and for how the filter interacts with it, but not for the pattern signals.
- **Warm-up.** All indicators (volatility, swings, patterns, moving averages, ATR) start calculating from the beginning of the data, 2013-07-01, so they're ready by 2014. Breakouts from late 2013 can count in the filter window. No trades open before 2014-01-01. The first trade on each pair comes from the first crossover on or after that date: we don't jump into a trend that was already running.
- **End of the test.** Any trade still open on the end date is closed at the last bar's close (bid for longs, ask for shorts), counted, and marked as closed by the end of the data.
- **Freeze before looking.** We lock the rules, the code and the validation, and tag them `mw-s2-freeze`, before running any S2 version on the ten pairs. Until then, only USDJPY may be run. Anything we change after the freeze gets written down in the deviations log, with the reason.

## Costs and position size

Exactly as in S1, nothing new:

- **Spread:** paid inside the fills (buy at the ask, sell at the bid).
- **Commission:** 18 USD per million USD traded, on both the open and the close.
- **Overnight swaps:** from the swap table we already built (central-bank rates plus each pair's broker markup), charged on every 17:00 New York rollover a trade is held through.
- **Size:** every trade is USD 100,000. Results are reported as a percentage of that amount, so pairs can be compared and pooled.
- **Trade return:** calculated the same unit-free way as in S1, and the same daily mark-to-market series is used for Sharpe.

## Checking the code (Python vs Java)

As with S1, we write the strategy twice so that a coding mistake shows up as a disagreement.

- **Java version.** An independent JForex implementation of S2-0, S2-A and S2-B. It's written from this directive, not translated from the Python code. It reads the same exported bars, builds the same larger bars, and finds the pattern breakouts itself.
- **Bar-by-bar match.** On a USDJPY sample, Python and Java must agree on every trade of all three versions: the same breakouts, the same crossovers, the same accepted and rejected entries, the same entry and exit bars and exit reasons, prices within 0.1 pip, and each trade's net return within 1e-8. Only after this passes do we trust the Python results.
- **Tick check.** The Java version also runs the sample with real tick-by-tick fills in the JForex tester. This shows how far our bar-based fills are from realistic ones. It is reported, but doesn't affect the verdict.
- **Sample.** USDJPY on 15m, 1h and 4h, 2015 to 2020, the same sample used for S1. If a tricky case is missing, we extend it one year earlier at a time. The tick check runs on 4h and 1h. The sample must include at least one of each tricky case:
  - a weekend gap;
  - the spread spike at the daily rollover;
  - a stop hit on a gap;
  - a close and reverse at the same open;
  - a stop-out and a crossover in the same bar;
  - a rejected crossover that still closes the old trade;
  - a breakout on the crossover bar itself;
  - a breakout exactly 19 bars before the crossover (inside the window) and one exactly 20 bars before (outside);
  - a same-direction re-cross. It is rare (3 times on USDJPY 15m in 2014 to 2026), so if none falls in the sample, a test vector covers it.

  A count on USDJPY 2015 to 2020 (no returns looked at) found the filter-window cases already in the sample: a same-direction breakout on the crossover bar 72 times on 15m and 17 times on 1h, a breakout exactly 19 bars before 13 times on 15m, and exactly 20 bars before 16 times on 15m.
- **Hand-made test cases.** Small made-up price series with the expected answers worked out by hand, one per tricky case, shared by both versions, as in S1.

## How we decide GO or NO-GO

S2-A is judged separately on each of the three verdict timeframes (15m, 1h and 4h), using the pooled results of the ten pairs. It gets a GO on a timeframe only if it passes all three checks:

1. **It makes money on its own.** Its average net profit per trade, after all costs, is above zero. A filter that only makes a losing strategy lose less is not something we would trade.
2. **It beats the plain trend strategy on Sharpe** (return per unit of risk), and not just by luck. We compare the daily returns of S2-A and S2-0 with a **paired bootstrap**: we reshuffle the history in blocks of calendar days thousands of times and see how often the advantage disappears. This is set up as in S1:
   - All ten pairs and both strategies are resampled together, so their correlations are kept.
   - Blocks average max(20 trading days, 60 bars of the timeframe) in length.
   - 10,000 reshuffles, with a fixed random seed so the result can be reproduced.

   **p_sharpe** is the share of reshuffles in which S2-A's Sharpe is not better than S2-0's.
3. **The gain isn't just from trading less.** Skipping trades at random can sometimes improve a Sharpe ratio by itself, so we check that the filter does better than chance. On each pair we pick crossovers at random, taking the same number of long crossovers and the same number of short crossovers as S2-A took, and trade them with the same rules. Keeping the long/short mix stops a filter that happens to favour one direction from passing as good timing. We repeat this 10,000 times, with a fixed seed. **p_rf** is the share of these random filters that did as well as or better than the real filter on Sharpe, computed as (1 + count) / (1 + 10,000).

   This is cheap to compute. A trade always ends at or before the next crossover, so each crossover's trade never overlaps another, and its result doesn't depend on which other crossovers were taken. Each crossover's trade can be worked out once, and every random filter is just a different choice among them.

**One number per test.** Checks 2 and 3 must both pass, so each timeframe gets the larger of the two: **p = max(p_sharpe, p_rf)**. This is the same "all conditions must hold" logic used for S1 (an intersection-union test, Berger 1982).

**Correcting for running three tests.** We test S2-A on 3 timeframes. The more tests you run, the more likely one passes by luck, so we use the **Holm correction** at an overall 5% risk:
- Sort the three p-values from smallest to largest.
- The smallest must be below 0.05/3 = 0.0167, the next below 0.05/2 = 0.025, and the last below 0.05.
- At the first one that fails, that test and all the ones after it are NO-GO.

**Final rule.** A timeframe is GO only if check 1 passes and its p-value passes its Holm step.

**Could we even have seen an effect?** For each verdict timeframe, the report states the smallest Sharpe improvement over S2-0 that we would detect 80% of the time. It is computed as (z at the strictest Holm threshold, 0.0167, + z at 0.80) × the bootstrap standard error of the Sharpe difference between S2-A and S2-0. Here z is the standard normal quantile, one-sided. The strictest threshold is used because it is fixed before the run. The report also gives the same figure at the Holm step each timeframe actually landed on. That way a NO-GO caused by too little data isn't mistaken for proof that there's no effect.

## Extra results (reported, but don't affect the verdict)

- **S2-0 on its own:** average net profit per trade, Sharpe, number of trades, and share of time in the market.
- **For S2-A and S2-B:**
  - the share of crossovers it accepted;
  - how the accepted crossovers did compared with the rejected ones;
  - its time in the market;
  - its average net profit per trade compared with S2-0.
- **S2-B on all four timeframes,** with the same numbers as S2-A and its p_sharpe and p_rf, but no GO or NO-GO.
- **1d:** S2-0 and S2-A, with the same numbers, but no GO or NO-GO.
- **S2-A compared with S2-B.**
- **Is it the pattern, or just momentum? (matched momentum control).** On USDJPY, about 86% of the crossovers S2-A accepts also come right after a strong move. So S2-A could be picking up momentum rather than anything specific to the patterns. To check, we build a filter that ignores patterns:
  1. Score every crossover by the move over its 20-bar window, in the crossover's direction: (close at t − the window's lowest close) ÷ σ for a long, (the window's highest close − close at t) ÷ σ for a short. Closes are in logs, and σ is the 100-bar volatility at t.
  2. On each pair, keep the highest-scoring crossovers, taking the same number of longs and shorts as S2-A took. On equal scores, the earlier crossover wins.
  3. Trade them with the same rules, and compare their Sharpe and net profit per trade with S2-A.

  If S2-A doesn't beat this control, the report says the gain comes from momentum rather than from the patterns. A plain threshold (for example "moved at least 5σ") is not used, because on USDJPY it accepted 37% to 46% of crossovers against S2-A's 10%, which would mix up which crossovers are picked with how many.
- **Longs and shorts separately.**
- **Each pair separately,** with a Holm correction across the ten pairs.
- **USDJPY** (the practice pair) on its own.

## Name

The strategy is **"S2, trend with pattern filter (directive-s2 v1)"**. Its filter uses the S1-modified breakout rules, not the original S1 rules from the note's daily USDJPY study, so a result tells us about this exact rule set only.

A related idea came up while planning (enter on the breakout and use the trend as the filter). It is written up separately in `docs/idea-s2c-breakout-with-trend-filter.md` and is not part of this study.
