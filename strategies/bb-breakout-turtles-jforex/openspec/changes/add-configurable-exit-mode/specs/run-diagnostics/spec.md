## MODIFIED Requirements

### Requirement: Run header

The first lines each run writes SHALL be: `mode`, `riskPerN`, `fixedUnits`, `exitMode`, instrument, host period, account currency, starting equity, and the host strategy name. The test start and end dates SHALL be written as observed: the first and last host bar times of the run. They SHALL be written once the run ends, in the same format.

#### Scenario: Header identifies the run

- **WHEN** a run starts
- **THEN** its log opens with the header fields before any signal, skip or fill line

#### Scenario: Observed range recorded

- **WHEN** a run ends
- **THEN** the observed first and last host bar times are written alongside the header fields

#### Scenario: Header names the exit rule

- **WHEN** a run starts with `exitMode = FIRST_CLOSE_INSIDE`
- **THEN** the header contains `exitMode=FIRST_CLOSE_INSIDE`, and a run left at the default contains `exitMode=MIDDLE_BAND`
