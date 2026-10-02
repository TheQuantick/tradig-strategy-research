## MODIFIED Requirements

### Requirement: Exit signals

The exit rule SHALL be selected by the `exitMode` parameter, which is either `MIDDLE_BAND` (default) or `FIRST_CLOSE_INSIDE`. In both modes, exits SHALL be evaluated only at bar close, and only on bars after the entry bar. A bar that returns `EXIT` SHALL NOT also produce an entry in the opposite direction.

With `exitMode = MIDDLE_BAND`:
- While a long position is open, `EXIT` SHALL be returned at the close of the first bar `t` with `close[t] < middle[t-1]`.
- While a short position is open, `EXIT` SHALL be returned at the close of the first bar `t` with `close[t] > middle[t-1]`.

With `exitMode = FIRST_CLOSE_INSIDE`, each close is tested against the bands of the bar before it:
- While a long position is open, `EXIT` SHALL be returned at the close of the first bar `t` with `close[t-1] > upper[t-2]` and `close[t] <= upper[t-1]`.
- While a short position is open, `EXIT` SHALL be returned at the close of the first bar `t` with `close[t-1] < lower[t-2]` and `close[t] >= lower[t-1]`.
- The middle band SHALL NOT trigger an exit in this mode.
- Once the condition has held for an open position, `EXIT` SHALL be returned at the close of every later bar until the position is flat. This way an exit that could not be executed, for example because the market was closed, is retried, even though the crossover itself cannot recur.

#### Scenario: Long exits on a close through the middle band

- **WHEN** `exitMode = MIDDLE_BAND`, a long position is open and `close[t] < middle[t-1]`
- **THEN** `EXIT` is returned

#### Scenario: Intrabar pierce without a close through

- **WHEN** `exitMode = MIDDLE_BAND`, a long position is open, the low of bar `t` is below `middle[t-1]`, and `close[t]` is above it
- **THEN** `EXIT` is not returned

#### Scenario: Short exits on a close through the middle band

- **WHEN** `exitMode = MIDDLE_BAND`, a short position is open and `close[t] > middle[t-1]`
- **THEN** `EXIT` is returned

#### Scenario: No same-bar reversal

- **WHEN** a long position is open and bar `t` closes below `lower[t-1]` after opening above it, with the squeeze holding
- **THEN** only `EXIT` is produced for bar `t`, and a short can open only after re-qualifying on a later bar

#### Scenario: Default reproduces the middle-band exit

- **WHEN** a run does not set `exitMode`
- **THEN** exits follow the `MIDDLE_BAND` rule, and the run's entries and exits are identical to a run of the strategy before `exitMode` existed on the same data and settings

#### Scenario: Long exits at the first close back inside the upper band

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, a long position is open, `close[t-1] > upper[t-2]` and `close[t] < upper[t-1]`
- **THEN** `EXIT` is returned at the close of bar `t`

#### Scenario: Short exits at the first close back inside the lower band

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, a short position is open, `close[t-1] < lower[t-2]` and `close[t] > lower[t-1]`
- **THEN** `EXIT` is returned at the close of bar `t`

#### Scenario: Close exactly on the band exits

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, a long position is open, `close[t-1] > upper[t-2]` and `close[t]` equals `upper[t-1]` exactly
- **THEN** `EXIT` is returned

#### Scenario: Exit on the bar after the entry bar

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, a long was entered on bar `t0` (`close[t0] > upper[t0-1]`), and `close[t0+1] <= upper[t0]`
- **THEN** `EXIT` is returned at the close of bar `t0+1`

#### Scenario: Band expansion does not hide the exit

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, a long position is open, `close[t-1] > upper[t-2]`, the band widened so that `upper[t-1] > close[t-1]`, and `close[t] <= upper[t-1]`
- **THEN** `EXIT` is returned at the close of bar `t`

#### Scenario: Close still outside the band holds the position

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, a long position is open and `close[t] > upper[t-1]`
- **THEN** `EXIT` is not returned for bar `t`

#### Scenario: Unexecuted exit is retried

- **WHEN** `exitMode = FIRST_CLOSE_INSIDE`, `EXIT` was returned for a long at bar `t` but the position is still open at the close of bar `t+1`, whatever `close[t+1]` is
- **THEN** `EXIT` is returned again at bar `t+1`

#### Scenario: Inside exit is never later than the middle-band exit

- **WHEN** the same entry is taken in a `MIDDLE_BAND` run and in a `FIRST_CLOSE_INSIDE` run on the same data
- **THEN** the `FIRST_CLOSE_INSIDE` exit bar is the same as, or earlier than, the `MIDDLE_BAND` exit bar, unless the stop closed one of the two positions first
