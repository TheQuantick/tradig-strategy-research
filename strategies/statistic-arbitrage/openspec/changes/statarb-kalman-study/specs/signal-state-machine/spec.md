## Purpose

Turns the z-score into positions: when to enter, which way, and when each position ends. It holds the one-position-at-a-time state machine and rejects any illegal transition.

## ADDED Requirements

### Requirement: Entry
While FLAT, at the close of bar t ≥ M, the system SHALL go:
- short the spread when 2 ≤ z_t < 3.5;
- long the spread when −3.5 < z_t ≤ −2.

The entry fills at the open of bar t+1. At the signal bar, α̂ = α_t, β̂ = β_t and σ̂ = σ_t are frozen for the life of the position. No entry SHALL be taken at |z_t| ≥ 3.5. Phase 0's entry neighbours replace the 2 by 1.5 or 2.5 and keep everything else.

#### Scenario: Entry boundaries
- **WHEN** a synthetic series gives z_t = 2.0, 3.5 and −2.0 at FLAT closes
- **THEN** z = 2.0 enters short, z = 3.5 does not enter, and z = −2.0 enters long

#### Scenario: No signal before warm-up
- **WHEN** any run is executed
- **THEN** no signal bar has t < M

### Requirement: Legs and hedge sign
Leg A SHALL take side s (+1 buy, −1 sell) on 1 unit of notional. Leg B SHALL take |β̂| units on side d_B = −s·sign(β̂). If β̂ = 0 exactly, leg B is not traded.

#### Scenario: Negative hedge ratio
- **WHEN** a long spread opens with β̂ < 0, as on AUDUSD/USDCAD
- **THEN** both legs are bought

#### Scenario: Positive hedge ratio
- **WHEN** a long spread opens with β̂ > 0
- **THEN** leg A is bought and leg B is sold

### Requirement: Exits on the frozen z-score
From the close of the entry fill bar e onward, at each close j the system SHALL compute ẑ_j = (y_j − α̂ − β̂·x_j) / σ̂ and take the first that holds:
1. target: s·ẑ_j ≥ 0;
2. stop: s·ẑ_j ≤ −3.5;
3. time: j − e ≥ T_max.

Both legs close at the open of bar j+1. A position still open at the close of bar n−2 SHALL close at the open of bar n−1, tagged `end`, and be included in all statistics. No signal is formed at the close of bar n−1.

#### Scenario: Exit boundaries
- **WHEN** a synthetic position reaches s·ẑ = 0 exactly, s·ẑ = −3.5 exactly, j − e = T_max, and j − e = T_max − 1, each in a separate case
- **THEN** the first exits on target, the second on stop, the third on time, and the fourth does not exit

#### Scenario: Live indicators ignored
- **WHEN** α_j, β_j or σ_j change while a position is open
- **THEN** its exit is decided only by α̂, β̂ and σ̂

#### Scenario: Open at the end of data
- **WHEN** a position has no exit by the close of bar n−2
- **THEN** it closes at the open of bar n−1 with reason `end`, and it is counted in the trade statistics

### Requirement: Re-entry and no reversal
After an exit fill at the open of bar j+1, the model SHALL be FLAT. The earliest new signal is at the close of bar j+1, with its fill at the open of bar j+2. A position SHALL never flip from long to short without passing through FLAT. There SHALL be one position at a time per pair and timeframe.

#### Scenario: Earliest re-entry
- **WHEN** a position exits at the open of bar j+1 and z_{j+1} meets an entry condition
- **THEN** a new position fills at the open of bar j+2

#### Scenario: Gap between positions
- **WHEN** any run completes
- **THEN** no two trades overlap, and every entry fill comes at least one bar after the previous exit fill

### Requirement: State legality
The engine SHALL follow the state table of spec Section 3.6 (WARMUP, FLAT, PENDING_LONG, PENDING_SHORT, LONG, SHORT, PENDING_EXIT). It SHALL raise an error on any other transition, in particular FLAT → PENDING_EXIT, LONG → SHORT, or an entry while LONG or SHORT.

#### Scenario: Illegal transition
- **WHEN** a fixture forces an entry while a position is LONG
- **THEN** the engine raises an error

#### Scenario: Legality over full runs
- **WHEN** run F completes on the development pair on 15m, 1h and 4h
- **THEN** every logged transition is in the state table

### Requirement: Reproduction of the discovery run
With commission and swaps set to zero, run F on AUDUSD/USDCAD SHALL reproduce `outputs/kalman_horizons.csv`, rows `1M` / `kalman`, and run S SHALL reproduce rows `1M` / `ols`. Trade lists SHALL match `research/statarb.py: simulate` trade for trade, with P&L equal to a relative tolerance of 1e−9.

#### Scenario: Run F reproduction
- **WHEN** run F runs on AUDUSD/USDCAD with zero commission and swaps
- **THEN** it gives 489 trades and 10.321324 bp net (15m), 353 and 11.010813 bp (1h), and 292 and 12.042995 bp (4h)

#### Scenario: Run S reproduction
- **WHEN** run S runs on AUDUSD/USDCAD with zero commission and swaps
- **THEN** it gives 417 trades and −2.593187 bp (15m), 354 and −0.284260 bp (1h), and 297 and −5.488206 bp (4h)

#### Scenario: Five-bar toy replay
- **WHEN** the engine runs on the synthetic pair frame of spec test 11 (H = 2, M = 4, then five tradable bars)
- **THEN** the z-score, the entry, the frozen exit and the P&L equal the hand computation exactly
