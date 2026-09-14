# metrics-and-diagnostics

Stage 9. Reduce the trade log to the numbers the pre-registration scores against, plus the
diagnostics that let a reader judge whether those numbers mean anything.

## ADDED Requirements

### Requirement: Pin every metric convention before computing any number

The pipeline SHALL fix, in configuration and stated in the output: a single equity sampling
grid applied to every combination regardless of its signal timeframe, the year-count basis,
the compounding convention, the Sharpe annualisation basis derived from that common grid,
and the risk-free rate — and SHALL use the same risk-free rate in the metrics module and
the tearsheet generator.

Maximum drawdown can only see troughs present in the sampled series, so a coarser grid
systematically understates it and inflates every drawdown-normalised ratio. Sampling
equity at different frequencies across timeframes and then comparing MDD or MAR between
them makes the comparison meaningless — and comparing combinations is the point of running
sixty.

#### Scenario: All 60 combinations share one equity grid

- **WHEN** equity curves are produced
- **THEN** every combination is marked on the same grid, and a test asserts the grids are
  identical in length and timestamps

#### Scenario: The year-count basis is stated with every annualised figure

- **WHEN** a CAGR or annualised volatility is reported
- **THEN** the basis (calendar 365.25 or trading 252) is labelled alongside it

### Requirement: Label every number gross or net

The pipeline SHALL report both gross and net figures, each explicitly labelled. An
unlabelled number is a defect.

#### Scenario: Sharpe appears twice, labelled

- **WHEN** the per-combination metrics table is rendered
- **THEN** gross Sharpe and net Sharpe appear as separate labelled columns

#### Scenario: Costs are decomposed

- **WHEN** net figures are reported
- **THEN** spread, commission and slippage contributions are separable, with slippage
  marked as assumed rather than measured

### Requirement: Compute costs per combination, never as a shared constant

The pipeline SHALL compute `c_one_way = 0.5 * spread_empirical + commission + slippage` per
instrument and per timeframe over the actual backtest window, using the pip size
appropriate to each instrument (0.01 for the five JPY-quoted pairs, 0.0001 otherwise)
wherever a figure is expressed in pips, and SHALL assert that total realised cost equals
turnover times unit cost to a tolerance of 1e-8 in return units.

Using 0.0001 for a JPY-quoted pair mis-scales its cost model by 100×.

#### Scenario: Cost accounting reconciles

- **WHEN** the trade log's summed cost columns are compared against turnover times unit
  cost
- **THEN** they agree to within 1e-8 in return units

#### Scenario: JPY pip size is applied to the five JPY-quoted pairs

- **WHEN** a spread expressed in pips is converted to return units for GBPJPY
- **THEN** a pip size of 0.01 is used, and a test with 0.0001 produces a figure 100× wrong

#### Scenario: The illustrative worked example never appears as a result

- **WHEN** the cost table is rendered
- **THEN** no value is carried over from the specification's Section 6 EURUSD/1H worked
  example, which is explicitly labelled placeholder numbers

### Requirement: Classify every combination's cost regime explicitly

The pipeline SHALL compute `C/sigma(T) = c_one_way / (sigma_bar * sqrt(T))` per combination
using the realised median holding period, and SHALL state plainly whether each sits in the
first-order regime (above ~0.2, where a negative result is plausibly attributable to costs)
or the second-order regime (below ~0.05, where costs cannot explain a negative result).

On fine timeframes this is often the primary determinant of viability, not a footnote.

#### Scenario: Every combination carries a regime verdict

- **WHEN** the cost-to-volatility table is rendered
- **THEN** each of the 60 rows carries an explicit first-order, intermediate or
  second-order label

#### Scenario: The assumed slippage value is stated beside the regime verdict

- **WHEN** a combination lands near the first-order threshold
- **THEN** the assumed slippage figure is reported alongside, since it is the term carrying
  the uncertainty there

### Requirement: Emit every diagnostic the specification mandates

The pipeline SHALL produce, per combination: exit-reason binding rates for signal exit,
protective stop and time stop; signals fired versus signals traded with the ratio; the
fixed-horizon signal test giving mean and standard error of direction-adjusted return at
`h` in `{5, 20, 100}` bars over all ungated events; turnover and annual cost drag; time in
market, trade count and holding-period distribution (median, p90, maximum) in bars and
wall-clock time; intrabar-ambiguity fraction; gap-fill incidence; and quantisation drag
distribution.

These are contractual deliverables from Section 10, not optional additions.

#### Scenario: A condition binding on under 10% of exits is reported as such

- **WHEN** the time stop accounts for fewer than 10% of a combination's exits
- **THEN** the binding-rate table says so explicitly, since removing it would barely change
  the system

#### Scenario: The fixed-horizon test is reported alongside, never instead of, the trade result

- **WHEN** Section 6 of the notebook is rendered
- **THEN** the fixed-horizon signal test appears with error bars beside the realised-trade
  result for the same combination

#### Scenario: A low traded-to-fired ratio is surfaced

- **WHEN** a combination trades a small fraction of the events that fired
- **THEN** the ratio is reported, because it changes what the backtest is evidence about

### Requirement: Run the conditioned random-entry benchmark from a seeded generator

The pipeline SHALL, per combination, hold the realised entry instants and holding lengths
fixed, randomise only the long/short direction over 1,000 Monte Carlo draws from an
explicitly seeded `numpy.random.default_rng(seed)`, and report the realised directional
Sharpe's percentile in the resulting null distribution.

Buy-and-hold is not an acceptable substitute for a directional, event-triggered system.
Drawing from bare global `numpy.random` state would break Acceptance Test #2 across kernel
runs.

#### Scenario: The benchmark reproduces across fresh processes

- **WHEN** the benchmark is run twice in separate processes
- **THEN** the null distributions are identical

#### Scenario: The realised statistic is located in the null distribution

- **WHEN** a combination's benchmark completes
- **THEN** the realised Sharpe's percentile and the corresponding p-value are reported

### Requirement: Score the pre-registered accept/reject criteria

The pipeline SHALL emit a verdict of PASS, FAIL or INSUFFICIENT DATA per combination
against the criteria fixed in advance: fewer than 30 OOS trades is INSUFFICIENT DATA and is
never scored as a pass or a fail; a PASS requires positive OOS net-of-cost Sharpe, clearing
the Bonferroni-adjusted threshold `alpha = 0.05 / 60 ≈ 0.00083`, and beating the
conditioned-random-entry benchmark at the same threshold.

The pipeline SHALL report beside every Sharpe its standard error, approximately
`1/sqrt(y)` with `y` the calendar span in years — about 0.52 on the 3.67-year OOS window —
and SHALL state that this does not improve with finer sampling.

#### Scenario: A combination with 22 OOS trades is not scored

- **WHEN** a combination completes 22 trades out of sample
- **THEN** its verdict is INSUFFICIENT DATA, and it appears in neither the pass nor the fail
  count

#### Scenario: The family size and adjusted threshold are reported

- **WHEN** the statistical evaluation section is rendered
- **THEN** the family size (60), the nominal level (0.05) and the adjusted per-combination
  threshold (≈0.00083) are stated explicitly

#### Scenario: The suppression caveat on the family size is stated

- **WHEN** the Bonferroni result is reported
- **THEN** the text states that cross-timeframe suppression makes the 60 sleeves neither
  independent nor exchangeable, so the correction is conservative — and `m` is not adjusted
  after the fact

#### Scenario: No Sharpe is quoted without its standard error, and no MAR without its MDD

- **WHEN** any Sharpe or MAR ratio is reported
- **THEN** `SE(SR)` accompanies the Sharpe and absolute maximum drawdown accompanies the
  MAR

### Requirement: Assert the absence of look-ahead automatically

The pipeline SHALL run an automated check, pre-delivery and in CI, that no predicate at
signal bar `t` (row `i`) references row `i+1` or later, and that no fill occurs at or before
the signal bar's own close.

A comment saying there is no look-ahead is not a control. A test that fails when a one-bar
shift is introduced is.

#### Scenario: A one-bar forward shift changes the results

- **WHEN** the look-ahead injection harness shifts the price series forward by one bar
- **THEN** the trade log changes materially

#### Scenario: No fill precedes its signal bar's close

- **WHEN** the trade log is scanned
- **THEN** every `entry_ts` is strictly after its `signal_ts`

### Requirement: Handle degenerate inputs without failing or fabricating

The pipeline SHALL produce an empty trade log and an INSUFFICIENT DATA verdict for a
combination with zero fired signals, rather than raising an exception or emitting a
division-by-zero NaN in the metrics table.

#### Scenario: A zero-signal combination completes cleanly

- **WHEN** a combination fires no events at all
- **THEN** its trade log is empty, its metrics row carries explicit nulls rather than NaN
  arithmetic artefacts, and its verdict is INSUFFICIENT DATA

#### Scenario: A combination with trades but no losses does not divide by zero

- **WHEN** a combination has zero losing trades
- **THEN** profit factor is reported as undefined rather than as infinity

### Requirement: Reconcile the tearsheet against the metrics module

The pipeline SHALL treat its own metrics module as the source of truth, generate the
quantstats tearsheet for presentational consistency, and report a reconciliation table of
headline figures with any difference beyond a stated tolerance called out.

quantstats applies its own conventions for annualisation, risk-free rate and drawdown, and
they may not match the pinned ones. Two unreconciled metric sets in one notebook are worse
than one.

#### Scenario: A divergence beyond tolerance is called out

- **WHEN** the tearsheet's Sharpe differs from the metrics module's by more than the stated
  tolerance
- **THEN** the reconciliation table flags the difference and names the convention
  responsible

#### Scenario: The metrics module wins

- **WHEN** the two disagree
- **THEN** every number quoted in the findings comes from the metrics module
