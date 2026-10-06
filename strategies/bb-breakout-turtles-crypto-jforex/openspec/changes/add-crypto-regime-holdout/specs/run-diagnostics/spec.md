## ADDED Requirements

### Requirement: Instrument profile in the run parameters

The `RUN_PARAMS` line SHALL include the instrument profile: `calendar=<5DAY|7DAY>`, `amountStep=<base units>`, `minAmount=<base units>` and `amountUnit=<factor>`. It SHALL be written once the profile is known, before any signal.

#### Scenario: Profile recorded for FX

- **WHEN** a EUR/USD run starts
- **THEN** its `RUN_PARAMS` contain `calendar=5DAY amountStep=1000` and the FX amount unit

#### Scenario: Profile recorded for crypto

- **WHEN** a BTC/USD run starts
- **THEN** its `RUN_PARAMS` contain `calendar=7DAY`, the step, the platform's reported minimum and increment, the amount unit and `maxUnits=100000`, and its `RUN_SUMMARY` contains `unitsCapped`
