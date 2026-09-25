## Purpose

Defines the signals the Bollinger squeeze-breakout benchmark produces: the indicator basis they are computed from, the squeeze pre-condition that gates them, and the entry and exit conditions for both directions. This capability decides when to act and says nothing about how the action is executed.

## ADDED Requirements

### Requirement: Indicator basis

Bollinger Bands SHALL use a 20-period simple moving average of the close as the middle band, with the upper and lower bands at 2.0 population standard deviations (divisor N) of the close over the same 20-period window. ATR SHALL use 14 periods with Wilder smoothing.

All indicators SHALL be computed from the bid side of the market, and bars from closed-market periods SHALL be excluded from every indicator window.

#### Scenario: All indicators share one price side

- **WHEN** the bands and ATR are computed for the same bar
- **THEN** both are derived from bid prices, so no signal is displaced by the bid-ask spread

#### Scenario: Closed-market bars never enter an indicator window

- **WHEN** a weekend or other market closure falls inside the 20-bar band window or the 14-bar ATR window
- **THEN** no synthetic or zero-range bar is contributed by that closure, and the window is filled only from bars in which the market traded

#### Scenario: Standard deviation divisor is N

- **WHEN** the band standard deviation is computed over 20 closes
- **THEN** the population form (dividing by 20) is used, not the sample form (dividing by 19)

### Requirement: Bar eligibility

A bar SHALL be evaluated by the signal chain only if it reflects real market activity. A bar produced for a period in which the market was closed for the whole interval, carrying no traded volume, SHALL be excluded from bar counting, from the warm-up count, and from every signal test, in the same way it is already excluded from indicator windows.

#### Scenario: Closed-market bar is not counted

- **WHEN** a bar is generated for a period the market was closed throughout, and carries no traded volume
- **THEN** that bar does not advance the warm-up count and produces no signal evaluation

#### Scenario: Closed-market bars do not inflate the warm-up

- **WHEN** a run spans one or more weekends
- **THEN** the warm-up gate opens after 120 bars of real market activity have been observed, not after 120 calendar periods have elapsed

### Requirement: Normalized bandwidth

Bandwidth SHALL be defined as `(upper - lower) / middle`, evaluated from the band values of a single bar.

#### Scenario: Bandwidth is scale-free

- **WHEN** bandwidth is computed for an instrument quoted near 1.10 and for one quoted near 150
- **THEN** both values are dimensionless ratios and are directly comparable to each other

### Requirement: Squeeze pre-condition

A squeeze SHALL be required for any entry signal. The squeeze condition for a candidate breakout bar `t` is that the bandwidth at bar `t-1` is less than or equal to the bandwidth of every bar in `[t-20, t-2]`, i.e. bar `t-1` holds the minimum bandwidth of the 20-bar window ending at `t-1` inclusive.

Exact equality SHALL satisfy the condition; a strictly unique minimum SHALL NOT be required.

#### Scenario: Squeeze measured at the bar before the breakout

- **WHEN** bar `t` produces a band cross but the bandwidth minimum of the window ending at `t-1` sits at some bar other than `t-1`
- **THEN** no entry signal is produced

#### Scenario: Tied minimum still counts

- **WHEN** the bandwidth at `t-1` equals the lowest bandwidth in `[t-20, t-2]` rather than being strictly below it
- **THEN** the squeeze condition is satisfied

#### Scenario: Breakout bar cannot satisfy its own squeeze

- **WHEN** the breakout at bar `t` widens the bands and therefore raises the bandwidth at `t`
- **THEN** the squeeze evaluation is unaffected, because it reads only bars `t-1` and earlier

### Requirement: Long entry signal

A long entry signal SHALL be produced at the close of bar `t` when the squeeze pre-condition holds and both of the following are true against the bands computed at bar `t-1`: the close of bar `t` is strictly above the upper band at `t-1`, and the open of bar `t` is strictly below the upper band at `t-1`.

#### Scenario: Bar opens inside the band and closes outside it

- **WHEN** the squeeze holds, `open[t] < upper[t-1]` and `close[t] > upper[t-1]`
- **THEN** a long entry signal is produced

#### Scenario: Bar gaps open above the band

- **WHEN** the squeeze holds and `close[t] > upper[t-1]` but `open[t]` is also above `upper[t-1]`
- **THEN** no long entry signal is produced, because the bar did not cross the band within itself

#### Scenario: Close exactly on the band is not a breakout

- **WHEN** `close[t]` equals `upper[t-1]` exactly
- **THEN** no long entry signal is produced, because the comparison is strict

### Requirement: Short entry signal

A short entry signal SHALL be produced at the close of bar `t` when the squeeze pre-condition holds and both of the following are true against the bands computed at bar `t-1`: the close of bar `t` is strictly below the lower band at `t-1`, and the open of bar `t` is strictly above the lower band at `t-1`.

#### Scenario: Bar opens inside the band and closes below it

- **WHEN** the squeeze holds, `open[t] > lower[t-1]` and `close[t] < lower[t-1]`
- **THEN** a short entry signal is produced

#### Scenario: Bar gaps open below the band

- **WHEN** the squeeze holds and `close[t] < lower[t-1]` but `open[t]` is also below `lower[t-1]`
- **THEN** no short entry signal is produced

### Requirement: Exit signals

While a long position is open, an exit signal SHALL be produced at the close of the first bar `t` whose close is strictly below the middle band at `t-1`. While a short position is open, an exit signal SHALL be produced at the close of the first bar `t` whose close is strictly above the middle band at `t-1`.

Exit signals SHALL be evaluated only at bar close.

#### Scenario: Long exits on a close through the middle band

- **WHEN** a long position is open and `close[t] < middle[t-1]`
- **THEN** a long exit signal is produced

#### Scenario: Price dips through the middle band intrabar but closes above it

- **WHEN** a long position is open and the low of bar `t` is below `middle[t-1]` but `close[t]` is above it
- **THEN** no exit signal is produced and the position is held

#### Scenario: Short exits on a close through the middle band

- **WHEN** a short position is open and `close[t] > middle[t-1]`
- **THEN** a short exit signal is produced

### Requirement: Warm-up gate

No entry signal SHALL be acted upon until at least 120 completed bars have been observed in the run.

#### Scenario: Early signal is suppressed

- **WHEN** all entry conditions are satisfied on a bar at index below 120
- **THEN** no position is opened

#### Scenario: First legal signal

- **WHEN** all entry conditions are satisfied on the first bar at index 120 or above
- **THEN** the signal is acted upon
