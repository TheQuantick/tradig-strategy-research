# research-notebook

The deliverable. It presents the research result so a reader can judge it, not merely read
it.

## ADDED Requirements

### Requirement: Keep all strategy logic out of the notebook

The notebook SHALL import from the `strategy` package, call functions and render output,
and SHALL contain no indicator, signal, execution, exit, portfolio or metric logic in its
own cells.

A notebook is not a reliable unit of reproducibility — cells execute out of order and carry
stale kernel state — whereas the package is. Ambiguity Register #13 makes this the
specification's own requirement, not just an engineering preference: leaving strategy logic
inline makes Acceptance Test #2 unverifiable, since two "runs" could differ only through
accumulated cell-execution history.

#### Scenario: No computation is defined in a notebook cell

- **WHEN** the notebook's code cells are scanned
- **THEN** each is an import, a function call, an assignment of its result, or a render;
  none defines a strategy function or an indicator formula

#### Scenario: Results are accepted only from a fresh kernel

- **WHEN** results are recorded as accepted
- **THEN** they came from Restart Kernel and Run All, and the first cell states this
  requirement

### Requirement: Record full provenance in Section 0

The notebook SHALL open with the configuration hash, the frozen parameter set printed in
full, the resolved `PROJECT_ROOT`, a data file inventory with checksums, the run timestamp,
and resolved library versions.

A reader must be able to tell exactly what produced these numbers.

#### Scenario: The configuration hash appears on every figure

- **WHEN** any figure is rendered or saved
- **THEN** its caption carries the SHA-256 of `config/frozen_params.yaml`, so a chart
  produced by a parameter set that no longer exists is detectable

#### Scenario: The frozen parameter set is printed, not summarised

- **WHEN** Section 0 renders
- **THEN** every value from `config/frozen_params.yaml` appears verbatim

### Requirement: Present data quality before any performance result

The notebook SHALL render the Stage 1 coverage table and a gap timeline chart, with
defect-class gaps in a distinct colour, before any equity curve, metric or verdict.

A reader who cannot see the data-quality report first cannot interpret anything that
follows.

#### Scenario: Section 1 precedes every performance output

- **WHEN** the notebook is read top to bottom
- **THEN** the coverage table appears before the first performance figure

#### Scenario: Clustered outages are visible at a glance

- **WHEN** the gap timeline renders
- **THEN** defect-class gaps are distinguishable by colour from scheduled, holiday and
  thin-liquidity classes

### Requirement: Follow the prescribed section structure

The notebook SHALL contain, in order: Section 0 provenance; Section 1 data quality;
Section 2 feature and signal sanity, including the indicator tier table and an overlay
chart with entry and exit markers for one representative combination over a few hundred
bars; Section 3 cost model, including the cost-to-volatility heatmap with regime
boundaries; Section 4 in-sample results; Section 5 out-of-sample results; Section 6
diagnostics; Section 7 statistical evaluation with the pre-registered accept/reject table;
Section 8 findings in plain prose; Section 9 the escalation register; and an appendix
carrying the reconciled quantstats tearsheet.

The Section 2 overlay chart is the single most effective check that the signal logic does
what the specification's prose describes.

#### Scenario: The escalation register is reproduced in the notebook

- **WHEN** Section 9 renders
- **THEN** every open item appears with its provisional choice and sensitivity, so a reader
  can see which numbers would move if an item were resolved differently

#### Scenario: The findings section does not editorialise

- **WHEN** Section 8 renders
- **THEN** it states what the pipeline found, what it could not determine, and which of the
  specification's stated falsification conditions were met — and does not opine on whether
  the strategy should be traded

### Requirement: Archive every figure and table

The notebook SHALL obtain every figure from a function in the plots module returning a
`Figure`, save it under `outputs/figures/`, and write every table under `outputs/metrics/`.

#### Scenario: A figure exists on disk for every figure in the notebook

- **WHEN** the notebook completes a full run
- **THEN** each rendered figure has a corresponding file under `outputs/figures/`

#### Scenario: Headless runs set a non-interactive backend

- **WHEN** the notebook runs headless
- **THEN** the matplotlib backend is set to `Agg`

### Requirement: Apply the charting conventions

The notebook SHALL use a log vertical axis for every equity curve, a fixed colour mapping
per instrument consistent across every figure, an explicitly drawn IS/OOS boundary on every
time-series chart, explicit zero lines, units on every axis, and no dual-axis charts.

#### Scenario: Equity curves use a log axis

- **WHEN** any equity curve renders
- **THEN** its vertical axis is logarithmic

#### Scenario: The IS/OOS boundary is drawn on every time-series chart

- **WHEN** any time-series chart renders
- **THEN** a vertical line marks 2023-01-01

#### Scenario: Instrument colours are stable across figures

- **WHEN** the same instrument appears in two different figures
- **THEN** it carries the same colour in both
