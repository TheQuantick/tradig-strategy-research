# Model 3 rules

This document describes how model 3 decides to enter, manage, exit and limit risk on a trade. It follows the code in `engine/s2.py`, `engine/study3.py`, `engine/costs.py` and `java/jforex/MwStudy3Native.java`. When the Python engine and the JForex strategy differ, the difference is said in the text.

`Mode-3-Rules.md` in this folder covers the same strategy, copied from the older `MwStudy3Strategy`. This file is a rewrite organised by entry, management, exit and risk.

## 1. The idea

Model 3 follows the trend on USDJPY, on 1-hour candles. It watches two simple moving averages (SMA, the plain average of the last N closing prices, every bar weighted the same) of the bid close:

- **Fast MA:** SMA(20)
- **Slow MA:** SMA(50)

When the fast MA crosses the slow MA, the trend has probably turned. The strategy then flips its position to follow the new direction. It is always either long, short, or flat. It is flat only before the first trade or after a skipped signal (see section 3.3).

There are two versions. They share every rule except one entry filter.

- **S2-0** takes every counted crossover.
- **S2-0G** skips a crossover when the two averages are still too close together (the gap filter, section 3.2).

## 2. Parameters

| Item | Value |
|---|---|
| Instrument | USDJPY |
| Candle size | 1 hour |
| Fast MA | SMA(20) of the bid close |
| Slow MA | SMA(50) of the bid close |
| ATR period | 14 |
| Stop distance | 3 x ATR(14) |
| Gap cutoff (S2-0G only) | 0.042 |
| Notional per trade | 100,000 USD |
| Maximum slippage | 5 pips per order |
| Study start | 2014-01-01 00:00 New York time |

ATR(14) is Wilder's average true range of the bid bars. It measures how much price normally moves per bar. Wilder's version smooths each new value into the previous one instead of taking a plain average.

## 3. Entry rules

Every entry decision is made at the close of a 1-hour bar. The order itself is filled at the open of the next bar.

### 3.1 Find a counted crossover

1. **Trend sign.** At each bar close, compare the two averages:
   - SMA20 above SMA50: sign is +1.
   - SMA20 below SMA50: sign is -1.
   - Exactly equal: sign is 0.
   - The sign exists only once 50 bars are available.
2. **Crossover.** A crossover is a change of sign between the previous bar and this one.
   - Long crossover: the sign is +1 now and was 0 or -1 on the previous bar.
   - Short crossover: the sign is -1 now and was 0 or +1 on the previous bar.
3. **Counted crossover.** A crossover counts only if it points the other way from the last counted one. The very first crossover always counts. This stops the strategy from reacting twice in the same direction when the averages wobble around each other.

The Python engine compares the averages as integer sums of prices in points (1,000 points per unit for JPY pairs), so the sign has no rounding error. The gap in section 3.2 uses ordinary decimals.

### 3.2 The gap filter (S2-0G only)

For a counted crossover, the strategy measures how far apart the averages are, in units of normal price movement:

```
gap = |SMA20 - SMA50| / ATR(14)
```

All three values are taken at the close of the crossover bar.

- S2-0G takes the crossover only if `gap >= 0.042`.
- S2-0 does not look at the gap.

The gap filter applies to entries only. It never blocks an exit.

### 3.3 Other reasons an entry is blocked

Even if the version accepts the crossover, no position opens when:

- the crossover bar is before the study start (2014-01-01 00:00 New York time), so the warm-up period never trades;
- ATR is not available yet, so no stop can be set;
- the stop would already be on the wrong side of the market when the order is about to go out (JForex only, logged as `stop_beyond_price`);
- a position is somehow still open at that moment (JForex only, logged as `position_open`).

A skipped crossover still counts as the last counted one. The next crossover must point the other way to count. So after a skip the strategy stays flat until the next counted crossover that passes the filter.

### 3.4 The entry order

If nothing blocks it, the strategy goes in the direction of the crossover at the open of the next bar:

- **Long:** buy at the ask.
- **Short:** sell at the bid.

## 4. Position management

- **One position at a time.** Every change of direction is a full reversal: close the old position, then open the new one. The exit is sent before the entry.
- **No scaling.** The strategy never adds to a position, scales out or pyramids.
- **Fixed size.** The size is 100,000 USD notional per trade. USD is the base currency of USDJPY, so this is 100,000 units. For other pairs the units would be the notional divided by price. The size is rounded to the nearest 1,000 units, with a minimum of 1,000. It does not change with equity, volatility or past results.
- **No active management.** There is no take-profit, no trailing stop, no break-even move and no time exit. Once the trade is open, only the stop or the next counted crossover can close it. A trade can stay open for weeks.
- **Weekend.** Candles that open in the weekend (Friday 17:00 to Sunday 17:00 New York time) are dropped. Orders are never sent in the weekend. They go out at the first tick after it.

## 5. Exit rules

A trade ends in one of three ways.

### 5.1 The next counted crossover (the normal exit)

At a counted crossover, the strategy closes any open position at the open of the next bar:

- a long sells at the bid;
- a short buys at the ask.

The exit happens on every counted crossover, even when the entry is then blocked by the gap filter or by any rule in section 3.3. In short, the first crossover in the opposite direction closes the trade. Because counted crossovers alternate in direction, the next counted crossover is always that opposite one.

### 5.2 The stop

Each trade has a fixed stop at 3 x ATR(14) from the entry fill. The ATR is the value at the crossover bar.

```
long stop  = entry fill - 3 x ATR
short stop = entry fill + 3 x ATR
```

- A long's stop triggers when the bid trades strictly below the stop.
- A short's stop triggers when the ask trades strictly above the stop.
- If the market gaps past the stop, the fill is at the open price of that bar, not at the stop.
- On candles (the Python engine), a long is stopped if the bid low is below the stop. It fills at the lower of the stop and the bar's open. A short is stopped if the ask high is above the stop. It fills at the higher of the stop and the ask open.
- On the entry bar, the stop is checked after the entry fill, so a trade can be stopped out on its first bar.

### 5.3 End of the data or of the run

- In the Python engine, an open position at the end of the data closes at the last bar's close (bid for a long, ask for a short).
- In JForex, if the option to close on stop is on (the default), an open position is closed when the strategy stops.

## 6. Risk rules

Risk is controlled by only three things:

1. **The stop.** It is the only loss limit per trade: 3 x ATR(14), set once at the entry fill. It is never trailed, widened or tightened. Because it scales with ATR, it is wider in volatile markets and tighter in quiet ones.
2. **The exit on the opposite crossover.** This closes a losing trade before the stop when the trend turns.
3. **Fixed notional.** Every trade has the same size, 100,000 USD, whatever the stop distance. So the money lost at the stop changes with ATR, not with a fixed risk per trade.

There are no daily loss limits, no drawdown stop and no cap on the number of trades. There is no portfolio level either, because it trades one instrument and one position.

In JForex, the stop is set in two steps:

1. The order is sent with a stop computed from the current price, so the platform accepts it.
2. When the fill arrives, the stop is moved to 3 x ATR from the actual fill price, rounded to 0.1 pip, the step the tester accepts.

### Costs

- **Slippage:** at most 5 pips per order.
- **Commission, Python engine:** 2 x 18 / 1,000,000 of notional per round trip, which is 0.0036%.
- **Commission, JForex:** the platform or tester charges its own.
- **Swaps** (overnight financing): the Python engine adds historical swaps from a table, counted for each rollover between entry and exit. In JForex, the platform charges them. Tester swaps use current rates, not historical ones.

## 7. Order of events at a bar

For one bar `i` in the Python engine:

1. Fill the pending exit at the open of bar `i`.
2. Fill the pending entry at the open of bar `i`.
3. Check the stop against bar `i`'s prices.
4. At the close of bar `i`, compute the averages, ATR, crossover and gap. Decide the next exit and entry.

## 8. A trade from entry to exit

1. At the close of a bar, SMA20 crosses above SMA50. It is the first long crossover after a counted short, so it counts.
2. For S2-0G, the gap is checked. If it is below 0.042, the strategy only closes any open short and stays flat.
3. At the open of the next bar, the strategy buys at the ask.
4. It sets the stop at the entry fill minus 3 x ATR(14).
5. While the trade is open, nothing else happens, unless the bid trades below the stop (exit at the stop) or SMA20 crosses back below SMA50.
6. On that counted short crossover, at the close of the bar, the strategy sells at the open of the next bar. For S2-0G it opens a short only if the gap passes.

## 9. Caveats

- The signal uses only the bid close. The ask matters only for fills and for the short stop.
- ATR is calculated over at most the last 1,000 candles in JForex. The starting seed is then weighted about 1e-32, so it has no effect.
- The Python engine fills at the bar open and at the stop level. JForex fills at the first tick and at the stop order's 0.1 pip rounding. In the TOM-7 check this gave entry fills within 0.2 pip and stop exits within 0.4 pip.
