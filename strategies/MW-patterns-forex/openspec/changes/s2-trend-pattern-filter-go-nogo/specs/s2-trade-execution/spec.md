## Purpose

Defines how S2-0, S2-A and S2-B find crossovers, apply the pattern filter, and open, manage and close positions under the bars-only fill model. All three versions use the same bars, fills and costs, so any difference between them comes from the filter alone.

## ADDED Requirements

### Requirement: Moving averages in integer points

The 20-bar and 50-bar simple moving averages SHALL use bid closes converted to integer points: the close × 1,000, rounded to the nearest integer, for JPY pairs, and the close × 100,000 for the others. With S20 and S50 the sums of the last 20 and 50 integer closes ending at bar t, "SMA20 above SMA50" at t SHALL mean 50 × S20 > 20 × S50, and "below" SHALL mean 50 × S20 < 20 × S50. Otherwise the averages are equal. The comparison is defined from the 50th bar of the data onwards.

#### Scenario: Exact tie
- **WHEN** 50 × S20 = 20 × S50 at bar t
- **THEN** the averages are equal at t, and bar t is not a crossover

### Requirement: Crossovers

A long crossover SHALL happen on bar t when SMA20 is above SMA50 at t and was not above it at t − 1 (below or equal). A short crossover SHALL happen on bar t when SMA20 is below SMA50 at t and was not below it at t − 1 (above or equal). Crossovers SHALL be tracked from the first bar where both bars t and t − 1 have a comparison, including the warm-up. A crossover SHALL count only if it points the opposite way from the previous counted crossover. The first crossover on the data counts. A crossover in the same direction as the previous counted one is a re-cross: it SHALL be written to the log and SHALL have no other effect. It closes no trade, opens no trade, and is not checked by the filter.

#### Scenario: Touch and re-cross
- **WHEN** a long crossover counts on bar 300, the averages are equal on bar 320, and SMA20 is above again on bar 321
- **THEN** bar 321 is a logged re-cross, any long opened from bar 300 stays open, and nothing is entered

#### Scenario: Re-cross after a stop-out
- **WHEN** a long from the crossover on bar 300 is stopped out on bar 310, and a long re-cross happens on bar 321
- **THEN** no trade opens on bar 322, and the version stays flat until the next counted (short) crossover

### Requirement: Filter window and filters

For a counted crossover on bar t, the filter window SHALL be bars t − 19 to t inclusive, in bars of the timeframe being tested. The three versions SHALL decide as follows, using the breakout list of spec `s2-pattern-signals`:
- **S2-0** SHALL accept every counted crossover.
- **S2-A** SHALL accept a crossover only if the window holds a breakout in the crossover's direction.
- **S2-B** SHALL reject a crossover only if the latest bar in the window that has a breakout has one in the opposite direction. With no breakout in the window, it SHALL accept.

#### Scenario: Window edges
- **WHEN** a long crossover is on bar 108, and the only long breakout is on bar 89
- **THEN** S2-A accepts it (89 = 108 − 19); with the breakout on bar 88 instead, S2-A rejects it

#### Scenario: Breakout on the crossover bar
- **WHEN** a long breakout and a long crossover are both on bar 108
- **THEN** S2-A accepts the crossover

#### Scenario: Veto by the latest breakout
- **WHEN** a long crossover is on bar 108, with a long breakout on bar 95 and a short breakout on bar 102
- **THEN** S2-B rejects it, and S2-A accepts it

### Requirement: Entry

An accepted crossover on bar t SHALL open a trade at the open of bar t + 1: a long at the ask open, a short at the bid open. A crossover on the last bar SHALL open nothing. A rejected crossover SHALL open nothing. A breakout after a rejected crossover SHALL not open a trade later.

#### Scenario: Accepted long
- **WHEN** S2-A accepts a long crossover on bar 108
- **THEN** the long fills at the ask open of bar 109

### Requirement: ATR and stop level

ATR(14) SHALL be Wilder's average true range on bid bars:
- the true range of bar i ≥ 1 is max(high − low, |high − close of i − 1|, |low − close of i − 1|);
- the first ATR, at bar 14, is the plain mean of the true ranges of bars 1 to 14;
- from then on, ATR(i) = (13 × ATR(i − 1) + TR(i)) ÷ 14.

The stop SHALL be fixed at entry from the ATR of the crossover bar t: entry fill − 3 × ATR(t) for a long, entry fill + 3 × ATR(t) for a short. It SHALL never move.

#### Scenario: Long stop
- **WHEN** a long fills at 110.250 and ATR on the crossover bar is 0.180
- **THEN** its stop is 110.250 − 0.540 = 109.710

### Requirement: Stop trigger and fill

A long's stop SHALL trigger on a bar whose bid low is strictly below the stop level, and SHALL fill at the bid, at the lower of the stop level and that bar's bid open. A short's stop SHALL trigger on a bar whose ask high is strictly above the stop level, and SHALL fill at the ask, at the higher of the stop level and that bar's ask open. The stop SHALL be active from the entry bar onwards. A stop fill SHALL be timestamped at the open time of the bar in which it triggers, as in the S1 change's spec `trade-execution`.

#### Scenario: Gap through the stop
- **WHEN** a long's stop is 109.710 and the next bar opens at a bid of 109.600
- **THEN** the trade exits at 109.600

#### Scenario: Spread triggers a short's stop
- **WHEN** a short's stop is 1.09600, a bar's bid high is 1.09580 and its ask high is 1.09610
- **THEN** the stop triggers and fills at the ask, at 1.09600 or the ask open, whichever is higher

### Requirement: Close and reverse at the opposite crossover

When a counted crossover happens on bar t, the steps SHALL be, in this order:
1. A trade still open in the other direction exits at the open of bar t + 1 (bid for a long, ask for a short), whatever the filter decides.
2. The filter decides on the new crossover.
3. If it accepts, the new trade opens at the same open of t + 1, right after the exit.
4. If it rejects, the version stays flat until the next counted crossover.

There SHALL be no take-profit and no time limit. If a trade's stop triggers inside bar t and a counted crossover happens at the close of t, both SHALL count: the stop fills inside bar t, and the crossover is handled by steps 2 to 4. Each version SHALL hold at most one trade per pair and timeframe. The three versions SHALL run independently of each other and of S1.

#### Scenario: Reverse
- **WHEN** S2-0 is long and a short crossover counts on bar 400
- **THEN** at the open of bar 401 the long closes at the bid, then a short opens at the bid

#### Scenario: Rejected crossover still closes the trade
- **WHEN** S2-A is long and a short crossover counts on bar 400 with no short breakout in bars 381 to 400
- **THEN** the long closes at the bid open of bar 401, and no short opens

#### Scenario: Stop and crossover on one bar
- **WHEN** S2-A's long is stopped inside bar 400, and a short crossover with a short breakout in its window counts at the close of bar 400
- **THEN** the long exits at its stop fill in bar 400, and a short opens at the bid open of bar 401

### Requirement: Study window and end of data

Indicators, breakouts and counted crossovers SHALL be computed from the first exported bar. A crossover SHALL open a trade only if its bar opens on or after 2014-01-01 00:00 New York time. Earlier crossovers still count for the alternation rule. The confirmatory window SHALL end at the last bar before 2026-09-30 17:00 New York. A trade still open at that last bar, or whose exit would fill at the open after it, SHALL be closed at that bar's close (bid for longs, ask for shorts), counted, and flagged as closed at end of data.

#### Scenario: Trend already running
- **WHEN** a long crossover counts in December 2013 and the next counted crossover is a short in January 2014
- **THEN** the first trade on the pair is that short (if the version accepts it), and no long is opened in January

#### Scenario: Open at the end
- **WHEN** S2-0 is short at the last bar of the window
- **THEN** the short closes at that bar's ask close and is flagged

### Requirement: Costs and returns

Fills, commission, swaps, the unit-free trade return and the daily marked-to-market series SHALL be exactly those of the S1 change's spec `market-data`, with the same bars, swap table and constant notional of 100,000 USD per trade.

#### Scenario: Same return formula
- **WHEN** an S2 long fills at 110.250, exits at 111.000 and is held through no rollover
- **THEN** its return is ln(111.000 / 110.250) − 0.000036
