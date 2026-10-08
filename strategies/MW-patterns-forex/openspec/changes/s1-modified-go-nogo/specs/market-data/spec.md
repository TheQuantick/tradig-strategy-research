## Purpose

Defines the price bars, costs and per-trade return that every part of the S1-modified study uses, so the Python engine and the Java reference read identical inputs and measure results in the same unit-free way.

## ADDED Requirements

### Requirement: Fifteen-minute bid/ask export

The study SHALL use 15-minute bid and ask bars exported from JForex for the eleven pairs EURUSD, USDJPY, GBPUSD, EURGBP, EURJPY, AUDUSD, NZDUSD, AUDJPY, NZDJPY, USDCAD and USDCHF, from 2013-07-01 00:00 New York time to the study end date. Each bar SHALL carry its open time in UTC, open, high, low, close and tick volume, separately for bid and ask. The export SHALL be stored once and read by every later step; no later step SHALL fetch bars from another source.

#### Scenario: Complete export
- **WHEN** the export finishes
- **THEN** for each of the eleven pairs there is a bid series and an ask series covering 2013-07-01 to the end date, with identical bar open times on both sides

#### Scenario: Other bar sources rejected
- **WHEN** a run is configured with bars that do not come from this export (for example the older files in `data/raw/`)
- **THEN** the run stops with a message naming the bar source

### Requirement: Data-quality checks

Before any strategy run on a pair, its exported bars SHALL pass these checks: open times strictly increasing with no duplicates; high ≥ max(open, close) and low ≤ min(open, close) on each side; ask close ≥ bid close on every bar; and no gap longer than 4 hours outside weekends and the holidays listed in the check report. A failed check SHALL stop every run on that pair until it is resolved and recorded. These checks SHALL report only data properties, never strategy results.

#### Scenario: Crossed quotes
- **WHEN** a bar has an ask close below its bid close
- **THEN** the check fails, names the pair and bar time, and no strategy run starts on that pair

#### Scenario: Mid-week gap
- **WHEN** a pair has no bars for 6 hours on a Wednesday
- **THEN** the check report lists the gap, and the pair is blocked until the gap is explained in the report

### Requirement: Bar filtering

Fifteen-minute bars whose open time falls between Friday 17:00 and Sunday 17:00 America/New_York SHALL be dropped. Fifteen-minute bars with zero tick volume SHALL be dropped. Filtering SHALL happen before aggregation and SHALL be applied identically to bid and ask, keeping a bar only if it survives on both sides.

#### Scenario: Weekend bar
- **WHEN** a 15-minute bar opens on Saturday 10:00 New York time
- **THEN** it is not in any series

#### Scenario: Holiday flat bar
- **WHEN** a 15-minute bar on 25 December has zero tick volume
- **THEN** it is dropped, and the aggregated bar containing that time is built from the remaining 15-minute bars

### Requirement: Aggregation anchored at 17:00 New York

1h, 4h and 1d bars SHALL be built from the filtered 15-minute bars, separately for bid and ask: open of the first 15-minute bar, maximum high, minimum low, close of the last 15-minute bar, sum of volumes. Bar boundaries SHALL be computed in America/New_York local time using the time-zone database: 1h bars on each whole hour; 4h bars starting at 17:00, 21:00, 01:00, 05:00, 09:00 and 13:00; 1d bars from 17:00 to 17:00. An aggregated bar's timestamp SHALL be its boundary start. An aggregated bar with no surviving 15-minute bars SHALL not exist. The 15m timeframe SHALL use the filtered 15-minute bars directly.

#### Scenario: Six 4h bars per day
- **WHEN** a normal Tuesday is aggregated to 4h
- **THEN** there are six bars, starting at 17:00, 21:00, 01:00, 05:00, 09:00 and 13:00 New York time

#### Scenario: Daylight-saving change
- **WHEN** a trading day contains a daylight-saving change in New York
- **THEN** bar boundaries stay at the listed New York local times, and the bar spanning the change is one hour shorter or longer

#### Scenario: Sunday open
- **WHEN** the market opens on Sunday at 17:00 New York time
- **THEN** the first 4h bar of the week starts at 17:00 and covers four hours, with no short stub bar

### Requirement: Swap table from the JForex tester

Historical swaps SHALL come from a swap probe run in the JForex tester with hedging off: for each pair, one run holding 1,000 units long and a separate run holding 1,000 units short, from 2013-07-01 to the end date. Each probe SHALL record, for every rollover, the adjustment in pips for its side, including rollovers that apply more than one day's swap. The resulting table (pair, rollover time, long pips, short pips) SHALL be the only swap source. Rollover SHALL be taken at 17:00 New York time for all pairs except NZDUSD and NZDJPY, whose rollover is at 19:00 GMT in summer and 18:00 GMT in winter.

If the USDJPY spike shows that the tester does not apply historical rates (spec `reference-validation`), swaps SHALL instead be computed from central-bank policy-rate differentials plus a fixed markup recorded before the freeze, and the report SHALL state this.

#### Scenario: Multiple-day rollover
- **WHEN** a rollover applies three days of swap
- **THEN** the table records the full adjustment for that rollover, not one day's

#### Scenario: NZD rollover time
- **WHEN** the table is built for NZDJPY
- **THEN** its rollover times are at 19:00 GMT in summer and 18:00 GMT in winter

### Requirement: Trade return

Every trade SHALL be measured by its unit-free net return:

`r = dir × ln(exit fill / entry fill) − c + Σ s`

where `dir` is +1 for long and −1 for short; `c` = 2 × 18 / 1,000,000 = 0.000036 (Dukascopy commission of 18 USD per million on each side); and each `s` is a swap adjustment for a rollover the trade is held through, equal to the adjustment in pips × pip size ÷ the bid close of the last 15-minute bar before that rollover, positive for a credit and negative for a debit. A trade is held through a rollover at time R when entry fill time < R ≤ exit fill time. No currency conversion SHALL enter the return. USD amounts, at a constant notional of 100,000 USD per trade, SHALL be illustrative only.

#### Scenario: Long trade, no rollover
- **WHEN** a long fills at 1.08000 and exits at 1.08540 within the same trading day
- **THEN** r = ln(1.08540 / 1.08000) − 0.000036

#### Scenario: Exit at the rollover time
- **WHEN** a trade enters at Monday 17:00 New York and exits at Tuesday 17:00 New York
- **THEN** it pays exactly one rollover, Tuesday's

#### Scenario: Entry at the rollover time
- **WHEN** a trade enters at Monday 17:00 New York, the moment of Monday's rollover
- **THEN** it does not pay Monday's rollover

### Requirement: Daily marked-to-market series

For the Sharpe ratio and the bootstrap, each strategy SHALL produce, per pair, a daily return series over all trading days (the 17:00-to-17:00 New York days that have bars). On a day a position is held, the return SHALL be `dir × ln(mark_end / mark_start)`, where marks are the bid close for longs and the ask close for shorts at each 17:00 New York close, replaced by the entry fill on the entry day and the exit fill on the exit day. Commission SHALL be charged half (0.000018) on the entry day and half on the exit day, and each swap on the day its rollover falls. On a day with no position the return SHALL be 0. Summed over a trade's days, the daily returns SHALL equal the trade return.

#### Scenario: Daily returns add up to the trade return
- **WHEN** a trade is held over five trading days
- **THEN** the sum of its five daily returns equals its trade return to within 1e-12

#### Scenario: Flat day
- **WHEN** a strategy holds no position on a pair for a whole trading day
- **THEN** that pair's daily return for the day is 0
