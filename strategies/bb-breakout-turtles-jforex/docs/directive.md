# Goal

Develop a minimum implementation for JFOREX Bollinger Band Breakout Strategy.

The reules are the following:

# Notation

`t` is the breakout bar (the bar whose close produces the signal). `t-1` is the bar immediately before it.

All indicator values used by the rules below are taken at `t-1`. Only the open and close of bar `t` itself are current values. This is deliberate: it prevents the breakout bar from widening its own band or its own stop.

# Band Pre-Conditions

## Squeeze

The squeeze is a band compression measured on bandwidth and is a necessary condition to signal a long/short breakout.

Bandwidth is normalized:

BW = (upper - lower) / middle
The compression condition is that the bandwidth at bar `t-1` is the lowest bandwidth of the 20-bar window ending at `t-1` (inclusive):

BW[t-1] <= BW[k]   for all k in [t-20, t-2]
Exact ties count as a squeeze; the comparison must not require a strictly unique minimum.

# Long Setup

## Entry

Open a long position on bar `t` when both of the following hold, using the bands computed at bar `t-1`:

close[t] > upper[t-1]     (close above the upper band)
open[t]  < upper[t-1]     (open below the upper band)
Both conditions together are the Cross Over: the bar must open inside the band and close outside it.

The signal is evaluated at the close of bar `t`. The order is filled at the open of bar `t+1`, i.e. on the first tick of the next bar, not at the close of bar `t`.

## Exit

Hold the position until a bar closes below the Bollinger Band middle band:

close[t] < middle[t-1]
The exit order is filled at the open of bar `t+1`, on the same terms as the entry.

# Short Setup

## Entry

Open a short position on bar `t` when both of the following hold, using the bands computed at bar `t-1`:

close[t] < lower[t-1]     (close below the lower band)
open[t]  > lower[t-1]     (open above the lower band)
Both conditions together are the Cross Under: the bar must open inside the band and close outside it.

The signal is evaluated at the close of bar `t`. The order is filled at the open of bar `t+1`, i.e. on the first tick of the next bar, not at the close of bar `t`.

## Exit

Hold the position until a bar closes above the Bollinger Band middle band:

close[t] > middle[t-1]
The exit order is filled at the open of bar `t+1`, on the same terms as the entry.

# Position and Reversal Rules

* One position at a time.
* While a position is open, entry signals are ignored.
* No reversal on the same bar. A bar that both closes the open position and qualifies as an entry in the opposite direction closes the position only. The opposite entry must re-qualify on a later bar, including its own squeeze pre-condition.

# Position Management

Position management rules are defined here: `turtle-position-sizing-spec.md` so stritly follow these rules.

# Indicators

## Bollinger Band

Use default parameters:

20 perios for SMA

2 standar deviations for the bands

## ATR

Use 14 periods ofr ATR

# Indicator Computation

These apply to every indicator, instrument and timeframe:

* Compute all indicators on `OfferSide.BID`. Bands and ATR taken from different sides would shift every signal by a spread.
* Pass `Filter.WEEKENDS` on every indicator call, so that closed-market bars never enter the moving average, standard deviation, bandwidth or ATR windows. A zero-range synthetic weekend bar would deflate bandwidth and manufacture false squeezes.
* The standard deviation used for the bands is the population standard deviation, dividing by N. This is what the platform returns and it is recorded here so that it is not later "corrected" to N-1.

# Warm-up

No position may be opened until 120 completed bars have been observed.

ATR is the binding constraint, not the bands. The 20-period SMA and its standard deviation are exact from bar 19, and the 20-value bandwidth window is complete at bar 38, so the squeeze is first testable at bar 39. ATR uses Wilder smoothing, an exponential recursion with a factor of 1/14 seeded from the mean of the first 14 true ranges, so the seed's weight decays as (13/14)^k and only falls below 0.1% after roughly 93 recursion steps, near bar 107. 120 bars clears all three.

The warm-up is consumed from the front of the test range, so the loaded data must start 120 bars before the intended evaluation start. On the daily timeframe that is roughly six months of data that produces no trades.

# Instruments and Time Frames

Consider the following instruments for the implementation:

* EURUSD
* USDJPY
* GBPUSD
* USDCHF

Consider the following timeframes

5m, 15m, 1h, 4h, 1d

This implementation is  just to set a benchmark so the solegoal is backtesting and benchmark.


Note: The instrument to be traded needs to be selected as midifiable parameter, not just hardcoded.

# Run Assertions

Each run must check and report these. They catch the failure modes that are invisible in an equity curve:

* The count of trades skipped for falling below the minimum lot size is zero.
* The Strategy Tester date range is the same for every run. Runs over different ranges are not comparable to each other, and the range is set in the tester interface rather than by the strategy, so nothing in the code enforces this.

# Constraints.

* DO THE MINIMUM implementation enoigh for backtesting.
* DO NO consder scalabilty
* Do it in at most 3 statges, do not overplanify.
* Target Plaform: JForex
* Terget language: JAVA
* This is a SINGLE module mean to run on JFOREX platform, not as an independet module to run against the API.
