# Idea: the minimum-gap filter on USDJPY 15m

Status: idea only, parked for later. Not adopted, not tested. Raised on 2026-10-13 during study 3 (`docs/directive-s3.md`), which tests the gap filter on 1h only. Related: `docs/idea-usdjpy-ma-gap-filter.md` (the 1h idea) and `docs/findings-s3.md`.

## The idea

Study 3's S2-0G skips a 1h crossover when the two moving averages are still close together. The question here is whether the same kind of filter also improves S2-0 on 15m.

The rule would be S2-0G with a 15m cut-off:

- Take S2-0 exactly as frozen at `mw-s2-freeze`, on USDJPY 15m: 20/50 SMA crossover on bid closes, entry at the next open, a fixed stop at 3 × ATR(14), exit at the next counted crossover or the stop.
- At the close of the crossover bar, compute the **MA gap** = |SMA20 − SMA50| ÷ ATR(14). ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar.
- **If the MA gap is below the 15m cut-off, skip the entry.** Exits are unchanged: a skipped crossover still closes the open trade at the next open, and the strategy stays flat until the next counted crossover.

## Why it is only an idea

- **The evidence so far is against it.** In the manual-run analysis (`docs/idea-usdjpy-ma-gap-filter.md`), the gap filter did not help on 15m, and it hurt badly on 4h. The idea is worth noting because study 3's H2 passed on 1h, not because 15m looked good.
- **There is no 15m cut-off yet.** The 0.042 cut-off is the 40th percentile of the MA gap on S2-0's 1h trades. On 15m the averages and ATR(14) cover a quarter of the time, so the gap has a different distribution. The same 0.042 would skip a different share of trades, for a reason nobody has checked.
- **It can't be tested on 2014-2026.** Study 3 and the manual runs have already looked at USDJPY 15m over that period. Any cut-off or result taken from it would be fitted to data already seen.
- **The 1h filter itself is unconfirmed.** Study 3 is exploratory, and on the trades from 2021-03 the 1h filter did no better than random subsets (p_rf = 0.155). Testing 15m only makes sense next to a confirmatory test of 1h.

## How to test it later

Write a directive for it before looking at any new data, and keep everything below fixed in that directive.

1. **Fix the cut-off before the test data is used.** Two choices, to be settled in the directive:
   - use the same rule that produced 0.042: the 40th percentile of the MA gap on S2-0 15m trades, measured on a calibration stretch that is separate from the test stretch; or
   - reuse 0.042 unchanged, as a test of whether the 1h number carries over.

   The first is fairer to 15m; the second needs no calibration data. Either way, the number is written down before the test runs.
2. **Use new data only:** USDJPY before 2013-07 (for example 2004-2013, which includes the 2007-2011 fall of USDJPY and so tests the short side), or a forward period after 2026-09-30. If the first cut-off choice is taken, split that data: an early calibration stretch for the cut-off, and a later stretch for the test.
3. **Use the same tests as study 3's H2,** on 15m:
   - S2-0G 15m makes money on its own: net mean per trade above 0;
   - it beats S2-0 15m on net mean per trade;
   - it beats random subsets of S2-0 15m's trades with the same numbers of longs and shorts, on the Sharpe ratio of the daily marked-to-market series (p_rf, 10,000 draws, fixed seed).
4. **Put it in a multiple-testing family** with whatever else that study tests, for example the confirmatory 1h H2 and the H1 timing tests, with a Holm correction.
5. **Freeze before the first run** on the test data, with a deviations log, as in S1, S2 and study 3.
6. **Reuse study 3's code.** `engine/study3.py` (the gap, the mask, the outcomes) works on any timeframe and takes the cut-off as a parameter. The study function in `analysis/study3_tests.py` runs S2-0G on 1h only, so the new study would need its own run script. The Java strategy (`java/jforex/MwStudy3Strategy.java`) reads 1h candles, so it would need a 15m variant for its own check.

## What to report

- The cut-off, and how it was fixed.
- Crossovers kept and skipped, and the share of S2-0 15m's P&L kept.
- Net mean per trade, Sharpe and maximum drawdown, filtered against unfiltered.
- The skipped trades on their own: they should lose money on average if the idea is right.
- Longs and shorts separately, P&L per year, and the stability periods of that study.
