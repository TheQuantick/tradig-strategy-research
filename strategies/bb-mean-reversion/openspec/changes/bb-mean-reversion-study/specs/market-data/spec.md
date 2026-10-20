## Purpose

Defines which bars the study reads on each of its four timeframes, how they are checked before any metric is computed, which bars count as usable, how 5-minute bars map to the traded bars, and how prices, conversion rates and swaps turn quote-currency results into USD.

## ADDED Requirements

### Requirement: Instruments, timeframes and bar files

The study SHALL use exactly these 12 FX pairs: EURUSD, USDJPY, GBPUSD, EURGBP, EURJPY, GBPJPY, AUDUSD, AUDJPY, NZDUSD, NZDJPY, USDCAD, USDCHF. It SHALL run on exactly four timeframes: 5 minutes, 15 minutes, 1 hour and 4 hours. Each timeframe SHALL be a separate, complete run.

For each pair and timeframe it SHALL read the bid and ask files `data/raw/<PAIR>_<TF>_{Bid,Ask}_<start>_2026.09.01.parquet`, with `<TF>` one of `5 Mins`, `15 Mins`, `Hourly`, `4 Hours`. The 5-minute files `data/raw/<PAIR>_5 Mins_{Bid,Ask}_2014.09.01_2026.09.01.parquet` SHALL also serve as the intrabar bars for every timeframe.

`timestamp` SHALL be read as the bar's open time in UTC. Bid and ask bars SHALL be joined on exact timestamps. The research runs SHALL use the `data/raw` bars on their own grid and SHALL NOT resample them.

#### Scenario: Files of one timeframe are aligned
- **WHEN** the 24 files of one timeframe are loaded
- **THEN** they all have identical timestamps, with 897,900 rows (5m), 299,300 rows (15m), 74,825 rows (1h) or 18,712 rows (4h)

#### Scenario: Start of the files
- **WHEN** the files are loaded
- **THEN** the 5m, 15m and 1h files start at 2014-09-01 03:00 UTC and the 4h files at 2014-09-01 01:00 UTC

#### Scenario: Missing file
- **WHEN** any required file for a pair and timeframe is missing
- **THEN** the run for that pair and timeframe stops with the missing path named

### Requirement: Data-quality gate

Before any metric is computed, every file SHALL pass these checks:

- no duplicate timestamps;
- identical bid and ask timestamps;
- `low ≤ min(open, close)` and `max(open, close) ≤ high` on every bar;
- `ask close ≥ bid close` on every bar.

Known defects listed in `strategies/bb-breakout-standard/docs/raw-data-ohlc-defects.csv` and `raw-data-negative-spread-exceptions.csv` SHALL be excused by exact-value match, and those bars SHALL stay in the backtest. Any other failure SHALL stop the run and SHALL be listed for the originator. No metric SHALL be reported for a pair and timeframe with an undecided defect. The 5-minute and 15-minute files have not been through this gate before, so the gate SHALL run on all 96 files before any engine result is produced.

#### Scenario: Known defect excused
- **WHEN** a bar fails a check and matches a row of the defect CSVs exactly
- **THEN** the bar stays in the data and is listed as an accepted exception

#### Scenario: New defect
- **WHEN** a bar fails a check and matches no listed exception
- **THEN** the run stops, naming the pair, timeframe, file, timestamp and check, and the defect is listed for the originator's decision

### Requirement: Usable history

No signal SHALL be evaluated before bar index 300 (0-based) of the traded timeframe. Bar 300 starts at:

| Timeframe | Bar 300 starts (UTC) |
|---|---|
| 5 minutes | 2014-09-02 04:00 |
| 15 minutes | 2014-09-04 06:00 |
| 1 hour | 2014-09-17 15:00 |
| 4 hours | 2014-11-10 02:00 |

The last row of each file SHALL be used only if all of its 5-minute bars exist. The 5-minute data ends at 2026-09-02 02:55 UTC, so the last bar used opens on 2026-09-02 at 02:55 (5m), 02:45 (15m) and 02:00 (1h). The last 4h row (2026-09-02 01:00 UTC) SHALL be dropped, so the last 4h bar used opens at 2026-09-01 21:00 UTC.

#### Scenario: Warm-up
- **WHEN** an entry condition holds on bar index 299 of any timeframe
- **THEN** no order is created

#### Scenario: Last bar on 4h
- **WHEN** the 4h run reaches the end of the data
- **THEN** the last bar processed opens at 2026-09-01 21:00 UTC

### Requirement: 5-minute membership

A 5-minute bar SHALL belong to the bar of the traded timeframe whose interval contains its open time. On the 5-minute run, each bar SHALL be its own single intrabar step.

#### Scenario: Intrabar mapping
- **WHEN** the 5-minute bars of one 15-minute, one 1-hour and one 4-hour bar are looked up
- **THEN** they are exactly the 3, 12 and 48 bars whose open time falls inside it

#### Scenario: Bar with no 5-minute bars
- **WHEN** a traded bar has no 5-minute bars
- **THEN** it is resolved on the bar itself and logged

### Requirement: USD conversion

V, the USD value of a 1.0 price move per unit of base currency, SHALL use the mid close `(C + C_ask)/2` of the conversion pair on the same timeframe:

| Pairs | V |
|---|---|
| EURUSD, GBPUSD, AUDUSD, NZDUSD | 1 |
| USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY | 1 / USDJPY mid |
| USDCAD | 1 / USDCAD mid |
| USDCHF | 1 / USDCHF mid |
| EURGBP | GBPUSD mid |

V SHALL be taken at these bars:

- **sizing:** the signal bar's close;
- **E4 exits:** the open mid of the fill bar;
- **stop, target and end-of-data exits:** the close mid of the fill bar;
- **swaps:** the bar that contains the rollover.

#### Scenario: JPY-quoted pair
- **WHEN** an EURJPY half's gross P&L is 100,000 JPY and the USDJPY mid at the exit bar is 150.0
- **THEN** its USD gross P&L is 666.67 USD

### Requirement: Swaps

Each half SHALL be charged or credited the swap of every rollover R at 17:00 America/New_York for which `entry fill time < R ≤ the half's exit fill time`. The swap is swap pips × pip size × size of the half, converted to USD with V at that rollover. Wednesday triples SHALL follow the table. The tables are:

- `strategies/MW-with-trend_filter/data/swaps/<PAIR>_swaps.parquet` for the 11 other pairs, read-only;
- `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet` for GBPJPY, read-only.

Each table's sha256 SHALL be recorded in the run manifest.

#### Scenario: Wednesday triple
- **WHEN** a half is held through exactly one Wednesday rollover
- **THEN** it is charged that rollover's triple swap from the table

#### Scenario: Fill at the rollover instant
- **WHEN** a half fills exactly at a rollover time R
- **THEN** that rollover is not charged to the half

#### Scenario: Halves charged separately
- **WHEN** half A closes before a rollover and half B is held through it
- **THEN** only half B is charged that rollover
