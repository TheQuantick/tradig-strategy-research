## Purpose

Loads the Dukascopy bid/ask bars that every run uses. It joins the two legs of a spread into one pair frame, checks the files for defects, converts quote-currency amounts to USD, and supplies the swap paid or earned at each rollover.

## ADDED Requirements

### Requirement: Pair frame
The system SHALL build one pair frame per spread and timeframe from `data/raw/<PAIR>_<TF>_{Bid,Ask}_<start>_2026.09.01.parquet`, where `<TF>` is `15 Mins`, `Hourly` or `4 Hours`. It SHALL read `timestamp` (UTC, bar open), `open` and `close` from each file, and join bid and ask of both legs on exact timestamps (inner join). Leg A is the first pair as written. Row 0 is the first common bar. A bar missing in either leg SHALL be dropped, never forward-filled. Mid close = (bid close + ask close) / 2, and mid open likewise.

#### Scenario: Row counts of the confirmation pairs
- **WHEN** the pair frame of any confirmation pair is built
- **THEN** it has 299,300 rows on 15m, 74,825 on 1h and 18,712 on 4h, and its last bar opens at 2026-09-02 02:45, 02:00 and 01:00 UTC respectively

#### Scenario: Bar missing in one leg
- **WHEN** a timestamp exists in leg A's files but not in leg B's
- **THEN** that timestamp is absent from the pair frame, and no value is carried over from a neighbouring bar

#### Scenario: Missing or duplicate file
- **WHEN** zero or more than one file matches a pair, timeframe and side
- **THEN** loading stops with an error naming the pair, timeframe and side

### Requirement: Data-quality gate
Before any indicator is computed on a pair, the system SHALL run the quality gate on every file it uses. The gate checks:
- no duplicate timestamps;
- identical bid and ask timestamps;
- `low ≤ min(open, close)` and `max(open, close) ≤ high`;
- `ask close ≥ bid close`.

Known, accepted defects SHALL be excused only by an exact-value match against `strategies/bb-breakout-standard/docs/raw-data-ohlc-defects.csv` and `raw-data-negative-spread-exceptions.csv`. Any other defect SHALL stop the run. The gate SHALL write one report per pair and timeframe.

#### Scenario: Known defect excused
- **WHEN** a file contains a defect whose exact values are listed in an exception file
- **THEN** the gate passes, and the report lists the defect as excused

#### Scenario: New defect
- **WHEN** a file contains a defect that is not listed
- **THEN** the gate fails, the run stops before any indicator is computed, and the report lists the bar and the check that failed

#### Scenario: Coverage of the confirmation set
- **WHEN** the frozen run starts
- **THEN** a passing gate report exists for every file of NZDUSD, USDCAD, EURUSD, GBPUSD, AUDJPY, NZDJPY, EURJPY, GBPJPY and USDJPY on 15m, 1h and 4h

### Requirement: USD conversion
The system SHALL provide V_t, the USD value of a 1.0 price move per unit of base currency, for each leg and bar:
- V = 1 for USD-quoted pairs (NZDUSD, EURUSD, GBPUSD, AUDUSD);
- V = 1 / USDCAD mid close for USDCAD;
- V = 1 / USDJPY mid close, from USDJPY bars of the same timeframe, for AUDJPY, NZDJPY, EURJPY and GBPJPY.

Sizing SHALL use V from mid closes at the signal bar. The quote-currency P&L of a trade SHALL be converted with V from the mid open at the exit fill bar, as in spec Section 5. USDJPY SHALL be loaded for conversion only and never traded. If the conversion pair has no bar at a needed timestamp, the last USDJPY bar before it SHALL be used, and the case SHALL be counted in the diagnostics. Conversion feeds only the USD account, never the test statistic.

#### Scenario: JPY-quoted leg
- **WHEN** a trade on EURJPY/GBPJPY closes at an exit fill bar where the USDJPY mid open is 150.00
- **THEN** its quote-currency P&L is converted to USD with V = 1/150

#### Scenario: Conversion bar missing
- **WHEN** USDJPY has no bar at a timestamp the JPY pair frame needs for conversion
- **THEN** the last earlier USDJPY bar is used, the case is counted, and the bp statistic is unaffected

### Requirement: Swap tables and rollover window
The system SHALL read swaps from the reconstructed tables, read-only:
- GBPJPY from `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet`;
- every other leg from `strategies/MW-with-trend_filter/data/swaps/<PAIR>_swaps.parquet`.

A rollover at instant R (17:00 America/New_York) SHALL be charged to a position when entry fill time < R ≤ exit fill time, for that leg's side. The table's pips already include the day count, so a Wednesday rollover holds the triple. Each table's path and sha256 SHALL be recorded in the run manifest. The tables SHALL cover the rollovers from the first legal signal to 2026-09-02.

#### Scenario: One rollover crossed
- **WHEN** a trade fills at 16:59 New York time and closes at 17:01 the same day
- **THEN** it is charged exactly one rollover on each leg

#### Scenario: No rollover crossed
- **WHEN** a trade fills and closes between two rollovers
- **THEN** it is charged no swap

#### Scenario: Wednesday triple
- **WHEN** a trade is held through a Wednesday rollover
- **THEN** that rollover is charged at the table's triple value

#### Scenario: Fill exactly at the rollover
- **WHEN**, on real 4h bar timestamps in summer time and in winter time, a trade's entry fill is at exactly 17:00 New York
- **THEN** that rollover is not charged; and **WHEN** a trade's exit fill is at exactly 17:00 New York, **THEN** that rollover is charged
