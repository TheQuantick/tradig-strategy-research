# Validation: native JForex strategy vs Python engine (USDJPY)

Tasks 6.2-6.4 of OpenSpec change `breakout-trend-filter`, run on 2026-10-15. Spec `reference-validation`.

## What was compared

The native strategy `java/jforex/MwBreakoutTrend.java` ran in the headless JForex tester (real orders, all ticks) on USDJPY. For each run, the Python engine ran on the same candles: the strategy's warm-up replay (2,100 candles before the first live candle) plus the live window, with entries allowed only from the first live candle. `engine/validate.py` compared every live breakout and every bar-model trade. Logs: `outputs/validation/logs/`; per-run results: `outputs/validation/compare_*.json`.

## Samples (task 6.2)

The shortest windows from the start of 2015 that contain the edge cases on each timeframe. The test `min_gap` values are fixed numbers used only to exercise the gap filter; they play no part in the study's decision.

| TF | Window (UTC) | Test `min_gap` |
|---|---|---|
| 15m | 2015-01-02 to 2015-07-01 | 0.53 |
| 1h | 2015-01-02 to 2015-08-01 | 0.57 |
| 4h | 2015-01-02 to 2016-08-15 | 0.63 |

Edge cases present: setup cancelled by a stop close, setup expiry, entry on the activation candle, trend-rejected breakout, gap-rejected breakout, time stop, trade held over a weekend. A stop gapped through occurs on 15m (2015-06-28) but **never on 1h or 4h in the whole USDJPY window 2014-2026** (8 and 1 stops in total, none through a gap), so it cannot be in those samples.

## Result (task 6.3): pass

| TF | Gap filter | Breakouts | Trades | Mismatches | Near-ties |
|---|---|---|---|---|---|
| 1h | off | 24 | 16 | 0 | 0 |
| 1h | on | 24 | 10 | 0 | 0 |
| 15m | off | 110 | 63 | 0 | 0 |
| 15m | on | 110 | 41 | 0 | 0 |
| 4h | off | 22 | 7 | 0 | 0 |
| 4h | on | 22 | 4 | 0 | 0 |

Every breakout matches on candle time, setup, direction and outcome; every trade on signal, entry and exit time, direction and exit reason, with bar-model fills within 0.1 pip and gross returns within 1e-8. Because the strategy reads JForex's own 1h and 4h candles, the 1h and 4h passes also confirm the UTC aggregation of the bar files on USDJPY.

## Tick fills and swaps (task 6.4)

This report shows how far the tester's real orders drift from the bar model, and how its swaps compare with the reconstructed swap table. It is a report only and does not enter the decision. Built by `engine/tick_report.py` from the six logs; results in `outputs/validation/tick_fill_report.json`, per-trade swaps in `outputs/validation/tick_fill_swaps.csv`.

### Fills

Real tester fills against bar-model fills, per run:

| Run | Trades | Mean g difference | Max abs g difference | Max fill difference |
|---|---|---|---|---|
| 15m off | 63 | +0.00017% | 0.0115% | 1.1 pip |
| 15m on | 41 | -0.00034% | 0.0064% | 0.7 pip |
| 1h off | 16 | -0.00005% | 0.0042% | 0.5 pip |
| 1h on | 10 | +0.00017% | 0.0042% | 0.5 pip |
| 4h off | 7 | -0.00004% | 0.0025% | 0.2 pip |
| 4h on | 4 | -0.00089% | 0.0025% | 0.2 pip |

### Swaps

**How the tester's swap is measured.** The tester logs each trade's total USD P&L with swaps included and commission kept apart. The swap is what is left after removing the price move: P&L − dir × (exit − entry) × units ÷ exit fill, the JPY move converted to USD at the exit fill. This works because the leftover is close to zero on trades held through no rollover: −0.08 to −0.34 USD on average per run, at most 0.61 USD on 100,000 units (about 0.07 pip). That is small next to one night's swap (about 1 pip).

The table's swap is the same trade's rollovers read from the swap table (rollover R at 17:00 New York counts when entry < R ≤ exit). Triple nights count as 3 days, as the table's `days` column says.

| Run | Trades through a rollover | Rollovers (swap days, triple nights) | Tester total | Table total |
|---|---|---|---|---|
| 15m off | 15 | 15 (19 days, 2 triple) | −3.07 pip | −3.02 pip |
| 15m on | 9 | 9 (9 days, 0 triple) | +2.19 pip | −1.33 pip |
| 1h off | 12 | 17 (23 days, 3 triple) | −1.15 pip | −3.64 pip |
| 1h on | 8 | 11 (17 days, 3 triple) | −1.90 pip | −2.72 pip |
| 4h off | 7 | 31 (47 days, 8 triple) | −1.46 pip | −7.29 pip |
| 4h on | 4 | 15 (21 days, 3 triple) | −13.61 pip | −4.80 pip |

Per day of swap, as an annual % of price (the table's unit), over the 55 trade rows held through a rollover:

| Side | Tester | Table |
|---|---|---|
| Long | +2.38% median (+2.05% to +2.46%) | −0.42% median |
| Short | −3.39% median (−3.60% to −3.29%) | −0.56% median |

What this shows:

- **The tester uses today's rates, not 2015-2016 rates.** Its long credit and short debit imply a rate differential of about 2.9% a year (USD over JPY), which matches 2026, not 2015 (0.075% in the table). This is the known difference that the spec rules out comparing net returns for. The run totals above therefore differ in size and sometimes in sign.
- **The markup agrees.** The markup is the broker's charge on top of the rate differential, paid on both sides, so it equals minus half the sum of the long and short rates. It is about 0.50% a year in the tester (−(2.38 − 3.39) ÷ 2) and 0.49% in the table (−(−0.42 − 0.56) ÷ 2).
- **The days charged agree, triple nights included.** Divided by the table's swap days, the tester's charge is nearly constant per trade (spread 0.09% on shorts). A wrong day count or a misplaced triple night would show up as a jump of 2 or 3 times.
- **One boundary differs.** Two rows (one trade, in both 15m runs: long, entered 2015-04-20) closed exactly at the rollover instant, 21:00 UTC. The table rule charges that rollover (R ≤ exit), but the tester charged nothing (leftover −0.14 USD, the conversion noise). In the study this case covers 129 of the 13,095 OOS trades (about 1%), each by one day's swap: about 0.001-0.002% of notional per trade. Left as is: the report does not enter the decision, and the effect is far below the losses.

## Notes

- The tester delivered some weekday candles without ticks (10 on 4h, a few on 15m around 2015-05-06); the export has zero volume at the same times, and both sides skip them.
- On 4h, JForex fetched hourly history chunks back to 2010-2011 (the server answered 202 and the run continued). The strategy's own requests reach about January 2013, through the 1,000-value ATR window of breakouts during the warm-up replay. Those breakouts cannot trade (`before_study`), and by the first live candle the ATR seeds differ by a factor below (13/14)^2000, so results are unaffected. Left as is (decision of 2026-10-15).
- History came from USDJPY 1-minute candles copied from the JForex GUI cache into the headless cache (2013-2016), because the data server was throttling downloads.
