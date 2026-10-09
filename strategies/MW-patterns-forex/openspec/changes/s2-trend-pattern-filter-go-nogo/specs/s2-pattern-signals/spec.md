## Purpose

Defines the pattern breakouts that S2's filter reads: where they come from (the frozen S1-modified engine, unchanged), what one entry in the list means, when a breakout may be used, and the checks that guard the list.

## ADDED Requirements

### Requirement: Breakout source

The breakouts SHALL come from the S1-modified engine as frozen at git tag `mw-s1-freeze`, run with no code or parameter change on the same bars as S2, from the first exported bar. The S1 change's specs `swing-pattern-detection` and `trade-execution` define that engine. A breakout is an S1 setup event of kind "signal": the first close strictly beyond the neckline of an active setup. This includes signals that S1 could not trade: those whose entry would fall before 2014-01-01 00:00 New York, and a signal on the last bar. S1's trades, stops, exits and returns SHALL play no part in S2.

#### Scenario: Warm-up breakout kept
- **WHEN** a double bottom breaks out in November 2013, so S1 records the signal but opens no trade
- **THEN** the breakout is in S2's list and can fall in an early filter window

#### Scenario: S1 code untouched
- **WHEN** the S2 freeze commit is compared with `mw-s1-freeze`
- **THEN** the S1 engine and detector files are identical

### Requirement: One entry per bar and direction

The breakout list SHALL hold at most one entry per bar, carrying the bar index, its close time and its direction (+1 for a double bottom or inverse head-and-shoulders, −1 for a double top or head-and-shoulders). Several signals on the same bar SHALL give a single entry. Such signals are a double bottom and an inverse head-and-shoulders completed by the same swing low, or a double top and a head-and-shoulders completed by the same swing high, and they share the same neckline and stop.

#### Scenario: Twin setups
- **WHEN** a double bottom signals on bar 500, and an inverse head-and-shoulders completed by the same swing low is discarded by S1 as "not_taken" on the same bar
- **THEN** the list has one long entry for bar 500

### Requirement: When a breakout can be used

A breakout SHALL belong to the bar whose close crossed the neckline. It SHALL be visible to S2 from that bar's close onwards, and never at an earlier bar.

#### Scenario: No look-ahead
- **WHEN** a breakout happens on bar 108 and a crossover on bar 107
- **THEN** the breakout plays no part in the filter decision for the crossover on bar 107

### Requirement: Guard assertions

Both implementations SHALL stop with an error if either of these ever fails, on any pair and timeframe:
- all breakouts on one bar point the same way;
- the S1 engine discarded no setup because a position was open (event "discard" with cause "position_open").

Both hold by construction. A new turning point cancels every live setup, so all live setups come from the same turning point. Turning points alternate, so the first turning point after an S1 entry always triggers that trade's exit. The assertions catch any future change that breaks this reasoning.

#### Scenario: Assertion trips
- **WHEN** a bar carries a long and a short breakout
- **THEN** the run stops with an error naming the pair, timeframe and bar, and writes no results
