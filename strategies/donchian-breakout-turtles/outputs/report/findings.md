# Donchian breakout with Turtle management: findings

**Short answer: the idea fails.** On all 12 FX pairs, at 4h, the out-of-sample (OOS) trades lose money on average, and none of them beats random timing or random direction. The trend filter does not help either.

Every number below is read from the frozen outputs of the run at tag `donchian-freeze` (commit `15a19cde79`), on 2026-10-20. The notebook `notebooks/report.ipynb` shows the full tables.

## What was tested

- **The rule:** enter on a close beyond the 20-bar Donchian channel (the highest high or lowest low of the last 20 bars). Take the trade only if ADX, a measure of trend strength, is above 20 and the close is on the trade's side of the 55-bar midline. Manage it the Turtle way: a stop 2 N away (N is the 20-day average true range), up to 4 Units added every 0.5 N, exit on the opposite 10-bar channel, skip the next 20-bar breakout after a winner, and keep a 55-bar failsafe entry.
- **The data:** 12 pairs, 4h bars. The in-sample (IS) window runs up to 2022-08-01; the OOS window starts there. Only run F's OOS trades decide the verdict.
- **The decision rule, fixed before the run:** a pair is a LEAD if its OOS mean R is above 0 and its random-direction p-value is below 0.05 after the Holm correction over 12 pairs. R is a trade's result divided by the risk taken at entry. A pair with fewer than 30 OOS positions is INSUFFICIENT. Every other pair is a FAIL.

## 1. Verdict

| Pair | OOS positions | Mean R | p, random direction | p, random entry | Verdict |
|---|---|---|---|---|---|
| EURUSD | 119 | −0.349 | 0.9997 | 0.9902 | FAIL |
| USDJPY | 110 | −0.228 | 0.9372 | 0.8509 | FAIL |
| GBPUSD | 124 | −0.134 | 0.7953 | 0.7106 | FAIL |
| EURGBP | 117 | −0.417 | 0.9965 | 0.9721 | FAIL |
| EURJPY | 105 | −0.107 | 0.5676 | 0.5827 | FAIL |
| GBPJPY | 112 | −0.298 | 0.9546 | 0.9673 | FAIL |
| AUDUSD | 102 | −0.260 | 0.9345 | 0.7400 | FAIL |
| AUDJPY | 109 | −0.174 | 0.7964 | 0.8600 | FAIL |
| NZDUSD | 115 | −0.099 | 0.6149 | 0.3673 | FAIL |
| NZDJPY | 107 | −0.370 | 0.9772 | 0.9745 | FAIL |
| USDCAD | 114 | +0.008 | 0.3240 | 0.2389 | FAIL |
| USDCHF | 120 | −0.179 | 0.7953 | 0.7543 | FAIL |

- 11 of 12 pairs have a negative mean R. USDCAD is the only positive one, at +0.008 R, which is about zero.
- After the Holm correction every p-value is 1.0. The smallest raw p-value is USDCAD's random-entry p of 0.239, far from 0.05.
- Pooled over all 1,354 OOS positions, the mean is −0.217 R. Only 19.8% of trades win.
- IS was no better: the pooled IS mean is −0.011 R. So this is not a strategy that worked and then stopped.

## 2. Where the losses come from

**Not from costs.** Commission and swaps take about 0.02 R per trade. Before costs the pooled OOS mean is already −0.198 R. On USDJPY and GBPJPY, swaps even add a little.

**The breakouts mostly fail.** About 94% of OOS positions end on the 10-bar channel exit and about 5% on the 2 N stop (pair averages). A typical trade gets stopped out by the channel before a trend develops:

- win rate 19.7% (pair average);
- average winner +1.96 R, average loser −0.75 R;
- so the payoff ratio, about 2.6 to 1, is good but nowhere near enough for a win rate under 20%. Breaking even would need about 28% winners.

**Pyramiding concentrates the result in the few big trends.** Across pairs, positions that never add a Unit average −0.52 R, while those that reach 4 Units average +0.89 R. But most added Units lose: their mean gross result is −71 USD per added Unit, averaged over pairs. Adds pay off only on the rare trend that keeps going.

**The skip rule is not the problem.** The 20-bar breakouts skipped after a winner (tracked as "shadows") would have done worse than the trades taken: −0.42 R against −0.07 R gross on the first Unit. Samples are small, so treat this as a direction, not a measurement.

## 3. The trend filter (H2)

- **Not supported on any pair.** H2 asks whether trades whose entry passed both filters beat those that failed one. It needs the OOS 95% bootstrap interval of that difference to lie entirely above zero. None does. The intervals are wide (for example EURUSD −0.589 to +0.213), and NZDJPY comes closest to the wrong side (−0.913 to +0.030).
- **The filter rejects most signals.** About 33% of OOS triggers pass both filters. ADX alone rejects 57%.
- **Unfiltered is no worse.** Run U, which takes every signal, averages −0.187 R OOS across pairs, against −0.217 R for run F.

## 4. Controls

- **Random direction:** each OOS position is replayed with its direction flipped at random (seed 20261019). Real directions do worse than the flips on most pairs: 11 of 12 have p above 0.5, and 6 above 0.9.
- **Random entry (run R):** 10,000 replays enter at random flat bars (seed 20261020). The entry probability is calibrated on pilot replays (seed 20261022), so that the replays take as many trades as run F. They do, within 5% on all 12 pairs. For example, EURUSD averages 119.3 replay entries against 119 for run F. Run F's timing is no better than random on any pair.
- **Caveat on independence:** 67% of a pair's OOS entries, on average, come within 24 hours of a same-direction entry on another pair that shares a currency. The 12 tests are therefore not independent. The Holm correction stays valid, but it is conservative. That does not matter here, because no raw p-value comes near 0.05.

## 5. JForex validation

The strategy was rebuilt natively in JForex and run in the tester on EURUSD, USDJPY and EURGBP from 2019 to 2021. The full report is `outputs/validation/report.md`.

- Indicators match on every bar for all three pairs.
- Market fills match exactly.
- Every signal matches on EURUSD and USDJPY. EURGBP has two traced divergences: one from the ADX seed (JForex 20.014 against Python 19.995), and one from add fills a tick apart that flipped one trade from winner to loser.
- Stop and add fills land up to 4.1 pips past Python's, because JForex fills at the next tick. Gross P&L differs by −3.8% to −13.9%.
- EURGBP bar parity is 98.97%, under the 99% bar, because of weekend re-open candles.

The deviations note explains each gap as platform behaviour, not a difference in the rules, so the research results are unblocked. The next-tick fills make JForex slightly worse than Python. Real trading would therefore be, if anything, a bit worse than the results above.

## 6. Size of the D6 approximation

Flipped trades in the random-direction test (design decision D6) fill stops and adds using the spread at the start of their 5-minute bar. Over run F's OOS fills, that spread averages:

- **at adds:** 0.47 pip (EURUSD) to 5.42 pips (NZDJPY);
- **at stops:** 0.32 pip (EURUSD) to 5.10 pips (EURGBP).

Most Units open and close at market, where the approximation is exact. Against mean losses of 0.1 to 0.4 R per trade, these spreads cannot change a verdict whose smallest raw p-value is 0.239.

## 7. Against the idea's own claims (for comparison only)

The source idea claims a filtered win rate of 50–63% and a reward-to-risk ratio of about 2 to 1. Out of sample, run F wins 15–27% of trades, by pair. Its average winner is 1.7 (EURUSD) to 4.0 (EURJPY) times its average loser. The payoff ratio is in line with the claim; the win rate is not, by a wide margin. This comparison is not a criterion; the verdict above is.

## Limitations

- **One timeframe, one asset class.** The result covers 4h bars on 12 FX pairs. It says nothing about daily bars, futures or other markets, where the Turtle rules were first used.
- **Frozen parameters.** The parameters (20/10/55 bars, ADX 20, 2 N stop, 0.5 N adds) were fixed in advance and not tuned. A tuned version might look better in IS, but this study was not designed to search for one.
- **Run R calibration.** The original spec says run R's raw entry probability matches run F's entry count. In fact it gave 11–16% more entries, so it was calibrated on pilot replays (user decision, 2026-10-20). The originator's spec document `docs/donchian-breakout-spec.md` has not been updated for this.

## Conclusion

Donchian breakouts with Turtle management and the ADX and midline filters show no edge on these 12 FX pairs at 4h, in or out of sample. The losses come from a low win rate, not from costs. Neither the filter nor the timing beats chance. No pair is worth taking further as it stands.
