# Mode 3 Rules: MwStudy3Strategy

Source: `strategies/MW-patterns-forex/java/jforex/MwStudy3Strategy.java` (Study 3, directive-s3 v1).

## What the strategy is

It is a trend-following strategy on USDJPY, on 1-hour candles. It looks at two simple moving averages (SMA, the plain average of the last N closes) of the bid close:

- a fast one over 20 bars, SMA20
- a slow one over 50 bars, SMA50

When the fast average crosses the slow one, the trend has probably changed, so the strategy flips its position to follow the new direction.

There are two versions. They share every rule except one filter:

- **S2-0** takes every counted crossover.
- **S2-0G** skips a crossover when the two averages are still too close together (the "gap filter", described below).

All numbers below are the constants in the code.

| Item | Value |
|---|---|
| Instrument | USDJPY |
| Candle size | 1 hour |
| Fast average | SMA(20) of the bid close |
| Slow average | SMA(50) of the bid close |
| ATR period | 14 |
| Stop distance | 3 x ATR(14) |
| Gap cutoff (S2-0G) | 0.042 |
| Notional per trade | 100,000 USD |

ATR(14) is Wilder's average true range of the bid bars, a measure of how much price normally moves per bar.

## Which candles are used

The strategy builds no candles of its own. It uses JForex's 1-hour bid and ask candles, and it drops a candle when:

- it opens in the weekend, meaning from Friday 17:00 to Sunday 17:00 New York time, or
- the bid or the ask side has zero volume.

SMA20, SMA50 and ATR(14) are JForex's built-in indicators, fed with the kept candles. The indicators use the bid prices. The ask prices are used only for fills.

## Entry signals

Everything in this section is decided at the close of a 1-hour bar.

### 1. The trend sign

At each bar's close the strategy compares the two averages:

- SMA20 above SMA50: sign is +1 (uptrend)
- SMA20 below SMA50: sign is -1 (downtrend)
- exactly equal: sign is 0

The sign exists only once 50 bars are available. Crossovers can be detected from the bar after that.

### 2. A crossover

A crossover is a change of sign between the previous bar and this one:

- **Long crossover:** the sign is +1 now and was 0 or -1 on the previous bar.
- **Short crossover:** the sign is -1 now and was 0 or +1 on the previous bar.

### 3. A counted crossover

A crossover is counted only if it points the other way from the last counted one. The very first crossover is always counted.

This matters when the averages wobble around each other. Two long crossovers in a row, with no short one counted between them, give only one counted signal.

The "last counted" direction is updated at every counted crossover, including the ones that end up not being traded.

### 4. The MA gap (S2-0G only)

For a counted crossover, the strategy measures how far apart the averages are, in units of normal price movement:

```
gap = |SMA20 - SMA50| / ATR(14)
```

S2-0G takes the crossover only if `gap >= 0.042`. A smaller gap means the averages are still almost touching, which the study treats as a weak signal. S2-0 does not look at the gap.

### 5. Other reasons an entry is blocked

Even if the version accepts the crossover, no position is opened when:

- the crossover bar is before the study start (default 2014-01-01 00:00 New York time), so the warm-up period never trades, or
- ATR is not available yet, so no stop can be set.

### 6. What the entry is

If nothing blocks it, the strategy goes in the direction of the crossover, at the next bar's open:

- long: buy at the ask
- short: sell at the bid

## Exit signals

A trade ends in one of three ways.

### 1. The opposite counted crossover

This is the normal exit. At a counted crossover the strategy closes any open position at the next bar's open (a long sells at the bid, a short buys at the ask). The exit is sent before the new entry.

One detail is easy to miss: the exit happens on every counted crossover, even when the entry is then blocked. So if S2-0G skips a crossover because the gap is too small, the old position is still closed, and the strategy stays flat until the next counted crossover that passes.

### 2. The stop

Each trade has a fixed stop at 3 x ATR(14) from the entry fill. The ATR is the value from the crossover bar.

```
long stop  = entry fill - 3 x ATR
short stop = entry fill + 3 x ATR
```

- A long's stop triggers when the bid trades strictly below the stop.
- A short's stop triggers when the ask trades strictly above the stop.
- If the market gaps past the stop, the fill is at the open price of that bar, not at the stop.

In BARS mode (see below) these tests are made on the candles: a long is stopped if the bid low is below the stop, and fills at the lower of the stop and the bar's open. A short is stopped if the ask high is above the stop, and fills at the higher of the stop and the ask open.

### 3. End of the run

- At the end of the data in BARS mode, an open position is closed at the last bar's close (bid for a long, ask for a short).
- In TICKS mode, if `closeOnStop` is on (the default), the open position is closed when the strategy stops.

## Position management

### One position at a time

The strategy holds at most one position. It is always a full reversal: close the old position, then open the new one. It never adds to a position, scales out or pyramids.

### Size

The size is a fixed notional of 100,000 USD per trade. USDJPY has USD as its base currency, so this is 100,000 units. For other pairs the units would be notional divided by price. The size is rounded to the nearest 1,000 units, with a minimum of 1,000. It does not change with equity, volatility or past results.

### The stop never moves

The stop is set once and is never trailed or tightened. It is the only risk control besides the opposite crossover.

In TICKS mode, the stop is set in two steps:

1. The order is sent with a stop computed from the current price, so the platform accepts it.
2. When the fill arrives, the stop is moved to 3 x ATR from the actual fill price. It is rounded to 0.1 pip, the price step the tester accepts.

If the stop would already be on the wrong side of the market when the order is about to go out, the entry is skipped and logged as `stop_beyond_price`. An entry is also skipped, logged as `position_open`, if a position is somehow still open at that moment.

### Costs

- Maximum slippage is 5 pips per order.
- In BARS mode the commission is 2 x 18 / 1,000,000 of notional per round trip (0.0036%), and historical swaps (overnight financing) can be added from a CSV table.
- In TICKS mode the platform or tester charges its own commission and swaps.

## The two fill modes

The signals are the same in both modes. Only the way trades are filled differs.

### BARS mode

- No orders are sent. Fills are simulated on the candles.
- Entry and exit fill at the next candle's open.
- The stop is checked on the candles. On the entry bar, the stop is checked after the entry fill, so a trade can be stopped out on its first bar.
- All candles are read from history in `onStart`, from the warm-up start to `barsEndNy`.
- It exists for the Python vs Java comparison. In the tester, the window must start after `barsEndNy`.

### TICKS mode

- Real orders go to the platform. This is the mode for manual runs and tester runs with tick-by-tick fills.
- When a bar closes, the exit and entry orders are kept. They are sent at the first tick at or after the bar's end, and never in the weekend. The exit goes first, then the entry.
- The warm-up replays the candles before the first live bar so that the averages and ATR are ready.

## Order of events at a bar

For one bar `i`, in BARS mode:

1. Fill the pending exit at the open of bar `i`.
2. Fill the pending entry at the open of bar `i`.
3. Check the stop against bar `i`'s prices.
4. At the close of bar `i`, compute the averages, ATR, crossover and gap, and decide the next exit and entry.

## Start-up self-check

If `vectorDir` is set, `onStart` first runs the shared test vectors through the same rules and the same JForex indicators, for both versions. It stops the run if any vector fails. Manual runs leave it empty.

## Caveats

- The signal uses only the bid close. The ask side matters only for fills and for the short stop.
- Because the first crossover is always counted and later ones must alternate, a skipped S2-0G crossover still uses up its turn. The next crossover has to point the other way to be counted.
- The study rules use no take-profit, no trailing stop and no time exit. A trade can stay open for weeks if no counted crossover appears.
- ATR is calculated over at most the last 1,000 candles. The starting seed is then weighted about 1e-32, so it has no effect.
