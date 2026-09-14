# portfolio-aggregation

Stage 8. Mandatory for this study: two resolved escalation items couple the 60 combinations,
so they cannot be run independently and concatenated.

## ADDED Requirements

### Requirement: Run a two-pass architecture with sequential constraint application

The pipeline SHALL run Stages 2 through 7 per combination independently to produce
*candidate* trades (Pass 1, parallel across combinations), then merge every candidate entry
and exit into one chronologically ordered stream and walk it once (Pass 2, sequential),
maintaining open positions, aggregate risk, aggregate notional and shared portfolio equity.

Per-combination results are therefore **not** standalone and must never be presented as if
the sleeves had been run independently. Pass 2 can veto an entry that a sleeve's own state
machine considered legal.

#### Scenario: Candidate trades and traded trades differ

- **WHEN** Pass 2 completes
- **THEN** the traded set is a subset of the candidate set, and the difference is
  attributable row by row to a named binding constraint

#### Scenario: Pass 1 is independent across combinations

- **WHEN** Pass 1 runs
- **THEN** no combination's candidate trades depend on any other combination's output

### Requirement: Recompute position sizes against running shared equity in Pass 2

The pipeline SHALL size every entry in Pass 2 against portfolio equity as of that moment,
rather than reusing the size computed in Pass 1.

Under shared fixed-fractional equity (ESC-02) a skipped trade changes subsequent equity,
which changes subsequent sizes, which changes which later entries breach the cap. Reusing
Pass 1's sizes would break that feedback loop and simulate a different system.

#### Scenario: A skipped trade changes later sizes

- **WHEN** a candidate entry is skipped by a binding constraint
- **THEN** subsequent entries are sized against the equity path that excludes that trade,
  and their sizes differ from the Pass 1 candidates

#### Scenario: Equity compounds across the whole portfolio

- **WHEN** any trade closes
- **THEN** its net P&L updates one shared portfolio equity used by every subsequent entry
  across all 60 sleeves

### Requirement: Enforce the 5% aggregate risk cap by skipping and logging

The pipeline SHALL sum the risk-at-stop of all simultaneously open positions and SHALL
skip, never queue, any candidate entry that would take the aggregate above 5% of equity,
setting `portfolio_constraint_binding_flag` and recording the skip.

Queueing would be a different strategy. The cap permits at most 10 simultaneous
0.5%-risk positions.

#### Scenario: An entry breaching the cap is skipped, not deferred

- **WHEN** ten 0.5%-risk positions are open and an eleventh candidate entry arrives
- **THEN** the entry is skipped and logged, and it is not re-attempted on a later bar

#### Scenario: A forced binding produces exactly the expected skips

- **WHEN** a synthetic scenario is constructed to force the cap to bind on known entries
- **THEN** exactly those entries are skipped, each carrying the flag, and no others

#### Scenario: The cap is flat, not per currency factor

- **WHEN** eight of ten open slots are short-JPY positions
- **THEN** no additional constraint binds, because the per-currency sub-cap was explicitly
  declined; the concentration is reported as a diagnostic rather than prevented

### Requirement: Suppress cross-timeframe concurrency on the same instrument

The pipeline SHALL permit at most one open position per **instrument** across all five
timeframes, skipping and logging any candidate entry on an instrument that another
timeframe's sleeve currently holds.

This is the ESC-04 resolution. It makes the 60 sleeves share a single per-instrument
position slot, so they are neither independent nor exchangeable — a fact the statistical
reporting must state rather than leave implicit.

#### Scenario: A second timeframe cannot open the same instrument

- **WHEN** the EURUSD 1H sleeve holds a long and the EURUSD 5m sleeve produces an entry
  candidate
- **THEN** the 5m entry is skipped and logged with the cross-timeframe reason

#### Scenario: Opposing exposure on one instrument never occurs

- **WHEN** the merged open-position set is inspected at any point in the walk
- **THEN** no instrument appears twice, in either direction

#### Scenario: The slot frees on exit

- **WHEN** the holding sleeve's position exits
- **THEN** the instrument becomes available to any sleeve's next candidate entry, subject
  to the other constraints

### Requirement: Order the merged stream deterministically

The pipeline SHALL impose a total order on the merged candidate stream — fill timestamp
ascending, then coarser timeframe first (1D, 4H, 1H, 15m, 5m), then instrument
alphabetically — so that simultaneous candidates on one instrument resolve identically on
every run.

Suppression (ESC-04) makes ties consequential: two sleeves competing for one instrument
slot at the same timestamp must resolve the same way every time, or Acceptance Test #2
cannot pass. ESC-05 records that the direction of the rule is still open.

#### Scenario: Simultaneous candidates resolve identically across runs

- **WHEN** two sleeves on one instrument produce entry fills at the same timestamp, across
  two independent runs
- **THEN** the same sleeve wins the slot in both runs

#### Scenario: Tie counts are reported

- **WHEN** the diagnostics run
- **THEN** the number of exact-timestamp ties resolved by the rule is reported, so its
  materiality is visible rather than assumed small

### Requirement: Report binding and concentration diagnostics

The pipeline SHALL report, per combination and for the portfolio: the number and percentage
of candidate entries skipped by each constraint separately (5% aggregate cap, leverage cap,
cross-timeframe suppression), the distribution of concurrent open positions, the realised
return correlation among simultaneously open positions, and the cross-timeframe suppression
count per instrument.

A flat aggregate cap does not prevent concentration. The specification names this as the
most likely source of a drawdown larger than the per-trade risk budget suggests, and as the
first thing to revisit if that shows up out of sample.

#### Scenario: Each constraint's binding rate is separately attributable

- **WHEN** the binding diagnostics are rendered
- **THEN** aggregate-cap skips, leverage skips and cross-timeframe skips appear as distinct
  counts, not as one combined figure

#### Scenario: Correlation among simultaneous positions is reported

- **WHEN** two or more positions are open at once
- **THEN** the realised return correlation across those positions is computed and reported,
  so USD-bloc and JPY-bloc concentration is visible
