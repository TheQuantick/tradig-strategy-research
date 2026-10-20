## Purpose

Defines the indicators behind every signal, stop and size: Bollinger Bands, Wilder ADX(14) and Wilder ATR(14), all on the traded timeframe. It also fixes which bars each one may read, so that no decision uses data it could not have had.

## ADDED Requirements

### Requirement: Bollinger Bands with the population standard deviation

For bar `t` of the traded timeframe, on bid closes:

- `MID[t]` = the mean of `C[t-19 … t]`;
- `SD[t]` = the population standard deviation of `C[t-19 … t]`, dividing by 20;
- `UB[t] = MID[t] + 2·SD[t]` and `LB[t] = MID[t] − 2·SD[t]`.

The bands SHALL include the signal bar's own close. They are known at the close of `t`, which is when the decision is made.

#### Scenario: Matches the reference
- **WHEN** the bands are computed over a pair's full bid series on any timeframe
- **THEN** they equal TA-Lib `BBANDS(20, 2, 2, SMA)` to within 1e-9

#### Scenario: Sample standard deviation rejected
- **WHEN** the standard deviation divides by 19 instead of 20
- **THEN** the reference test fails

### Requirement: ADX(14) at the signal bar

ADX SHALL be Wilder's ADX(14) as defined by TA-Lib, on bid H/L/C of the traded timeframe:

- +DM, −DM and TR are smoothed with Wilder's recursion, α = 1/14;
- DX = 100·|+DI − −DI| / (+DI + −DI);
- ADX is the Wilder-smoothed DX.

A decision at the close of bar `t` SHALL read `ADX[t]`.

#### Scenario: Matches the reference
- **WHEN** ADX(14) is computed over a pair's full bid series on any timeframe
- **THEN** it equals TA-Lib's ADX to within 1e-9 on every bar from index 300 on

#### Scenario: Not span-based smoothing
- **WHEN** the smoothing is replaced with an exponential average of span 14 (α = 2/15)
- **THEN** the reference test fails

### Requirement: ATR(14) on the traded timeframe, frozen at entry

ATR SHALL be Wilder's ATR(14) as in TA-Lib, on bid bars of the traded timeframe:

- `TR_k = max(H_k − L_k, |H_k − C_{k-1}|, |L_k − C_{k-1}|)`;
- `ATR_k = (13·ATR_{k-1} + TR_k) / 14`, seeded with the mean of the first 14 TR values.

A position SHALL use `ATR[t]` of its entry signal bar `t` for its stop and its size until it closes. ATR from any other timeframe SHALL NOT be used.

#### Scenario: Matches the reference
- **WHEN** ATR(14) is computed over a pair's full bid series on any timeframe
- **THEN** it equals TA-Lib's ATR to within 1e-9 on every bar from index 300 on

#### Scenario: Frozen ATR
- **WHEN** ATR changes while a position is open
- **THEN** that position's stop and size still use the ATR of its entry signal bar

#### Scenario: Per-timeframe ATR
- **WHEN** the 15-minute run sizes a position
- **THEN** the ATR used is computed on 15-minute bars

### Requirement: Lookahead assertion

For every signal, the run SHALL log the timestamp of the last bar each input used. It SHALL assert that:

- the bands, ADX and ATR end at `t`;
- the trigger uses only bars `t` and `t-1`;
- every target level used inside bar `k` comes from bar `k-1`;
- every fill comes after the close of the signal bar.

A failed assertion SHALL stop the run.

#### Scenario: Fill on the signal bar
- **WHEN** a fixture fills an entry on its own signal bar
- **THEN** the run stops with a lookahead error

#### Scenario: Target from the current bar
- **WHEN** a fixture uses `MID[k]` as the target level inside bar `k`
- **THEN** the run stops with a lookahead error

#### Scenario: Target levels recomputed
- **WHEN** 100 random open-position bars are drawn
- **THEN** the target level used on each equals the logged band of the previous closed bar
