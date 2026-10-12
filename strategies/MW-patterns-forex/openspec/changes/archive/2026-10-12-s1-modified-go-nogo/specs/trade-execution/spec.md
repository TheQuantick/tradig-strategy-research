## Purpose

Defines how S1-modified and the S3 benchmark open, manage and close positions under the bars-only fill model, so that both strategies are measured on the same bars, fills and costs.

## ADDED Requirements

### Requirement: Entry fill

An entry signal at the close of bar t SHALL fill at the open of bar t + 1: a long at the ask open, a short at the bid open. The stop level SHALL be the setup's stop level and SHALL stay fixed for the life of the trade.

#### Scenario: Long entry
- **WHEN** a double bottom gives its signal at the close of bar 120
- **THEN** the long fills at the ask open of bar 121, with the stop at P4

### Requirement: One position per pair

Each strategy SHALL hold at most one position per pair and timeframe. A setup that becomes active while a position is open and its exit has not been triggered SHALL be discarded; it SHALL not be kept for later. If two setups give an entry signal on the same bar, the one that became active first (by the same-bar order of spec `swing-pattern-detection` when they activated on the same bar) SHALL be taken and the other discarded.

#### Scenario: Setup during a trade
- **WHEN** a long is open and a new long setup becomes active at a bar where no exit is triggered
- **THEN** the setup is discarded and gives no signal later, even after the long closes

### Requirement: Stop

A long's stop SHALL trigger on a bar whose bid low is strictly below the stop level, and SHALL fill at the bid at the lower of the stop level and that bar's bid open. A short's stop SHALL trigger on a bar whose ask high is strictly above the stop level, and SHALL fill at the ask at the higher of the stop level and that bar's ask open. The stop SHALL be active from the entry bar onwards. If the stop triggers on a bar where another exit is also triggered, the stop SHALL take precedence. A stop fill SHALL be timestamped at the open time of the bar in which it triggers, for the rollover rule and the daily series.

#### Scenario: Gap through the stop
- **WHEN** a long's stop is 1.0812 and the next bar opens at a bid of 1.0790
- **THEN** the trade exits at 1.0790

#### Scenario: Spread triggers a short's stop
- **WHEN** a short's stop is 1.0960, a bar's bid high is 1.0958 and its ask high is 1.0961
- **THEN** the stop triggers and fills at the ask at 1.0960 or the ask open, whichever is higher

### Requirement: Other exits

A position SHALL also exit at the next bar's open (bid for longs, ask for shorts) after:
- the close of the first bar, from the entry bar onwards, on which an opposite turning point is confirmed (a swing high for longs, a swing low for shorts);
- the time stop: the position exits at the open of the bar 60 bars after the entry bar.

There SHALL be no take-profit. The value 60 is frozen and counted in bars of the timeframe.

#### Scenario: Opposite swing
- **WHEN** a long is open and a swing high is confirmed at the close of bar 150
- **THEN** the long exits at the bid open of bar 151

#### Scenario: Time stop
- **WHEN** a long enters at the open of bar 200 and no other exit triggers
- **THEN** it exits at the bid open of bar 260

### Requirement: Same-bar exit and new setup

A position whose exit is triggered on bar t (an opposite turning point confirmed at the close of t, the time stop due at the open of t + 1, or a stop hit inside t) SHALL count as closed for setup purposes at bar t. A setup that becomes active on bar t SHALL then be kept. If that setup also gives an entry signal on bar t, the exit and the new entry SHALL both fill at the open of bar t + 1, the exit first.

#### Scenario: Reversal on the same bar
- **WHEN** a long is open, and at the close of bar 300 a swing high is confirmed that completes a double top whose bar also closes below the neckline
- **THEN** the long exits and the short enters, both at the open of bar 301, the long first

### Requirement: Study window

The detector SHALL run from the first exported bar. No entry SHALL fill before 2014-01-01 00:00 New York time. A trade belongs to the study window if its entry fills on or after that time. An entry signal whose fill would fall before that time opens no trade and consumes its setup. A position still open at the last bar of the end date, or whose exit would fill at the open after the last bar, SHALL be closed at that bar's close (bid for longs, ask for shorts), counted, and flagged as closed at end of data.

#### Scenario: Warm-up signal
- **WHEN** a setup gives an entry signal in November 2013
- **THEN** no trade is opened

#### Scenario: Open at the end
- **WHEN** a short is still open at the last bar of the end date
- **THEN** it is closed at that bar's ask close and flagged

### Requirement: S3 benchmark

S3 (always-in swing following) SHALL use the same bars, turning points, fill model and costs as S1-modified. At the close of each bar on which a turning point is confirmed, from 2014-01-01 onwards, S3 SHALL target long after a swing low and short after a swing high, filling at the next open and reversing any open position (the exit first). S3 SHALL have no stop, no time stop and no take-profit. Its first position SHALL be at the first turning point whose confirmation bar opens on or after 2014-01-01 00:00 New York. Each reversal SHALL count as one closed trade and one new trade.

#### Scenario: Reversal
- **WHEN** S3 is long and a swing high is confirmed at the close of bar 400
- **THEN** at the open of bar 401 the long closes at the bid and a short opens at the bid, each charged commission
