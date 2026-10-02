## ADDED Requirements

### Requirement: Regime settings in the run header

The `RUN start` line SHALL include `regimeFilter=<true|false>`, `volWindow=500`, `volThreshold=0.6667` and `dailySma=50`.

#### Scenario: Header names the variant

- **WHEN** a run starts with `regimeFilter=true`
- **THEN** the first `RUN start` line contains `regimeFilter=true volWindow=500 volThreshold=0.6667 dailySma=50`

### Requirement: Regime line per signal

Every evaluated signal SHALL emit one `REGIME` line carrying:
- the signal bar time and side;
- `volPct`, `dailyBarTime`, `dailyClose` and `dailySma50`;
- `volPass`, `trendPass`, `pass`;
- `action=OPEN` or `action=REJECTED`.

#### Scenario: Filter-off run is fully tagged

- **WHEN** a `regimeFilter=false` run produces N post-warm-up signals while flat
- **THEN** the log has N `REGIME` lines, each with `action=OPEN`

### Requirement: Commission and net R per position

`POSITION_CLOSED` SHALL additionally carry:
- `commissionUsd`, the position's commission from `IOrder.getCommissionInUSD()`;
- `rNet = (pnlAccountCcy − commissionUsd) / (0.005 × equityAtEntry)`.

#### Scenario: Net R reconciles with equity

- **WHEN** a run ends with every position closed
- **THEN** `Σ(pnlAccountCcy − commissionUsd)` over its `POSITION_CLOSED` lines equals `endingEquity − startingEquity` to within 1 USD per position

### Requirement: Regime counters and assertion in the run summary

`RUN_SUMMARY` SHALL include `regimeEvaluated`, `regimeRejected` and `regimeUnavailable`, and a `regimeAvailabilityAssertion` that is `PASS` only when `regimeUnavailable = 0`.

#### Scenario: Unavailable regime fails the run

- **WHEN** any signal in the run logged `REGIME_UNAVAILABLE`
- **THEN** `regimeAvailabilityAssertion=FAIL(<count>)` and the run is not counted in the holdout until fixed and rerun
