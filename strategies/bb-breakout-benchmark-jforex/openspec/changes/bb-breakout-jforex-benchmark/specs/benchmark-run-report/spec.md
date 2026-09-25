## Purpose

Defines what each backtest run must report and assert so that the collated benchmark can be trusted. Its job is to make the failure modes that leave an equity curve looking plausible visible instead, and to record the conditions under which a run was produced.

## ADDED Requirements

### Requirement: Per-run summary

Each run SHALL emit, once, a summary identifying the run and describing its outcome. The summary SHALL state the instrument, the timeframe, the starting and ending equity, the number of signals produced, the number of positions actually opened, and the split of closed positions by exit cause, separated into middle-band exits and stop-loss exits.

The summary SHALL be emitted in a form that can be transcribed into the collated results table without re-deriving any value by hand.

#### Scenario: Run identifies itself

- **WHEN** a run completes
- **THEN** its summary names the instrument and timeframe, so a report collected from the tester cannot be attributed to the wrong cell of the benchmark

#### Scenario: Signals produced versus positions opened

- **WHEN** entry signals were suppressed by the warm-up gate, by an already-open position, or by the same-bar reversal rule
- **THEN** the summary reports both the number of signals produced and the smaller number of positions opened, so the gap is visible rather than assumed to be zero

#### Scenario: Exit cause is attributed

- **WHEN** positions have closed by a mix of middle-band exits and stop-loss exits
- **THEN** the summary reports the count of each, so a run carried entirely by its stop is distinguishable from one carried by its exit signal

### Requirement: Realized risk assertion

Each run SHALL check that the realized loss on every stop-loss exit equals 0.500% of the account equity recorded at that position's entry, within rounding tolerance, and SHALL report the check as passed or failed.

#### Scenario: Currency conversion error is caught

- **WHEN** the quote-to-account conversion is wrong for an instrument whose quote currency is not the account currency
- **THEN** the realized loss on its stopped positions departs from 0.500% of equity and the assertion fails

#### Scenario: Assertion passes on a correct run

- **WHEN** sizing, conversion and the stop anchor are all correct
- **THEN** every stop-loss exit lands at 0.500% of equity at entry within rounding, and the assertion passes

### Requirement: Order fill integrity assertion

Each run SHALL check that the size requested for every order equals the size actually filled, and SHALL report the check as passed or failed.

#### Scenario: Margin-truncated order is caught

- **WHEN** an order is reduced or rejected because its notional exceeds what the tester account permits
- **THEN** the requested size no longer matches the filled size and the assertion fails, rather than the run continuing as a quietly different strategy

#### Scenario: Largest positions are the ones at risk

- **WHEN** the run is on the fastest timeframe, where the stop distance is smallest and the position is therefore largest
- **THEN** this assertion is the one that detects a tester leverage setting too low for the benchmark

### Requirement: Skipped trade assertion

Each run SHALL report the number of signals that were not traded because the position size floored to zero, and SHALL assert that this count is zero.

#### Scenario: Minimum size never binds at the intended equity

- **WHEN** a run is executed at the intended starting equity
- **THEN** the skipped-trade count is zero and the assertion passes

#### Scenario: Skips are surfaced rather than hidden

- **WHEN** the count is non-zero
- **THEN** the run reports it and the assertion fails, because a run that silently dropped signals is not comparable to one that did not

### Requirement: Run comparability conditions

Each run SHALL record the conditions that must be held constant across the benchmark: the account currency, the starting equity, and the evaluated date range.

The benchmark SHALL be treated as valid only when all runs share the same account currency, the same starting equity of 100,000 USD, and the same date range. Where a condition is set outside the strategy and therefore cannot be enforced by it, the run SHALL record the value it observed so that a mismatch is detectable after the fact.

#### Scenario: Divergent starting equity invalidates comparison

- **WHEN** two runs are executed from different starting equity
- **THEN** their recorded values differ and the pair is not comparable, because risk is taken as a fraction of equity

#### Scenario: Date range is recorded, not enforced

- **WHEN** the date range is chosen in the tester interface rather than by the strategy
- **THEN** each run records the range it actually observed, so that an inconsistent range across the benchmark can be detected when the results are collated

#### Scenario: Warm-up consumed from the front of the range

- **WHEN** the first 120 bars of the chosen range are consumed by the warm-up gate
- **THEN** the evaluated span is shorter than the chosen range, and the run records both so the difference is not mistaken for a period of no signals
