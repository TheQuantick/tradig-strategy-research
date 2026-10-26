# Outcome: stat-arb Kalman spread confirmation test

Jira: TMR-12 (story TMR-52, subtask TMR-62). OpenSpec change `statarb-kalman-study`. Spec `docs/statarb-kalman-spec.md`, rev. 3. Frozen run from tag `statarb-freeze` (commit `5a0a8b5`), executed once on 2026-10-23.

**Verdict: NO-GO. No cell is confirmed, and only 2 of 12 cells are positive. By the pre-registered rule, TMR-12 closes.**

## What was tested

The follow-up to directive 1 found one lead on AUDUSD/USDCAD. It traded the spread between the two pairs, with a Kalman-filter hedge ratio and one-month windows, and made +10 to +12 bp per trade after bid/ask. Because it came from a search over 48 combinations, it was a hypothesis, not a result.

This study froze the lead's rules and ran them once on four pairs it had never traded: NZDUSD/USDCAD, EURUSD/GBPUSD, AUDJPY/NZDJPY and EURJPY/GBPJPY, each on 15m, 1h and 4h bars. That makes 12 cells (one pair on one timeframe). Every trade paid bid/ask fills, a commission of 0.0035% of each leg's notional per fill, and swaps.

The pre-registered decision, per cell, used run F's mean net P&L per trade:

1. INSUFFICIENT if fewer than 100 trades;
2. CONFIRMED if the mean is above 0 and the one-sided bootstrap p-value is below 0.05 after Holm over the 12 cells;
3. FAIL otherwise.

The study is GO if any cell is CONFIRMED. If none is, 7 or more positive cells would open one replication study on 2004–2014 data, and 6 or fewer close TMR-12.

## Result

Net P&L in bp of leg A's notional per trade, after all costs. "H1 p" is the raw bootstrap p-value; after Holm over 12 it is 1.0 on every cell.

| Cell | Trades | Net bp | H1 p | Verdict | H2 d̄ (bp) |
| --- | --- | --- | --- | --- | --- |
| NZDUSD/USDCAD 15m | 504 | −1.67 | 0.639 | FAIL | +3.70 |
| NZDUSD/USDCAD 1h | 390 | −4.26 | 0.759 | FAIL | +4.03 |
| NZDUSD/USDCAD 4h | 292 | −6.35 | 0.794 | FAIL | +5.66 |
| EURUSD/GBPUSD 15m | 477 | −1.44 | 0.650 | FAIL | −7.70 |
| EURUSD/GBPUSD 1h | 372 | −3.42 | 0.750 | FAIL | −11.91 |
| EURUSD/GBPUSD 4h | 277 | −6.68 | 0.839 | FAIL | −22.65 |
| AUDJPY/NZDJPY 15m | 527 | −6.86 | 0.973 | FAIL | −1.77 |
| AUDJPY/NZDJPY 1h | 388 | −9.79 | 0.981 | FAIL | −3.12 |
| AUDJPY/NZDJPY 4h | 277 | −18.38 | 0.999 | FAIL | −12.20 |
| EURJPY/GBPJPY 15m | 465 | +3.52 | 0.219 | FAIL | −0.08 |
| EURJPY/GBPJPY 1h | 354 | +3.60 | 0.278 | FAIL | −2.66 |
| EURJPY/GBPJPY 4h | 273 | −0.92 | 0.549 | FAIL | −5.14 |

- **Confirmed cells: 0 of 12.** The smallest raw p-value is 0.219. The first Holm step needs 0.05 / 12 ≈ 0.0042.
- **Positive cells: 2 of 12** (EURJPY/GBPJPY on 15m and 1h). The replication trigger needs 7. Under the null, the spec expected about 1 or 2 positive cells by chance.
- **Pooled over the four pairs** (descriptive, no verdict): −1.78 bp on 15m (1,973 trades), −3.63 bp on 1h (1,504 trades) and −8.09 bp on 4h (1,119 trades).
- **H2** (the Kalman hedge beats the rolling-regression hedge) is supported on no cell. The Kalman system did better on NZDUSD/USDCAD and worse on the other three pairs.
- **Run R** (random entries toward the mean) gave no cell a p-value below 0.05; the smallest is 0.104. Its calibration converged on all 12 cells, in 9 to 13 steps, within the rev. 3 limit of 25.

## Why it failed

- **The gross edge is not there.** Before any cost, the mean per trade is between −7.5 and +8.0 bp on the confirmation cells, against +13 to +16 bp on the development pair. Costs (3.1 to 10.9 bp per trade) then turn most cells negative. Costs alone do not explain the result.
- **The discovery pair's twin lost too.** NZDUSD/USDCAD shares USDCAD with the discovery pair, and on 1h 70% of its trades overlap a same-direction AUDUSD/USDCAD trade. It still loses on all three timeframes.
- **The development pair stays positive** (+5.6 to +6.2 bp after all costs, shown in the report next to the cells). Together with the above, this points to the lead being a feature of the data it was found on.

## Caveats

- The design had low power: after costs, a cell had roughly a 4% to 23% chance of passing even at the full discovery effect. On its own, a NO-GO would only mean "not confirmed". Here the means are also at or below zero on 10 of 12 cells, so the result points away from an effect.
- Both legs fill at the same bar open, which is optimistic for real execution. Real results would be slightly worse.
- Swaps come from reconstructed tables, not broker statements.

## Next step

**Close TMR-12 with a NO-GO** (criterion 6, 6 or fewer positive cells). As pre-registered, no rule may be changed and re-run on these pairs; any variant is a new study with its own pre-registration.

## Files

- `outputs/report/verdict.csv`, `outputs/report/study.json`, `outputs/report/diagnostics.json`: the verdict table, the study verdict and every Section 10 diagnostic.
- `outputs/controls/`, `outputs/runs/`: per-cell controls and trades with manifests; `outputs/development/`: the development pair, run the same way.
- `notebooks/report.ipynb` (built by `notebooks/build_report.py`): the report, read from the frozen outputs only.
- `docs/phase0-outcome.md`: the Phase 0 kill check, which passed before the frozen run.
