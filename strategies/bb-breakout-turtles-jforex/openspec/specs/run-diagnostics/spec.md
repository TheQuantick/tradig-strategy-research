# run-diagnostics Specification

## Purpose

Makes every one of the 60 manual Historical Tester runs self-describing, self-checking and comparable. It covers the run header, arithmetic self-checks at start, the logs and aggregates needed to judge hypotheses (A) and (B), the matched size that configures R0, and the assertions that expose failures an equity curve hides.

## Requirements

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

### Requirement: Start-up self-checks

Before any order is placed, the run SHALL check the position-management arithmetic against known values. It SHALL stop with a message naming the failed check if any of these does not hold:
- N recursion: on a fixed 25-day series, N for days 21 to 25 matches hand-computed values to 1e-12.
- Unit size: 153,000 at 100,000 USD equity; 123,000 at 88,000 USD equity (EURUSD, N = 0.0065).
- Add levels and stops: the ladder from a 1.09000 long with N = 0.0065. `L(k)` equals 2.0, 3.5, 4.5 and 5.0 percent.
- Gap re-basing: an add filled at 1.09345 gives stop 1.08045 and next trigger 1.09670.
- Stop monotonicity across the ladder.
- Unit limit: no fifth Unit. The leverage-cap rejection applies above 20 times equity.
- Drawdown boundary: `k = 1` at 10.00% and `k = 0` at 9.99%.
- Matched size: on a fixed 3-trade record, the matched `fixedUnits` equals the formula in the matched-size requirement.

#### Scenario: All checks pass

- **WHEN** the run starts with correct arithmetic
- **THEN** a single line reports every self-check as passed, and the run proceeds

#### Scenario: A check fails

- **WHEN** any self-check produces a value that differs from its expected value
- **THEN** the run stops before the first bar is evaluated, with a message naming the check, the expected value and the actual value

### Requirement: Per-fill log

Every fill SHALL be logged with: instrument, time, Unit index (1-4), fill price, trigger price, slippage, N, U, stop after the fill, `E_s`, and `k`.

#### Scenario: Add fill logged

- **WHEN** Unit 2 of a long fills
- **THEN** a fill line reports Unit index 2, its trigger level, its fill price, the difference between them, and the new common stop

### Requirement: Per-position log

Every closed position SHALL be logged with:
- Units at exit;
- the exit reason, either `STOP` or `HOST_EXIT`;
- P&L per Unit and total P&L in account currency;
- P&L in N units (`z`).

#### Scenario: Stopped 2-Unit position

- **WHEN** a 2-Unit long is closed by its stop
- **THEN** the position line reports 2 Units, reason `STOP`, and one P&L figure per Unit

### Requirement: Aggregate diagnostics

At the end of the run the strategy SHALL report:
- P&L by Units at exit (1, 2, 3, 4): mean, count and total.
- The summed P&L of added Units (Units 2-4 only) and the mean per add.
- The percentage of positions reaching each Unit count.
- The percentage of exits by `STOP` and by `HOST_EXIT`.
- `Cov(N, z)` across positions.
- Net P&L, profit factor, max drawdown, largest single-position loss, standard deviation of losing positions' P&L, number of fills, and total costs.

It SHALL also report `insufficient data` when fewer than 30 positions closed.

#### Scenario: Low-count run flagged

- **WHEN** a run closes 22 positions
- **THEN** the summary reports the statistics and the `insufficient data` flag

### Requirement: Skip log

Every rejected entry or add SHALL be logged once, with time and reason. The reason SHALL be one of `WARMUP_HOST`, `WARMUP_DAILY`, `U_ZERO` or `LEVERAGE`. The run summary SHALL report the count per reason.

#### Scenario: Leverage skip counted

- **WHEN** an add is rejected by the leverage cap
- **THEN** one `LEVERAGE` skip line is written, and the end-of-run `LEVERAGE` count includes it

### Requirement: Lookahead assertion

For every entry, the run SHALL log both the host signal bar time and the close time of the last daily bar used for N. It SHALL assert that the daily bar ended strictly before the host signal bar closed. The number of violations SHALL be reported at the end of the run.

#### Scenario: Violation reported

- **WHEN** a daily bar used for N ends at or after the host signal bar's close
- **THEN** the violation is logged at that entry, and the end-of-run lookahead assertion reports FAIL

### Requirement: Matched size for R0

In `UNITS_ONLY` runs, the end-of-run output SHALL print the matched constant size for R0:

`fixedUnits = 1000 * floor(mean(U * DV) / (1000 * mean(DV)))`

The means are taken over the run's positions. The value SHALL be printed so that it can be pasted directly into the `fixedUnits` parameter.

#### Scenario: R1 prints R0's size

- **WHEN** a `UNITS_ONLY` run ends
- **THEN** it prints a `fixedUnits` value that is a positive multiple of 1,000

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
