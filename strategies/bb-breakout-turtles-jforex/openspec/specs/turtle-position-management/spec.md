# turtle-position-management Specification

## Purpose

Applies the original Turtle position-management rules to the host signal. It covers volatility-normalised Unit sizing on daily N, pyramiding up to four Units, a common 2N stop that ratchets on every add, a leverage cap, and drawdown scaling. Three evaluation modes let the sizing effect and the pyramiding effect be measured separately. Authority: `docs/turtle-position-sizing-spec.md` rev. 6.

## Requirements

### Requirement: Evaluation modes and parameters

The strategy SHALL expose these user-modifiable parameters, in addition to instrument and host period:
- `mode`: `FIXED`, `UNITS_ONLY` or `FULL`; default `FULL`.
- `riskPerN` (rho): default 0.01.
- `fixedUnits`: default 0.
- `exitMode`: `MIDDLE_BAND` or `FIRST_CLOSE_INSIDE`; default `MIDDLE_BAND`. It selects the host exit rule (specs/squeeze-breakout-signal - Exit signals) and has the same effect in every `mode`.

All other Turtle parameters SHALL be fixed at the spec's frozen values: nPeriod 20, nWindowDays 150, addStepN 0.5, stopN 2.0, maxUnits 4, ddStep 0.10, ddCut 0.20, maxLeverage 20, lotStepUnits 1000, anchorEquity 0.

The modes SHALL behave as follows:

| Mode | Size per entry | Adds | Stop | Drawdown scaling |
|---|---|---|---|---|
| `FIXED` | `fixedUnits` on every entry | never | 2N from entry | none |
| `UNITS_ONLY` | Turtle Unit `U` | never | 2N from entry | applied |
| `FULL` | Turtle Unit `U` | up to 4 Units | 2N ratchet | applied |

#### Scenario: FIXED never adds

- **WHEN** `mode = FIXED` and price moves more than 1/2 N in the position's favour
- **THEN** no add is submitted, and every entry has exactly `fixedUnits` units

#### Scenario: UNITS_ONLY never adds

- **WHEN** `mode = UNITS_ONLY` and price moves more than 1/2 N in the position's favour
- **THEN** no add is submitted

#### Scenario: Same entries and exits across modes when no add changed the stop

- **WHEN** the three modes are run on the same data, dates and `exitMode`, and no add changed a position's stop
- **THEN** all three produce the same entry and exit timestamps

#### Scenario: exitMode is independent of mode

- **WHEN** a run uses `mode = UNITS_ONLY` and `exitMode = FIRST_CLOSE_INSIDE`
- **THEN** the run proceeds, sizing and stops follow `UNITS_ONLY`, and host exits follow the first-close-inside rule

### Requirement: Parameter validation

At start the strategy SHALL stop the run with a clear message, before any order is placed, when any of these holds:
- `riskPerN <= 0`
- `mode = FIXED` and `fixedUnits` is zero, negative, or not a multiple of 1,000

#### Scenario: Invalid risk

- **WHEN** the run starts with `riskPerN = 0`
- **THEN** the run stops at start with a message naming `riskPerN`

#### Scenario: Invalid fixed size

- **WHEN** the run starts with `mode = FIXED` and `fixedUnits = 1500`
- **THEN** the run stops at start with a message naming `fixedUnits`

#### Scenario: fixedUnits ignored outside FIXED

- **WHEN** the run starts with `mode = FULL` and `fixedUnits = 0`
- **THEN** the run proceeds

### Requirement: Turtle N

At each entry signal, N SHALL be computed from the last 150 completed daily bid bars that end strictly before the host signal bar, with weekends filtered. The computation is:
- True range: `TR_d = max(H_d - L_d, |H_d - C_{d-1}|, |L_d - C_{d-1}|)`, giving 149 TR values.
- Seed: the mean of the first 20 TR values.
- Recursion: `N_d = (19 * N_{d-1} + TR_d) / 20`.

N SHALL be frozen when the position opens and used for that position's add levels, stops and add sizes until it closes.

#### Scenario: N ignores the current day

- **WHEN** a 4h host signal fires during a daily bar that has not closed
- **THEN** N uses only daily bars that closed before that daily bar started

#### Scenario: N frozen while open

- **WHEN** a position is open and new daily bars close
- **THEN** the position's add levels and stop distance do not change

### Requirement: Daily warm-up

An entry SHALL be skipped and recorded as a warm-up skip when fewer than 150 completed daily bars are available for N.

#### Scenario: Insufficient daily history

- **WHEN** an entry signal arrives and only 140 completed daily bars exist before it
- **THEN** no order is placed, and a warm-up skip is recorded

### Requirement: Currency conversion

The dollar value of N SHALL be computed as `DV = N x rate`, where `rate` converts one unit of the instrument's quote currency into the USD account currency. The rate SHALL be derived from the quote currency, not hard-coded per instrument, and SHALL be 1 when the quote currency is USD.

#### Scenario: USD-quoted instrument

- **WHEN** the instrument is EURUSD or GBPUSD
- **THEN** `rate = 1`

#### Scenario: Non-USD quote

- **WHEN** the instrument is USDJPY trading at 150.00 and N = 1.20 JPY
- **THEN** `DV` is approximately 0.008 USD per unit

### Requirement: Unit size

In `UNITS_ONLY` and `FULL` the Unit size SHALL be `U = 1000 * floor(riskPerN * E_s / (1000 * DV))`, where `E_s` is the sizing equity. When `U = 0` the entry SHALL be skipped and recorded as a `U=0` skip. Every added Unit SHALL use the same `U` as the initial Unit.

#### Scenario: Worked example

- **WHEN** `E_s = 100,000` USD, `riskPerN = 0.01`, and EURUSD N = 0.0065
- **THEN** `U = 153,000` units

#### Scenario: Floor, never round

- **WHEN** the unfloored size is 153,846 units
- **THEN** `U = 153,000`, not 154,000

### Requirement: Drawdown scaling

In `UNITS_ONLY` and `FULL`, the sizing equity SHALL be `E_s = min(E, E_anc * 0.8^k)`, with `k = floor(max(0, (E_anc - E) / E_anc) / 0.10)`. Here:
- `E` is the current mark-to-market equity.
- `E_anc` is the mark-to-market equity at the first eligible host bar of the run, and again at the first eligible host bar of each new calendar year.

The size cut SHALL lift automatically when equity recovers.

#### Scenario: Ten percent boundary

- **WHEN** `E_anc = 100,000` and `E = 90,000` (a 10.00% drawdown)
- **THEN** `k = 1`

#### Scenario: Just below the boundary

- **WHEN** `E_anc = 100,000` and `E = 90,010` (a 9.99% drawdown)
- **THEN** `k = 0`

#### Scenario: Worked example

- **WHEN** `E_anc = 100,000`, `E = 88,000` and EURUSD N = 0.0065
- **THEN** `E_s = 80,000` and `U = 123,000`

#### Scenario: Anchor resets yearly

- **WHEN** the first eligible host bar of a new calendar year closes
- **THEN** `E_anc` is set to the equity at that bar

### Requirement: Leverage cap

An entry or add SHALL be skipped and recorded as a leverage skip when it would take open notional above 20 times mark-to-market equity. Open notional includes the candidate Unit and is measured in USD. For an instrument whose base currency is USD, the notional is the unit count. For a USD-quoted instrument, it is the unit count x current price.

#### Scenario: Cap binds on an add

- **WHEN** an add is triggered and the open plus candidate notional would exceed 20 x equity
- **THEN** no order is placed, a leverage skip is recorded, and the next add level stays measured from the same last fill

### Requirement: Entry execution

On an accepted `ENTER_LONG` or `ENTER_SHORT` while flat, a market order for the entry size SHALL be submitted at the close of the signal bar. It fills at the next available price. On fill, a server-side stop SHALL be attached at `fill - 2N` for longs and `fill + 2N` for shorts.

#### Scenario: Stop anchored on the actual fill

- **WHEN** a long fills at 1.09000 with N = 0.0065
- **THEN** the stop is 1.07700

#### Scenario: Fill is after the signal bar

- **WHEN** an entry signal is produced at the close of bar `t`
- **THEN** the fill timestamp belongs to bar `t+1`

### Requirement: Pyramiding

In `FULL` only, while a position has fewer than 4 Units, an add SHALL be triggered on the first tick at which:
- for a long, the ask reaches `P_last + N/2`;
- for a short, the bid reaches `P_last - N/2`.

`P_last` is the actual fill price of the most recent Unit. Each add SHALL be a market order of `U` units, and its actual fill price SHALL become the new `P_last`. A skipped add SHALL NOT be re-attempted on every following tick. It is recorded once per level, and the same level may trigger again only after price has moved back below it and then reached it again.

#### Scenario: Add ladder

- **WHEN** a long opens at 1.09000 with N = 0.0065 and every add fills at its trigger
- **THEN** adds trigger at 1.09325, 1.09650 and 1.09975

#### Scenario: Gap re-bases the ladder

- **WHEN** Add 1 fills at 1.09345 instead of 1.09325
- **THEN** the next add triggers at 1.09670

#### Scenario: No fifth Unit

- **WHEN** a position holds 4 Units and price moves another 1/2 N in its favour
- **THEN** no add is triggered

### Requirement: Common ratcheting stop

All Units of a position SHALL share one stop at `P_last - 2N` for a long and `P_last + 2N` for a short. After every add fill, the stop SHALL be moved on every open Unit of the position. The stop SHALL NOT be moved at any other time, and SHALL never be moved away from the position. Stop prices SHALL be rounded to the instrument's price precision.

#### Scenario: Stop ladder

- **WHEN** a long opens at 1.09000 with N = 0.0065 and adds fill at 1.09325, 1.09650 and 1.09975
- **THEN** the common stop is 1.07700, then 1.08025, then 1.08350, then 1.08675

#### Scenario: Every Unit updated

- **WHEN** the third Unit fills
- **THEN** Units 1, 2 and 3 all carry the same new stop

#### Scenario: Monotonic

- **WHEN** any sequence of add fills occurs
- **THEN** a long's stop never decreases and a short's stop never increases

### Requirement: Position state and host exit

At most one position SHALL be open per run.
- `ENTER_*` signals SHALL be ignored while a position is open.
- `EXIT` SHALL be ignored while flat.
- On `EXIT`, all Units SHALL be closed at market.
- When the stop is touched, all Units SHALL be closed by their stops.

After any close, the position SHALL be flat. An opposite entry SHALL need a fresh signal on a later bar. Positions SHALL be carried over weekends.

#### Scenario: No reversal

- **WHEN** a long is open and the host returns `ENTER_SHORT`
- **THEN** nothing changes

#### Scenario: Host exit closes every Unit

- **WHEN** a 3-Unit long is open and the host returns `EXIT`
- **THEN** all 3 Units are closed at market, and the position is flat

### Requirement: Event precedence

Within one tick, the order of precedence SHALL be: stop, then host `EXIT`, then add. No add SHALL be submitted on a tick that opens a new host bar, or while a close of the position is pending.

#### Scenario: Exit and add on the same tick

- **WHEN** the tick that closes host bar `t` produces `EXIT` and also crosses the next add level
- **THEN** the position is closed and no add is submitted
