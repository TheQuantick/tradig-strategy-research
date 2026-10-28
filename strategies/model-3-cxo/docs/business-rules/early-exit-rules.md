# Early Exit Rules

## Overview

A trader wants to keep as much profit as possible. The strategy opens a trade on a crossover, and the usual exit is the next crossover in the opposite direction.

Two cases make the choice of exit matter:

- **High momentum move.** The price trends hard after the crossover. If the trade waits for a contrary crossover, it can give back a large share of the profit. Exiting at the first contrary crossover keeps more of that profit.
- **Range or low momentum market.** A crossover here often fails within a few bars. Exiting at the first contrary crossover, as soon as it happens, limits the loss.

This document sets the early exit rule that covers both cases. It exits at the first contrary crossover.

## Terms

- **Fast MA:** the 20-bar simple moving average, SMA20. A simple moving average (SMA) is the plain average of the last N closing prices, with every bar weighted the same.
- **Slow MA:** the 50-bar simple moving average, SMA50.
- **Crossover:** the moment the fast MA moves past the slow MA.
  - A crossover above means the fast MA moves from below the slow MA to above it.
  - A crossover below means the reverse.
- **Contrary crossover:** a crossover in the opposite direction to the open trade.
- **Closed bar:** a bar whose final price is known. Crossovers are checked on closed bars only.
- **Gap filter:** a minimum distance between the fast MA and the slow MA. It applies to entries only, never to exits. The model 3 engine (`engine/study3.py`) measures the gap as |fast MA − slow MA| / ATR(14), where ATR(14) is the 14-bar average true range.

## Rules

This one rule applies to every trade, in both the high momentum case and the range market case. The strategy does not switch rules based on market conditions.

### Short trade

1. A short trade is open. The fast MA is below the slow MA.
2. The fast MA crosses above the slow MA.
3. Record the first closed bar where the fast MA is above the slow MA. This is the crossover bar.
4. Exit the short trade at the open of the bar after the crossover bar.

### Long trade

The rule is the mirror image of the short trade rule.

1. A long trade is open. The fast MA is above the slow MA.
2. The fast MA crosses below the slow MA.
3. Record the first closed bar where the fast MA is below the slow MA. This is the crossover bar.
4. Exit the long trade at the open of the bar after the crossover bar.

## Hypothesis

The idea is that the early exit raises the profit per trade. To test it, the study runs the strategy twice on the same data:

- **Baseline run:** the current strategy, with the early exit off.
- **Early exit run:** the same strategy, with the early exit on.

Both runs open the same trades. Each trade therefore has a baseline profit and an early exit profit, both after costs. The **change** for a trade is its early exit profit minus its baseline profit.

- **Null hypothesis (H0):** the mean change per trade is zero. The early exit does not move the mean profit per trade.
- **Alternative hypothesis (H1):** the mean change per trade is greater than zero. The early exit raises the mean profit per trade.

The test is one-sided, because only an improvement matters here. "Significantly" means a p-value below 0.05, which is fixed before the run and not adjusted after seeing the results.

## Steps for the implementation

### 1. Test the hypothesis in Python first

1. Run the baseline and the early exit on the same data window.
2. Check that both runs open exactly the same trades, at the same entry bars. If they do not, stop and report the difference before testing anything.
3. Pair the trades by entry bar and compute the change for each one.
4. Test H0 with a one-sided paired bootstrap of the mean change. A bootstrap resamples the trades many times to see how often chance alone gives a mean change this large.
5. Report:
   - the mean change per trade, with its confidence interval
   - the p-value
   - how many trades improved, stayed equal and got worse
6. If the test supports H1, go on to JForex. If it does not, stop and record the result.

### 2. Implement in JForex

1. Add a configurable parameter named **Early Exit**. It switches the early exit on or off. Its default is off.
2. With Early Exit off, the strategy must give exactly the same results as the current version. Check this by running both versions on the same data and comparing the trade lists.
3. With Early Exit on, the strategy must follow the Rules section. Check this by comparing its trades with the Python early exit run.
