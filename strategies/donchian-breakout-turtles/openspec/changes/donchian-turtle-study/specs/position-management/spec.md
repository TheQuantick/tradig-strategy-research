## Purpose

Defines how a position is sized, grown, protected and closed, from entry fill to exit fill. It covers Turtle Units, drawdown scaling, the leverage cap, pyramiding, the shared 2N stop, intrabar resolution on 5-minute bars, and the cost accounting that turns fills into net USD results.

## ADDED Requirements

### Requirement: Accounts

Each pair SHALL be backtested as its own USD account starting at 50,000 USD. There SHALL be one continuous run per pair over the whole history, so equity, `lastWinner` and any open shadow carry across the IS/OOS boundary.

#### Scenario: Carry over the boundary
- **WHEN** a shadow is open at 2022-07-31 23:59 UTC
- **THEN** it is still open at the first OOS bar

### Requirement: Unit size

At the close of signal bar `t`:

- DV = N · V_t;
- U = 1000 · floor(ρ · Eˢ_t / (1000 · DV)), with ρ = 0.01.

Eˢ_t is the sizing equity after drawdown scaling. If U = 0, or the first Unit would break the leverage cap, the entry SHALL be skipped and logged. Added Units SHALL use the same U.

#### Scenario: Worked example
- **WHEN** an EURUSD long is sized with equity 50,000 USD, no drawdown and N = 0.0078
- **THEN** U = 64,000 units

### Requirement: Drawdown scaling

E^anc SHALL be the mark-to-market equity at the first 4h bar of each UTC calendar year. Then:

- k = floor(max(0, (E^anc − E_t)/E^anc) / 0.10);
- Eˢ_t = min(E_t, E^anc · 0.8^k).

#### Scenario: Step boundary
- **WHEN** equity is exactly 10.00% below the anchor
- **THEN** k = 1

#### Scenario: Just below the step
- **WHEN** equity is 9.99% below the anchor
- **THEN** k = 0

### Requirement: Leverage cap

An entry or add that would take the position's open USD notional above 20 × mark-to-market equity SHALL be skipped and logged. Notional SHALL use the conversion rate at the last closed 4h bar. A rejected add level SHALL NOT be tried again until price has moved back below it (long) or above it (short) and returned.

#### Scenario: Add rejected and re-armed
- **WHEN** an add is rejected by the cap, price retraces below the level and then reaches it again
- **THEN** the add is tried again

### Requirement: Pyramiding and the shared stop

For a long with last fill P_last:

- the next Unit SHALL trigger when the ask reaches P_last + ½N;
- all Units SHALL share a stop at P_last − 2N, triggered on the bid.

Shorts mirror this: adds trigger when the bid reaches P_last − ½N, and the stop is P_last + 2N, triggered on the ask. There SHALL be at most 4 Units. The add's actual fill SHALL become the new P_last, and the stop and the next level SHALL move from that fill. The stop SHALL never move at any other time.

#### Scenario: Turtle ladder
- **WHEN** an EURUSD long fills at 1.10000 with N = 0.0078
- **THEN** the add levels are 1.10390, 1.10780 and 1.11170, and the stops are 1.08440, 1.08830, 1.09220 and 1.09610

#### Scenario: Add filled above its level
- **WHEN** the first add fills at 1.10410 instead of 1.10390
- **THEN** the stop moves to 1.08850 and the next level to 1.10800

### Requirement: Intrabar resolution on 5-minute bars

While a position is open, each 4h bar SHALL be resolved on its 5-minute bid and ask bars in time order. For a long (shorts mirror, with bid and ask swapped), on each 5-minute bar j:

1. **Stop first.** If `O_bid[j] ≤ stop`, close all Units at `O_bid[j]`. Else if `L_bid[j] ≤ stop`, close at the stop. Nothing else happens on that bar.
2. **Then adds.** While there are fewer than 4 Units:
   - if `O_ask[j] ≥ level`, fill at `O_ask[j]`;
   - else if `H_ask[j] ≥ level`, fill at the level;
   - otherwise stop checking adds.

   After each add, move the stop and the level, then check the new stop again on the same bar: `L_bid[j] ≤ new stop` closes at the new stop.

An E2 exit SHALL fill at the 4h open before any 5-minute bar of that 4h bar. On the entry fill bar, the stop and adds SHALL be live from the first 5-minute bar after the fill. If a 4h bar has no 5-minute bars, it SHALL be resolved on the 4h bar itself with the same two steps, and logged.

#### Scenario: Stop and add on the same bar
- **WHEN** one 5-minute bar crosses both the stop and the add level
- **THEN** the position closes and no Unit is added

#### Scenario: Bid low exactly at the stop
- **WHEN** a long's 5-minute bid low equals the stop exactly
- **THEN** the position is stopped at the stop price

#### Scenario: Ask high exactly at the add level
- **WHEN** a long's 5-minute ask high equals the add level exactly
- **THEN** a Unit is added at the level

#### Scenario: Gap through the stop
- **WHEN** the first 5-minute bar after a weekend opens below a long's stop
- **THEN** all Units close at that bar's bid open

### Requirement: End of data (E3)

A position still open at the close of the last bar used SHALL be closed at that close (bid for a long, ask for a short), tagged `END_OF_DATA`, and included in all statistics.

#### Scenario: Open at the end
- **WHEN** a long is open at the close of the 2026-09-01 21:00 UTC bar
- **THEN** it is closed at that bar's bid close and tagged `END_OF_DATA`

### Requirement: P&L, R and costs

For each position, the engine SHALL compute:

- **Gross P&L** (quote currency) = s · U · Σ_u (P_out − P_in,u), where s is +1 for a long and −1 for a short.
- **Commission** = 0.000035 × USD notional on every fill, that is each Unit's entry and its exit.
- **Net P&L** = gross − commission − swaps, in USD.
- **R** = net P&L ÷ initial risk, where the initial risk is the first Unit's 2N stop distance × U × V at entry.

#### Scenario: Cost identity
- **WHEN** any position of a full run is checked
- **THEN** gross − net equals commission + swaps to within 1e-9 USD

#### Scenario: Total commission
- **WHEN** the commission of a run is summed
- **THEN** it equals Σ fill notional × 0.000035

#### Scenario: Conversion per quote currency
- **WHEN** one position on each quote currency (USD, JPY, CAD, CHF, GBP) is recomputed by hand
- **THEN** its USD P&L and initial risk equal the hand calculation

### Requirement: Toy replay

The engine SHALL reproduce the 7-bar toy replay of spec test 15 exactly. Its settings are:

- periods: entry 2, exit 2, midpoint 3;
- the ADX gate forced true;
- N fixed at 0.25;
- no spread;
- each 4h bar treated as a single intrabar step.

#### Scenario: Toy replay
- **WHEN** the toy bars are run
- **THEN** a long is entered at 10.95, adds fill at 11.075 and 11.2, all 3 Units stop at 10.7 for −2.25R, and a short is entered at the close of bar 5 and filled at 10.0 with stop 10.5
