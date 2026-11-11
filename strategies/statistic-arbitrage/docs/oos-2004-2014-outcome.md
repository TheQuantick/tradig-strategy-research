# Outcome: AUDUSD/USDCAD Kalman spread, out-of-sample test on 2004–2014

Spec: `docs/arbitrage-kalman-spec.md`, Section 9.1 (pre-registered 2026-10-30). Script: `research/oos_2004_2014.py`. Outputs: `outputs/oos-2004-2014/`. Run on 2026-10-30.

**Verdict: FAIL.** On the primary 15-minute timeframe the strategy loses 8.2 bp per trade after all costs, over 443 trades. It loses before costs too, so costs do not explain the result. The lead found in the notebook is closed.

## What was tested

The strategy is frozen: AUDUSD against USDCAD, a Kalman hedge ratio with an 8-month memory, a one-month z-score, entry at 2 ≤ |z| < 3.5, exit at z = 0, a stop at |z| ≥ 3.5 and a four-month time stop. The rules and parameters are those of the spec, unchanged.

The data is the Dukascopy history from 2004-01-01 to 2014-08-31. It ends the day before the in-sample data starts, and no signal had ever been computed on it. The Kalman filter burned in on the first 8 months, so the first legal signal fell on 2004-08-23.

The decision rule was written into the spec before any indicator was computed, and applied to 15m only:

1. INSUFFICIENT with fewer than 100 trades;
2. FAIL if the mean net P&L per trade, after all costs, is at or below 0;
3. CONFIRMED if it is above 0 with a one-sided bootstrap p below 0.05;
4. NOT CONFIRMED otherwise.

## Result

Mean P&L per trade, in bp of leg A's notional. "p" is the one-sided bootstrap p-value (10,000 resamples, seed 20261030).

| Timeframe | Trades | Gross (no costs) | Bid/ask only | + commission | All costs | SE | p | Positive years |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **15 minutes (verdict)** | **443** | **−0.16** | **−4.41** | **−5.82** | **−8.23** | **6.5** | **0.898** | **3 of 11** |
| 1 hour | 334 | −2.21 | −6.34 | −7.76 | −10.55 | 8.3 | 0.898 | 4 of 11 |
| 4 hours | 267 | −3.93 | −8.28 | −9.69 | −13.66 | 10.3 | 0.905 | 4 of 11 |

For comparison, the in-sample result on 2015–2026 was +13 to +16 bp gross and +5.6 to +6.2 bp after all costs.

- **The verdict does not depend on the swaps.** Without swaps, 15m is still −5.8 bp. With the notebook's cost (bid/ask only), it is −4.4 bp.
- **The verdict does not depend on a few trades.** Without its 5 best trades, 15m is −14.8 bp. The first half of the trades (−7.9 bp) and the second half (−8.5 bp) agree.
- **Betting toward the mean was worth nothing.** In run D, the same entry times and holding lengths with random directions did as well or better in 52% (15m), 59% (1h) and 66% (4h) of replays. In-sample, the share was 0.2% to 1.5%.
- **Every timeframe is negative**, and every one has a bootstrap p near 0.9.

## Why it failed

- **The gross edge is not there.** Before any cost, the mean trade is −0.2 to −3.9 bp. The in-sample gross edge of +13 to +16 bp did not appear in the earlier decade.
- **More trades hit the stop.** The stop closed 79% of 15m trades (in-sample: 71%), and the target only 21% (in-sample: 28%). That is close to the 29% the null predicts at a typical entry, with fewer wins than even that.
- **The pair was less tightly linked.** The median one-month return correlation was −0.40 on 15m (in-sample: −0.66). The Kalman hedge ratio moved about twice as fast (median change over one month 0.056, against 0.026). The hedge kept the right sign throughout, so the hedge itself did not break; the spread simply did not come back often enough.
- **Spreads were wider.** Bid/ask cost 4.3 bp per trade, against 2.8 bp in-sample. It adds to the loss, but the loss is there before costs.

Taken with the confirmation study (four new pairs, NO-GO), this points to the in-sample result being a feature of 2015–2026 on this pair, found by the search, and not a lasting edge.

## Checks

- **Data gate.** No duplicates and no OHLC errors in any of the 12 files. Bid and ask timestamps are identical. AUDUSD has crossed quotes (ask close below bid close) on 239 / 85 / 20 bars of 15m / 1h / 4h, all in 2007–2010. The gate stopped on them, as pre-registered. The originator then chose to keep them unchanged before any indicator was computed. Every crossed bar is listed in `outputs/oos-2004-2014/quality.json`. They cannot explain the result: the strategy loses before any cost.
- **Swaps.** Rebuilt from BIS policy rates with the method of the existing tables. On the 303 rollovers where they overlap (2013-07 to 2014-08), the rebuilt AUDUSD and USDCAD tables match the existing ones exactly (largest difference 0.0 pips). The rebuild applies today's broker markup to 2004–2013, so its swap figures are an estimate; the verdict holds without them.
- **Lookahead and state legality.** The lookahead assertion passed on every signal (886 / 668 / 534), and every state transition was legal.
- **Spec integrity.** The SHA-256 of the spec at run time is in `outputs/oos-2004-2014/manifest.json`, with the hashes of the 12 source CSVs.

## Caveats

- The 2004–2014 market was different: it includes 2008, when AUDUSD lost more than a third of its value between July and October. A reader could argue that the strategy fits only calmer, more tightly linked periods. Even then it would need a rule that knows in advance which regime it is in, and that is a new strategy, not this one.
- Fills on both legs at the same bar open are optimistic, as in-sample. Real results would be slightly worse.

## Next step

Close the lead. By the pre-registered rule, no parameter may be changed and re-run on this data. Any variant, for example a correlation filter, would be a new study with its own pre-registration, and there is no unseen AUDUSD/USDCAD data left to test it on.

## Files

- `outputs/oos-2004-2014/verdict.json`: the verdict, the means per cost layer, the bootstrap and yearly totals.
- `outputs/oos-2004-2014/diagnostics.json`: every Section 10 diagnostic per timeframe, run D included.
- `outputs/oos-2004-2014/quality.json`, `swaps_check.json`, `manifest.json`: the data gate, the swap check, the hashes.
- `outputs/oos-2004-2014/trades_{15m,1h,4h}.parquet`, `{AUDUSD,USDCAD}_swaps_2004_2014.parquet`: the trades and the rebuilt swap tables.
- `data/raw-2004-2014/`: the parquet copies of the source CSVs (not in git).
