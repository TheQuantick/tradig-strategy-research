# Goal


Develop a minimum implementation for JFOREX Bollinger BAnd Breakout Strategy.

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

* One position at a time. No pyramiding and no simultaneous long and short.
* While a position is open, entry signals are ignored.
* No reversal on the same bar. A bar that both closes the open position and qualifies as an entry in the opposite direction closes the position only. The opposite entry must re-qualify on a later bar, including its own squeeze pre-condition.


# Safety Stop Loss

Use ATR to calculate the stop loss distance. The distance is measured at the bar before the breakout, so the breakout bar's own range does not widen the stop:

    D = 2 x ATR[t-1]

The stop loss price is anchored on the actual fill price of the entry order:

    long:   stopLoss = fillPrice - D
    short:  stopLoss = fillPrice + D

The stop is attached to the order so that it can trigger intrabar. This is the one exception to bar-close evaluation: the middle-band exit is tested only at bar close, the stop is not.


# Risk

Calculate the position size so that the stop loss distance `D = 2 x ATR[t-1]` represents 0.5% of account equity at the time of the signal:

    units = (0.005 x equity) / (D x point value per unit, in account currency)

`D` is known at the close of bar `t`, so the position size is computed before the order is submitted. Only the stop loss price depends on the fill.

## Account and currency

The account currency is USD. The Strategy Tester account must be set to USD for every run.

Position size is in units of the instrument's base currency, but profit and loss accrue in its quote currency. The "point value per unit, in account currency" above is therefore the quote-to-account conversion rate. Derive it generically rather than per instrument:

    quote currency == account currency  ->  rate = 1        (EURUSD, GBPUSD)
    otherwise                           ->  convert         (USDJPY: rate = 1 / current price)

Worked check, USD account with 100,000 equity and a 500 USD budget: for USDJPY with `D = 0.200` JPY the size is `500 / (0.200 / 150) = 375,000` units, and the loss at the stop is `375,000 x 0.200 = 75,000` JPY = 500 USD. Omitting the conversion gives 2,500 units, wrong by a factor of 150.

Equity comes from `IAccount.getEquity()`, sampled at the close of the signal bar `t`. The distinction between equity and base equity does not arise here, because sizing only ever happens while flat.

Starting equity is 100,000 USD and must be identical for all runs; runs started from different equity are not comparable to each other.

Risk is taken against live equity, not starting equity, so the benchmark compounds and reported returns are geometric. This is accepted, and it is why high-frequency and low-frequency timeframes cannot be compared on cumulative return alone.

## Lot step

Order amount in JForex is expressed in millions of base currency units, with a minimum of 1,000 units, so size is quantized to a 0.001 grid. Always round down, so that realized risk is at or below the 0.5% budget and never above it:

    amount = floor(units / 1000) / 1000     (millions, 3 decimal places)

The resulting quantization drag is at most about 1.2% of the risk budget, on the smallest positions (daily timeframe), and needs no correction.

If `floor(units / 1000)` is zero, skip the trade and log it. Never trade the 1,000-unit minimum instead, because that would overshoot the risk budget by an unbounded amount.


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

Consider the following timeframes

5m, 15m, 1h, 4h, 1d

This implementation is  just to set a benchmark so the solegoal is backtesting and benchmark.


# Run Assertions

Each run must check and report these. They catch the failure modes that are invisible in an equity curve:

* Realized loss on every stopped-out trade equals 0.500% of equity at entry, within rounding. A wrong currency conversion fails this immediately on USDJPY.
* Requested order amount equals filled order amount. An amount silently reduced by a margin constraint turns the run into a different strategy, and this is most likely on the 5m timeframe where positions are largest.
* The count of trades skipped for falling below the minimum lot size is zero.
* The Strategy Tester date range is the same for every run. Runs over different ranges are not comparable to each other, and the range is set in the tester interface rather than by the strategy, so nothing in the code enforces this.


# Constraints.

* DO THE MINIMUM implementation enoigh for backtesting.
* DO NO consder scalabilty
* Do it in at most 3 statges, do not overplanify.
* Target Plaform: JForex
* Terget language: JAVA
* This is a SINGLE module mean to run on JFOREX platform, not as an independet module to run against the API.
