## Purpose

Defines how confirmed turning points are found on bid prices and how the four pattern setups (double top, double bottom, head-and-shoulders, inverse head-and-shoulders) are recognised, activated and cancelled with no look-ahead. These are study 1's frozen detector rules, restated for this project.

## ADDED Requirements

### Requirement: Volatility and swing filter

On each timeframe, σ at bar t SHALL be the sample standard deviation (n − 1 denominator) of the 100 most recent bid close-to-close log returns ending at bar t. It SHALL be computed as the mean first, then the sum of squared deviations, oldest to newest. The swing filter SHALL be θ_t = 5 × σ_t. No turning point SHALL be confirmed before σ has 100 returns. The values 5 and 100 are frozen.

#### Scenario: Warm-up
- **WHEN** fewer than 101 valid bid closes are available
- **THEN** no turning point is confirmed

#### Scenario: θ value
- **WHEN** σ at a bar is 0.002
- **THEN** θ at that bar is 0.010

### Requirement: Confirmed turning points

Turning points SHALL be detected on bid prices, with extremes taken from bar highs and lows:

- **Swing highs.** While seeking a swing high, the running high SHALL be the highest bid high since the search started. It SHALL move only when a later high is strictly greater. The swing high at price H, set on bar b, SHALL be confirmed at the first tested bar t ≥ b whose bid close C satisfies ln H − ln C ≥ θ_b, where θ_b is θ at bar b.
- **Swing lows.** These SHALL mirror swing highs: the running low comes from bid lows, moves only on a strictly lower low, and is confirmed when ln C − ln L ≥ θ_b.
- **Start of the data.** The detector SHALL track both a running high and a running low from the first bar on which σ is defined. Whichever is confirmed first SHALL be the first turning point. If both would be confirmed on the same bar, the one with the earlier extreme bar SHALL be taken, and the high if both extremes are on the same bar.
- **One per bar.** At most one turning point SHALL be confirmed per bar. After a confirmation at the close of bar t with extreme bar b, the opposite running extreme SHALL be initialised over bars b + 1 to t and tested from bar t + 1. Turning points therefore alternate between highs and lows.
- **Record.** Each turning point SHALL record its type, price, extreme bar and confirmation bar. It SHALL be usable only from the close of its confirmation bar.

#### Scenario: Confirmation by a later close
- **WHEN** a bid high of 1.1000 is set on bar 10 with θ_10 = 0.006, and the first bid close at or below 1.1000 × e^(−0.006) is on bar 14
- **THEN** a swing high at 1.1000 with extreme bar 10 is confirmed at bar 14, and no rule sees it before the close of bar 14

#### Scenario: Equal highs
- **WHEN** bars 10 and 12 both have a bid high of 1.1000 and no bar in between is higher
- **THEN** the extreme bar is 10, and θ is read at bar 10

#### Scenario: Confirmation on the extreme bar
- **WHEN** the bar that sets the high also closes at least θ below it
- **THEN** the swing high is confirmed on that bar, and the swing-low search starts from the next bar

### Requirement: Setup shapes

When a turning point is confirmed, the latest turning points, labelled P1 (oldest) to Pn (just confirmed), SHALL be tested against these shapes. θ SHALL be read at the extreme bar of Pn.

| Setup | Points | Direction | Condition | Neckline | Stop level |
|---|---|---|---|---|---|
| Double bottom | P1 high, P2 low, P3 high, P4 low | long | P3 < P1 and abs(ln P4 − ln P2) ≤ 0.5θ | P3 | P4 |
| Double top | P1 low, P2 high, P3 low, P4 high | short | P3 > P1 and abs(ln P4 − ln P2) ≤ 0.5θ | P3 | P4 |
| Head-and-shoulders top | P1 high, P2 low, P3 high, P4 low, P5 high | short | P3 > P1 and P3 > P5 (strict) | P4 | P5 |
| Inverse head-and-shoulders | P1 low, P2 high, P3 low, P4 high, P5 low | long | P3 < P1 and P3 < P5 (strict) | P4 | P5 |

All necklines SHALL be horizontal at the stated price. A matching setup SHALL become active at the confirmation bar of its last point. Setups activated on the same bar SHALL be ordered doubles first, then head-and-shoulders.

#### Scenario: Double bottom activates
- **WHEN** the latest turning points are a high at 1.0945, a low at 1.0820, a high at 1.0912 and a low at 1.0812 just confirmed, with θ = 0.006
- **THEN** a long double-bottom setup becomes active with neckline 1.0912 and stop level 1.0812

#### Scenario: Head equal to a shoulder
- **WHEN** P3 and P1 of a candidate head-and-shoulders top have equal prices
- **THEN** no head-and-shoulders setup is created

#### Scenario: Tolerance boundary
- **WHEN** abs(ln P4 − ln P2) equals exactly 0.5θ
- **THEN** the double setup is created

### Requirement: Breakout

An active setup SHALL break out at the first bar, from its activation bar onwards, whose bid close is strictly beyond the neckline: above it for long setups, below it for short setups. The activation bar itself SHALL be able to break out. A setup SHALL break out at most once. After its breakout bar it SHALL be removed, whether or not a trade is opened (spec `trade-execution`).

#### Scenario: Breakout on the activation bar
- **WHEN** the bar that confirms P4 of a double bottom also closes above P3
- **THEN** the breakout is on that bar

#### Scenario: Close exactly at the neckline
- **WHEN** a bid close equals the neckline price
- **THEN** there is no breakout on that bar

### Requirement: Setup cancellation

Before its breakout, an active setup SHALL be cancelled at the close of the first bar on which any of these holds, recorded in this order:

1. the bid close is strictly beyond its stop level (below it for a long setup, above it for a short setup);
2. a new turning point is confirmed after the activation bar;
3. 60 bars have been evaluated without a breakout, counting the activation bar as the first.

On a bar with a new turning point, the setup SHALL be cancelled even if the same close is beyond its neckline. On the 60th bar, a breakout SHALL take precedence over expiry. The value 60 is frozen and counted in valid bars of the timeframe.

#### Scenario: Close below the stop level
- **WHEN** a double bottom's stop level is 1.0835 and a bid close of 1.0828 comes before any close above the neckline
- **THEN** the setup is cancelled at that bar

#### Scenario: Breakout on the 60th bar
- **WHEN** a setup's first close beyond the neckline is on the 60th bar counted from activation
- **THEN** it breaks out on that bar and is not expired
