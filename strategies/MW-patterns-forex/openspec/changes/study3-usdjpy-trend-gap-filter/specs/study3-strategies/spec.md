## Purpose

Defines the two strategies study 3 measures on USDJPY: S2-0 exactly as frozen at `mw-s2-freeze`, and S2-0G, the same strategy minus the crossovers whose moving averages are still too close together. It also fixes the data, the window, the costs and the stability periods used to group results.

## ADDED Requirements

### Requirement: S2-0 as frozen

S2-0 SHALL be the S2-0 version defined by spec `s2-trade-execution` and produced by the S2 engine at tag `mw-s2-freeze`, with no code or parameter change:
- SMA20 and SMA50 on bid closes, compared in integer points as `50 × sum of the last 20 closes > 20 × sum of the last 50 closes`;
- only crossovers pointing the opposite way from the previous counted one count;
- entry at the next open (buys at the ask, sells at the bid);
- a fixed stop at 3 × ATR(14), where ATR(14) is Wilder's 14-bar average true range on bid bars, read on the crossover bar;
- exit at the open after the next counted crossover, or at the stop, whichever comes first.

S2-0 SHALL be run on USDJPY 15m and 1h. Pattern breakouts play no part in S2-0 or S2-0G.

#### Scenario: Same trades as the frozen S2 run
- **WHEN** study 3 runs S2-0 on USDJPY 15m and 1h
- **THEN** its trade list is identical, field by field, to S2-0's USDJPY trades produced by the S2 engine at `mw-s2-freeze` on the same bars, swap table and window

#### Scenario: Frozen code untouched
- **WHEN** the study 3 freeze commit is compared with `mw-s2-freeze`
- **THEN** the S2 engine and analysis files, and the S1 files they import, are identical

### Requirement: MA gap

For each counted crossover on bar t, the MA gap SHALL be |SMA20 − SMA50| ÷ ATR(14), all three read at the close of bar t. SMA20 and SMA50 SHALL be the plain averages of the last 20 and 50 bid closes in price units, and ATR(14) the same value S2-0 uses for its stop. The gap SHALL be computed in double precision.

#### Scenario: Gap value
- **WHEN** at a crossover bar SMA20 = 150.120, SMA50 = 150.100 and ATR(14) = 0.500
- **THEN** the MA gap is 0.020 ÷ 0.500 = 0.040

### Requirement: S2-0G entry rule

S2-0G SHALL be S2-0 on USDJPY 1h, except that a counted crossover whose MA gap is below 0.042 SHALL NOT open a trade. A counted crossover with an MA gap of 0.042 or more SHALL open a trade exactly as in S2-0. The cut-off 0.042 is fixed and SHALL NOT be changed. S2-0G SHALL NOT be run on 15m or any other timeframe.

#### Scenario: Below the cut-off
- **WHEN** a counted crossover has an MA gap of 0.040
- **THEN** S2-0G opens no trade on it

#### Scenario: At the cut-off
- **WHEN** a counted crossover has an MA gap of exactly 0.042
- **THEN** S2-0G opens the same trade as S2-0 on it

### Requirement: A skipped crossover still closes the previous trade

Skipping a crossover SHALL change only whether a new trade opens. If the previous trade is still open, it SHALL close at the open after the skipped crossover, as in S2-0. The strategy SHALL then stay flat until the next counted crossover, which is judged by the same rule. Each S2-0G trade SHALL therefore be identical to the S2-0 trade of the same crossover, and S2-0G's trades SHALL be a subset of S2-0's.

#### Scenario: Skip after a long
- **WHEN** a long from crossover k is open, and the short crossover k+1 on bar 500 has an MA gap of 0.030
- **THEN** the long closes at the bid open of bar 501, no short opens, and the next trade, if any, comes from crossover k+2

#### Scenario: Subset
- **WHEN** S2-0 and S2-0G are run on the same 1h bars
- **THEN** every S2-0G trade equals the S2-0 trade of the same crossover in every field

### Requirement: Data and window

Both strategies SHALL use the USDJPY 15-minute bid/ask bars exported for S1 and S2, from 2013-07-01 to 2026-09-30, with the same cleaning, data-quality exceptions and checksum manifest. 1h bars SHALL be built from them with days starting at 17:00 New York time, as in S1 and S2. Indicators and counted crossovers SHALL be computed from the first bar. The window SHALL be the one in spec `s2-trade-execution` ("Study window and end of data"): a crossover opens a trade only if its bar opens on or after 2014-01-01 00:00 New York time, and the window ends at the last bar before 2026-09-30 17:00 New York, where any open trade is closed at that bar's close and flagged as closed at end of data.

#### Scenario: Checksums
- **WHEN** a study 3 run starts
- **THEN** it verifies the USDJPY bar files against `data/manifest.json` and stops on a mismatch

#### Scenario: No warm-up trades
- **WHEN** the last counted crossover before 2014 is a long on 2013-12-30
- **THEN** no trade opens on it, and the first trade comes from the first counted crossover on or after 2014-01-01 00:00 New York

### Requirement: Costs

Costs SHALL be those of S1 and S2:
- the spread inside the fills;
- commission of 18 USD per million USD traded on the open and on the close;
- swaps from the project's historical swap table on every 17:00 New York rollover held through.

Each trade SHALL be USD 100,000. Trade returns and the daily mark-to-market series SHALL be computed as in S1 and S2. JForex's current-rate swaps SHALL NOT be used for any test.

#### Scenario: Historical swaps
- **WHEN** a long is held through the 17:00 New York rollover of 2016-05-10
- **THEN** its swap for that night comes from the historical swap table, not from JForex's current rates

### Requirement: Stability periods

Every trade SHALL be assigned to the period in which its entry bar opens, by New York time:
- P1: from 2014-01-01 00:00 to before 2018-04-01 00:00;
- P2: from 2018-04-01 00:00 to before 2022-07-01 00:00;
- P3: from 2022-07-01 00:00 to the end of the window.

The strategies SHALL run once over the whole window, and results SHALL be grouped by period afterwards. Grouping SHALL NOT change any trade.

#### Scenario: Last bar of P1
- **WHEN** a 1h trade's entry bar opens at 2018-03-31 23:00 New York
- **THEN** it counts in P1

#### Scenario: First bar of P2
- **WHEN** a trade's entry bar opens at 2018-04-01 00:00 New York
- **THEN** it counts in P2

#### Scenario: Trade spanning a boundary
- **WHEN** a trade enters in P1 and exits in P2
- **THEN** the whole trade counts in P1
