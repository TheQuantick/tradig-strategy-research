## Purpose

Defines how confirmed turning points are found on bid prices and how the four S1-modified setups (double top, double bottom, head-and-shoulders, inverse head-and-shoulders) are recognised, activated and cancelled, with no look-ahead.

## ADDED Requirements

### Requirement: Volatility and swing filter

On each timeframe, σ at bar t SHALL be the sample standard deviation (n − 1 denominator) of the 100 most recent bid close-to-close log returns ending at bar t. The swing filter SHALL be θ_t = 5 × σ_t. No turning point SHALL be confirmed before σ has 100 returns. The parameters 5 and 100 are frozen.

#### Scenario: Warm-up
- **WHEN** fewer than 101 bid closes are available
- **THEN** no turning point is confirmed

#### Scenario: θ value
- **WHEN** σ at a bar is 0.002
- **THEN** θ at that bar is 0.010

### Requirement: Confirmed turning points

Turning points SHALL be detected on bid prices, with extremes taken from bar highs and lows:
- While seeking a swing high, the running high SHALL be the highest bid high since the search started; it SHALL move only when a later bar's high is strictly greater (on equal highs the first bar keeps it). The swing high at price H, set on bar b, SHALL be confirmed at the first bar t ≥ b whose bid close C satisfies ln H − ln C ≥ θ_b, where θ_b is θ at bar b.
- Swing lows SHALL mirror this: running low from bid lows, moved only by a strictly lower low, confirmed at the first bar t ≥ b with ln C − ln L ≥ θ_b.
- After a swing high set on bar b is confirmed, the search for the next swing low SHALL start from bar b + 1, and vice versa. Turning points SHALL therefore alternate between highs and lows.
- At the start of the data, the detector SHALL track both a running high and a running low, starting at the first bar on which σ has 100 returns (earlier bars are never extremes); whichever is confirmed first SHALL be the first turning point, and the search SHALL then alternate. If both would be confirmed on the same bar, the one whose extreme bar is earlier SHALL be taken (the high if both extremes are on the same bar).
- At most one turning point SHALL be confirmed per bar: after a confirmation at the close of bar t with extreme bar b, the next search's running extreme SHALL be initialised over bars b + 1 to t, and its confirmation SHALL be tested from bar t + 1.
- Each turning point SHALL record its type, price, extreme bar and confirmation bar, and SHALL be usable only from the close of its confirmation bar.

#### Scenario: Confirmation by a later close
- **WHEN** a bid high of 1.1000 is set on bar 10 with θ_10 = 0.006, and the first bid close at or below 1.1000 × e^(−0.006) occurs on bar 14
- **THEN** a swing high at 1.1000 with extreme bar 10 is confirmed at bar 14, and is not visible to any rule before the close of bar 14

#### Scenario: Equal highs
- **WHEN** bars 10 and 12 both have a bid high of 1.1000 and no bar in between is higher
- **THEN** the swing high's extreme bar is 10, and θ is read at bar 10

#### Scenario: Confirmation on the extreme bar
- **WHEN** the bar that sets the high also closes at least θ below it
- **THEN** the swing high is confirmed on that bar, and the swing-low search starts from the next bar

### Requirement: Setup shapes

When a turning point is confirmed, the detector SHALL test the latest turning points, labelled P1 (oldest) to Pn (just confirmed), against these shapes. θ in a shape condition SHALL be θ at the extreme bar of the just-confirmed point.

| Setup | Points | Direction | Condition | Neckline | Stop level |
|---|---|---|---|---|---|
| Double bottom | P1 high, P2 low, P3 high, P4 low | long | P3 < P1 and abs(ln P4 − ln P2) ≤ 0.5θ | P3 | P4 |
| Double top | P1 low, P2 high, P3 low, P4 high | short | P3 > P1 and abs(ln P4 − ln P2) ≤ 0.5θ | P3 | P4 |
| Head-and-shoulders top | P1 high, P2 low, P3 high, P4 low, P5 high | short | P3 > P1 and P3 > P5 (strict) | P4 | P5 |
| Inverse head-and-shoulders | P1 low, P2 high, P3 low, P4 high, P5 low | long | P3 < P1 and P3 < P5 (strict) | P4 | P5 |

All necklines are horizontal at the stated price. A setup that matches SHALL become active at the confirmation bar of its last point (P4 or P5).

Setups activated on the same bar SHALL be ordered double top or double bottom before head-and-shoulders. A double bottom and an inverse head-and-shoulders on the same points share neckline and stop, as do a double top and a head-and-shoulders top.

#### Scenario: Double bottom activates
- **WHEN** the latest turning points are a high at 1.0945, a low at 1.0820, a high at 1.0912 and a low at 1.0812 just confirmed, with θ = 0.006
- **THEN** a long double-bottom setup becomes active with neckline 1.0912 and stop level 1.0812

#### Scenario: Head equal to a shoulder
- **WHEN** P3 and P1 of a candidate head-and-shoulders top have equal prices
- **THEN** no head-and-shoulders setup is created

#### Scenario: Lows too far apart
- **WHEN** abs(ln P4 − ln P2) is 0.0031 and θ is 0.006
- **THEN** no double-bottom setup is created

### Requirement: Entry signal

An active setup SHALL give an entry signal at the first bar, from its activation bar onwards, whose bid close is strictly beyond the neckline: above it for long setups, below it for short setups. The activation bar itself SHALL be able to give the signal.

#### Scenario: Signal on the activation bar
- **WHEN** the bar that confirms P4 of a double bottom also closes above P3
- **THEN** the entry signal is on that bar

#### Scenario: Close exactly at the neckline
- **WHEN** a bid close equals the neckline price
- **THEN** there is no entry signal on that bar

### Requirement: Setup cancellation

Before its entry signal, an active setup SHALL be cancelled at the close of the first bar on which any of these holds:
- the bid close is strictly beyond its stop level (below it for a long setup, above it for a short setup);
- a new turning point is confirmed after the activation bar;
- 60 bars have been evaluated, counting the activation bar as the first, without an entry signal.

On a bar where a new turning point is confirmed after the activation bar, the setup SHALL be cancelled even if the same close is beyond its neckline. On the 60th bar, an entry signal SHALL take precedence over expiry. When several causes hold on the same bar, the recorded cause SHALL be the first in the order listed above.

A cancelled setup SHALL never give a signal. The value 60 is frozen and counted in bars of the timeframe.

#### Scenario: Close below P4
- **WHEN** a double bottom has P2 = 1.0820, P4 = 1.0835, and a bid close of 1.0828 comes before any close above the neckline
- **THEN** the setup is cancelled at that bar

#### Scenario: Expiry
- **WHEN** 60 bars from the activation bar pass with no signal and no other cancellation
- **THEN** the setup is cancelled at the close of the 60th bar
