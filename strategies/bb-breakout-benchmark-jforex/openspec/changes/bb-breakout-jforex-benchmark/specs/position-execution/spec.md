## Purpose

Defines how a signal becomes a position: when orders fill, how large they are, where the protective stop sits, and which state rules decide whether a signal may be acted upon at all. This capability turns decisions into trades and takes the signals themselves as given.

## ADDED Requirements

### Requirement: Fill timing

An order produced by a signal at the close of bar `t` SHALL be filled at the open of bar `t+1`, on the first tick of that bar. No order SHALL be filled at the close of the bar that produced it.

This applies to entries and to signal-driven exits alike.

#### Scenario: Entry fills on the next bar

- **WHEN** an entry signal is produced at the close of bar `t`
- **THEN** the position opens at the first tick of bar `t+1`, and the price paid is that tick's price rather than `close[t]`

#### Scenario: Exit fills on the next bar

- **WHEN** an exit signal is produced at the close of bar `t`
- **THEN** the position closes at the first tick of bar `t+1`

#### Scenario: Reported performance is fill-to-fill

- **WHEN** a trade's return is reported
- **THEN** it is measured between the actual entry and exit fill prices, never between bar closes

### Requirement: Stop loss distance and anchor

The stop loss distance SHALL be `D = 2 x ATR[t-1]`, where `t` is the bar that produced the entry signal. The stop loss price SHALL be anchored on the actual entry fill price: `fillPrice - D` for a long position and `fillPrice + D` for a short position.

The stop SHALL be attached to the position so that it can trigger at any time within a bar, and SHALL NOT wait for a bar close.

#### Scenario: Stop uses the pre-breakout ATR

- **WHEN** the breakout bar `t` has an unusually wide range that raises `ATR[t]` above `ATR[t-1]`
- **THEN** the stop distance is still computed from `ATR[t-1]`, so the breakout bar does not widen its own stop

#### Scenario: Stop anchored on the fill, not the signal bar

- **WHEN** the fill price at the open of bar `t+1` differs from `close[t]`
- **THEN** the stop price is measured from the fill price, so the distance risked is exactly `D`

#### Scenario: Stop triggers intrabar

- **WHEN** price reaches the stop level part-way through a bar and recovers before that bar closes
- **THEN** the position is already closed at the stop level

#### Scenario: Stop and exit signal on the same bar

- **WHEN** the stop level is reached within bar `t` and bar `t` also closes through the middle band
- **THEN** the stop has already closed the position, and the exit signal has no position to act on

### Requirement: Risk-based position sizing

Position size SHALL be set so that the stop loss distance `D` represents 0.5% of account equity, where equity is the mark-to-market account equity sampled at the close of the signal bar `t`:

```
units = (0.005 x equity) / (D x quote-to-account conversion rate)
```

Equity SHALL be read live rather than fixed at its starting value, so risk grows and shrinks with the equity curve and reported returns are geometric.

#### Scenario: Risk per trade is constant across timeframes

- **WHEN** the same instrument is traded on the 5m and the 1d timeframe with equity 100,000
- **THEN** both risk 500 at the stop, and only the notional differs

#### Scenario: Notional varies widely while risk does not

- **WHEN** ATR is small on a fast timeframe and large on a slow one
- **THEN** position size scales inversely with ATR, so notional exposure may differ by more than an order of magnitude between timeframes

#### Scenario: Sizing is computed before the order is sent

- **WHEN** an entry signal is produced at the close of bar `t`
- **THEN** the size is already determined from `D` and equity at that moment, and only the stop price depends on the later fill

### Requirement: Quote-to-account currency conversion

Position size is expressed in units of the instrument's base currency while profit and loss accrue in its quote currency, so the risk calculation SHALL convert the stop distance into the account currency. The account currency SHALL be USD.

The conversion rate SHALL be derived from the instrument's quote currency rather than hard-coded per instrument: where the quote currency equals the account currency the rate is 1, and otherwise the quote currency is converted to the account currency at the prevailing rate.

#### Scenario: Quote currency is the account currency

- **WHEN** sizing a EURUSD or GBPUSD position with equity 100,000 and `D = 0.00210`
- **THEN** the conversion rate is 1 and the size is `500 / 0.00210 = 238,095` units

#### Scenario: Quote currency differs from the account currency

- **WHEN** sizing a USDJPY position with equity 100,000, `D = 0.200` JPY and a rate of 150 JPY per USD
- **THEN** the size is `500 / (0.200 / 150) = 375,000` units, and the loss at the stop is `375,000 x 0.200 = 75,000` JPY, equal to 500 USD

#### Scenario: Conversion is not silently skipped

- **WHEN** the conversion is omitted for USDJPY
- **THEN** the resulting size is wrong by the size of the exchange rate, and the run assertion on realized risk fails

### Requirement: Lot step quantization

Order size SHALL be rounded down to the nearest 1,000 base currency units, so that realized risk is at or below the 0.5% budget and never above it.

If the rounded-down size is zero, no order SHALL be placed; the skipped signal SHALL be recorded. The minimum tradable size SHALL NOT be substituted.

#### Scenario: Size is floored, not rounded to nearest

- **WHEN** the computed size is 238,095 units
- **THEN** 238,000 units are traded

#### Scenario: Quantization reduces risk rather than raising it

- **WHEN** flooring discards a fraction of the computed size
- **THEN** the realized risk at the stop is slightly below 0.5% of equity, by at most about 1.2% of the risk budget on the smallest positions

#### Scenario: Size below the minimum is skipped

- **WHEN** the computed size floors to zero units
- **THEN** no position is opened and the skip is recorded for the run report

### Requirement: Single position at a time

At most one position SHALL be open at any moment. Entry signals arriving while a position is open SHALL be ignored, with no pyramiding and no simultaneous long and short exposure.

#### Scenario: Entry signal while already positioned

- **WHEN** an entry signal in either direction is produced while a position is open
- **THEN** the signal is ignored and the open position is unaffected

#### Scenario: Re-entry after a flat period

- **WHEN** a position has closed and a later bar produces a fresh entry signal that satisfies its own squeeze pre-condition
- **THEN** a new position is opened

### Requirement: No same-bar reversal

A bar that both closes the open position and satisfies the entry conditions for the opposite direction SHALL close the position only. The opposite entry SHALL NOT be opened on that bar, and SHALL be required to re-qualify in full, including its own squeeze pre-condition, on a later bar.

#### Scenario: Long exit coincides with a short entry condition

- **WHEN** a long position is open and bar `t` closes below the lower band at `t-1`, which is necessarily also below the middle band at `t-1`
- **THEN** the long position is closed and no short position is opened on bar `t`

#### Scenario: Reversals are consequently rare

- **WHEN** the run report counts positions opened on the bar immediately following a close in the opposite direction
- **THEN** that count is expected to be low, because the opposite entry must find a fresh squeeze at its own preceding bar
