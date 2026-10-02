## ADDED Requirements

### Requirement: Regime filter parameter

The strategy SHALL expose a boolean `@Configurable` parameter `regimeFilter`, default `false`. With `regimeFilter=false`, the strategy SHALL open and close exactly the same positions as the TSR-3 benchmark build on the same data and settings.

#### Scenario: Default reproduces the benchmark

- **WHEN** the new build runs with `regimeFilter=false` on the same instrument, period, range and tester settings as a TSR-3 canonical run
- **THEN** every `POSITION_OPENED` and `POSITION_CLOSED` line matches the TSR-3 log in time, side, amounts and prices

### Requirement: Volatility regime

At the close of signal bar `t`, the strategy SHALL compute `a_k = ATR14[k] / close[k]` for the 500 host-period bars ending at `t` inclusive. Both series SHALL be bid-side and filtered with `Filter.WEEKENDS`, and ATR SHALL be the platform's 14-period ATR. The strategy SHALL set `volPct = count(a_k ≤ a_t) / 500` and `volPass = volPct > 2/3`.

#### Scenario: Top tercile passes

- **WHEN** `a_t` is greater than or equal to 400 of the 500 values
- **THEN** `volPct = 0.8` and `volPass` is true

#### Scenario: Exactly two thirds does not pass

- **WHEN** `volPct` equals 2/3 to double precision
- **THEN** `volPass` is false, because the comparison is strict

#### Scenario: Signal bar included

- **WHEN** the volatility rank is computed for a signal at bar `t`
- **THEN** the window's newest bar is `t` itself, not `t-1`

### Requirement: Daily trend regime

The strategy SHALL take the last daily bar completed at or before the close of signal bar `t`, with any Sunday session merged into the following Monday. It SHALL compute the 50-bar simple moving average of the merged daily closes ending at that bar. With `trendSign = sign(dailyClose − SMA50)`, `trendPass` SHALL be true for a long only when `trendSign = +1`, and for a short only when `trendSign = −1`.

#### Scenario: Long with the trend

- **WHEN** a long signal fires and the last completed daily close is above its SMA50
- **THEN** `trendPass` is true

#### Scenario: Short against the trend

- **WHEN** a short signal fires and the last completed daily close is above its SMA50
- **THEN** `trendPass` is false

#### Scenario: Close equal to the average

- **WHEN** the last completed daily close equals its SMA50
- **THEN** `trendPass` is false for both directions

#### Scenario: Sunday session not counted as a day

- **WHEN** the 50 daily closes for the SMA are assembled across a weekend
- **THEN** the Sunday session's bar is merged into Monday's, and no Sunday bar counts as one of the 50

#### Scenario: Current day excluded

- **WHEN** a 1h signal bar closes at 14:00 GMT
- **THEN** the daily bar used is the one that closed at 00:00 GMT that day, not the day still in progress

### Requirement: Regime entry gate

The regime SHALL be evaluated only on bars where a long or short entry signal is produced and the warm-up gate is open. Then `pass = volPass AND trendPass`. With `regimeFilter=true`, an entry SHALL be opened only when `pass` is true. Otherwise the signal SHALL be logged as rejected and no position opened. With `regimeFilter=false`, the entry SHALL be opened regardless of `pass`.

#### Scenario: Filter on, both pass

- **WHEN** `regimeFilter=true` and a long signal has `volPass` and `trendPass` both true
- **THEN** the long position is opened as in the benchmark

#### Scenario: Filter on, one fails

- **WHEN** `regimeFilter=true` and a signal has `volPass` true but `trendPass` false
- **THEN** `REGIME_REJECTED` is logged, no order is sent, and a later signal can open a position

#### Scenario: Filter off still measures

- **WHEN** `regimeFilter=false` and a signal is produced
- **THEN** the regime is computed and logged, and the entry is opened whatever `pass` is

### Requirement: Missing regime data

If either regime measure cannot be computed, the strategy SHALL log `REGIME_UNAVAILABLE` with the reason, set `pass` to false, and count the event. Reasons include fewer than 500 host bars, fewer than 50 merged daily bars, ATR and close arrays of different length or with misaligned last bar times, and a non-finite value.

#### Scenario: Short history

- **WHEN** the platform returns fewer than 500 host bars for the volatility window
- **THEN** `REGIME_UNAVAILABLE reason=volWindow` is logged, the signal is treated as not passing, and `regimeUnavailable` is incremented
