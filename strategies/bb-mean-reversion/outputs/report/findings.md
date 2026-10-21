# Findings: Bollinger Band mean reversion with an ADX filter

Study of `docs/bb-mean-reversion-adx-spec.md` rev. 3, run from tag `bb-mr-freeze` (commit `5283e98`) on
2026-10-21. 12 FX pairs × 4 timeframes (5m, 15m, 1h, 4h) = 48 pre-registered trials. The verdict uses run F's
out-of-sample (OOS) positions only, from 2022-08-01 to the end of the data (2026-09-01/02). Numbers below come
from `outputs/report/verdict.csv`, `outputs/controls/` and `outputs/runs/*/*/*/diagnostics.json`; the notebook
`notebooks/report.ipynb` shows every table.

## The verdict

**All 48 trials FAIL. There is no LEAD and no INSUFFICIENT trial.**

A LEAD needed at least 100 OOS positions, a net mean R above 0, and a one-sided bootstrap p-value below 0.05
after Holm adjustment over the 48 trials. Every trial had enough positions (278 to 17,946), but:

| Timeframe | OOS positions per pair | Net mean R per position (range over 12 pairs) | Pairs with mean R > 0 |
| --- | --- | --- | --- |
| 5m | 14,775 to 17,946 | −0.77 to −0.33 | 0 |
| 15m | 4,984 to 5,760 | −0.48 to −0.16 | 0 |
| 1h | 1,166 to 1,349 | −0.20 to −0.06 | 0 |
| 4h | 278 to 342 | −0.16 to +0.11 | 2 (EURUSD +0.02, AUDUSD +0.11) |

R is a position's net result divided by its initial risk (entry to stop, times the size), so −0.3 means the
average position lost 30% of what it risked.

The smallest raw bootstrap p-value is AUDUSD 4h: 0.025 (mean R +0.106 on 304 positions). After Holm over 48
trials it is 1.0. With 48 trials, one raw p-value around 0.025 is about what chance alone produces, so this is
not a lead. Every Holm-adjusted bootstrap p-value is 1.0.

## Why it loses: the costs, not the signal

The zero-cost counterfactual sets spread, commission and swaps to zero. It is close to zero on every timeframe:

| Timeframe | Net mean R | Gross mean R (spread paid, no commission or swaps) | Zero-cost mean R |
| --- | --- | --- | --- |
| 5m | −0.49 | −0.34 | −0.008 |
| 15m | −0.29 | −0.20 | −0.015 |
| 1h | −0.13 | −0.09 | −0.016 |
| 4h | −0.08 | −0.06 | −0.010 |

(Averages over the 12 pairs, run F, OOS.) Before costs, the band re-entry earns what a random walk would: about
nothing. The losses are almost all costs, and mostly the spread. They are largest on the fast timeframes, where
the stop is small and the spread is a large share of it, exactly as the spec's cost table warned (a round trip
costs 20–39% of 1R on 5m). No pair and timeframe has a zero-cost mean R large enough to survive its costs.

## The ADX filter does not help (H2)

H2 asked whether band re-entries taken with ADX < 25 do better than those taken with ADX ≥ 25, in run U (no ADX
rules). The OOS difference is negative on average on every timeframe (−0.02 to −0.06 R). H2 is supported only
if the 95% interval is entirely above zero; that holds for 1 of 48 trials (AUDUSD 4h, interval 0.004 to 0.350),
again about what chance gives. Run U's OOS mean R is no worse than run F's on any timeframe, so dropping the
ADX rules would not have hurt.

The ADX filter rejects 42–45% of band re-entries (filter binding rate, run U). The ADX exit (E4) closes only
1–2% of halves, so it is close to redundant, as the spec anticipated.

## How the trades behave

- **Win rate and payoff.** 30% (5m) to 41% (4h) of positions win; the average win is about 0.84–0.95R and the
  average loss about −0.79 to −1.06R. The high win rate the spec expected under the null did not appear once
  costs are paid.
- **Half A and the stop.** Half A reaches the middle band before the stop in 47% (5m) to 59% (1h) of positions.
- **Losing target exits.** Because the targets move toward price, a target can close a half below its entry
  (user decision, 2026-10-20, to report this). On 5m, 14% of half-A target exits lose money; on 4h, 2%.
- **Overlap.** About 70–75% of OOS entries come within two bars of a same-direction entry on another pair that
  shares a currency, and 85% (1h) to 97% (4h) of 1h and 4h positions overlap a same-direction position on a
  faster timeframe of the same pair. The 48 trials are far from independent; Holm is conservative under this
  dependence, and here it does not matter, since no trial comes close.

## Controls

- **Random-entry control (run R).** 10,000 replays per trial, entering toward the middle band at random FLAT
  closes with ADX < 25. The calibrated replays enter as often as run F: within 0.98% on every trial (the spec
  asks for 5%). Run R only labels a LEAD, and there is none. On a few trials run F does better than most
  random-entry replays (Holm-adjusted random-entry p-value below 0.05 for NZDJPY, USDCAD and GBPJPY on 5m, and
  AUDUSD on 4h). So in those cases the band touch picks slightly better entries than fading from any point in a
  range, but never enough to cover the costs.
- **Bootstrap.** Seed 20261023; run R seed 20261024, calibration seed 20261025; H2 seed 20261026.

## The JForex check

The native JForex strategy reproduces the Python model on EURUSD, USDJPY and EURGBP on all four timeframes
(`outputs/validation/report.md`): bars match 98.97–100%, every indicator matches under the agreed seed criterion,
and 99.0–100% of JForex positions match a Python position on signal bar, direction and exit reason per half. The
gaps are explained in the deviations note (an ADX within 0.01 of 25, tick-gap fills, weekend and rollover ticks).
A manual run in the JForex GUI logs exactly the same 8,247 events as a headless run over the same eight months
(`outputs/manual-run/README.md`). So the result above is the model's, not the platform's.

On 5-minute bars, Python resolves a bar where both the stop and a target were reachable as stop-first. The
JForex tick runs disagree on stop versus target in 0.6–1.0% of positions, which moves the mean R by less than
0.008: the stop-first rule is not what makes 5m lose.

## Method notes: deviations from spec rev. 3

1. **Run R calibration** (user decision, 2026-10-20): p_w is calibrated on 1,000 pilot replays until the
   replays enter as often as run F, instead of the raw ratio of run F's entries to its FLAT closes.
2. **Seeded-k ADX and ATR parity** (user decisions, 2026-10-20): JForex's feed ADX and ATR are seeded only
   about 100–150 candles back, so criterion 2 checks them against TA-Lib seeded k candles back (ADX k 125–155,
   ATR k 100–150) to 1e-9, instead of against the full-history values.
3. **Sizing from the starting equity** (user decision, 2026-10-20): every position risks 1% of 50,000 USD and
   the leverage cap is 20 × 50,000 USD; sizes do not compound. With compounding, run F ruined every 5m and 15m
   account within IS, which would have left those 24 trials with no OOS positions. R per position, the test
   statistic, does not depend on the equity level.
4. **Validation deposit** of 1,000,000 USD instead of 50,000 USD, so the fixed-size positions never run out of
   margin in the tester. Sizes and rules are unchanged.

Two implementation details changed during validation, both toward the spec's equality rules: the Python middle
band is summed on integer prices so that a mean exactly equal to a price compares equal to it, and the JForex
strategy treats a close within 1e-7 of its feed's middle band as on the band.

## Conclusion

The textbook Bollinger Band re-entry fade with an ADX range filter has no edge on these 12 FX pairs on 5-minute,
15-minute, 1-hour or 4-hour bars over 2022-08 to 2026-09. Before costs it earns about zero R per position; after
costs it loses on 46 of 48 trials, and the two small positive results do not survive the multiple-testing
correction. The ADX filter adds nothing. A retune of the same rules on the same data would be data mining; a new
idea would need new data or a different mechanism.
