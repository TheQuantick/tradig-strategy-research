## Purpose

Defines which bars the study reads, how they are checked before any metric is computed, which bars count as usable, and how prices, conversion rates and swaps turn quote-currency results into USD.

## ADDED Requirements

### Requirement: Instruments and bar files

The study SHALL use exactly these 12 FX pairs: EURUSD, USDJPY, GBPUSD, EURGBP, EURJPY, GBPJPY, AUDUSD, AUDJPY, NZDUSD, NZDJPY, USDCAD, USDCHF. For each pair, it SHALL read these files from the repository's `data/raw/`:

- 4h bid and ask: `<PAIR>_4 Hours_{Bid,Ask}_2014.08.31_2026.09.01.parquet`;
- daily bid: `<PAIR>_Daily_Bid_2013.12.31_2026.09.01.parquet`;
- 5-minute bid and ask: `<PAIR>_5 Mins_{Bid,Ask}_2014.09.01_2026.09.01.parquet`.

`timestamp` SHALL be read as the bar's open time in UTC. Bid and ask bars SHALL be joined on exact timestamps. The research run SHALL use these bars on their own grid (the New York close grid) and SHALL NOT resample them.

#### Scenario: 4h files are aligned
- **WHEN** the 24 4h files are loaded
- **THEN** each has 18,712 rows with identical timestamps, from 2014-09-01 01:00 to 2026-09-02 01:00 UTC

#### Scenario: Missing file
- **WHEN** any of the required files for a pair is missing
- **THEN** the run for that pair stops with the missing path named

### Requirement: Data-quality gate

Before any metric is computed, every file SHALL pass these checks:

- no duplicate timestamps;
- identical bid and ask timestamps;
- `low ≤ min(open, close)` and `max(open, close) ≤ high` on every bar;
- `ask close ≥ bid close` on every bar.

Known defects listed in `strategies/bb-breakout-standard/docs/raw-data-ohlc-defects.csv` and `raw-data-negative-spread-exceptions.csv` SHALL be excused by exact-value match, and those bars SHALL stay in the backtest. Any other failure SHALL stop the run. The five 4h bars with `high = low` or zero volume (NZDJPY 2, NZDUSD 1, USDCHF 2) SHALL be kept and listed in the quality report.

#### Scenario: Known defect excused
- **WHEN** a bar fails a check and matches a row of the defect CSVs exactly
- **THEN** the bar stays in the data and is listed as an accepted exception

#### Scenario: New defect
- **WHEN** a bar fails a check and matches no listed exception
- **THEN** the run stops, naming the pair, file, timestamp and check

### Requirement: Usable history

The last 4h row of each file (2026-09-02 01:00 UTC) SHALL be dropped as possibly incomplete, so the last bar used opens at 2026-09-01 21:00 UTC. No signal SHALL be evaluated before 4h bar index 300 (0-based), which is 2014-11-10 02:00 UTC. No entry SHALL be made unless 150 completed daily bars exist.

#### Scenario: Warm-up
- **WHEN** a breakout condition holds on bar index 299
- **THEN** no order and no shadow are created

#### Scenario: Last bar
- **WHEN** the run reaches the end of the data
- **THEN** the last bar processed opens at 2026-09-01 21:00 UTC

### Requirement: Daily bar close time and 5-minute membership

A daily bar's close time SHALL be the next daily bar's open time, or its open + 24 h for the last one. A 5-minute bar SHALL belong to the 4h bar whose interval contains its open time.

#### Scenario: Friday daily bar
- **WHEN** the daily bar opening Thursday 21:00 UTC is followed by one opening Sunday 21:00 UTC
- **THEN** the Thursday bar closes at Sunday 21:00 UTC

### Requirement: USD conversion

V, the USD value of a 1.0 price move per unit of base currency, SHALL use the mid close `(C + C_ask)/2` of the conversion pair:

| Pairs | V |
|---|---|
| EURUSD, GBPUSD, AUDUSD, NZDUSD | 1 |
| USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY | 1 / USDJPY mid |
| USDCAD | 1 / USDCAD mid |
| USDCHF | 1 / USDCHF mid |
| EURGBP | GBPUSD mid |

V SHALL be taken at these bars:

- **sizing:** the signal bar's close;
- **E2 exits:** the open mid of the fill bar;
- **stop exits and end of data:** the close mid of the fill bar;
- **swaps:** the 4h bar that contains the rollover.

#### Scenario: JPY-quoted pair
- **WHEN** an EURJPY position's gross P&L is 100,000 JPY and the USDJPY mid at the exit bar is 150.0
- **THEN** its USD gross P&L is 666.67 USD

### Requirement: Swaps

Each Unit SHALL be charged or credited the swap of every rollover R at 17:00 America/New_York for which `Unit fill time < R ≤ exit fill time`. The swap is swap pips × pip size × U, converted to USD with V at that rollover. Wednesday triples SHALL follow the table. The tables are:

- `strategies/MW-with-trend_filter/data/swaps/<PAIR>_swaps.parquet` for the 11 other pairs, read-only;
- `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet` for GBPJPY.

Each table's sha256 SHALL be recorded in the run manifest.

#### Scenario: Wednesday triple
- **WHEN** a Unit is held through exactly one Wednesday rollover
- **THEN** it is charged that rollover's triple swap from the table

#### Scenario: Fill at the rollover instant
- **WHEN** a Unit fills exactly at a rollover time R
- **THEN** that rollover is not charged to the Unit
