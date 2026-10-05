# squeeze-breakout-signal Specification

## Purpose

Defines the host signal: when the Bollinger squeeze-breakout asks to enter long, enter short, or exit. It covers the indicator basis, the squeeze pre-condition and the host-bar warm-up. It decides when to act. It never sizes, adds to, stops or modifies a position.

## Requirements

### Requirement: Host signal interface

The signal SHALL be evaluated once at the close of each eligible bar of the configured host instrument and host period. Each evaluation SHALL return exactly one of `ENTER_LONG`, `ENTER_SHORT`, `EXIT` or `NONE`. Bars of any other instrument or period SHALL produce no evaluation. The signal SHALL NOT submit, modify or close orders.

#### Scenario: Other periods are ignored

- **WHEN** a bar closes for a period other than the configured host period, or for another instrument
- **THEN** no signal is evaluated for that bar

#### Scenario: Signal does not act on orders

- **WHEN** the signal returns `ENTER_LONG`
- **THEN** any resulting order is submitted by position management, not by the signal

### Requirement: Indicator basis

Bollinger Bands SHALL use a 20-period simple moving average of the close as the middle band. The upper and lower bands SHALL be 2.0 population standard deviations (divisor N) of the close over the same 20-period window. Bands SHALL be computed from bid prices, and bars from closed-market periods SHALL be excluded from every indicator window. The signal SHALL NOT use any ATR.

#### Scenario: Bands computed on the bid side

- **WHEN** the bands are computed for a bar
- **THEN** they are derived from bid prices

#### Scenario: Closed-market bars never enter an indicator window

- **WHEN** a weekend or other market closure falls inside the 20-bar band window
- **THEN** that closure contributes no synthetic or zero-range bar, and the window is filled only from bars in which the market traded

#### Scenario: Standard deviation divisor is N

- **WHEN** the band standard deviation is computed over 20 closes
- **THEN** the population form (dividing by 20) is used, not the sample form (dividing by 19)

### Requirement: Bar eligibility

A host bar SHALL be evaluated only if it reflects real market activity. A bar produced for a period in which the market was closed throughout, carrying no traded volume, SHALL be excluded from bar counting, from the warm-up count and from every signal test.

#### Scenario: Closed-market bar is not counted

- **WHEN** a host bar is generated for a period the market was closed throughout, and it carries no traded volume
- **THEN** that bar does not advance the warm-up count and produces no signal evaluation

### Requirement: Normalized bandwidth

Bandwidth SHALL be defined as `(upper - lower) / middle`, evaluated from the band values of a single bar.

#### Scenario: Bandwidth is scale-free

- **WHEN** bandwidth is computed for an instrument quoted near 1.10 and for one quoted near 150
- **THEN** both values are dimensionless ratios and can be compared directly

### Requirement: Squeeze pre-condition

A squeeze SHALL be required for any entry signal. For a candidate breakout bar `t`, the squeeze condition is that the bandwidth at bar `t-1` is less than or equal to the bandwidth of every bar in `[t-20, t-2]`. That is, bar `t-1` holds the minimum bandwidth of the 20-bar window ending at `t-1` inclusive. Exact equality SHALL satisfy the condition.

#### Scenario: Squeeze measured at the bar before the breakout

- **WHEN** bar `t` produces a band cross, but the bandwidth minimum of the window ending at `t-1` sits at a bar other than `t-1`
- **THEN** no entry signal is produced

#### Scenario: Tied minimum still counts

- **WHEN** the bandwidth at `t-1` equals the lowest bandwidth in `[t-20, t-2]` rather than being strictly below it
- **THEN** the squeeze condition is satisfied

#### Scenario: Breakout bar cannot satisfy its own squeeze

- **WHEN** the breakout at bar `t` widens the bands and so raises the bandwidth at `t`
- **THEN** the squeeze evaluation is unaffected, because it reads only bar `t-1` and earlier

### Requirement: Long entry signal

`ENTER_LONG` SHALL be returned at the close of bar `t` when the squeeze holds and both of these conditions are true against the bands at `t-1`:
- `close[t] > upper[t-1]`
- `open[t] < upper[t-1]`

#### Scenario: Bar opens inside the band and closes outside it

- **WHEN** the squeeze holds, `open[t] < upper[t-1]` and `close[t] > upper[t-1]`
- **THEN** `ENTER_LONG` is returned

#### Scenario: Bar gaps open above the band

- **WHEN** the squeeze holds and `close[t] > upper[t-1]`, but `open[t] >= upper[t-1]`
- **THEN** `ENTER_LONG` is not returned

#### Scenario: Close exactly on the band is not a breakout

- **WHEN** `close[t]` equals `upper[t-1]` exactly
- **THEN** `ENTER_LONG` is not returned

### Requirement: Short entry signal

`ENTER_SHORT` SHALL be returned at the close of bar `t` when the squeeze holds and both of these conditions are true against the bands at `t-1`:
- `close[t] < lower[t-1]`
- `open[t] > lower[t-1]`

#### Scenario: Bar opens inside the band and closes below it

- **WHEN** the squeeze holds, `open[t] > lower[t-1]` and `close[t] < lower[t-1]`
- **THEN** `ENTER_SHORT` is returned

#### Scenario: Bar gaps open below the band

- **WHEN** the squeeze holds and `close[t] < lower[t-1]`, but `open[t] <= lower[t-1]`
- **THEN** `ENTER_SHORT` is not returned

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

### Requirement: Host-bar warm-up

No entry signal SHALL be acted upon until at least 120 eligible host bars have been observed in the run. This gate SHALL be kept even though the bands need fewer bars, so that the first eligible signal falls on the same bar as in the TSR-3 benchmark.

#### Scenario: Early signal is suppressed

- **WHEN** all entry conditions are satisfied on an eligible host bar with index below 120
- **THEN** no position is opened, and the suppression is recorded as a warm-up skip

#### Scenario: First legal signal

- **WHEN** all entry conditions are satisfied on the first eligible host bar with index 120 or above, and the daily warm-up is also satisfied
- **THEN** the signal is passed to position management
