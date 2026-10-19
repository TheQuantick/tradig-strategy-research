## Purpose

Defines how the breakout-with-trend-filter strategy decides, opens, manages and closes positions bar by bar under the bars-only fill model, with and without the optional gap filter, so that every version and control is measured on the same bars, fills and costs.

## ADDED Requirements

### Requirement: Indicators

On bid bars of each timeframe, the strategy SHALL compute:

- **SMA20 and SMA50:** the arithmetic mean of the last 20 and 50 valid bid closes, bar t included.
- **ATR(14):** Wilder's 14-bar average true range, TR_t = max(H_t − L_t, abs(H_t − C_{t−1}), abs(L_t − C_{t−1})). Its first value is the plain mean of the first 14 true ranges, then ATR_t = (13 × ATR_{t−1} + TR_t) / 14.
- **MA gap:** gap_t = abs(SMA20_t − SMA50_t) / ATR_t, computed in double precision.

All three SHALL be read at the close of bar t, using bars up to and including t only.

#### Scenario: Gap value
- **WHEN** at the close of a bar SMA20 = 150.200, SMA50 = 150.100 and ATR(14) = 0.500
- **THEN** the MA gap is 0.2

### Requirement: Entry decision

At the close of each bar t with a breakout (spec `swing-pattern-detection`), the strategy SHALL take the first breaking-out setup in activation order and open a trade in its direction only if all of these hold:

1. **Trend:** SMA20_t > SMA50_t for a long, or SMA20_t < SMA50_t for a short (strict).
2. **Gap:** the gap filter is off, or gap_t ≥ `min_gap` for that pair and timeframe (spec `gap-calibration`).
3. **Study start:** bar t + 1 exists and its open time is on or after 2014-01-01T00:00Z.
4. **One position:** no position is open, or the open position's exit was triggered on bar t.

Every setup that broke out on bar t SHALL be removed. The run log SHALL record each one as `taken`, `not_taken`, `rejected_trend`, `rejected_gap` or `before_study`. A rejected breakout SHALL use up its setup: a later close beyond the same neckline is not a new breakout.

#### Scenario: Trend agrees
- **WHEN** a double bottom breaks out at the close of bar 120 and SMA20 > SMA50 at bar 120
- **THEN** a long is scheduled for the open of bar 121

#### Scenario: Trend disagrees
- **WHEN** a double bottom breaks out at bar 120 and SMA20 < SMA50 at bar 120, and a later bar 130 closes above the same neckline while SMA20 > SMA50
- **THEN** no trade opens at either bar, and the setup is logged `rejected_trend` at bar 120

#### Scenario: Equal averages
- **WHEN** SMA20 equals SMA50 at a breakout bar
- **THEN** no trade opens, and the setup is logged `rejected_trend`

#### Scenario: Gap at the cut-off
- **WHEN** the gap filter is on and gap_t equals `min_gap` exactly
- **THEN** the trade opens

#### Scenario: Gap below the cut-off
- **WHEN** the gap filter is on and gap_t is below `min_gap`
- **THEN** no trade opens, and the setup is logged `rejected_gap`

### Requirement: Gap filter setting

The gap filter SHALL be controlled by `gap_filter_enabled` (default off). When off, the MA gap SHALL still be computed and logged for every breakout, so that it can be used for calibration. Neither the trend state nor the MA gap SHALL affect an open trade.

#### Scenario: Trend flips during a trade
- **WHEN** a long is open and SMA20 falls below SMA50
- **THEN** the long stays open until one of the exits in requirement "Exits" closes it

### Requirement: Entry fill

An entry decided at the close of bar t SHALL fill at the open of bar t + 1: a long at the ask open, a short at the bid open. The stop level SHALL be the taken setup's stop level and SHALL stay fixed for the life of the trade.

#### Scenario: Long entry
- **WHEN** a long is decided at the close of bar 120 from a double bottom with P4 = 1.0812
- **THEN** it fills at the ask open of bar 121 with a fixed stop at 1.0812

### Requirement: One position per pair

The strategy SHALL hold at most one position per pair and timeframe. A setup that becomes active while a position is open and its exit has not been triggered SHALL be discarded and SHALL NOT be kept for later.

#### Scenario: Setup during a trade
- **WHEN** a long is open and a new long setup becomes active on a bar where no exit is triggered
- **THEN** the setup is discarded and never breaks out, even after the long closes

### Requirement: Exits

For an open position entered at the open of bar e, the exits SHALL be checked on each bar i ≥ e in this order:

1. **Stop, inside bar i.**
   - A long's stop triggers when the bid low is strictly below the stop level, and fills at the lower of the stop level and the bid open.
   - A short's stop triggers when the ask high is strictly above the stop level, and fills at the higher of the stop level and the ask open.
   - A stop fill is timestamped at the open time of bar i. It takes precedence over every other exit on the same bar.
2. **Opposite turning point.** A swing high (for a long) or a swing low (for a short) confirmed at the close of bar i. The position exits at the open of bar i + 1.
3. **Time stop.** At the close of bar e + 59, the position exits at the open of bar e + 60. If rules 2 and 3 trigger together, the exit reason SHALL be `opposite_tp`.
4. **End of data.** A position still open at the last bar, or whose exit would fill after it, SHALL close at the last bar's close and be flagged `end_of_data`.

Longs exit at the bid, shorts at the ask. There SHALL be no take-profit. The value 60 is frozen.

#### Scenario: Gap through the stop
- **WHEN** a long's stop is 1.0812 and a bar opens at a bid of 1.0790
- **THEN** the trade exits at 1.0790 on that bar

#### Scenario: Stop exactly touched
- **WHEN** a long's stop is 1.0812 and a bar's bid low is exactly 1.0812
- **THEN** the stop does not trigger

#### Scenario: Time stop
- **WHEN** a long enters at the open of bar 200 and no other exit triggers
- **THEN** it exits at the bid open of bar 260 with reason `time`

### Requirement: Same-bar exit and new entry

A position whose exit is triggered on bar t SHALL count as closed for setup purposes at bar t, so a setup that becomes active on bar t SHALL be kept. If that setup also breaks out on bar t and passes the entry decision, the exit and the new entry SHALL both fill at the open of bar t + 1, the exit first.

#### Scenario: Reversal at one open
- **WHEN** a long is open and, at the close of bar 300, a swing high is confirmed that completes a double top, the same close is below its neckline, and SMA20 < SMA50
- **THEN** the long exits and a short enters, both at the open of bar 301, the long first

### Requirement: Study window

The detector and indicators SHALL run from the first valid bar. No entry SHALL fill before 2014-01-01T00:00Z. A trade SHALL belong to the window if its entry fills on or after that time.

#### Scenario: Warm-up breakout
- **WHEN** a setup breaks out in November 2013 with the trend agreeing
- **THEN** no trade opens, and the setup is logged `before_study`

### Requirement: Benchmarks

Two benchmarks SHALL be run on the same bars, turning points, fill model and costs. They SHALL be reported but SHALL NOT enter the pass rule:

- **Unfiltered breakout rule:** the strategy above with the trend check and the gap check removed.

- **Always-in swing following:** at the close of each bar with a confirmed turning point, target long after a swing low and short after a swing high. Fill at the next open, reversing any open position (exit first). There is no stop, time stop or take-profit. The first position is taken at the first turning point whose confirmation bar opens on or after 2014-01-01T00:00Z (study 1's rule). Each reversal counts as one closed trade and one new trade.


#### Scenario: Unfiltered rule takes a rejected breakout
- **WHEN** a breakout is logged `rejected_trend` by the strategy
- **THEN** the unfiltered breakout rule opens a trade on it, if it has no position open
