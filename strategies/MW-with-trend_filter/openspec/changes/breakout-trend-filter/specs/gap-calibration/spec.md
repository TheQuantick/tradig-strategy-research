## Purpose

Defines how the gap filter's cut-off, `min_gap`, is calculated for each pair and timeframe on in-sample data only, and how the data window is split so that every decision is made on out-of-sample trades.

## ADDED Requirements

### Requirement: In-sample / out-of-sample split

The window SHALL be split by calendar time at 2021-08-25T00:00Z, which is 60% of the span from 2014-01-01 to 2026-10-01, rounded down to the day. A trade SHALL be in-sample (IS) if its entry fill time is before the split and out-of-sample (OOS) otherwise. The split date SHALL be the same for every pair, timeframe and version. Indicators, σ and the pattern detector SHALL run continuously across the split; the split SHALL only decide which trades count where.

#### Scenario: Trade straddling the split
- **WHEN** a trade enters on 2021-08-24 and exits on 2021-08-26
- **THEN** it is an IS trade

#### Scenario: Entry exactly at the split
- **WHEN** a trade's entry fill time is 2021-08-25T00:00Z
- **THEN** it is an OOS trade

### Requirement: Calculating min_gap

For each pair and timeframe, `min_gap` SHALL be calculated from the strategy run with the gap filter off. It SHALL be the `gap_percentile`-th percentile (default 40, frozen) of the MA gap at the breakout bars of the IS trades. The percentile SHALL use linear interpolation between order statistics (Hyndman-Fan type 7): with the n gaps sorted ascending as x_1..x_n and h = (n − 1) × q + 1, where q = `gap_percentile` / 100, `min_gap` = x_⌊h⌋ + (h − ⌊h⌋) × (x_⌊h⌋+1 − x_⌊h⌋). Each `min_gap` SHALL be written to a calibration file with the pair, timeframe, n and the file's commit, and SHALL be frozen before any OOS result of a gap-filter-on run is produced.

#### Scenario: Interpolated value
- **WHEN** the IS gaps sorted ascending are 0.01, 0.02, 0.03, 0.04, 0.05, 0.06 and q = 0.40
- **THEN** h = 3.0, and `min_gap` = 0.03

#### Scenario: Between two values
- **WHEN** the IS gaps sorted ascending are 0.10, 0.20, 0.30, 0.40 and q = 0.40
- **THEN** h = 2.2, and `min_gap` = 0.20 + 0.2 × 0.10 = 0.22

#### Scenario: No OOS data used
- **WHEN** `min_gap` is calculated
- **THEN** no trade with an entry fill on or after 2021-08-25T00:00Z contributes to it

### Requirement: Minimum sample warning

Each `min_gap` SHALL be checked against n_min = ⌈1.96² × q × (1 − q) / 0.10²⌉ IS trades, which is 93 for q = 0.40. This is the sample needed for the true percentile rank of `min_gap` to lie within ±10 points of `gap_percentile` with 95% confidence. If a pair and timeframe has fewer than n_min IS trades, `min_gap` SHALL still be calculated and used, and the run log, the calibration file and the report SHALL show a warning naming the pair, the timeframe and n.

#### Scenario: Small sample on 4h
- **WHEN** a pair has 57 IS trades on 4h with the gap filter off
- **THEN** `min_gap` is calculated from those 57 gaps and a small-sample warning is shown in the log, the calibration file and the report

#### Scenario: Enough trades
- **WHEN** a pair has 210 IS trades on 1h
- **THEN** no warning is shown

### Requirement: Where versions are judged

Both versions, gap filter off and gap filter on, SHALL be judged on OOS trades only. The gap-filter-off version SHALL also be reported on the full window (all trades from 2014-01-01), marked as an extra result outside the decision.

#### Scenario: Full-window result
- **WHEN** the report is produced
- **THEN** the gap-off full-window results appear in a separate section, with no pass/fail label
