# Idea: neckline breakout with a trend filter

Status: idea only, not part of this study. To be analysed in a separate project. Raised on 2026-10-09 while planning the study of an SMA 20/50 crossover strategy with a pattern filter (`docs/directive-s2.md`).

## The idea

Enter on a pattern's neckline breakout, and use the trend only as a filter.

The breakout rule:

- **Patterns.** Double top, double bottom, head-and-shoulders and inverse head-and-shoulders, built from turning points measured on bid high/low. A turning point needs a swing of 5 × σ, where σ is the volatility over the last 100 bars. Double tops/bottoms use turning points P1-P4; head-and-shoulders use P1-P5.
- **Neckline.** A horizontal line at P3 for double tops and bottoms. A flat line at P4 for head-and-shoulders.
- **Breakout.** The first close strictly beyond the neckline of an active setup. The bar that activates the setup can itself be the breakout bar.
- **Setup expiry.** A setup expires after 60 bars, or when price closes strictly past its stop level before entry.

With the trend filter added:

- **Long:** a long breakout (the first close strictly above the neckline of an active double bottom or inverse head-and-shoulders) while SMA20 > SMA50 on that bar → buy at the next open.
- **Short:** the mirror image (a double top or head-and-shoulders top breaking down while SMA20 < SMA50).

The trend condition is a state (SMA20 above or below SMA50), not a crossover event. The breakout decides when to trade, and the trend decides which breakouts to take.

## Why it came up

In the crossover strategy with a pattern filter, as the reference note defines it, the SMA 20/50 crossover triggers the entry and a neckline breakout only filters it:

- The "confirm" version takes a crossover only if a breakout pointing the same way happened in the last 20 bars (the crossover bar plus the 19 before it).
- The "veto" version skips a crossover if the most recent breakout in those 20 bars pointed the other way.

A breakout may come up to 19 bars before the crossover, so the crossover strategy gives up the move between the neckline break and the crossover. This idea trades that move.

## How it differs from the crossover strategy with a breakout filter

| | Crossover with a breakout filter (note) | Breakout with a trend filter (this idea) |
|---|---|---|
| Trigger | SMA 20/50 crossover | Neckline breakout |
| Filter | Neckline breakout in the last 20 bars (the crossover bar plus the 19 before it): "confirm" needs one pointing the same way; "veto" skips the crossover if the most recent one points the other way | SMA20 vs SMA50 state |
| Entry timing | Next open after the crossover | Next open after the breakout |
| Hypothesis | Patterns improve a trend strategy's timing | A trend filter makes the pattern breakout profitable |
| Benchmark | The unfiltered crossover | The unfiltered breakout rule, and always-in swing following |

The benchmarks:

- **Unfiltered crossover.** Every SMA 20/50 crossover is taken, with no pattern filter. It uses the same averages, stop (3 × ATR(14), fixed), exits, costs and bars as the filtered versions. Each crossover closes the open trade and opens one the other way, so it is always in the market, except after a stop-out, when it waits for the next crossover.
- **Always-in swing following.** No pattern conditions. At the close of each turning-point confirmation, go long on a confirmed swing low and short on a confirmed swing high, filling at the next open and reversing any open position. There is no stop and no take-profit: the only exit is the reversal at the next confirmed turning point.

## What is already known

- The unfiltered breakout rule was tested in study 1 (directive v1). It used the breakout rule above with these exits: a fixed stop at P4 for doubles and P5 for head-and-shoulders, the first opposite confirmed turning point, or a 60-bar time stop. It is NO-GO on all four timeframes on the ten pooled pairs, 2014-2026: net mean per trade −0.022% (15m), −0.031% (1h), −0.081% (4h), −0.008% (1d), with direction no better than random (p_rd 0.47 to 0.88). See `docs/findings.md`.
- So the trend filter would have to turn a losing rule into a winning one, not improve a working one. The results of the unfiltered neckline breakout on the ten pooled pairs, 2014-2026, are already seen, and so is the crossover study's data window once that study has run. A test of this idea therefore needs fresh data: earlier years (for example 2004-2013), other instruments, or a forward period.

## Open points for that project

1. Stops and exits: use the pattern exits. The crossover strategy's exits (3 × ATR(14) stop, opposite crossover) are not used. A trade ends at whichever of these comes first:
   - the stop: fixed at P4 for double tops and bottoms, and at P5 (the right shoulder) for head-and-shoulders, for the life of the trade;
   - the first opposite confirmed turning point;
   - 60 bars after entry (the time stop), counted in bars of the timeframe being tested.
2. Trend flip while a trade is open: the trade is kept, and only the pattern exits in point 1 can close it. The trend filter is checked only on the breakout bar, to decide whether to enter. A later change in SMA20 vs SMA50 has no effect on an open trade.
3. Trend filter parameters: SMA20 vs SMA50, as in the note, computed on the bid close (the same price side used to find the patterns). These lengths are fixed before testing and are not tuned or varied.
4. Controls: both of these are run.
   - **4a.** A random-direction test. At each actual entry bar, draw long or short with probability 1/2. Place the stop at the same distance as the real stop (entry ± |entry − stop|). Use the same exits, the same one-position-per-pair rule, the same fill model and the same costs. Run 10,000 replications with a fixed seed, pooled over the pairs. p_rd = (1 + number of replications whose net mean per trade ≥ the observed one) / (1 + 10,000), one-sided.
   - **4b.** A random-filter control. It checks whether the trend filter picks better breakouts than chance, so a filter that only cuts the number of trades does not count. Draft rules:
     - *Pool to draw from:* the trades of the unfiltered breakout rule (the same breakout rule and exits, with no trend filter), per pair and timeframe. These trades never overlap, so any subset of them respects the one-position-per-pair rule, and each trade keeps its actual entry, exit and net return.
     - *Count:* for each pair and timeframe, draw exactly K trades at random without replacement, where K is the number of trades the trend-filtered rule took on that pair and timeframe.
     - *Replications:* 10,000, with a fixed seed. For each one, pool the drawn trades over the pairs and compute the net mean per trade.
     - *p-value (one-sided):* p_rf = (1 + number of replications whose net mean per trade ≥ the observed one) / (1 + 10,000), where the observed value is the trend-filtered rule's pooled net mean per trade.
     - *Caveat:* the trend-filtered rule can take a breakout that the unfiltered rule skipped because it was still in an earlier trade. Those trades are not in the pool. The report states how many such trades there are, per pair and timeframe.
5. Multiple-testing family: the timeframes only, one test per timeframe. There are no filter variants: the filter is fixed (point 3), so no variants are added to the family.
   - *Timeframes:* 15m, 1h, 4h and 1d, so the family has four members.
   - *Correction:* Holm step-down (Holm 1979), family-wise α = 0.05. Sort the four per-timeframe p-values from smallest to largest. The k-th smallest must be below 0.05 / (4 − k + 1), that is 0.0125, 0.0167, 0.025 and 0.05. Stop at the first failure: that timeframe and all later ones fail. All four timeframes count in the family, even if some are not reported.
