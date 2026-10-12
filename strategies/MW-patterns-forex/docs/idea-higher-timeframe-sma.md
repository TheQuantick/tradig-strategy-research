# Idea: compute the 20/50 SMAs on the next higher timeframe

Status: idea only, a hypothesis to test. Not adopted. Raised on 2026-10-12, after the manual JForex run on USDJPY (`docs/findings-manual-run-usdjpy.md`).

## The idea

In S2, SMA20 and SMA50 (the 20-bar and 50-bar simple moving averages) are computed on the same timeframe as the trade. The idea is to add an option to compute them one timeframe higher instead, so the crossover reflects a slower, larger-scale trend, while everything else still runs on the trade timeframe.

**Timeframe mapping:**

| Trade timeframe | SMAs computed on |
|---|---|
| 15m | 1h |
| 1h | 4h |
| 4h | 1d |

**Everything else stays as frozen in `mw-s2-freeze`:**

- SMAs on bid closes, compared in integer points (`50 × S20 > 20 × S50`), but using the closes of the higher-timeframe bars.
- Crossover rules unchanged: a crossover counts only if it points the opposite way from the previous counted one; re-crosses are logged and ignored.
- Entry at the next open of the trade timeframe.
- Stop: fixed 3 × ATR(14), with ATR on the **trade** timeframe. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar.
- Exit at the opposite crossover (now a higher-timeframe crossover) or at the stop, whichever comes first. The stop is checked on trade-timeframe bars.
- For S2-A and S2-B, the M/W pattern filter stays on the trade timeframe, including its 20-bar look-back window counted in trade-timeframe bars.

The option is a switch. Off, the strategy is exactly S2 as frozen.

## Timing: no look-ahead

The higher-timeframe SMAs only change when a higher-timeframe bar closes.

- On each trade-timeframe bar, use the SMAs of the **last completed** higher-timeframe bar. A higher-timeframe bar still in progress is never used.
- A higher-timeframe bar closes at the same moment as the last trade-timeframe bar inside it. A crossover on that bar is detected at that close, and the entry is at the open of the next trade-timeframe bar.
- Higher-timeframe bars are built as in S2: from the 15-minute bid bars, with days starting at 17:00 New York time. So 4h and 1d bars line up with the trade bars, and every higher-timeframe close is also a trade-timeframe close.
- Warm-up: the comparison needs 50 completed higher-timeframe bars. On 4h with daily SMAs that is about 10 weeks of data.

## Why it might help

- A slower trend signal should cross less often, so fewer whipsaws, where the averages cross and cross back soon after.
- The stop stays sized to the trade timeframe, so it is tighter than if the strategy simply traded the higher timeframe.

## What to watch out for

- **It is close to trading the higher timeframe.** With this option, S2-0 on 15m enters and exits at the same moments as S2-0 on 1h. The only differences are the tighter stop (3 × the 15m ATR instead of the 1h ATR) and, for S2-A and S2-B, the pattern filter on 15m bars. Any result must be compared against plain S2-0 on the higher timeframe, not only against the trade timeframe, or the option gets credit for what the higher timeframe already does.
- **A tighter stop means more stop-outs.** After a stop-out the strategy stays flat until the next counted crossover, which on the higher timeframe can be days or weeks away. The share of exits by stop should be reported.
- **Fewer trades.** Crossovers become roughly as rare as on the higher timeframe. For 4h with daily SMAs, USDJPY had 6 S2-A crossovers on 1d in 2014 to 2026, so S2-A on that setting will have too few trades for a test.
- **Data already seen.** The 2014 to 2026 data has been used, so it cannot confirm the idea. Testing needs new data, as in `docs/idea-usdjpy-trend-following.md`.

## How to test it

- **Comparisons for each timeframe, on the same data:**
  - S2 with the option off (trade-timeframe SMAs);
  - S2 with the option on (higher-timeframe SMAs);
  - plain S2-0 run on the higher timeframe itself.
- **Timeframes and versions** to include, and whether 4h with daily SMAs counts in the verdict, decided before the first run.
- **Count each test in the multiple-testing family**, with a Holm correction, together with any other ideas tested on the same data.
- **Freeze before the first run** on the new data, with a deviations log, as in S1 and S2.
- **Python and JForex must agree.** The cross-check against `MwS2Strategy` should include a case where a crossover lands on a higher-timeframe close, to confirm both use only completed bars.
- **Careful with JForex's own higher-timeframe candles.** JForex 4h candles start at 00:00 GMT, not at 17:00 New York like the study's bars. In the manual run, this alone made native S2-0 on 4h match none of `MwS2Strategy`'s trades (`docs/findings-manual-run-usdjpy.md`). So the 4h and 1d SMAs should be built from the study's bars, as `MwS2Strategy` does. If `MwS0Native` uses JForex's candles instead, its 1h → 4h and 4h → 1d results are on a different bar grid and will not match.

## What to report

- Number of trades, net mean per trade, Sharpe and maximum drawdown for the three comparisons.
- Share of exits by stop and by opposite crossover.
- Longs and shorts separately, and P&L per year.
