# position-management

Stage 5. Under this specification the stage is a deliberate no-op with assertions attached.
That is the requirement, not a gap in the implementation.

## ADDED Requirements

### Requirement: Record the full position state at entry

The pipeline SHALL record at entry: side, entry timestamp, entry bar index, entry fill
price, size in units, stop level, take-profit level (`None`), time-stop deadline index, the
conversion rate used, and the configuration hash.

Everything the trade needs is fixed at this moment. Nothing later in the holding period
adds to it.

#### Scenario: The position record is complete at entry

- **WHEN** a position is opened
- **THEN** every field above is populated, with `take_profit_level` explicitly `None`
  rather than absent

#### Scenario: The configuration hash is carried on the position

- **WHEN** a position record is written
- **THEN** it carries the SHA-256 of `config/frozen_params.yaml`, so a trade log can be
  matched to the parameter set that produced it

### Requirement: Perform no active management and prove it

The pipeline SHALL assert on every bar of every holding period that `stop_level`,
`size_units`, `take_profit_level` and `side` are unchanged from entry, raising rather than
correcting on any violation.

The default posture here is that nothing happens. The stage exists anyway so that a future
specification requiring active management has somewhere to go, and so the assertions
proving nothing happened have a home.

#### Scenario: A mid-position stop mutation raises

- **WHEN** a test mutates `stop_level` while a position is open
- **THEN** the guard raises rather than logging and continuing

#### Scenario: A side change without an intervening flat bar raises

- **WHEN** a position's side is changed from LONG to SHORT without passing through FLAT
- **THEN** `StateMachineError` is raised; the transition is not handled gracefully

### Requirement: Mark to market without feeding back into open positions

The pipeline SHALL mark open positions to the `close` of the most recently closed bar for
equity-curve and drawdown diagnostics only, and SHALL NOT allow that mark to change the
size or stop of an already-open position.

Whether the mark feeds the sizing of *new* positions is the ESC-02 question, resolved as
shared fixed-fractional equity: new entries size against running portfolio equity, open
positions do not re-size.

#### Scenario: Marking does not re-size an open position

- **WHEN** portfolio equity moves while a position is open
- **THEN** that position's `size_units` and `stop_level` are unchanged

#### Scenario: Marking does feed the next entry's size

- **WHEN** a new entry is sized after a run of winning trades has raised portfolio equity
- **THEN** the new position's size reflects the higher equity, per the fixed-fractional
  resolution

### Requirement: Gate entries through an explicit state machine over the sparse event index

The pipeline SHALL convert the ungated event series into the traded sequence with an
explicit state machine over the three states `FLAT`, `LONG`, `SHORT`, looping over the
sparse event index rather than over bars: at a candidate entry, if the state permits, open
the position, resolve its exit, then advance the cursor to the first event **after** the
exit fill, counting every event in between as swallowed.

Position state is a scan — output `t` cannot exist before output `t-1` — so there is no
correct vectorised form of it. The common fake, computing entries and exits independently
and pairing them afterwards, produces overlapping positions the state table forbids.

#### Scenario: Events firing while in a position are swallowed, not traded

- **WHEN** three events fire between an entry and its exit
- **THEN** none of them opens a position, and all three are counted toward the
  signals-fired-versus-traded ratio

#### Scenario: The loop is sparse

- **WHEN** the state machine runs over a 5m combination of roughly 850,000 bars
- **THEN** the iteration count is on the order of the event count, not the bar count

### Requirement: Reject every transition absent from the state table

The pipeline SHALL check each transition against the Section 3 state table and SHALL raise
`StateMachineError` on any transition not listed, rather than logging and continuing.

#### Scenario: A direct reversal raises

- **WHEN** the engine attempts `LONG -> SHORT` without an intervening `FLAT` bar
- **THEN** `StateMachineError` is raised and the run stops

#### Scenario: Every observed transition is legal across the full run

- **WHEN** the transition sequence for all 60 combinations is replayed against the state
  table
- **THEN** every transition appears in the table

### Requirement: Forbid reversal and enforce a minimum flat interval

The pipeline SHALL, when an open position's exit predicate and the opposite-direction entry
predicate both hold on the same signal bar, execute only the exit on that bar and
re-evaluate the entry no earlier than the following bar.

Ambiguity Register #6 forbids direct reversal. The consequence is structural: the system
spends a strictly positive fraction of time flat, with at least one bar of flat time
between an exit fill and the earliest possible next entry.

#### Scenario: A coincident exit and opposite entry produce only the exit

- **WHEN** a long position's middle-band exit and a short entry event fall on the same bar
- **THEN** the long exits on that bar and no short position is opened on it

#### Scenario: At least one flat bar separates every exit from the next entry

- **WHEN** consecutive trades in one combination are inspected
- **THEN** each entry's signal bar index is strictly greater than the previous trade's exit
  bar index

### Requirement: Open no position before the warm-up boundary

The pipeline SHALL open no position before row index 119 in any of the 60 combinations.

#### Scenario: The warm-up boundary holds across every combination

- **WHEN** all trade logs are scanned
- **THEN** the minimum `signal_bar_idx` is at least 119

#### Scenario: The synthetic warm-up chain lands the first signal no earlier than bar 119

- **WHEN** the ≥120-bar synthetic series (flat, then contracting, then breaking out) is
  replayed
- **THEN** the first legal signal occurs at or after bar 119 and the squeeze percentile
  logic activates as hand-verified

### Requirement: Produce byte-identical output across runs

The pipeline SHALL produce identical signals, fills and state transitions on identical
inputs across repeated runs in independent fresh processes, seeding every random number
generator explicitly through `numpy.random.default_rng(seed)` and relying on no set
ordering or global random state.

Determinism is a deliverable, not hygiene: the Monte Carlo benchmark in Stage 9 cannot
satisfy the specification's Acceptance Test #2 if it draws from bare `numpy.random`.

#### Scenario: Two fresh processes hash to the same trade log

- **WHEN** the pipeline is run twice in separate processes on the same data
- **THEN** the SHA-256 of each combination's trade log matches between runs
