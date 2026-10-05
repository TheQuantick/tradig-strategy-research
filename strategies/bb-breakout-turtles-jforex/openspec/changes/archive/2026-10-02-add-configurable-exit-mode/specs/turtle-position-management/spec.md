## MODIFIED Requirements

### Requirement: Evaluation modes and parameters

The strategy SHALL expose these user-modifiable parameters, in addition to instrument and host period:
- `mode`: `FIXED`, `UNITS_ONLY` or `FULL`; default `FULL`.
- `riskPerN` (rho): default 0.01.
- `fixedUnits`: default 0.
- `exitMode`: `MIDDLE_BAND` or `FIRST_CLOSE_INSIDE`; default `MIDDLE_BAND`. It selects the host exit rule (specs/squeeze-breakout-signal - Exit signals) and has the same effect in every `mode`.

All other Turtle parameters SHALL be fixed at the spec's frozen values: nPeriod 20, nWindowDays 150, addStepN 0.5, stopN 2.0, maxUnits 4, ddStep 0.10, ddCut 0.20, maxLeverage 20, lotStepUnits 1000, anchorEquity 0.

The modes SHALL behave as follows:

| Mode | Size per entry | Adds | Stop | Drawdown scaling |
|---|---|---|---|---|
| `FIXED` | `fixedUnits` on every entry | never | 2N from entry | none |
| `UNITS_ONLY` | Turtle Unit `U` | never | 2N from entry | applied |
| `FULL` | Turtle Unit `U` | up to 4 Units | 2N ratchet | applied |

#### Scenario: FIXED never adds

- **WHEN** `mode = FIXED` and price moves more than 1/2 N in the position's favour
- **THEN** no add is submitted, and every entry has exactly `fixedUnits` units

#### Scenario: UNITS_ONLY never adds

- **WHEN** `mode = UNITS_ONLY` and price moves more than 1/2 N in the position's favour
- **THEN** no add is submitted

#### Scenario: Same entries and exits across modes when no add changed the stop

- **WHEN** the three modes are run on the same data, dates and `exitMode`, and no add changed a position's stop
- **THEN** all three produce the same entry and exit timestamps

#### Scenario: exitMode is independent of mode

- **WHEN** a run uses `mode = UNITS_ONLY` and `exitMode = FIRST_CLOSE_INSIDE`
- **THEN** the run proceeds, sizing and stops follow `UNITS_ONLY`, and host exits follow the first-close-inside rule
