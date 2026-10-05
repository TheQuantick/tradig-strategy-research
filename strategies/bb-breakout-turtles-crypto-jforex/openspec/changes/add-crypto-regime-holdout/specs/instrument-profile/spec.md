## ADDED Requirements

### Requirement: Instrument profile

At run start, once the platform has loaded the instrument's trading data, the strategy SHALL determine for its instrument:
- the **trading calendar**: `5DAY` for instruments that close at weekends (FX), or `7DAY` for instruments that trade every day (BTC/USD, ETH/USD);
- the **amount step**: the smallest order the backtest engine accepts, in units of the base currency, also used as the size step (1,000 units for FX and for crypto in the JForex tester; the platform's reported minimum is logged);
- the **order-amount unit**: the factor between a size in base-currency units and the amount the platform's order API expects.

For FX instruments the profile SHALL reproduce the values the FX strategy (`BbTurtleBreakout`) uses: `5DAY`, a 1,000-unit step, and amounts in millions of units. A run SHALL stop at start with a message naming the instrument if the profile cannot be determined.

#### Scenario: FX profile unchanged

- **WHEN** a run starts on EUR/USD
- **THEN** the profile is `5DAY`, a step of 1,000 units, and amounts in millions, as in the FX strategy

#### Scenario: Crypto profile

- **WHEN** a run starts on BTC/USD
- **THEN** the profile is `7DAY`, with the tester's enforced 1,000-coin minimum as the step, the platform's reported minimum logged, and amounts in millions

#### Scenario: Profile not available

- **WHEN** the instrument's minimum trade amount cannot be read after login
- **THEN** the run stops before any order with a message naming the instrument and the missing value

### Requirement: Calendar-dependent bar filter

Every price window the strategy reads (the Bollinger bands, the host bars for the volatility rank, and the daily bars for N and the trend) SHALL exclude closed-market periods according to the instrument's calendar. For `5DAY` instruments the weekend filter SHALL apply as before. For `7DAY` instruments no weekend filter SHALL apply, and every calendar day SHALL count.

#### Scenario: Crypto weekend bars kept

- **WHEN** a 4h BTC/USD signal is evaluated on a Monday
- **THEN** the band and volatility windows include the Saturday and Sunday bars

#### Scenario: FX weekend bars still excluded

- **WHEN** a 4h EUR/USD signal is evaluated on a Monday
- **THEN** no weekend bar is in any window, as in the FX strategy
