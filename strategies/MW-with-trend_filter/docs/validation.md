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

## Tick fills (task 6.4, partly)

Real tester fills against bar-model fills, per run (`outputs/validation/tick_fill_report.json`):

| Run | Trades | Mean g difference | Max abs g difference | Max fill difference |
|---|---|---|---|---|
| 15m off | 63 | +0.00017% | 0.0115% | 1.1 pip |
| 15m on | 41 | -0.00034% | 0.0064% | 0.7 pip |
| 1h off | 16 | -0.00005% | 0.0042% | 0.5 pip |
| 1h on | 10 | +0.00017% | 0.0042% | 0.5 pip |
| 4h off | 7 | -0.00004% | 0.0025% | 0.2 pip |
| 4h on | 4 | -0.00089% | 0.0025% | 0.2 pip |

Not measured: the tester's swaps against the reconstructed swap table. The tester logs only total USD P&L per trade, with swaps folded in, so they cannot be separated cleanly.

## Notes

- The tester delivered some weekday candles without ticks (10 on 4h, a few on 15m around 2015-05-06); the export has zero volume at the same times, and both sides skip them.
- On 4h, JForex fetched hourly history chunks back to 2010-2011 (the server answered 202 and the run continued). The strategy's own requests reach about January 2013, through the 1,000-value ATR window of breakouts during the warm-up replay. Those breakouts cannot trade (`before_study`), and by the first live candle the ATR seeds differ by a factor below (13/14)^2000, so results are unaffected. Left as is (decision of 2026-10-15).
- History came from USDJPY 1-minute candles copied from the JForex GUI cache into the headless cache (2013-2016), because the data server was throttling downloads.
