## Purpose

Defines when the model enters, skips or exits, and which state it is in: filtered and failsafe breakouts, Turtle skip-after-winner with shadow trades, the channel exit, and the full set of legal state transitions.

## ADDED Requirements

### Requirement: Filtered breakout

At the close of bar `t`:

- a long breakout SHALL fire when `ADX[t-1] > 20` and `C[t] > MID55[t]` and `C[t] > HH20[t]`;
- a short breakout SHALL fire when `ADX[t-1] > 20` and `C[t] < MID55[t]` and `C[t] < LL20[t]`.

All comparisons SHALL be strict. The conditions are levels, not crossings. In the unfiltered control (run U), the ADX and `MID55` conditions SHALL always be true.

#### Scenario: Equality is no breakout
- **WHEN** `C[t] = HH20[t]`, or `C[t] = MID55[t]`, or `ADX[t-1] = 20` exactly
- **THEN** no long breakout fires

#### Scenario: Run U ignores the filters
- **WHEN** `ADX[t-1] = 15` and `C[t] > HH20[t]` in run U
- **THEN** a long breakout fires

### Requirement: Failsafe breakout

A long failsafe SHALL fire when `ADX[t-1] > 20` and `C[t] > HH55[t]`. A short failsafe SHALL fire when `ADX[t-1] > 20` and `C[t] < LL55[t]`. Comparisons SHALL be strict. In run U the ADX condition SHALL always be true.

#### Scenario: Equality is no failsafe
- **WHEN** `C[t] = HH55[t]` exactly
- **THEN** no long failsafe fires

### Requirement: Skip-after-winner

Entries SHALL be evaluated only at a close where the real position is FLAT and no exit was signalled at that close. `lastWinner` SHALL start as false.

- **No shadow open:** on a breakout, the model SHALL enter if `lastWinner` is false. It SHALL also enter if the same bar is a failsafe in the same direction. Otherwise it SHALL open a shadow in the breakout direction.
- **Shadow open:** 20-bar breakouts SHALL be ignored. A failsafe in either direction SHALL be entered, and the shadow SHALL be dropped without changing `lastWinner`.
- **Position open:** breakouts and failsafes SHALL be ignored.

An entry skipped for size zero or the leverage cap SHALL NOT open a shadow and SHALL NOT change `lastWinner`.

#### Scenario: First breakout taken
- **WHEN** the first breakout of the run fires
- **THEN** it is entered

#### Scenario: Breakout after a winner
- **WHEN** the previous position closed with gross P&L above zero and the next breakout is not a failsafe
- **THEN** a shadow opens and no real position is entered

#### Scenario: Skipped bar is also a failsafe
- **WHEN** `lastWinner` is true and a long breakout is also a long failsafe on the same bar
- **THEN** a real long is entered at once

#### Scenario: Failsafe while a shadow is open
- **WHEN** a short failsafe fires while a long shadow is open
- **THEN** a real short is entered, the shadow is dropped, and `lastWinner` is unchanged

#### Scenario: Sizing skip
- **WHEN** a breakout would be entered but the Unit size is zero
- **THEN** the skip is logged, no shadow opens, and `lastWinner` is unchanged

### Requirement: Shadow trade

A shadow SHALL have one notional Unit. It SHALL fill like a real entry: `O_ask[t+1]` for a long, `O[t+1]` for a short. It SHALL have a fixed stop 2N from that fill, with N computed as for a real entry, and it SHALL have no adds. It SHALL end at the first of:

- **stop:** on a 4h bar `k` from the fill bar on, `L[k] ≤ stop` (long) or `H_ask[k] ≥ stop` (short). The shadow is a loser, and `lastWinner` becomes false before the close of `k` is evaluated.
- **channel exit:** at the close of `k`, `C[k] < LL10[k]` (long) or `C[k] > HH10[k]` (short). The shadow stays open through that close, and the rules for an open shadow still apply there. It fills at the next open: `O[k+1]` for a long, `O_ask[k+1]` for a short. It is a winner only if that fill gives a gross profit. `lastWinner` takes its result from the close of `k+1` on.
- **failsafe entry:** dropped with no result.
- **end of data:** dropped with no result, including when its channel exit fires at the last bar used.

#### Scenario: Shadow stopped
- **WHEN** a long shadow's stop is touched by a 4h bid low on bar k
- **THEN** `lastWinner` is false when the close of k is evaluated, so a breakout at that close is entered

#### Scenario: Breakout at the shadow's exit close
- **WHEN** a shadow's channel exit fires at the close of k and an ordinary 20-bar breakout fires at the same close
- **THEN** the breakout is ignored, the shadow fills at the open of k+1, and the close of k+1 uses the updated `lastWinner`

#### Scenario: Failsafe at the shadow's exit close
- **WHEN** a shadow's channel exit fires at the close of k and a failsafe fires at the same close
- **THEN** the failsafe is entered and the shadow is dropped with no result

### Requirement: lastWinner after a real position

When a real position closes for any reason, `lastWinner` SHALL be set to whether its gross P&L over all Units is above zero, before commission and swaps. The update SHALL apply to the next close evaluated. A position stopped inside bar `t` SHALL update `lastWinner` before the close of `t` is evaluated.

#### Scenario: Net loser, gross winner
- **WHEN** a position's gross P&L is +10 USD and its swaps are −30 USD
- **THEN** `lastWinner` is true

### Requirement: Channel exit (E2)

While a real position is open, at each close from the close of the entry fill bar on:

- a long SHALL signal an exit when `C[t] < LL10[t]`;
- a short SHALL signal an exit when `C[t] > HH10[t]`.

Comparisons SHALL be strict. E2 SHALL ignore ADX and `MID55`. All Units SHALL close at the open of `t+1`: a long at `O[t+1]`, a short at `O_ask[t+1]`. There SHALL be no take-profit. A close that signals E2 SHALL NOT evaluate any entry, so there is no direct reversal.

#### Scenario: Equality does not exit
- **WHEN** `C[t] = LL10[t]` exactly with a long open
- **THEN** no exit is signalled

#### Scenario: No reversal
- **WHEN** a long's exit close is also a short breakout
- **THEN** the long is closed at the next open and no short is entered at that close

#### Scenario: Filter turns off
- **WHEN** ADX falls below 20 while a long is open
- **THEN** the long stays open

### Requirement: Legal states only

Every transition SHALL be one of those in spec Section 3.7. In particular:

- no direct reversal from long to short or back;
- no entry while a position is open;
- no shadow while a real position is open;
- never more than 4 Units.

Any other transition SHALL stop the run.

#### Scenario: State legality over a full run
- **WHEN** the transition log of a full 12-pair run F is checked against the table
- **THEN** every transition is in the table

#### Scenario: Scripted skip-rule sequence
- **WHEN** the scripted sequence (a)–(g) of spec test 10 is replayed
- **THEN** every step produces the expected entry, shadow, drop or `lastWinner` value
