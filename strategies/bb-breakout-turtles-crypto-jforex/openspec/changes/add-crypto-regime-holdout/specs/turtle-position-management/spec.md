## MODIFIED Requirements

### Requirement: Turtle N

At each entry signal, N SHALL be computed from the last 150 completed daily bid bars that end strictly before the host signal bar, built according to the instrument's trading calendar. For `5DAY` instruments, weekends are filtered and any Sunday session is merged into the following Monday. For `7DAY` instruments, every calendar day is a daily bar and nothing is merged. The computation is:
- True range: `TR_d = max(H_d - L_d, |H_d - C_{d-1}|, |L_d - C_{d-1}|)`, giving 149 TR values.
- Seed: the mean of the first 20 TR values.
- Recursion: `N_d = (19 * N_{d-1} + TR_d) / 20`.

N SHALL be frozen when the position opens and used for that position's add levels, stops and add sizes until it closes.

#### Scenario: N ignores the current day

- **WHEN** a 4h host signal fires during a daily bar that has not closed
- **THEN** N uses only daily bars that closed before that daily bar started

#### Scenario: N frozen while open

- **WHEN** a position is open and new daily bars close
- **THEN** the position's add levels and stop distance do not change

#### Scenario: Crypto N uses every day

- **WHEN** N is computed for a BTC/USD signal
- **THEN** the 150 daily bars include Saturdays and Sundays, and no bar is merged

### Requirement: Unit size

In `UNITS_ONLY` and `FULL` the Unit size SHALL be `U = S * floor(riskPerN * E_s / (S * DV))`, where `E_s` is the sizing equity and `S` is the instrument's amount step in base-currency units (1,000 for FX). When `U = 0` the entry SHALL be skipped and recorded as a `U=0` skip. For `7DAY` instruments `U` SHALL then be capped at the backtest engine's largest order (100,000 coins in the JForex tester), and each capped entry SHALL be logged and counted. Every added Unit SHALL use the same `U` as the initial Unit. Sizes MAY be fractional when `S` is below 1.

#### Scenario: Worked example

- **WHEN** `E_s = 100,000` USD, `riskPerN = 0.01`, and EURUSD N = 0.0065
- **THEN** `U = 153,000` units

#### Scenario: Floor, never round

- **WHEN** the unfloored size is 153,846 units
- **THEN** `U = 153,000`, not 154,000

#### Scenario: Crypto size in the instrument's step

- **WHEN** `E_s = 100,000,000,000` USD, `riskPerN = 0.01`, BTC/USD N = 1,250 USD and the step is 1,000 BTC
- **THEN** the sized `U` is 800,000 BTC, capped to `U = 100,000` BTC, and the entry is logged as capped
