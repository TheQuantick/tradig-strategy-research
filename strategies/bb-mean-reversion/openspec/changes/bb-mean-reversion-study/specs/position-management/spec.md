## Purpose

Defines how an open position is sized, split into two halves, protected and closed: the 1% risk size with the leverage cap and 2,000-unit floor, the fixed stop, the two moving targets, the 5-minute intrabar order, every fill price, end of data, and the P&L, R and cost accounting.

## ADDED Requirements

### Requirement: Position size

At the close of signal bar `t`, with `E_0` = 50,000 USD the account's starting equity, the size SHALL be:

- `D = 1.5·ATR[t]`;
- `U = 2000·floor( min( 0.01·E_0 / (D·V_t), 20·E_0 / (C_mid[t]·V_t) ) / 2000 )`.

The first term risks 1% of the starting equity at the stop and the second caps USD notional at 20× the starting equity. The size does not compound (user decision, 2026-10-20; a deviation from spec rev. 3, which sized from the mark-to-market equity `E_t`). *Why:* with compounding, run F ruins every 5-minute and 15-minute account within IS (equity under 1,000 USD between late 2014 and early 2017), so every later signal sizes to zero and those trials would have no OOS positions. The verdict statistic is the mean R per position, which the equity level does not change except through ruin, the leverage cap and the 2,000-unit floor. Mark-to-market equity is still tracked and reported. `U` SHALL be rounded down, so the two halves A and B are each `U/2`, a multiple of 1,000 units. If `U = 0`, the entry SHALL be skipped and logged. Each pair and timeframe SHALL be its own USD account starting at 50,000 USD, with one position at a time and no pyramiding.

#### Scenario: Worked example on 1h
- **WHEN** a EURUSD 1h long is sized with equity 50,000 USD, signal close 1.10000 and ATR 0.00130, and fills at an ask of 1.10010
- **THEN** `U` = 256,000, each half is 128,000, the stop is 1.09815, and the loss if both halves stop exactly there is 499.20 USD

#### Scenario: Capped size on 5m
- **WHEN** the same trade is sized on 5-minute bars with ATR 0.00030
- **THEN** the leverage cap binds, `U` = 908,000 and the risk at the stop is 408.60 USD

#### Scenario: Size zero
- **WHEN** the computed `U` is 0
- **THEN** no position is opened and the skip is logged

### Requirement: Fixed stop (E1)

Both halves SHALL share one stop, set at the entry fill `P_in` and never moved: `P_in − D` for a long, `P_in + D` for a short. A long stop SHALL trigger on the bid, a short stop on the ask. The stop SHALL stay where it is after half A closes.

#### Scenario: Stop after half A
- **WHEN** half A has closed at target 1
- **THEN** half B's stop is still `P_in ∓ D`

#### Scenario: Bid low exactly at the stop
- **WHEN** a long's 5-minute bid low equals the stop exactly
- **THEN** the long stops at the stop price

### Requirement: Moving targets (E2, E3)

During bar `k`, half A's target SHALL be `MID[k-1]`, and half B's target SHALL be `UB[k-1]` for a long or `LB[k-1]` for a short. On the entry fill bar `t+1` the levels SHALL be those of bar `t`. A long's targets SHALL trigger on the bid, a short's on the ask. If half A is still open when half B's target is reached, both halves SHALL close, each at its own level, or at the 5-minute open if that open is already beyond it.

#### Scenario: Bid high exactly at target 1
- **WHEN** a long's 5-minute bid high equals `MID[k-1]` exactly
- **THEN** half A closes at `MID[k-1]`

#### Scenario: Target 2 reached with half A open
- **WHEN** one 5-minute bar reaches both targets of a long whose half A is open
- **THEN** half A closes at target 1 and half B at target 2, each at its level or at the 5-minute open if already beyond it

### Requirement: Intrabar resolution and precedence

Stops and targets SHALL be resolved on the 5-minute bid and ask bars inside the traded bar, in time order. On the 5-minute run each bar SHALL be one step. For each 5-minute bar `j` of a long (shorts mirror, bid and ask swapped):

1. **Stop first.** If `O_bid[j] ≤ stop`, everything open closes at `O_bid[j]`. Else if `L_bid[j] ≤ stop`, it closes at the stop. Nothing else happens on this bar.
2. **Then target 1** (half A, if open). If `O_bid[j] ≥ MID[k-1]`, half A closes at `O_bid[j]`; else if `H_bid[j] ≥ MID[k-1]`, at `MID[k-1]`.
3. **Then target 2** (half B). If `O_bid[j] ≥ UB[k-1]`, half B (and half A, if still open) closes at `O_bid[j]`; else if `H_bid[j] ≥ UB[k-1]`, at `UB[k-1]`.

On the entry fill bar, the stop and targets SHALL be live from the 5-minute bar that opens with it, including its open. An E4 exit SHALL fill at the bar's open, before any of that bar's 5-minute bars are processed. If the 5-minute extremes disagree with the traded bar, the 5-minute path SHALL decide intrabar events and the traded bar SHALL decide signals; such bars SHALL be counted.

#### Scenario: Stop and target 1 in the same 5-minute bar
- **WHEN** a 5-minute bar crosses both the stop and target 1
- **THEN** everything closes at the stop and no target is booked

#### Scenario: Gap through the stop
- **WHEN** a long's 5-minute bid open is below the stop
- **THEN** everything closes at that open, and the loss is more than 1R

#### Scenario: Middle band below the stop
- **WHEN** a long's `MID[k-1]` has fallen below its stop and the next 5-minute bid open is above both
- **THEN** half A closes at that open as E2, before the stop is reached (user decision, 2026-10-20)

#### Scenario: 5-minute run resolves on itself
- **WHEN** the 5-minute run processes an open position
- **THEN** each bar is resolved as one step on its own bid and ask prices, stop first

### Requirement: Market fills and end of data (E5)

Entries and E4 exits SHALL fill at the open of `t+1`: a long buys at the ask open and sells at the bid open, a short the reverse. A weekend or holiday gap SHALL be carried through, and a stop or target gapped through SHALL fill at the first 5-minute open after the gap. Anything still open at the close of the last bar used SHALL close at that close (bid for a long, ask for a short), tagged `END_OF_DATA`, and SHALL be included in all statistics.

#### Scenario: Open at the end
- **WHEN** half B is still open at the last bar used
- **THEN** it closes at that bar's close, tagged `END_OF_DATA`

### Requirement: P&L, R and cost accounting

For a position with direction `s`, size `U` and entry fill `P_in`, each half's gross P&L in the quote currency SHALL be `s·(U/2)·(P_out − P_in)`, converted to USD with V at that half's exit bar. Costs SHALL be:

- spread, paid through the bid/ask fills;
- commission of 0.0035% of USD notional on every fill (the entry of both halves and each half's exit);
- swaps per half (spec `market-data`).

R SHALL be the position's net USD result divided by its initial risk `U·D·V_t`. Net P&L SHALL equal gross − commission − swaps.

#### Scenario: Cost identity
- **WHEN** any position is checked
- **THEN** gross − net equals commission + swaps within 1e-9 USD

#### Scenario: Total commission
- **WHEN** a run's commission is summed
- **THEN** it equals the sum of all fill notionals × 0.000035

#### Scenario: Conversion per quote currency
- **WHEN** one position on each quote currency (USD, JPY, CAD, CHF, GBP) is recomputed by hand
- **THEN** its USD P&L and initial risk equal the hand calculation

### Requirement: Toy replay

With test settings BB(3, 1), the ADX condition forced true, ATR fixed at 0.5 (stop 0.75), size 2 (1 per half), no spread, no costs, and each bar treated as one intrabar step, the six bars of spec Section 11.1 test 13 SHALL give exactly the expected result.

#### Scenario: Toy series
- **WHEN** the six toy bars are run
- **THEN** a long is signalled at bar 3 and filled at 10.08 with a stop at 9.33; half A closes at bar 4 at MID[3] ≈ 10.0933; half B closes at the bar 5 open of 10.12; no short is signalled at bar 5; and R = +0.0356 (compared at full precision)
