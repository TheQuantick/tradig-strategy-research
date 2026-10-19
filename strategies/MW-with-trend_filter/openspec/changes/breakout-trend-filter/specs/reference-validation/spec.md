## Purpose

Defines the native JForex implementation of the strategy and how it validates the Python engine trade by trade, so that Python results are trusted only once an independent platform implementation agrees with them.

## ADDED Requirements

### Requirement: Native JForex strategy

A JForex strategy SHALL implement specs `market-data`, `swing-pattern-detection` and `trade-execution` independently of the Python engine, and SHALL meet these conditions:

- It is a single source module, with no imported helper modules of its own.
- It takes bars from the platform feed of the timeframe being tested, through `onBar`. It never builds larger bars from smaller ones.
- It uses the platform's built-in SMA and ATR indicators on bid bars, with flat bars filtered out. It codes σ, the turning-point detector and the setups itself.
- It skips bars with zero bid or ask volume, and logs weekday ones.
- It reads `gap_filter_enabled` and `min_gap` as configurable parameters. It does not calibrate.
- It runs unchanged both in the headless tester and in the JForex platform.

#### Scenario: Runs in both environments
- **WHEN** the same compiled strategy is started in the headless tester and in the JForex platform on USDJPY 1h
- **THEN** both runs start without code changes and produce the same event log for the same bars

### Requirement: Orders and bar-model ledger

The JForex strategy SHALL send real orders, so that it can trade in the platform:

- a market order at the bar after the decision;
- a stop-loss order at the setup's stop level, never trailed;
- a market close for the opposite-turning-point, time-stop and end-of-data exits.

The order amount SHALL be units / 1,000,000. Alongside the real orders, it SHALL keep a bar-model ledger that applies the fill rules of spec `trade-execution` to the bars it receives. It SHALL log every turning point, setup event (activation, breakout with its outcome, cancellation, discard) and trade, with both the bar-model fills and the real fills.

#### Scenario: Stop filled by the tester
- **WHEN** a long's stop is hit inside a bar during a tick run
- **THEN** the log shows the bar-model fill (the lower of the stop level and the bid open) and the tester's real fill

### Requirement: Shared test vectors

Hand-built bar sequences with their expected turning points, setups and trades SHALL cover at least:

- study 1's detector vectors, copied from `mw-s1-freeze`;
- a breakout accepted by the trend;
- a breakout rejected by the trend, and a later close beyond the same neckline that opens nothing;
- equal SMA20 and SMA50 at a breakout;
- a breakout rejected by the gap filter;
- a gap exactly equal to `min_gap`;
- a same-bar exit and opposite entry;
- a trade held over a triple-swap rollover.

The Python engine SHALL reproduce every expected result exactly.

#### Scenario: Vector fails
- **WHEN** the Python engine produces a different turning point or trade on any vector
- **THEN** no further run starts until the vector passes

### Requirement: Trade match on USDJPY

On a USDJPY validation sample covering 15m, 1h and 4h, with the gap filter both off and on, the Python engine and the JForex strategy SHALL agree trade by trade:

- the same breakouts, with the same outcomes;
- the same trades in the same order;
- the same signal, entry and exit bars, and the same exit reasons;
- bar-model fill prices within 0.1 pip;
- gross returns g within 1e-8.

Net returns SHALL NOT be compared. The tester applies current swap rates to every year, while the Python engine uses the reconstructed table.

The sample SHALL contain at least one each of:

- a weekend gap;
- a stop gapped through;
- an entry on the activation bar;
- a setup cancelled by a stop close;
- a setup expiry;
- a time stop;
- a trend-rejected breakout;
- a gap-rejected breakout.

Python results SHALL be used for a decision only after this passes.

#### Scenario: Price mismatch
- **WHEN** one trade's bar-model exit fill differs by 0.3 pip between the two implementations
- **THEN** validation fails and the trade is investigated before any further run

#### Scenario: Near-tie of the averages
- **WHEN** one breakout is accepted in one implementation and rejected in the other, and abs(SMA20 − SMA50) at that bar is below 1e-9 of price
- **THEN** the mismatch is logged as a rounding near-tie and does not fail validation; any other mismatch fails it

### Requirement: Tick-fill report

The validation sample SHALL also be run in the tester with real tick fills. The report SHALL state, per timeframe, the mean and spread of the difference between the real-fill gross return and the bar-model gross return, and the tester's swaps next to the reconstructed ones. This report SHALL NOT enter the decision.

#### Scenario: Fill gap reported
- **WHEN** the tick run finishes
- **THEN** the report shows the per-trade gross-return difference between real and bar-model fills for each timeframe in the sample
