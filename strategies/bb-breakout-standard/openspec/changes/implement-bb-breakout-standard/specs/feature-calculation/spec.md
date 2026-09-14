# feature-calculation

Stage 2. Every indicator as a pure, vectorised, stateless function of the price series.
Nothing in this stage knows about positions.

## ADDED Requirements

### Requirement: Compute indicators as pure vectorised functions of the bid series

The pipeline SHALL expose one function per indicator with signature
`f(df: DataFrame, **params) -> Series`, holding no hidden state and never mutating its
input, computing the middle band, population standard deviation, upper and lower bands,
BandWidth, the squeeze threshold, the squeeze indicator, True Range and Wilder's ATR from
the **bid** close series in float64.

Signals are computed on the bid series consistently across all 60 combinations; the ask
series reaches the pipeline only at the fill and cost layers.

#### Scenario: Indicator functions do not mutate their input

- **WHEN** any indicator function is called on a DataFrame
- **THEN** the input DataFrame compares equal to its pre-call copy

#### Scenario: float32 input is rejected or upcast

- **WHEN** a price series arrives as float32
- **THEN** it is upcast to float64 before any rolling standard deviation is computed,
  because rolling stdev on a high-numeric-level instrument subtracts nearly equal large
  numbers and float32 loses meaningful precision

### Requirement: Pin every statistical convention the specification names

The pipeline SHALL use population standard deviation (`ddof=0`), Wilder's smoothing for
ATR (an exponentially weighted mean with `alpha = 1/14` and `adjust=False`, never a 14-bar
simple mean of True Range), and linear interpolation for the rolling 10th-percentile
BandWidth threshold over a 100-value window inclusive of the current bar.

Each of these has a library default that differs from what the specification requires, and
each substitution is silent.

#### Scenario: Sample standard deviation is detected by fixture

- **WHEN** the band function is computed on a fixture whose population and sample standard
  deviations are known and differ by the factor `sqrt(20/19)`
- **THEN** the computed value matches the population figure to floating-point tolerance,
  and a deliberately `ddof=1` variant fails the same assertion

#### Scenario: Wilder's ATR is distinguished from a simple mean

- **WHEN** ATR is computed on a fixture where Wilder's smoothing and a 14-bar simple mean
  of True Range give different answers
- **THEN** the computed value matches the Wilder figure

#### Scenario: The percentile interpolation method is pinned explicitly

- **WHEN** the squeeze threshold is computed on a 100-value window whose 10th percentile
  falls between two observations
- **THEN** the result matches linear interpolation, and the call passes the interpolation
  method explicitly rather than relying on a library default that has changed across pandas
  versions

### Requirement: Assert the BandWidth algebraic identity

The pipeline SHALL assert `BW_t == 4 * s_t / BB0_t` to floating-point tolerance on every
computed series, per Eq. (11).

The specification calls for this as a cheap assertion: if BandWidth computed from the bands
disagrees with `4s/BB0`, the band construction itself is wrong, and one line catches the
whole class of error.

#### Scenario: A broken band construction fails the identity

- **WHEN** the upper band is computed with a multiplier of 2.0 and the lower with 1.9
- **THEN** the identity assertion fails and raises rather than producing a BandWidth series

#### Scenario: The identity holds on real data

- **WHEN** BandWidth is computed over a full EURUSD 1H series
- **THEN** the identity holds on every non-NaN row within tolerance

### Requirement: Preserve warm-up NaNs and publish the first tradeable index

The pipeline SHALL leave indicator warm-up values as NaN without filling them, SHALL assert
the first non-NaN index of every indicator is where the specification predicts, and SHALL
publish a first legally tradeable index of 119 to every downstream stage.

Where an indicator consumes more warm-up than the specification assumes, the maximum is
taken and the difference is stated.

#### Scenario: Warm-up NaNs are not filled

- **WHEN** the feature table for any combination is produced
- **THEN** rows 0 through 118 carry NaN for the squeeze threshold and no value has been
  forward-filled, back-filled or zero-filled

#### Scenario: The first tradeable index is honoured downstream

- **WHEN** the signal and engine stages receive the feature table
- **THEN** no position is opened before row index 119 in any of the 60 combinations

### Requirement: Record the implementation tier of every indicator

The pipeline SHALL record, per indicator, whether it was implemented in Tier 1
(numpy/pandas), Tier 2 (TA-Lib) or Tier 3 (hand-rolled), and SHALL cross-check every Tier 2
indicator against a Tier 1 reference implementation on a fixture to a stated tolerance.

The chain runs numpy/pandas first, TA-Lib second, hand-rolled last. All four indicator
families in this specification are expressible in Tier 1, so a Tier 2 or Tier 3 entry in
the table is a finding worth a reader's attention rather than a routine detail.

#### Scenario: A Tier 2 indicator disagreeing with its reference blocks delivery

- **WHEN** a TA-Lib ATR is used and disagrees with the pandas Wilder reference beyond the
  stated tolerance on the fixture
- **THEN** the cross-check test fails, and the cause is resolved before the indicator is
  used rather than the tolerance being widened

#### Scenario: The tier table reaches the notebook

- **WHEN** the notebook renders Section 2
- **THEN** a table lists each indicator with its tier, so a reader can see which parts of
  the feature set are auditable source, which are a third-party binary, and which are new
  code

### Requirement: Take every parameter from the frozen configuration

The pipeline SHALL read every indicator parameter from `config/frozen_params.yaml` and
SHALL contain no numeric literal in the features module other than mathematical constants.

#### Scenario: No strategy constant is hard-coded

- **WHEN** the features module is scanned for numeric literals
- **THEN** the values 20, 2.0, 100, 0.10 and 14 appear only as configuration lookups

#### Scenario: The configuration hash travels with the feature table

- **WHEN** a feature table is persisted to Parquet under `data/interim/`
- **THEN** the SHA-256 of the frozen parameter file is written into the file metadata
