# Findings: S1, modified (directive v1)

**Verdict: NO-GO on all four timeframes (15m, 1h, 4h, 1d).**

Pooled over the ten confirmatory pairs (EURUSD, GBPUSD, EURGBP, EURJPY, AUDUSD, NZDUSD, AUDJPY, NZDJPY, USDCAD, USDCHF), entries from 2014-01-01 to 2026-09-30, run once from the freeze commit `036d25afabbbeae31d4c65e5993f67e8f4daded3` (tag `mw-s1-freeze`). Every number below is in `notebooks/report.ipynb`, which reads the outputs of that run.

## Verdict per timeframe

| Timeframe | S1 trades | S1 net mean/trade | S3 net mean/trade | p_rd | p_S3mean | p_S3sharpe | p_TF | Holm threshold | Result |
|---|---|---|---|---|---|---|---|---|---|
| 15m | 19570 | −0.02209% | −0.02483% | 0.84092 | 0.1158 | 0.0000 | 0.84092 | 0.02500 | NO-GO |
| 1h | 5072 | −0.03149% | −0.02217% | 0.74103 | 0.8235 | 0.2941 | 0.82350 | 0.01667 | NO-GO |
| 4h | 1362 | −0.08124% | −0.04230% | 0.88061 | 0.8895 | 0.6281 | 0.88950 | 0.05000 | NO-GO |
| 1d | 244 | −0.00819% | −0.22639% | 0.46565 | 0.1901 | 0.0886 | 0.46565 | 0.01250 | NO-GO |

- **The net mean per trade is negative on every timeframe**, so the first GO condition fails everywhere, whatever the tests say.
- **Direction:** the patterns pick the direction no better than a coin flip at the same entries with the same exits (p_rd from 0.46565 to 0.88061).
- **Against plain swing-following (S3):** S1-modified is not better on net mean per trade on any timeframe. On 15m its Sharpe is higher (p_S3sharpe 0.0000) only because S3 loses more to costs; S1-modified itself still loses −0.02209% per trade.
- **Exits:** the sign-flip cross-check never rejects where random direction does not (p_A 1.0, 0.9981, 0.985001, 0.40266), so there is no edge from the exit rules either.

## What this supports, and what it does not

- It is a result for **"S1, modified (directive v1)"**: the S1 neckline breakout with the directive's stop at P4/P5, flat P4 neckline for head-and-shoulders, strict ties and cancellation at the stop level, on 15m, 1h, 4h and 1d bars, with the 60-bar time stop and expiry not rescaled (15 hours on 15m). It is **not a replication** of the note's daily USDJPY study, whose stop and neckline rules differ; it neither confirms nor refutes the note's +1.50% per trade on USDJPY.
- It does say that this rule set, out of sample on the ten pairs, has no positive net edge per trade after Dukascopy spread, commission (18 USD per million per side) and swaps.

## Power

The minimum net mean per trade detectable with 80% power at each timeframe's Holm threshold is 0.0063% (15m), 0.0262% (1h), 0.0800% (4h) and 0.5995% (1d); at the strictest threshold (0.0125) 0.0070%, 0.0272%, 0.0992% and 0.5995%. All are well below the note's +1.50% per trade, so these NO-GOs are not a matter of too few trades: an edge of the note's size would have been detected on every timeframe, including 1d with 244 trades.

## Secondary results (not part of the decision)

- **Long and short:** both negative on 15m (−0.0242%, −0.0200%), 1h (−0.0302%, −0.0328%) and 4h (−0.0908%, −0.0719%); on 1d long −0.0272%, short 0.0093%.
- **Per pair:** no pair passes the Holm step-down across the ten pairs on any timeframe. The best per-pair p-values are 0.030197 (AUDJPY, 15m), 0.031197 (USDCHF, 1h), 0.263074 (EURJPY, 4h) and 0.086991 (GBPUSD, 1d), against 0.005 for the best pair.
- **Trades closed at end of data:** 1, 1, 2 and 1.
- **USDJPY (development pair, reported on its own):** p_TF 0.7425 (15m), 0.5033 (1h), 0.7727 (4h), 0.3737 (1d); S1 net mean per trade −0.0091%, 0.0065%, −0.0563%, 0.4866% (1d: 28 trades).
- **Validation:** the Python engine and the Java reference agree trade by trade on USDJPY 15m, 1h and 4h, 2015-2020, and their aggregated bars are identical. In TICKS mode (real tester orders) the fill gap is zero on all 62 4h trades and on 227 of 229 1h trades; the other two are stops slipped by the tester (largest gap −3.491011e-04). The tester's commission follows Dukascopy's equity tier (matches 18 USD per million on 22 of 62 and 185 of 229 trades, 25 USD below 50,000 USD equity), and its USD P&L is not reproducible to the cent (up to 4.15 USD per trade); neither enters the decision.

## Caveats and deviations

- **Swaps are reconstructed**, not the broker's history: the JForex tester applies current swap rates to every year, so swaps were rebuilt from BIS central-bank policy rates plus a per-pair markup measured in the tester. The residual error is a fraction of a percent per year, small next to the per-trade losses.
- **Both implementations were written by the same author** (from the specs, not by translation); a misreading shared by both would not be caught by the validation. The hand-derived test vectors are the guard against that.
- **Departures from the directive**, all decided before the freeze (`docs/deviations.md`): swaps from policy rates; the JPY rate filled for the BoJ's 2013-2016 no-policy-rate period; NZD pairs rolled at 17:00 New York as the tester does; one cached probe month per pair; bars from JForex's own 15-minute export; validation sample extended to 2015-2020 by the design's rule; 132 data-quality failures of at most 1.4 pips accepted as exported; eight rule readings written into the specs. No change was made after the freeze.
