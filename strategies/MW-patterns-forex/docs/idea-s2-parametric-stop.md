# Idea: a parametric and optionally trailing stop-loss for S2

Status: idea only, not part of the S2 study. For future analysis. Raised on 2026-10-09 while planning S2 (`docs/directive-s2.md`).

## What S2 does now

In S2 (directive-s2 v1), the stop-loss is fixed:

- It sits **3 × ATR(14)** away from the entry price. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar, read on the crossover bar.
- It **never moves** for the life of the trade.
- It is the same for S2-0, S2-A and S2-B.

The 3 comes from the reference note. Nobody has tested whether it is a good value for these pairs and timeframes.

## The idea

Make the stop configurable in two ways:

1. **Distance (N).** The stop sits **N × ATR(14)** from the entry price, with N as a parameter (for example 2, 3, 4 or 5) instead of a fixed 3.
2. **Fixed or trailing.** A switch that chooses between:
   - **Fixed:** the stop stays where it was placed at entry, as in S2 now.
   - **Trailing:** the stop follows price as the trade moves into profit, but never moves back.
     - For a long, the stop is the highest price since entry minus N × ATR. It only moves up.
     - For a short, it is the lowest price since entry plus N × ATR. It only moves down.

A trailing stop locks in part of a trend's profit. A fixed stop gives the trade more room, and relies on the opposite crossover to exit.

## Questions to settle before testing

- **Which prices the trailing stop follows:** the bid high for longs and the ask low for shorts (matching the stop trigger sides), or closes only?
- **When the trailing stop moves:** at each bar's close, so the new level applies from the next bar. Moving it within the same bar it is computed on would use prices that haven't happened yet.
- **Which ATR it uses:** ATR frozen at entry, or the current ATR at each bar? With the current ATR the distance widens and narrows with volatility, so the stop could move back unless it is clamped to "never loosen".
- **The range of N to try,** fixed in advance.
- **How it interacts with the exits:** with a tight trailing stop, most trades end at the stop rather than at the opposite crossover, which turns the strategy into something different. Report the share of exits by reason.

## The main risk: choosing the best setting by looking

Trying several values of N, with and without trailing, and keeping the best one is a form of tuning. The more settings we try, the more likely one looks good by luck. To keep the result honest:

- **Count every setting in the multiple-testing family.** For example, 4 values of N × 2 stop types × 4 timeframes = 32 tests, which makes the Holm thresholds much stricter.
- **Or pick the setting on one period and judge it on another.** Choose N and the stop type on development data (for example USDJPY, or earlier years), freeze them, then test once on data the choice never saw. A walk-forward design (re-choosing on a rolling past window and testing on the next one) is another option.
- **Use fresh data for the final verdict.** The 2014-2026 data on the ten pairs will already have been used by S1 and S2 by then.
- **Fix the rules before looking at any results,** as in S1 and S2.

## What to report

- Net mean per trade, Sharpe, and maximum drawdown for each setting, against the fixed 3 × ATR stop from S2.
- The share of trades closed by the stop against the opposite crossover.
- Average holding time and time in the market.
- Whether the best setting is stable across timeframes and pairs, or changes from one to the next. A setting that only works in one place is likely luck.
