# Idea: S2-C, neckline breakout with a trend filter

Status: idea only, not part of this study. To be analysed in a separate project. Raised on 2026-10-09 while planning S2 (`docs/directive-s2.md`).

## The idea

Enter on the S1-modified neckline breakout, and use the trend only as a filter:

- **Long:** an S1-modified long breakout (the first close strictly above the neckline of an active double bottom or inverse head-and-shoulders) while SMA20 > SMA50 on that bar → buy at the next open.
- **Short:** the mirror image (a double top or head-and-shoulders top breaking down while SMA20 < SMA50).

The trend condition is a state (SMA20 above or below SMA50), not a crossover event. The breakout decides when to trade, and the trend decides which breakouts to take.

## Why it came up

In S2 as the note defines it (S2-A, S2-B), the SMA 20/50 crossover triggers the entry and the breakout only filters it. A breakout may come up to 19 bars before the crossover, so S2 gives up the move between the neckline break and the crossover. S2-C trades that move.

## How it differs from S2

| | S2-A / S2-B (note) | S2-C (this idea) |
|---|---|---|
| Trigger | SMA 20/50 crossover | Neckline breakout |
| Filter | Recent S1 breakout (confirm / veto) | SMA20 vs SMA50 state |
| Entry timing | Next open after the crossover | Next open after the breakout |
| Hypothesis | Patterns improve a trend strategy's timing | A trend filter makes the pattern breakout profitable |
| Benchmark | The unfiltered crossover (S2-0) | Unfiltered S1-modified, and S3 |

## What is already known

- S1-modified (directive v1), which is S2-C without the trend filter, is NO-GO on all four timeframes on the ten pooled pairs, 2014-2026: net mean per trade −0.022% (15m), −0.031% (1h), −0.081% (4h), −0.008% (1d), with direction no better than random (p_rd 0.47 to 0.88). See `docs/findings.md`.
- So the trend filter would have to turn a losing rule into a winning one, not improve a working one. The S1 results on 2014-2026 are already seen, and so is the S2 data window once S2 has run. A test of S2-C therefore needs fresh data: earlier years (for example 2004-2013), other instruments, or a forward period.

## Open points for that project

- Stops and exits: keep S1-modified's (stop at P4/P5, opposite turning point, 60-bar time stop), or S2's (3 × ATR(14), opposite crossover)?
- What happens when the trend flips while a trade is open: exit, or let the S1 exits run?
- Trend filter parameters (20/50 as in the note, or others), fixed before testing.
- Controls: a random-direction test as for S1, plus a random-filter control that takes the same number of breakouts at random, so a filter that only cuts trades does not count.
- Multiple-testing family: the timeframes, and any filter variants.
