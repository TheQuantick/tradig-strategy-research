## MODIFIED Requirements

### Requirement: Run header

The first lines each run writes SHALL be: `mode`, `riskPerN`, `fixedUnits`, `exitMode`, `regimeFilter`, instrument, host period, account currency, starting equity, and the host strategy name. The test start and end dates SHALL be written as observed: the first and last host bar times of the run. They SHALL be written once the run ends, in the same format.

#### Scenario: Header identifies the run

- **WHEN** a run starts
- **THEN** its log opens with the header fields before any signal, skip or fill line

#### Scenario: Observed range recorded

- **WHEN** a run ends
- **THEN** the observed first and last host bar times are written alongside the header fields

#### Scenario: Header names the exit rule

- **WHEN** a run starts with `exitMode = FIRST_CLOSE_INSIDE`
- **THEN** the header contains `exitMode=FIRST_CLOSE_INSIDE`, and a run left at the default contains `exitMode=MIDDLE_BAND`

#### Scenario: Header names the regime filter

- **WHEN** a run starts with `regimeFilter = true`
- **THEN** the header contains `regimeFilter=true` after `exitMode`, and a run left at the default contains `regimeFilter=false`

### Requirement: Run assertions

At the end of every run, the strategy SHALL report PASS or FAIL for each of these assertions:
- The count of `U_ZERO` skips is zero. Leverage and warm-up skips are reported but not asserted.
- The lookahead assertion has no violations.
- Every order was filled for its full requested amount.
- `REGIME_AVAILABLE`: no signal logged `REGIME_UNAVAILABLE`.

The overall `ASSERTIONS` verdict SHALL be PASS only when every assertion passes.

The strategy cannot enforce that the tester date range is identical across runs. It SHALL therefore make the range checkable by printing the observed range in the run header.

#### Scenario: U_ZERO skip fails the run

- **WHEN** one entry was skipped because `U = 0`
- **THEN** the `U_ZERO` assertion reports FAIL with the count

#### Scenario: Leverage skips do not fail the run

- **WHEN** three adds were skipped by the leverage cap and no other skip occurred
- **THEN** all assertions report PASS, and the `LEVERAGE` count is 3

#### Scenario: Unavailable regime fails the run

- **WHEN** any signal in the run logged `REGIME_UNAVAILABLE`
- **THEN** `ASSERT REGIME_AVAILABLE FAIL count=<n>` is logged, `ASSERTIONS` is FAIL, and the run is not counted in the holdout until fixed and rerun

## ADDED Requirements

### Requirement: Deferred deposit capture

When the account reports no equity at start, as the headless tester does, the strategy SHALL defer capturing the tester deposit, and the check that `startingEquity` does not exceed it, to the first host bar on which the account reports equity. It SHALL log `ACCOUNT_READY` with that equity, and skip host bars until then. When the account reports equity at start, as the GUI tester does, the capture and the check SHALL happen at start as before.

#### Scenario: Headless start

- **WHEN** a run starts with the account reporting 0 equity, and the first host bar sees 50,000
- **THEN** the header shows `accountEquity=0.0`, the next line is `ACCOUNT_READY accountEquity=50000.0`, and sizing uses 50,000 as the deposit

#### Scenario: Deposit too small, found late

- **WHEN** the deferred capture finds a deposit smaller than `startingEquity`
- **THEN** the run stops with the same `RUN_ABORT` message as a check at start, before any order

### Requirement: Regime constants in the run parameters

The `RUN_PARAMS` line SHALL include `volWindow=500`, `volThreshold=0.6667`, `dailySma=50` and `atrPeriod=14`, in both filter modes.

#### Scenario: Constants recorded

- **WHEN** a run starts
- **THEN** its `RUN_PARAMS` line contains `volWindow=500 volThreshold=0.6667 dailySma=50 atrPeriod=14`

### Requirement: Regime line per evaluated signal

Every signal on which the regime is evaluated SHALL emit one `REGIME` line carrying:
- the signal bar time and side;
- `volPct`, `dailyBarTime`, `dailyClose` and `dailySma50`;
- `volPass`, `trendPass`, `pass`;
- `action=ACCEPTED` or `action=REJECTED`.

A signal whose regime is unavailable SHALL also emit its `REGIME_UNAVAILABLE` line before the `REGIME` line.

#### Scenario: Filter-off run is fully tagged

- **WHEN** a `regimeFilter=false` run produces N entry signals that clear the host warm-up
- **THEN** the log has N `REGIME` lines, each with `action=ACCEPTED`

#### Scenario: Filter-on rejection is visible

- **WHEN** a `regimeFilter=true` run evaluates a signal with `pass=false`
- **THEN** its `REGIME` line has `action=REJECTED`, and no `ENTER` line follows for that bar

### Requirement: Regime counters in the run summary

`RUN_SUMMARY` SHALL include `regimeFilter`, `regimeEvaluated`, `regimeRejected` and `regimeUnavailable`.

#### Scenario: Counters add up

- **WHEN** a run ends
- **THEN** `regimeEvaluated` equals the number of `REGIME` lines, and `regimeRejected` equals the number with `action=REJECTED`, which is 0 when `regimeFilter=false`
