# signal-generation

Stage 3. The **ungated** event series first — every bar at which the entry predicate's
market conditions hold, ignoring whether the strategy happened to be flat.

## ADDED Requirements

### Requirement: Compute the ungated signal event series before any gating

The pipeline SHALL compute `S(t)` per Eq. (3) — the entry predicate with the
`state_t = FLAT` conjunct removed — and the direction `D(t)` per Eq. (4), as a fully
vectorised function of the bid series, and SHALL persist both before the state machine
runs.

Two reasons, and both matter. Scientific: the specification's null in Eq. (6) is stated
over the full event population while realised P&L is earned only on the flat-gated subset,
and the "signals fired versus signals traded" diagnostic cannot exist if the gated series
is the only one ever computed. Engineering: the ungated series is sparse, which is what
lets Stage 7 loop over events rather than bars.

#### Scenario: The ungated series is strictly larger than the traded set

- **WHEN** a combination produces both an ungated event count and a traded count
- **THEN** the traded count is less than or equal to the ungated count, and the difference
  equals the number of events swallowed while a position was open

#### Scenario: A combination firing zero events surfaces at this stage

- **WHEN** a combination produces no bars with `S(t) = 1`
- **THEN** it is reported in the Stage 3 event-count table as zero, rather than appearing
  as an empty trade log three stages later

### Requirement: Read the squeeze term from the bar preceding the breakout

The pipeline SHALL evaluate the squeeze conjunct as `Sq_{t-1}`, never `Sq_t`.

Requiring the squeeze on the same bar as the breakout is self-contaminating: the breakout
move itself widens that bar's own BandWidth via Eq. (11).

#### Scenario: A same-bar squeeze does not qualify

- **WHEN** a fixture has `Sq_{t-1} = 0` and `Sq_t = 1` with a close crossing above the
  upper band at bar `t`
- **THEN** no event fires at bar `t`

#### Scenario: A prior-bar squeeze qualifies

- **WHEN** a fixture has `Sq_{t-1} = 1` and `Sq_t = 0` with a close crossing above the
  upper band at bar `t`
- **THEN** an event fires at bar `t` with `D(t) = +1`

### Requirement: Implement crossing semantics, not level semantics

The pipeline SHALL require both the current-bar band condition and the prior-bar
non-condition, so an event fires once on the first close outside the band and does not
re-fire on subsequent bars while price remains extended.

Confusing "price is beyond the level" with "price crossed the level" inflates trade counts
by an order of magnitude.

#### Scenario: A sustained excursion fires exactly once

- **WHEN** the close is above the upper band on four consecutive bars following a squeeze,
  having been at or below it on the bar before
- **THEN** exactly one long event fires, on the first of the four

#### Scenario: The specification's toy replay reproduces bar for bar

- **WHEN** the 5-bar toy series with closes at
  `[Upper-0.0002, Upper-0.0001, Upper+0.0001, Upper+0.0003, Middle-0.0001]` against a
  constant Upper and Middle is replayed
- **THEN** the long entry fires exactly at bar 3 and the long exit crossing fires exactly at
  bar 5, matching the hand-verified expectation bar for bar

### Requirement: Implement the boundary operators exactly as written

The pipeline SHALL treat `C_t = BB+_t` as **not** a breakout, since Eq. (16) requires
strict `>`, and SHALL treat `BW_t = Q_t` as a squeeze, since Eq. (13) uses `<=`. The
prior-bar conjuncts use non-strict `<=` and `>=` as written.

The asymmetry between strict operators on the breakout bar and non-strict on the prior bar
is deliberate; the specification attaches an acceptance test to it.

#### Scenario: Exact equality at the band is not a breakout

- **WHEN** a fixture sets `C_t` exactly equal to `BB+_t` with `Sq_{t-1} = 1` and
  `C_{t-1} < BB+_{t-1}`
- **THEN** no long event fires

#### Scenario: Exact equality at the squeeze threshold is a squeeze

- **WHEN** a fixture sets `BW_t` exactly equal to `Q_t`
- **THEN** `Sq_t = 1`

### Requirement: Assert the direction legs are mutually exclusive

The pipeline SHALL assert on every bar that the long and short legs of Eq. (3) do not both
fire, rather than assuming the specification's argument that they cannot.

The specification argues both legs firing would require `C_t > BB+_t` and `C_t < BB-_t`
simultaneously, impossible since `BB+_t >= BB-_t`. That argument is a reason to expect the
assertion to hold, not a reason to omit it — if it ever fails, the band construction is
broken and every downstream number is wrong.

#### Scenario: Both legs firing raises

- **WHEN** a corrupted fixture produces an upper band below the lower band, allowing both
  legs to fire on one bar
- **THEN** the assertion raises rather than silently assigning a direction
