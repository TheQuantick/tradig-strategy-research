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

### Optional minimum-gap filter

The gap filter is an optional extra check on the trend. It skips breakouts where the two averages are so close together that the trend is barely there. It is off by default and is controlled by two parameters:

- `gap_filter_enabled`: on or off. Default: off.
- `gap_percentile`: the percentile of the MA gap used as the cut-off. Default: 40. It is fixed before testing and not tuned.

When it is on, each breakout that passes the trend filter gets one more check:

1. At the close of the breakout bar t, compute the MA gap = |SMA20 − SMA50| ÷ ATR(14). ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar. Its starting value is the plain average of the first 14 true ranges. Both averages and ATR are in price units, on bid bars, and the gap is computed in double precision.
2. If the MA gap is below `min_gap` for that pair and timeframe, skip the entry. If it is `min_gap` or more, enter at the next open as usual.

Skipping a breakout does not affect anything else. There is no open trade to close, because with one position per pair at a time a breakout is only taken when the pair is flat. The setup is used up and the strategy waits for the next breakout, which is judged by the same checks. The trades with the gap filter on are mostly a subset of the trades with it off, with the same entries, stops and exits. They are not an exact subset: after a skipped breakout, the gap-filter-on version is flat while the gap-filter-off version is still in the trade, so it can take a later breakout that the gap-filter-off version had to ignore.

#### Calibrating `min_gap`: in-sample / out-of-sample split

`min_gap` is not a single number. It is calculated separately for each pair and each timeframe, from data. A cut-off chosen on the same data it is tested on would favour the filter, so the gap filter forces a split of the data window into an in-sample part (IS, used only to calculate `min_gap`) and an out-of-sample part (OOS, used for the test):

- **Split.** The data window is split by calendar time: the first 60% is IS, the last 40% is OOS. The split date is the same for every pair and timeframe, so the results of different pairs cover the same dates.
- **Calibration (IS only).** For each pair and timeframe, run the strategy with the gap filter off, and take the trades entered in IS. `min_gap` is the `gap_percentile`-th percentile of the MA gap on the breakout bars of those trades.
- **Test (OOS only).** Run with the gap filter on, using each pair's and timeframe's `min_gap` unchanged. Only trades entered in OOS count for the test.
- **Indicators run across the split.** SMA20, SMA50, ATR(14), σ and the pattern detector run continuously from the start of the data. The split only decides which trades count where, so there is no warm-up gap at the OOS start.
- **No re-tuning.** Once calculated, each `min_gap` is frozen before any OOS result is looked at.
- **Minimum sample size.** A percentile computed from few trades is noisy, so each `min_gap` needs at least n_min IS trades on its pair and timeframe:
  - The rule: with 95% confidence, the true percentile rank of the calculated `min_gap` must lie within ±10 points of `gap_percentile` (for the default of 40, between the 30th and the 50th percentile).
  - The sample percentile's rank has a standard error of √(q × (1 − q) / n), where q = `gap_percentile` / 100 and n is the number of IS trades. This needs no assumption about the shape of the gap distribution.
  - So n_min = ⌈1.96² × q × (1 − q) / 0.10²⌉. For q = 0.40 this gives ⌈92.2⌉ = 93 trades.
  - If a pair and timeframe has fewer than n_min IS trades, `min_gap` is still calculated and used as normal. The run log and the report then show a warning naming the pair, the timeframe and its IS trade count.
- **What is judged where.** Both versions, gap filter off and gap filter on, are judged on OOS trades only, so the comparison is like-for-like. The gap-filter-off version is also reported on the full window as an extra result, not part of the decision.

Background and limits:

- The idea comes from an earlier manual-run analysis on USDJPY. There, the cut-off was 0.042: the 40th percentile of the MA gap on 1h trades of the plain SMA 20/50 crossover strategy, entered from 2015-09-01 to 2021-03-01. That number is not reused here; it was chosen on crossover trades, on one pair and one timeframe.
- That analysis used mid prices for the averages, while this rule uses bid closes. A constant spread cancels in SMA20 − SMA50, so the difference should be small.
- Small IS samples are most likely on 4h, the slowest timeframe tested. The minimum-sample-size warning above flags them.
- The gap-filter-on version is part of the multiple-testing family, one member per timeframe (point 5).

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
   - **4a.** A random-direction test. At each actual entry bar, draw long or short with probability 1/2. Place the stop at the same distance as the real stop (entry ± |entry − stop|). Use the same exits, the same one-position-per-pair rule, the same fill model and the same costs. Run 10,000 replications with a fixed seed, separately for each pair. p_rd = (1 + number of replications whose net mean per trade ≥ the observed one) / (1 + 10,000), one-sided.
   - **4b.** A random-filter control. It checks whether a filter picks better breakouts than chance (the trend filter for the gap-filter-off version, the gap filter for the gap-filter-on version), so a filter that only cuts the number of trades does not count. Draft rules:
     - *Pool for the gap-filter-off version:* the OOS trades of the unfiltered breakout rule (the same breakout rule and exits, with no trend filter), per pair and timeframe. These trades never overlap, so any subset of them respects the one-position-per-pair rule, and each trade keeps its actual entry, exit and net return.
     - *Pool for the gap-filter-on version:* the OOS trades of the gap-filter-off version (breakout plus trend filter), per pair and timeframe. This tests whether the gap filter adds anything beyond the trend filter. These trades also never overlap, so the same reasoning holds.
     - *Count:* for each pair and timeframe, draw exactly K trades at random without replacement, where K is the number of trades the version being tested (gap filter off or on) took on that pair and timeframe.
     - *Replications:* 10,000, with a fixed seed. For each one, compute the net mean per trade of the drawn trades. This is done separately for each pair.
     - *p-value (one-sided):* p_rf = (1 + number of replications whose net mean per trade ≥ the observed one) / (1 + 10,000), where the observed value is the net mean per trade of the version being tested on that pair.
     - *Caveat:* the trend-filtered rule can take a breakout that the unfiltered rule skipped because it was still in an earlier trade. The same applies one level down: the gap-filter-on version can take a breakout that the gap-filter-off version skipped. Those trades are not in the pool. The report states how many such trades there are, per pair and timeframe.
5. Multiple-testing family: one test per timeframe and per gap-filter setting. The trend filter itself is fixed (point 3), so it adds no variants.
   - *Timeframes:* 15m, 1h and 4h. 1d is not tested.
   - *Versions:* gap filter off, and gap filter on (see "Optional minimum-gap filter").
   - *Per pair:* results are not pooled across pairs. Each pair is its own family, corrected on its own, and its results are descriptive (see "Instruments" below).
   - *Members:* 3 timeframes × 2 versions = 6 members per pair. Each member gets one p-value, p = max(p_rd, p_rf), where p_rd comes from the random-direction test (4a) and p_rf from the random-filter control (4b). Both controls must reject together (an intersection-union test, Berger 1982), so there is no correction inside a member.
   - *Correction:* Holm step-down (Holm 1979), family-wise α = 0.05. Sort the six p-values from smallest to largest. The k-th smallest must be below 0.05 / (6 − k + 1), that is 0.00833, 0.01, 0.0125, 0.0167, 0.025 and 0.05. Stop at the first failure: that member and all later ones fail. All six members count in the family, even if some are not reported.

## Implementation

The strategy is built twice: first in Python, for a fast first test, and then natively in JForex, to validate the Python results.

1. **Python research engine.** Implements the rules above, the controls (point 4) and the statistics (point 5). It produces the first results.
2. **JForex strategy.** Implements the same trading rules, following `docs/jforex-strategy-implementaion-rules.md` (in the repository root):
   - It consumes the JForex platform price feed for each timeframe. It does not build higher timeframes from lower ones.
   - It prefers built-in indicators (SMA, ATR) over coded ones. The pattern detector (σ, turning points, setups) has no built-in equivalent, so it is coded.
   - It is a single module, with no imported helper modules.
   - It runs both in the headless tester and in the JForex platform.
3. **Validation.** On a sample, the Python engine must reproduce the JForex strategy trade by trade: the same entry and exit bars and exit reasons, fill prices within 0.1 pip, and each trade's net return within 1e-8. Python results are used for the decision only after this passes.

   - Because the JForex strategy reads the platform's own bars, the Python engine must read the same bars, with the same bar alignment (UTC boundaries, as the JForex feed). Bars built differently would make the comparison invalid.


### Decisions for the first test (2026-10-15)

- **Data window:** 2014-2026. The first test is **exploratory**, not confirmatory: the unfiltered breakout results on this window are already known (see "What is already known"), so a pass here is a lead to confirm on fresh data, not a GO.

- **Bar source:** JForex's own 15m bid/ask candles (study 1's export). 1h and 4h are built from them on UTC boundaries, the way the JForex feed delivers its own 1h and 4h candles, and checked equal to JForex's candles for every pair (decided 2026-10-15, after a probe on USDJPY found an exact match). The earlier studies aligned 1h and 4h at 17:00 New York instead.

- **Instruments:** the eleven FX pairs of the original study:
  - USD majors: EURUSD, USDJPY, GBPUSD, AUDUSD, NZDUSD, USDCAD, USDCHF.
  - Crosses: EURGBP, EURJPY, AUDJPY, NZDJPY.
  - USDJPY is the development pair: debugging, smoke runs and the JForex validation sample happen on it. Its results are reported like those of the other pairs.
  - Each pair is reported on its own; nothing is pooled across pairs. Each pair gets its own Holm correction over its 6 members (point 5), and the per-pair results are descriptive.
  - Caveat: with eleven pairs each corrected on its own, the chance that at least one pair passes by luck is well above 5%. A pair that passes is a lead to check on fresh data, not a finding.
