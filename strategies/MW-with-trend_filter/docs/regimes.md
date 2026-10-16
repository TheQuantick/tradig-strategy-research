# Where the losses come from: market regimes and exits

This is a follow-up to `docs/findings.md`. The study found no edge. This note asks why: do the losses cluster in particular market conditions, and are they caused by the exit rule?

**This analysis is exploratory and comes after the study.** It uses data already seen (2014-2026) and is not part of the decision. It describes and diagnoses the losses. The gradients below are not evidence for a new rule. Any rule they suggest must be tested on data no study has used.

## The short answer

- **No market regime makes the strategy profitable.** On 15m and 1h every regime bucket loses money, in sample and out of sample.
- **Only two patterns repeat in both periods.** On 15m, losses grow with volatility. On 1h, trades against the daily trend lose more than trades with it. Even the better side of each still loses.
- **The exit rule is not the cause.** Removing the opposite-turning-point exit and holding to 60 or 120 bars does not help.
- **Diagnosis: the entry carries no directional information.** Neither a regime filter nor a different exit can fix that.

## What was measured

All gap-off trades entered from 2014-01-01, the 11 pairs pooled per timeframe. Results are average net basis points (bp, hundredths of a percent) per trade, after spread, commission and swaps.

Each trade gets four regime measures, all read at its signal bar and using only bars up to that bar:

1. **MA gap:** |SMA20 − SMA50| ÷ ATR(14), the same measure the gap filter uses. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar. A large gap means a strong trend.
2. **Efficiency ratio (50 bars):** the net price move over 50 bars divided by the sum of the 50 absolute bar-to-bar moves. Near 1 means price moved in a straight line; near 0 means it went back and forth (choppy).
3. **Volatility percentile (500 bars):** where the current ATR(14) ranks among the last 500 bars, from 0 (calmest) to 1 (most volatile).
4. **Daily trend:** whether the trade's direction agrees with yesterday's daily close against its 50-day SMA. Only completed UTC days are used.

The first three are cut into thirds (low, mid, high). The cut-offs come from in-sample trades only (entries before 2021-08-25). Out-of-sample trades are then sorted with the same cut-offs, so the out-of-sample figures check whether an in-sample pattern holds up.

## Regime results

Average net bp per trade, in sample → out of sample. Trades per bucket: about 2,900 / 2,000 on 15m, 790 / 540 on 1h, 210 / 140 on 4h (thirds); the daily-trend split is uneven.

### 15m

| Measure | Low | Mid | High |
|---|---|---|---|
| MA gap | −1.73 → −1.60 | −1.66 → −2.65 | −1.80 → −3.64 |
| Efficiency ratio | −1.20 → −2.75 | −1.77 → −2.74 | −2.22 → −2.43 |
| Volatility | −1.18 → −1.93 | −1.79 → −2.69 | −2.23 → −3.33 |

| Daily trend | With the trade | Against the trade |
|---|---|---|
| | −1.58 → −2.52 | −1.87 → −2.76 |

Every cell is negative. Volatility is the only measure with the same order in both periods: low loses least, high loses most. Even the low-volatility third loses 1.93 bp per trade out of sample.

### 1h

| Measure | Low | Mid | High |
|---|---|---|---|
| MA gap | −0.98 → −3.34 | −1.55 → −9.32 | −1.90 → −2.96 |
| Efficiency ratio | −2.07 → −4.29 | −2.32 → −4.54 | −0.04 → −6.95 |
| Volatility | −2.83 → −2.26 | −2.36 → −7.27 | +0.77 → −6.02 |

| Daily trend | With the trade | Against the trade |
|---|---|---|
| | −0.73 → −2.91 | −2.23 → −7.17 |

The only positive cell (high volatility in sample, +0.77) turns into −6.02 out of sample. The daily trend is the one consistent split: trades against it lose more in both periods. Out of sample, the against side has a t-statistic of −3.78 and the with side −1.32. A t-statistic measures how far the average is from zero relative to its noise; beyond about ±2 is unlikely to be chance.

### 4h

Signs flip between in sample and out of sample on every measure. For example, the high-gap third goes from −20.36 to +4.81. With 120 to 210 trades per bucket and large per-trade swings, these numbers are noise. Full table: `outputs/regimes/regime_tables.csv`.

## Exit test

The performance reports showed that trades closed by the opposite turning point lose on average, while trades reaching the 60-bar time stop win. That suggests the opposite-turning-point exit cuts winners short.

To test this, every trade was re-simulated from the same entry, direction and stop, with the opposite-turning-point exit switched off. Only the fixed stop and a time stop could close it.

Average net bp per trade, in sample → out of sample:

| Exit rule | 15m | 1h | 4h |
|---|---|---|---|
| Actual (study rule) | −1.73 → −2.64 | −1.48 → −5.21 | −10.94 → −3.48 |
| Stop or 60 bars | −2.08 → −2.26 | −0.52 → −5.49 | −15.71 → −6.65 |
| Stop or 120 bars | −2.58 → −2.31 | −1.85 → −6.35 | −31.17 → −7.93 |

Trades: 8,838 / 6,109 (15m), 2,376 / 1,619 (1h), 625 / 435 (4h).

- Holding longer is no better. On 1h and 4h out of sample it is worse.
- With a 60-bar hold, the number of pairs positive in both periods is 0 on 15m, 0 on 1h and 1 on 4h (EURJPY: +5.0 → +6.3 bp, on 54 and 44 trades).
- **Why the time-stop trades looked good:** a trade only reaches the time stop if price kept going its way with no opposite turning point. Those trades are winners by selection, after the fact. Holding every trade that long doesn't produce more of them.

## What this means and what could come next

The M/W neckline breakout has now failed three ways on 2014-2026: unfiltered (study 1), with the SMA trend filter, and with the gap filter. Regime filters and different exits don't rescue it. More variants on the same data would be data mining: with enough tries, one would pass by luck.

Options, in order of recommendation:

1. **Retire this signal for directional trading.** This is the conclusion the evidence supports.
2. **If one more test is wanted, pre-register it and run it on fresh data only.** The best candidate is the 1h rule plus a daily-trend agreement filter. Fresh data means years before 2013 or after 2026-09-30. Expect it to fail: even the agreeing trades lost 2.91 bp per trade out of sample here.
3. **Try a structurally different idea**, such as the early-entry fade (S4 in the reference note), a mean-reversion trade that needs intraday bid/ask data.
4. **Do not reverse the signal.** The gross loss is small (about 1.5 bp per trade). Fading the breakout would win back that much but pay spread and commission again, netting out at about zero.

## Reproducing

From `strategies/MW-with-trend_filter`:

```
uv run python -m analysis.regimes   # regime tables -> outputs/regimes/regime_tables.csv, trades_with_regimes.parquet
uv run python -m analysis.exits     # exit test -> outputs/regimes/exit_alternatives.parquet
```

Both read the study's stored trades (`outputs/oos/`) and bars (`data/`). The exit test takes a few minutes.
