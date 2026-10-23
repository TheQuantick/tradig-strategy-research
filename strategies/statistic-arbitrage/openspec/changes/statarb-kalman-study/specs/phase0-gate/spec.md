## Purpose

A cheap kill check on data that has already been seen. It adds real costs to the lead on AUDUSD/USDCAD and checks that nearby settings also make money, before any work on the confirmation pairs. It can rule the lead out, but it cannot confirm it.

## ADDED Requirements

### Requirement: Scope of Phase 0
Phase 0 SHALL run on AUDUSD/USDCAD only, with the Kalman hedge (run F rules), on 15m, 1h and 4h. It SHALL use exactly the costs of `trade-accounting`: bid/ask fills, commission of 0.0035% per leg per fill, and swaps. It SHALL NOT compute any indicator, signal or P&L on a confirmation pair.

#### Scenario: Confirmation data untouched
- **WHEN** Phase 0 completes
- **THEN** no output file or log of Phase 0 refers to NZDUSD/USDCAD, EURUSD/GBPUSD, AUDJPY/NZDJPY or EURJPY/GBPJPY

### Requirement: Cost layers of the base setting
For the base setting (H = 21 trading days, M = 8H, entry at 2 ≤ |z| < 3.5, T_max = 4H), Phase 0 SHALL report the mean net P&L per trade on each timeframe in three layers:
1. bid/ask only;
2. plus commission;
3. plus swaps.

The base SHALL also be reported on its own full window, next to the discovery numbers.

#### Scenario: Bid/ask layer equals the discovery
- **WHEN** the base setting is scored on its full window with the bid/ask layer only
- **THEN** the trade counts and means equal `outputs/kalman_horizons.csv`, rows `1M` / `kalman`

### Requirement: Neighbour settings
Phase 0 SHALL score six neighbours, each changing one thing from the base:

| Axis | Low | High | Fixed |
| --- | --- | --- | --- |
| Kalman memory | M = 4H | M = 16H | H, T_max = 4H |
| Entry | 1.5 ≤ \|z\| < 3.5 | 2.5 ≤ \|z\| < 3.5 | exit at z = 0, stop at \|z\| = 3.5 |
| Horizon | H = 10 trading days | H = 30 trading days | M = 8H, T_max = 4H |

#### Scenario: Horizon neighbour windows
- **WHEN** the H = 30 trading days neighbour runs on 1h
- **THEN** H = 720, M = 5,760 and T_max = 2,880 bars

### Requirement: Common scoring window
All seven settings, the base included, SHALL be scored only on trades whose signal bar comes after the warm-up of the longest setting, 16H on H = 21 trading days (336 trading days of bars). Each setting still runs its own filter and indicators from the start of the data.

#### Scenario: Same calendar
- **WHEN** the seven settings are scored on one timeframe
- **THEN** every scored trade's signal bar is at or after the same first bar, 16 × 21 × bars per day into the pair frame

### Requirement: Gate rules
A setting SHALL be **positive** if its net mean P&L per trade, after all costs, is above 0 on at least 2 of the 3 timeframes. The gate SHALL pass only if all three hold:
- **A, base:** the base setting is positive;
- **B, plateau:** at least 4 of the 6 neighbours are positive;
- **C, no spike:** on every axis, at least one of its two neighbours is positive.

The gate result, the per-setting and per-timeframe means, and the cost layers SHALL be written to `outputs/phase0/` and recorded in the outcome note. No parameter SHALL change after the gate, even if a neighbour beats the base.

#### Scenario: Gate fails
- **WHEN** any of A, B or C does not hold
- **THEN** the result is recorded as a NO-GO for TMR-12, and no work on the confirmation pairs follows

#### Scenario: Gate passes
- **WHEN** A, B and C all hold
- **THEN** the result is recorded, and the confirmation run uses the base setting unchanged

#### Scenario: Spike on one axis
- **WHEN** both entry neighbours are not positive while every other setting is positive
- **THEN** rule C fails and the gate fails, although rule B holds (4 of 6)
