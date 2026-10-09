# Findings: S2, trend with pattern filter (directive-s2 v1)

**Verdict: NO-GO on all three verdict timeframes (15m, 1h, 4h).** A 20/50 moving-average crossover does not do reliably better when it only takes crossovers that a recent M/W pattern breakout confirms (S2-A).

Pooled over the ten pairs (EURUSD, GBPUSD, EURGBP, EURJPY, AUDUSD, NZDUSD, AUDJPY, NZDJPY, USDCAD, USDCHF), trades from 2014-01-01 to 2026-09-30, run once from the freeze commit `bcb80797e16b00604638f14a5084134113b3eff5` (tag `mw-s2-freeze`). Every number below is in `notebooks/s2_report.ipynb`, which reads the outputs of that run.

## What was tested

Three versions of one trend strategy: a 20/50 crossover on bid closes, entry at the next open, a fixed stop at 3 × ATR(14), and an exit at the opposite crossover or the stop. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar.

- **S2-0** takes every crossover. It is the yardstick.
- **S2-A, "confirm"**, takes a crossover only if a breakout of the frozen S1-modified detector pointed the same way in the crossover bar or the 19 bars before it.
- **S2-B, "veto"**, skips a crossover if the latest breakout in that window pointed the other way. It is an extra result.

S2-A is GO on a timeframe only if all three checks pass:
1. Its net mean per trade, after spread, commission and swaps, is above 0.
2. It beats S2-0 on Sharpe (p_sharpe, paired block bootstrap).
3. It beats random filters that take the same number of long and short crossovers on each pair (p_rf).

The p-value is p = max(p_sharpe, p_rf), with Holm over the three timeframes at α = 0.05.

## Verdict per timeframe

| Timeframe | S2-A trades | S2-A net mean/trade | S2-0 net mean/trade | p_sharpe | p_rf | p | Holm threshold | Result |
|---|---|---|---|---|---|---|---|---|
| 15m | 6889 | −0.02608% | −0.02199% | 0.0000 | 0.4215 | 0.4215 | 0.0250 | NO-GO |
| 1h | 1717 | −0.03482% | −0.02608% | 0.0763 | 0.5370 | 0.5370 | 0.0500 | NO-GO |
| 4h | 469 | 0.01238% | −0.07596% | 0.0041 | 0.0773 | 0.0773 | 0.0167 | NO-GO |

- **15m and 1h:** S2-A loses money per trade, and loses more per trade than S2-0, so the first check fails.
  - On 15m, S2-A's Sharpe is far above S2-0's (−1.369 against −3.021, p_sharpe 0.0000). That is only because S2-A is in the market much less often while the strategy loses: random filters with the same counts reach a mean Sharpe of −1.425, and do at least as well as S2-A in a share of 0.4215 of the draws (p_rf).
- **4h is the closest case, and still NO-GO:**
  - S2-A makes a small positive net mean per trade (0.01238%), and its Sharpe (0.039) beats S2-0's (−0.621) with p_sharpe 0.0041.
  - But random filters with the same long and short counts reach a mean Sharpe of −0.296 (SD 0.237) and match or beat S2-A's Sharpe in a share of 0.0773 of the draws (p_rf).
  - So p = 0.0773, above its Holm threshold of 0.0167. The patterns do not pick crossovers clearly better than chance.
- **No pair passes on its own:** the per-pair tests, with Holm across the ten pairs, pass on no timeframe. The best per-pair p-values are 0.2177 (AUDJPY, 15m), 0.0183 (EURGBP, 1h), 0.0489 (USDCAD, 4h) and 0.2630 (EURJPY, 1d), against 0.005 for the best pair.

## Power

The smallest Sharpe improvement over S2-0 the test would detect 80% of the time, at the strictest threshold (0.0167):

| Timeframe | Observed Sharpe improvement | Minimum detectable |
|---|---|---|
| 15m | 1.652 | 0.918 |
| 1h | 0.379 | 0.768 |
| 4h | 0.660 | 0.730 |

These are large improvements. On 4h, the observed 0.660 is close to the 0.730 the test could reliably see.
- **What the NO-GO rules out:** an improvement of that size or larger from the patterns themselves, beyond what trading less gives (p_rf).
- **What it doesn't:** a smaller real improvement. The 4h result in particular is weak evidence against an edge, not proof that there is none.

## Is it the pattern, or just momentum?

A filter that ignores patterns keeps, on each pair, the crossovers that followed the strongest move in their direction over the same 20-bar window, in S2-A's long and short numbers.

| Timeframe | S2-A Sharpe | Momentum control Sharpe | Share of S2-A's crossovers in common |
|---|---|---|---|
| 15m | −1.369 | −0.926 | 0.306 |
| 1h | −0.427 | −0.372 | 0.288 |
| 4h | 0.039 | 0.004 | 0.281 |
| 1d | −0.587 | −0.578 | 0.311 |

- **15m, 1h and 1d:** the momentum control does at least as well as S2-A.
- **4h:** S2-A is slightly ahead (0.039 against 0.004). But S2-A itself did not pass the random-filter test there, so this is no evidence for the patterns.

## Extra results (not part of the decision)

- **S2-0 on its own** loses on every timeframe:
  - net mean per trade −0.02199% (15m), −0.02608% (1h), −0.07596% (4h), −0.45411% (1d);
  - Sharpe −3.021, −0.806, −0.621, −0.642.

  The plain 20/50 crossover does not cover its costs on these pairs.
- **S2-B** takes a share of 0.988 to 0.995 of crossovers, so it is nearly S2-0. Its p-values are 0.9319 (15m), 0.9928 (1h), 0.7441 (4h) and 0.9637 (1d).
- **1d:** S2-A took 74 trades, net mean −1.05914% per trade, p 0.8298.
- **Longs and shorts on 4h:** S2-A's longs −0.03921% and shorts 0.06375% per trade. This split is small and not tested.
- **Trades closed at end of data (S2-A):** 1 (15m), 1 (1h), 4 (4h), 2 (1d).
- **USDJPY (development pair, reported on its own):**
  - p = 0.9490 (15m), 0.4337 (1h), 0.3982 (4h), 0.7325 (1d);
  - S2-A net mean per trade −0.00298%, 0.11959%, 0.06725%, 0.20483%.

## Validation

- **Python vs Java:** the Python engine and the independent Java reference agree on every breakout, crossover, filter decision and trade of all three versions on USDJPY 15m, 1h and 4h, 2015-2020. Fills agree within 0.1 pip and returns within 1e-8. Every edge case the spec lists is in that sample.
- **Breakouts vs S1:** the breakout list equals the frozen S1 engine's signals on all four timeframes.
- **TICKS mode:** the JForex tester reproduces every BARS trade on 4h and 1h, and every BARS stop is a tester stop.
  - The mean return gap is about −0.000010 per trade (log return), about −0.1 pip.
  - All non-zero gaps are stop fills. The largest is 0.000879 in log return on 1h (about 10 pips) and 0.000327 on 4h.
  - These gaps do not enter the decision.

## What this supports, and what it does not

- **It is a result for this exact rule set:**
  - the frozen S1-modified breakouts as the filter;
  - a 20/50 crossover on bid closes;
  - a 20-bar window not rescaled across timeframes;
  - a fixed 3 × ATR(14) stop;
  - Dukascopy spread, 18 USD per million commission per side, and swaps rebuilt from policy rates.

  It says nothing about other trend rules, windows or stops (see `docs/idea-s2-parametric-stop.md`), or about entering on the breakout with a trend filter (`docs/idea-s2c-breakout-with-trend-filter.md`).
- **The data are not fresh for the patterns.** The ten pairs and dates were already used to judge S1. They were fresh for the trend strategy and for how the filter interacts with it. Any follow-up needs new data: earlier years, other instruments or a forward period.
- **Both implementations were written by the same author**, from the specs and not by translation. A misreading shared by both would not be caught by the validation; the hand-derived test vectors are the guard against that.

## Deviations

None after the freeze (`docs/deviations-s2.md`). The confirmatory run ran once, from HEAD = tag, and a rerun with the same seeds gave identical results.

Before the freeze, two TICKS-mode adjustments were made. Neither touches BARS mode or the decision (`docs/run-sheet-s2.md`, 5.2):
1. The tester's stop-loss is rounded to 0.1 pip.
2. End-of-data trades are closed in the window's last minute.

A numerical note: in 2 to 5 of the 10,000 bootstrap resamples of three per-pair 1d tests, the Sharpe was undefined (no trade in the resampled days). Those resamples count as "not better", which moves those per-pair p-values by at most 0.0005.
