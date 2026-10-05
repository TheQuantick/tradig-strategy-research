## MODIFIED Requirements

### Requirement: Volatility regime

At the close of signal bar `t`, the strategy SHALL compute `a_k = ATR14[k] / close[k]` for the 500 host-period bars ending at `t` inclusive. Both series SHALL be bid-side and filtered by the instrument's trading calendar (the weekend filter for `5DAY` instruments, no filter for `7DAY` instruments), and ATR SHALL be the platform's 14-period ATR. The strategy SHALL set `volPct = count(a_k ≤ a_t) / 500` and `volPass = volPct > 2/3`.

#### Scenario: Top tercile passes

- **WHEN** `a_t` is greater than or equal to 400 of the 500 values
- **THEN** `volPct = 0.8` and `volPass` is true

#### Scenario: Exactly two thirds does not pass

- **WHEN** `volPct` equals 2/3 to double precision
- **THEN** `volPass` is false, because the comparison is strict

#### Scenario: Signal bar included

- **WHEN** the volatility rank is computed for a signal at bar `t`
- **THEN** the window's newest bar is `t` itself, not `t-1`

#### Scenario: Crypto window spans weekends

- **WHEN** the volatility rank is computed for a 1h ETH/USD signal
- **THEN** the 500 bars include weekend hours

### Requirement: Daily trend regime

The strategy SHALL take the last daily bar completed at or before the close of signal bar `t`, built according to the instrument's trading calendar: for `5DAY` instruments any Sunday session is merged into the following Monday as `TurtleMath.mergeSundays` does for N; for `7DAY` instruments every calendar day is a bar and nothing is merged. It SHALL compute the 50-bar simple moving average of those daily closes ending at that bar. With `trendSign = sign(dailyClose − SMA50)`, `trendPass` SHALL be true for a long only when `trendSign = +1`, and for a short only when `trendSign = −1`.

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

- **WHEN** the 50 daily closes for the SMA of a `5DAY` instrument are assembled across a weekend
- **THEN** the Sunday session's bar is merged into Monday's, and no Sunday bar counts as one of the 50

#### Scenario: Crypto weekend days counted

- **WHEN** the 50 daily closes for a BTC/USD signal are assembled
- **THEN** Saturdays and Sundays are among them as full days

#### Scenario: Current day excluded

- **WHEN** a 1h signal bar closes at 14:00 GMT
- **THEN** the daily bar used is the one that closed at 00:00 GMT that day, not the day still in progress

#### Scenario: Day that ends with the signal bar

- **WHEN** a 1h signal bar opens at 23:00 GMT and closes at 00:00 GMT
- **THEN** the daily bar used is the one that closed at that 00:00 GMT
