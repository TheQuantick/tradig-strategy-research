## Purpose

Defines the price bars, swaps and per-trade return used throughout this study, so that the Python engine and the native JForex strategy read the same bars and measure results in the same unit-free way.

## ADDED Requirements

### Requirement: Per-timeframe bid/ask export

The study SHALL use bid and ask bars exported from JForex separately for each timeframe (15m, 1h and 4h) for the eleven pairs EURUSD, USDJPY, GBPUSD, AUDUSD, NZDUSD, USDCAD, USDCHF, EURGBP, EURJPY, AUDJPY and NZDJPY, from 2013-07-01T00:00Z to 2026-09-30T23:59Z. Larger timeframes SHALL NOT be built from smaller ones. Each bar SHALL carry its open time in UTC milliseconds, plus open, high, low, close and tick volume, for bid and ask separately. The JForex daily-candle offset setting used for the export SHALL be recorded in the data manifest, together with the sha256 of every source and converted file. No later step SHALL read bars from any other source.

#### Scenario: Complete export
- **WHEN** the export finishes
- **THEN** each pair has a bid and an ask series for each of 15m, 1h and 4h, covering 2013-07-01 to 2026-09-30, with identical bar open times on both sides

#### Scenario: Other bar sources rejected
- **WHEN** a run is configured with bars not listed in the data manifest (for example study 1's 15-minute files or bars aggregated from them)
- **THEN** the run stops with a message naming the bar source

### Requirement: Data-quality checks

Before any strategy run on a pair and timeframe, its exported bars SHALL pass these checks:

- open times strictly increasing, with no duplicates;
- on each side, high ≥ max(open, close) and low ≤ min(open, close);
- ask close ≥ bid close on every bar;
- no gap between valid bars longer than 4 hours outside weekends and the holidays listed in the check report.

A failed check SHALL block every run on that pair and timeframe until it is resolved and recorded. These checks SHALL report only data properties, never strategy results.

#### Scenario: Crossed quotes
- **WHEN** a bar has an ask close below its bid close
- **THEN** the check fails, names the pair, timeframe and bar time, and no strategy run starts on that pair and timeframe

### Requirement: Bar validity

A bar SHALL be valid only if both its bid volume and its ask volume are greater than 0. Invalid bars SHALL be dropped from both sides before any indicator, turning point or bar count is computed. All bar counts in the study (σ window, SMA and ATR lengths, setup expiry and time stop) SHALL count valid bars only. The run log SHALL report every weekday invalid bar (one that does not fall between Friday 17:00 and Sunday 17:00 America/New_York) with its time, so that missing data is never silently dropped.

#### Scenario: Weekend flat bar
- **WHEN** a 1h bar on a Saturday has zero bid and ask volume
- **THEN** it is not in the series and is not reported

#### Scenario: Weekday bar with no ticks
- **WHEN** a 15m bar on a Wednesday has zero volume
- **THEN** it is dropped, and the run log lists its time

### Requirement: Swap table and rollover clock

Swaps SHALL come from study 1's reconstructed swap table (BIS policy-rate differentials plus a per-pair markup measured in the JForex tester), copied unchanged from the `mw-s1-freeze` tag, with its sha256 in the data manifest. Rollovers SHALL stay on the 17:00 America/New_York clock for every pair, even though bars are stamped in UTC. A trade SHALL be held through a rollover at time R when entry fill time < R ≤ exit fill time. Triple-swap days SHALL follow the table.

#### Scenario: Rollover on UTC bars
- **WHEN** a long enters at the open of a 1h bar at 20:00 UTC and exits at the open of a bar at 23:00 UTC on a day when 17:00 New York is 21:00 UTC
- **THEN** the trade pays exactly one rollover

#### Scenario: Entry at the rollover time
- **WHEN** a trade's entry fill time equals a rollover time
- **THEN** it does not pay that rollover

### Requirement: Trade return

Every trade SHALL be measured by its unit-free net return:

`r = g − 0.000036 + Σ s`, with gross return `g = dir × ln(exit fill / entry fill)`

where `dir` is +1 for long and −1 for short, and 0.000036 is the round-trip commission (18 USD per million on each side). Each `s` is a swap adjustment for a rollover the trade is held through, equal to the table's adjustment in pips × pip size ÷ the table's reference bid for that rollover. It is positive for a credit and negative for a debit. No currency conversion SHALL enter `r`.

#### Scenario: Long trade, no rollover
- **WHEN** a long fills at 1.08000 and exits at 1.08540 before the next rollover
- **THEN** r = ln(1.08540 / 1.08000) − 0.000036

### Requirement: Position size

Each trade SHALL have a constant notional of USD 100,000. Units SHALL be ⌊100,000 / V / 1,000⌋ × 1,000, always rounded down, where V is the USD value of one unit of the base currency at the signal bar:

- 1 for USD-base pairs;
- otherwise the bid close of EURUSD, GBPUSD, AUDUSD or NZDUSD at the signal bar's open time, or the last valid bid close before it if that pair has no valid bar then.

Size SHALL affect only the illustrative USD P&L, never `r`.

#### Scenario: EUR-base pair
- **WHEN** a EURGBP signal bar has a EURUSD bid close of 1.0850
- **THEN** the trade size is 92,000 units
