## Purpose

Defines when the model opens a position and when the ADX exit closes it: the long and short band re-entry signals with their exact equality rules, the ADX range filter, the E4 exit, what may happen after an exit, and which state transitions are legal.

## ADDED Requirements

### Requirement: Long entry signal

At the close of bar `t`, only when FLAT, a long SHALL be signalled if and only if all of these hold:

1. **Filter:** `ADX[t] < 25` (strict).
2. **Trigger:** `L[t] ≤ LB[t]` or `C[t-1] ≤ LB[t-1]`.
3. **Confirmation:** `C[t] > LB[t]` (strict).
4. **Room to the target:** `C[t] < MID[t]` (strict).

All prices are bid. The entry SHALL fill at the open of `t+1` at the ask.

#### Scenario: Touch on the signal bar
- **WHEN** `L[t] = LB[t]` exactly, `C[t] > LB[t]`, `C[t] < MID[t]` and `ADX[t] < 25`
- **THEN** a long is signalled

#### Scenario: Close on the band is not inside
- **WHEN** `C[t] = LB[t]` exactly
- **THEN** no long is signalled

#### Scenario: Close on the middle band
- **WHEN** `C[t] = MID[t]` exactly
- **THEN** no entry is signalled in either direction

#### Scenario: ADX exactly 25
- **WHEN** every other long condition holds and `ADX[t] = 25` exactly
- **THEN** no long is signalled

#### Scenario: Trigger on the previous bar
- **WHEN** `C[t-1] ≤ LB[t-1]`, `L[t] > LB[t]`, and the other long conditions hold at `t`
- **THEN** a long is signalled

### Requirement: Short entry signal

At the close of bar `t`, only when FLAT, a short SHALL be signalled if and only if:

1. `ADX[t] < 25`;
2. `H[t] ≥ UB[t]` or `C[t-1] ≥ UB[t-1]`;
3. `C[t] < UB[t]`;
4. `C[t] > MID[t]`.

The entry SHALL fill at the open of `t+1` at the bid. A long and a short SHALL never be signalled on the same bar.

#### Scenario: Mirror of the long
- **WHEN** `H[t] = UB[t]` exactly, `C[t] < UB[t]`, `C[t] > MID[t]` and `ADX[t] < 25`
- **THEN** a short is signalled

### Requirement: ADX exit (E4)

At the close of each bar `t` while any half is open, from the close of the entry fill bar `t+1` on, the model SHALL signal E4 if `ADX[t] > 30` (strict). Everything still open SHALL close at the open of `t+1`: a long sells at the bid open, a short buys back at the ask open. An ADX between 25 and 30 SHALL NOT close a position. A bar whose close signals E4 SHALL NOT evaluate an entry at that close.

#### Scenario: ADX exactly 30
- **WHEN** a position is open and `ADX[t] = 30` exactly
- **THEN** no exit is signalled

#### Scenario: ADX between the thresholds
- **WHEN** a position is open and `ADX[t] = 27`
- **THEN** the position stays open

#### Scenario: First E4 check
- **WHEN** a position fills at the open of `t+1` and `ADX[t+1] > 30`
- **THEN** everything still open closes at the open of `t+2`

### Requirement: Run U turns off both ADX rules

In run U, the ADX entry condition SHALL always be true and E4 SHALL never fire. Every other rule SHALL be identical to run F.

#### Scenario: Unfiltered entry
- **WHEN** a band re-entry occurs with `ADX[t] = 40` in run U
- **THEN** a position is opened, and it is never closed by E4

### Requirement: Behaviour after an exit

- A position closed inside bar `t` by E1, E2 or E3 SHALL be FLAT at the close of `t`, and an entry at that close SHALL be legal in either direction.
- There SHALL be no cool-down after a stop.
- A position SHALL never go from long to short, or short to long, without being FLAT at a close in between.

#### Scenario: Re-entry at the close of the stop bar
- **WHEN** a long stops out inside bar `t` and the long conditions hold at the close of `t`
- **THEN** a new long is signalled at that close

#### Scenario: No reversal
- **WHEN** a long is open and the short conditions hold at a close
- **THEN** the signal is ignored and the long stays open

### Requirement: Legal state transitions

Every transition SHALL be one of the table in spec Section 3.7:

| From | Event | To |
|---|---|---|
| FLAT | signal with size > 0 | OPEN(A+B) |
| FLAT | signal with size 0 | FLAT (skip logged) |
| OPEN(A+B) | target 1 | OPEN(B) |
| OPEN(A+B) | target 2 in the same 5-minute bar or on a gap | FLAT |
| OPEN(A+B) or OPEN(B) | stop (E1), E4, or end of data (E5) | FLAT |
| OPEN(B) | target 2 (E3) | FLAT |
| OPEN(A+B) or OPEN(B) | any entry signal | unchanged |

A direct LONG ↔ SHORT transition SHALL be illegal. Half B SHALL never close by target 1. The stop SHALL never move.

#### Scenario: State legality over a full run
- **WHEN** the transition log of a full run F is checked
- **THEN** every transition is in the table, and none is a reversal, an entry while open, a half B closed by target 1, or a moved stop
