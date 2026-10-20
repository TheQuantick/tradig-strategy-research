## Purpose

Defines the indicators behind every signal and every size: the Donchian channels and their midpoint, Wilder ADX(14), and the Turtle volatility N. It also fixes which bars each one may read, so that no decision uses data it could not have had.

## ADDED Requirements

### Requirement: Donchian channels end before the signal bar

For signal bar `t` and n ∈ {10, 20, 55}, the channels SHALL be:

- `HHn[t] = max(H[t-n .. t-1])`;
- `LLn[t] = min(L[t-n .. t-1])`;
- `MID55[t] = (HH55[t] + LL55[t]) / 2`.

All of them SHALL use bid 4h bars. The signal bar SHALL never be part of its own channel.

#### Scenario: Channel recomputed by hand
- **WHEN** 100 random signal bars are drawn and their channels recomputed from bid bars `t-n … t-1`
- **THEN** every recomputed value equals the logged value exactly

#### Scenario: Signal bar excluded
- **WHEN** bar `t` has the highest high of bars `t-20 … t`
- **THEN** `HH20[t]` equals the highest high of bars `t-20 … t-1`, not `H[t]`

### Requirement: ADX(14) read at t-1

ADX SHALL be Wilder's ADX(14) as defined by TA-Lib, on bid 4h H/L/C:

- +DM, −DM and TR are smoothed with Wilder's recursion, α = 1/14;
- DX = 100·|+DI − −DI| / (+DI + −DI);
- ADX is the Wilder-smoothed DX.

A decision at bar `t` SHALL read `ADX[t-1]`.

#### Scenario: Matches the reference
- **WHEN** ADX(14) is computed over a pair's full 4h bid series
- **THEN** it equals TA-Lib's ADX to within 1e-9 on every bar from index 300 on

#### Scenario: Not span-based smoothing
- **WHEN** the smoothing is replaced with an exponential average of span 14 (α = 2/15)
- **THEN** the reference test fails

### Requirement: N from completed daily bars

N for a new position SHALL be computed from the last 150 daily bid bars that closed at or before the open of signal bar `t`:

- `TR_d = max(H_d − L_d, |H_d − C_{d-1}|, |L_d − C_{d-1}|)`;
- N is seeded with the mean of the first 20 TR values in the 150-bar window;
- then `N_d = (19·N_{d-1} + TR_d) / 20`.

N SHALL be frozen at the initial entry. The same N SHALL be used for that position's Unit size, add spacing and stops until it closes.

#### Scenario: Toy series
- **WHEN** N is computed on a 25-day hand-built series
- **THEN** N on days 21 to 25 equals the hand computation to within 1e-12

#### Scenario: Daily bar still open
- **WHEN** a signal bar opens before the current daily bar has closed
- **THEN** that daily bar is not in the 150-bar window

#### Scenario: Frozen N
- **WHEN** N on the daily bars changes while a position is open
- **THEN** that position's stops and add levels still use its entry N

### Requirement: Lookahead assertion

For every signal, the run SHALL log the timestamp of the last 4h bar and the last daily bar each input used. It SHALL assert that:

- the channels and ADX end at `t-1`;
- the close is from `t`;
- every daily bar used closed at or before the open of `t`;
- every fill comes after the close of the signal bar.

A failed assertion SHALL stop the run.

#### Scenario: Fill on the signal bar
- **WHEN** a fixture fills an entry on its own signal bar
- **THEN** the run stops with a lookahead error
