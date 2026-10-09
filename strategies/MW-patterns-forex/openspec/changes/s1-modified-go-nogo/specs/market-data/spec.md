## Purpose

Defines the price bars, costs and per-trade return that every part of the S1-modified study uses, so the Python engine and the Java reference read identical inputs and measure results in the same unit-free way.

## ADDED Requirements

### Requirement: Fifteen-minute bid/ask export

The study SHALL use 15-minute bid and ask bars for the eleven pairs EURUSD, USDJPY, GBPUSD, EURGBP, EURJPY, AUDUSD, NZDUSD, AUDJPY, NZDJPY, USDCAD and USDCHF, from 2013-07-01 00:00 New York time to the study end date, built from the JForex 1-minute bid and ask candle export (one CSV per pair and side, weekends and market closures skipped, zero-volume minutes kept) by summing each UTC 15-minute slot: first open, maximum high, minimum low, last close, summed volume. Each bar SHALL carry its open time in UTC, open, high, low, close and tick volume, separately for bid and ask. The source CSVs and the 15-minute files SHALL be listed with their sha256 in the data manifest, stored once and read by every later step; no later step SHALL fetch bars from another source.

#### Scenario: Complete export
- **WHEN** the export finishes
- **THEN** for each of the eleven pairs there is a bid series and an ask series covering 2013-07-01 to the end date, with identical bar open times on both sides

#### Scenario: Same candles as JForex history
- **WHEN** a month of the 15-minute bars is compared with JForex's own 15-minute history candles
- **THEN** every bar with volume is identical on both sides, and the history's other bars are weekend or zero-volume bars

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

### Requirement: Swap table from policy rates

The USDJPY spike (spec `reference-validation`, run sheet 2.3) showed that the JForex tester applies current swap rates to every year, so historical swaps SHALL be reconstructed, and the report SHALL state this:

- **Rates:** daily central-bank policy rates from the BIS dataset WS_CBPOL (one download, its sha256 in the data manifest), for USD (US), JPY (JP), EUR (XM), GBP (GB), AUD (AU), NZD (NZ), CAD (CA) and CHF (CH), the last published value carried forward over days without one. BIS reports no BoJ policy rate from 2013-04-04 to 2016-09-20; JPY SHALL be 0.05% until 2016-02-15 (midpoint of the BoJ's last 0–0.1% overnight guideline) and −0.10% from 2016-02-16 (the rate the BoJ charged on policy-rate balances), and BIS from 2016-09-21.
- **Markup:** for each pair, a swap probe in the JForex tester (hedging off, 1,000 units long and 1,000 units short, one month of cached ticks) SHALL record the tester's current adjustments. The pair's markup is m = −(L + S) / 2, with L and S the long and short adjustments per day of swap, annualised as pips × pip size ÷ price × 365. It is constant over the study.
- **Schedule:** one rollover per trading day. The number of swap days per rollover SHALL be 3 on the weekday on which the pair's probe shows a triple adjustment and 1 on other days; holiday extensions are not modelled. Rollover SHALL be taken at 17:00 New York time for every pair, NZDUSD and NZDJPY included: the probe shows the tester rolls the NZD pairs at 17:00 New York, so the directive's 19:00/18:00 GMT is not used (a logged deviation).
- **Adjustment:** for a pair BASE/QUOTE at rollover R with n swap days, the swap added to a trade's return is s_long = (r_BASE − r_QUOTE − m) / 100 × n / 365 for a long and s_short = (r_QUOTE − r_BASE − m) / 100 × n / 365 for a short, with the policy rates (per cent) in effect on R's New York date. The table SHALL store, per pair and rollover: time, swap days, long and short adjustments in pips (s × ref_bid ÷ pip size) and ref_bid, the bid close of the last 15-minute bar before R, so that the Trade return requirement gives back s.

#### Scenario: Multiple-day rollover
- **WHEN** a rollover falls on the pair's triple-swap weekday
- **THEN** the table records three days of swap for that rollover, not one day's

#### Scenario: NZD rollover time
- **WHEN** the table is built for NZDJPY
- **THEN** its rollover times are at 17:00 New York, like every other pair

#### Scenario: Japan's no-policy-rate period
- **WHEN** the table is built for a JPY pair on 2015-06-10
- **THEN** the JPY rate used is 0.05%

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
