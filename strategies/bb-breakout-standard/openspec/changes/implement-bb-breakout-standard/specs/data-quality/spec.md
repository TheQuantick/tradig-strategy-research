# data-quality

Stage 1. A gate, not a report: it emits a verdict and the pipeline halts on failure. An
undetected gap does not produce an error, it produces a plausible-looking number.

## ADDED Requirements

### Requirement: Halt the pipeline on a defect-class gap

The pipeline SHALL classify every missing bar run against the `CME_FX` calendar as
scheduled closure, holiday closure, thin-liquidity omission, or genuine outage, and SHALL
raise `DataQualityError` and halt before any strategy logic runs when a genuine outage is
found in any series required by the run.

Scheduled, holiday and thin-liquidity classes are expected; they are counted and reported
but do not halt. Only a missing run inside an otherwise active session, longer than the
thin-liquidity threshold, is a defect.

#### Scenario: A genuine outage halts the run

- **WHEN** a 1H series is missing four consecutive bars inside an active London session on
  a non-holiday weekday
- **THEN** the check classifies the run as a genuine outage, `DataQualityError` is raised,
  and no feature, signal or trade output is produced for any combination

#### Scenario: A weekend gap does not halt the run

- **WHEN** a 1H series has no bars between Friday close and Sunday open per `CME_FX`
- **THEN** the run is classified as a scheduled closure, counted in the report, and the
  pipeline continues

#### Scenario: Missing bars are never forward-filled

- **WHEN** any gap of any class is detected
- **THEN** no synthetic bar is inserted into the series, and a test asserting that the
  post-quality bar count equals the observed bar count passes

A forward-filled bar has zero range: it corrupts True Range and therefore ATR, and it
corrupts rolling standard deviation and therefore BandWidth. The specification names this
explicitly for weekend bins built by `resample`.

### Requirement: Validate every loaded series structurally

The pipeline SHALL verify, per (instrument, timeframe, price side), that timestamps parse
to timezone-aware UTC, that the index is strictly monotonically increasing with no
duplicates, that every bar start is aligned to the timeframe grid, that OHLC coherence
holds on every row (`L <= min(O,C)` and `max(O,C) <= H`, all values finite and strictly
positive), and that paired bid and ask series have identical timestamp sets with
`ask >= bid` on every bar.

#### Scenario: A DST-duplicated timestamp is reported, not silently dropped

- **WHEN** a series contains two rows with the same timestamp across a DST transition
- **THEN** the duplicate is reported by count and timestamp and the run fails the
  structural check; the pipeline does not deduplicate silently

#### Scenario: A misaligned bar start is a parsing error

- **WHEN** a 15m series contains a bar starting at 09:07 UTC
- **THEN** grid alignment fails and the check reports the offending timestamps

#### Scenario: A negative spread is reported, never clipped

- **WHEN** any bar has `ask_close < bid_close`
- **THEN** the bar is reported by count and timestamp as a defect and the value is left
  unmodified

### Requirement: Draw warm-up from history before the in-sample start

The pipeline SHALL ingest at least 119 bars preceding 2015-01-01 for every combination, so
that the first tradeable bar is the in-sample start date rather than 119 bars after it,
and SHALL fail the gate for any combination where that pre-history is unavailable.

Without this, each timeframe loses a different amount of in-sample history and the
combinations stop being comparable — at 1D, 119 bars is roughly 5.5 calendar months of the
window silently deleted.

#### Scenario: Insufficient pre-history fails the combination

- **WHEN** a 1D series begins on 2015-01-01 with no earlier rows
- **THEN** the gate reports insufficient warm-up pre-history for that combination and the
  run fails rather than starting the first tradeable bar in mid-2015

#### Scenario: Adequate pre-history sets the first tradeable index to the IS start

- **WHEN** a 1D series begins in mid-2014 with more than 119 bars before 2015-01-01
- **THEN** the recorded first tradeable bar is the first bar on or after 2015-01-01

### Requirement: Verify conversion-instrument and intrabar-proxy coverage

The pipeline SHALL verify that every conversion instrument named by Eq. (24) has a bar at
the same `bar_start_ts` as each traded instrument's signal bar, counting exact matches and
nearest-prior-bar fallbacks separately and failing the gate when fallbacks exceed a
pre-declared threshold; and SHALL verify that the 5-minute series of each instrument covers
every trade's holding window with no defect-class gaps.

#### Scenario: Excess conversion fallbacks fail the gate

- **WHEN** more than the declared threshold of EURJPY signal bars have no exact-timestamp
  USDJPY bar and fall back to the nearest prior bar
- **THEN** the gate fails for that combination and the fallback count and timestamps are
  reported

#### Scenario: A 5m proxy gap inside a holding window fails the gate

- **WHEN** a 4H trade's holding window spans a defect-class gap in that instrument's 5m
  series
- **THEN** the gate fails, because the protective stop cannot be resolved at the resolution
  the specification requires over that window

### Requirement: Report data quality before any performance result

The pipeline SHALL write a machine-readable report under `outputs/quality/` with one row
per (instrument, timeframe, price side) carrying observed and expected bar counts, gaps by
class, defect count, coverage percentage and a PASS/FAIL flag, together with the
distributional sanity checks (annualised volatility, kurtosis, returns beyond ten standard
deviations listed individually with timestamps, price-level plausibility, and the spread
distribution's median, 90th and 99th percentiles per instrument and timeframe).

The spread distribution is not decoration here: the cost model consumes it directly.

#### Scenario: A mis-scaled file is caught before it reaches the strategy

- **WHEN** a USDJPY file is loaded with prices around 1.5 instead of around 150
- **THEN** the price-level plausibility check flags the instrument and the report marks it
  FAIL

#### Scenario: The report exists before any metric is computed

- **WHEN** the pipeline runs end to end
- **THEN** `outputs/quality/` is populated before any trade log or metrics table is
  written, and the notebook renders the coverage table before any performance figure
