# regime-filter Specification

## Purpose
TBD - created by archiving change add-regime-filter-holdout. Update Purpose after archive.

## Requirements

### Requirement: Regime filter parameter

The strategy SHALL expose a boolean `@Configurable` parameter `regimeFilter`, default `false`. With `regimeFilter=false`, the strategy SHALL open and close exactly the same positions as the TSR-8 build on the same data and settings.

#### Scenario: Default reproduces the TSR-7 R1 run

- **WHEN** the new build runs with `regimeFilter=false`, `mode=UNITS_ONLY` and `exitMode=MIDDLE_BAND` on EUR/USD 4h with TSR-7's range and tester settings
- **THEN** every `POSITION_CLOSED` line matches TSR-7 row 10's log in side, cause, net, z and exit time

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

The strategy SHALL take the last daily bar completed at or before the close of signal bar `t`, with any Sunday session merged into the following Monday as `TurtleMath.mergeSundays` does for N. It SHALL compute the 50-bar simple moving average of the merged daily closes ending at that bar. With `trendSign = sign(dailyClose − SMA50)`, `trendPass` SHALL be true for a long only when `trendSign = +1`, and for a short only when `trendSign = −1`.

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

#### Scenario: Day that ends with the signal bar

- **WHEN** a 1h signal bar opens at 23:00 GMT and closes at 00:00 GMT
- **THEN** the daily bar used is the one that closed at that 00:00 GMT

### Requirement: Regime entry gate

The regime SHALL be evaluated only on host bars where `signal()` returns a long or short entry (which happens only while flat) and the host warm-up gate is open, before `onEntrySignal`. Then `pass = volPass AND trendPass`. With `regimeFilter=true`, `onEntrySignal` SHALL be called only when `pass` is true. Otherwise the signal SHALL be logged as rejected and no order sent. With `regimeFilter=false`, `onEntrySignal` SHALL be called regardless of `pass`.

#### Scenario: Filter on, both pass

- **WHEN** `regimeFilter=true` and a long signal has `volPass` and `trendPass` both true
- **THEN** `onEntrySignal` runs as in the TSR-8 build, with its own skips unchanged

#### Scenario: Filter on, one fails

- **WHEN** `regimeFilter=true` and a signal has `volPass` true but `trendPass` false
- **THEN** the `REGIME` line has `action=REJECTED`, no order is sent, and a later signal can open a position

#### Scenario: Filter off still measures

- **WHEN** `regimeFilter=false` and an entry signal clears the host warm-up
- **THEN** the regime is computed and logged with `action=ACCEPTED`, and `onEntrySignal` runs whatever `pass` is

#### Scenario: Not evaluated while positioned

- **WHEN** an entry cross occurs while a position is open
- **THEN** only `ENTRY_IGNORED` is logged, and no `REGIME` line is written

### Requirement: Missing regime data

If either regime measure cannot be computed, the strategy SHALL log `REGIME_UNAVAILABLE` with the reason, set `pass` to false, and count the event. The reasons are `volWindow` (fewer than 500 host bars, ATR and close arrays of different length, or a newest bar other than `t`), `dailyWindow` (fewer than 50 merged daily bars), `dailyLookahead` (the newest daily bar ends after the close of `t`) and `nonFinite` (a non-finite ATR, close or average).

#### Scenario: Short history

- **WHEN** the platform returns fewer than 500 host bars for the volatility window
- **THEN** `REGIME_UNAVAILABLE reason=volWindow` is logged, the signal is treated as not passing, and `regimeUnavailable` is incremented

#### Scenario: Daily bar from the future

- **WHEN** the newest daily bar fetched for the trend ends after the close of the signal bar
- **THEN** `REGIME_UNAVAILABLE reason=dailyLookahead` is logged and the signal is treated as not passing
