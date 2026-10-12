## Purpose

Defines how the Python S2 engine is checked against an independent Java/JForex implementation and against the frozen S1 outputs, and the freeze that must come before any S2 run on the ten pooled pairs.

## ADDED Requirements

### Requirement: Java reference for S2

A Java strategy for the JForex tester SHALL implement S2-0, S2-A and S2-B from the S2 specs and the S1 change's specs `market-data` and `swing-pattern-detection`, independently of the Python S2 code. It SHALL read the same 15-minute candles, build its larger bars itself, and produce the breakout list itself. It SHALL have a fill-mode parameter:
- `BARS` (default): it keeps its own ledger under the bars-only fill model and sends no orders;
- `TICKS`: it sends market orders at the next open, with stop-loss orders at the stop level.

It SHALL log, in a format shared with the Python engine:
- every breakout (bar, direction);
- every crossover, marked counted or re-cross, with each version's filter decision;
- every trade of each version: entry and exit bars, fill prices, stop level, exit reason and return.

#### Scenario: BARS mode sends no orders
- **WHEN** the reference runs in `BARS` mode
- **THEN** the tester reports zero orders, and every trade is in the reference's own log

### Requirement: Breakout list matches the frozen S1 run

On USDJPY, for 15m, 1h, 4h and 1d over the whole data window, the Python S2 breakout list SHALL equal the "signal" events of the frozen S1-modified engine, reduced to one entry per bar and direction. The S1 event log SHALL contain no "discard" with cause "position_open".

#### Scenario: Extra breakout
- **WHEN** the S2 list holds a breakout on a bar with no S1 signal
- **THEN** validation fails, and the difference is investigated before any further run

### Requirement: Shared test vectors

A set of hand-built bar sequences with their expected breakouts, crossovers, filter decisions and trades SHALL cover at least:
- an exact SMA tie, and a cross out of a tie;
- a same-direction re-cross while a trade is open, and one after a stop-out;
- a breakout on the crossover bar, one exactly 19 bars before (inside the window), and one exactly 20 bars before (outside);
- an S2-B veto by the latest breakout despite an earlier same-direction one, and an S2-B accept with no breakout;
- close and reverse at the same open;
- a rejected crossover that still closes the open trade;
- a stop and a counted crossover on the same bar;
- a stop hit on a gap, and a short's stop triggered by the spread;
- the ATR seed (first ATR at bar 14) and one later Wilder step;
- a crossover before 2014-01-01 that opens nothing but sets the alternation;
- a trade closed at end of data.

The expected values SHALL be derived by hand from the specs, not from either implementation. Both implementations SHALL reproduce every expected result exactly.

#### Scenario: Vector fails
- **WHEN** either implementation gives a different crossover, filter decision or trade on any vector
- **THEN** validation stops until the difference is fixed and the vector passes in both

### Requirement: BARS-mode match on USDJPY

On USDJPY 15m, 1h and 4h, 2015-01-01 to 2020-12-31, the Python engine and the Java reference in `BARS` mode SHALL agree, for all three versions, on:
- the same breakouts;
- the same counted crossovers and re-crosses;
- the same filter decisions;
- the same trades in the same order, with the same entry and exit bars and exit reasons;
- fill prices within 0.1 pip, and each trade's net return within 1e-8.

The sample SHALL contain at least one of each of these:
- a weekend gap;
- a rollover spread spike;
- a stop hit on a gap;
- a close and reverse at the same open;
- a stop and a counted crossover on the same bar;
- a rejected crossover that closes the open trade;
- a breakout on the crossover bar;
- a breakout exactly 19 bars and one exactly 20 bars before a crossover.

If one is missing, the sample SHALL be extended one calendar year earlier at a time until all are present. A same-direction re-cross missing from the sample SHALL be covered by its test vector instead. Python results SHALL be used for any decision only after this match passes.

#### Scenario: Filter decision mismatch
- **WHEN** Python accepts and Java rejects the same S2-A crossover
- **THEN** validation fails and the crossover is investigated before any further run

#### Scenario: Edge case missing
- **WHEN** the 2015-2020 sample contains no stop hit on a gap
- **THEN** 2014 is added, then 2013 if still needed

### Requirement: TICKS-mode run

The Java reference SHALL also run the sample in `TICKS` mode on 4h and 1h. The report SHALL state, per timeframe, the mean and spread of the per-trade return difference between `TICKS` and `BARS` mode. This run SHALL not enter the decision.

#### Scenario: Fill gap reported
- **WHEN** the TICKS-mode run finishes
- **THEN** the report shows the per-trade return difference against BARS mode for 4h and 1h

### Requirement: Freeze before the confirmatory run

Before any S2 result exists on the ten pooled pairs, a freeze SHALL be recorded: one git commit, tagged `mw-s2-freeze`, containing the S2 directive, these specs, the S2 engine and analysis code, the test vectors and the validation evidence, with the end date 2026-09-30 recorded in the run sheet. Until then, only USDJPY may be run with S2 code. The confirmatory run SHALL record the freeze commit hash in every output, and SHALL refuse to run from a working tree with uncommitted changes to the engine or analysis code. Any change after the freeze SHALL be logged in a deviations file with its reason and effect, and the report SHALL list every deviation.

#### Scenario: Dirty tree
- **WHEN** the confirmatory run is started with an uncommitted change in the S2 engine
- **THEN** it stops before reading any pooled pair's bars

#### Scenario: Pre-freeze run attempted
- **WHEN** S2 code is pointed at EURUSD before the tag exists
- **THEN** it refuses to run
