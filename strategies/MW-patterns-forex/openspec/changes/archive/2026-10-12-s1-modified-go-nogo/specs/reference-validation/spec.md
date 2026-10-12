## Purpose

Defines how the Python research engine is validated against an independent Java/JForex reference implementation, which preliminary checks gate the work, and the freeze that must precede the confirmatory run.

## ADDED Requirements

### Requirement: Java reference implementation

A Java strategy for the JForex tester SHALL implement S1-modified by the same specs (`market-data`, `swing-pattern-detection`, `trade-execution`), independently of the Python engine. It SHALL take its 15-minute bid and ask bars from the same candle source as the export and build its larger bars itself by the aggregation rule. It SHALL have a fill-mode parameter: `BARS` (default), in which it keeps its own trade ledger with the bars-only fill model and sends no orders, and `TICKS`, in which it sends market orders with stop-loss orders to the tester. It SHALL log every turning point, setup event (activation, signal, cancellation, discard) and trade (entry and exit bar, fill prices, exit reason, return).

#### Scenario: BARS mode sends no orders
- **WHEN** the reference runs in `BARS` mode
- **THEN** the tester reports zero orders, and every trade is in the reference's own log

### Requirement: Shared test vectors

A set of hand-built bar sequences with their expected turning points, setups and trades SHALL cover at least: confirmation on the extreme bar, equal highs, each of the four setups, a signal on the activation bar, each cancellation cause, a discarded setup, a same-bar reversal, a stop hit on a gap, a short's stop triggered by the spread, the time stop, and a trade held over a multiple-day rollover. Both implementations SHALL reproduce every expected result exactly.

#### Scenario: Vector fails
- **WHEN** either implementation produces a different turning point or trade on any vector
- **THEN** validation stops until the difference is fixed and the vector passes in both

### Requirement: Preliminary spikes

Before the full export and the engines are built, three checks SHALL be run on USDJPY and recorded:
- **Bars:** a one-month 15-minute export, compared with the bars the tester delivers to a strategy over the same month, with any difference explained.
- **Swaps:** the swap probe over one month in 2014 and one month in 2023; the tester uses historical rates if the long-minus-short adjustment is near zero in 2014 and clearly positive for USDJPY longs in 2023. Otherwise the fallback in spec `market-data` applies.
- **Commission:** one small `TICKS`-mode trade, whose tester commission (`getCommissionInUSD()`) SHALL equal 18 USD per million on each side of the USD volume, to the cent.

#### Scenario: Current rates only
- **WHEN** the 2014 and 2023 probe months give the same USDJPY adjustment
- **THEN** the swap source switches to policy-rate differentials plus a markup, recorded before the freeze

### Requirement: BARS-mode trade match on USDJPY

On a USDJPY validation sample, the Python engine and the Java reference in `BARS` mode SHALL agree trade by trade: the same trades in the same order, the same entry and exit bars and exit reasons, fill prices within 0.1 pip, and net returns within 1e-8. Their aggregated 1h, 4h and 1d bars SHALL also be identical over the whole USDJPY window. The sample SHALL contain at least one of each: a weekend gap, a rollover spread spike, an entry on the activation bar, a setup cancellation, a time-stop exit, and a stop hit on a gap. Python results SHALL be used for any decision only after this passes.

#### Scenario: Price mismatch
- **WHEN** one trade's exit fill differs by 0.3 pip between the two implementations
- **THEN** validation fails and the trade is investigated before any further run

#### Scenario: Edge case missing
- **WHEN** the sample contains no stop hit on a gap
- **THEN** the sample is extended by the rule in the design until it does

### Requirement: TICKS-mode run

The Java reference SHALL also run the validation sample in `TICKS` mode. The report SHALL state, per timeframe, the mean and spread of the difference in trade returns between `TICKS` and `BARS` mode, and the commission check against `getCommissionInUSD()` with USD P&L to the cent. This run SHALL not enter the GO decision.

#### Scenario: Fill gap reported
- **WHEN** the TICKS-mode run finishes
- **THEN** the report shows the per-trade return difference against BARS mode for each timeframe in the sample

### Requirement: Freeze before the confirmatory run

Before any strategy result exists on the ten pooled pairs, a freeze SHALL be recorded: the end date, and one git commit containing the directive, these specs, the Python engine, the swap table, the validation evidence and the data-quality reports. The confirmatory run SHALL record that commit hash in every output, and SHALL refuse to run from a working tree with uncommitted changes to the engine. Any change after the freeze SHALL be logged in a deviations file with its reason and its effect, and the report SHALL list every deviation.

#### Scenario: Dirty tree
- **WHEN** the confirmatory run is started with an uncommitted change in the engine
- **THEN** it stops before reading any pooled pair's bars

#### Scenario: Pre-freeze access
- **WHEN** a pooled pair's bars are read before the freeze
- **THEN** only the data-quality checks and the swap probe have read them, and no strategy run has
