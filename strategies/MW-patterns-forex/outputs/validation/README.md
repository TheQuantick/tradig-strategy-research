# Validation evidence (tasks 7.1-7.3)

## 7.1 Aggregated bars, USDJPY, whole window (2026-10-08)

`java/tester/ref.sh dumpbars /media/mchiuminatto/sdisk/dukascopy USDJPY {1h,4h,1d} outputs/validation/java_bars_USDJPY_{tf}.csv`, then `uv run python -m analysis.validation bars USDJPY {tf} ...`:

| Timeframe | Bars | Result |
|---|---|---|
| 1h | 82,609 | identical (times and all eight prices) |
| 4h | 20,659 | identical |
| 1d | 3,449 | identical |

The dumps are not committed (git-ignored); they are rebuilt by the command above.

## 7.2 BARS-mode trade match, USDJPY 15m, 1h, 4h (2026-10-08)

Both implementations from the first bar (2013-07-01), entries from the sample start, last bar before 2020-12-31 17:00 New York; `java/tester/ref.sh run ...` and `uv run python -m analysis.validation trades ... --python-log ...`.

| Sample | 15m | 1h | 4h | Edge cases |
|---|---|---|---|---|
| 2019-01-01 to 2020-12-31 | 314 trades, match | 79, match | 18, match | no stop on a gap |
| 2018-01-01 to 2020-12-31 (D8: one year earlier) | 475, match | 117, match | 31, match | no stop on a gap |
| 2017, 2016 | | | | no stop on a gap (full-history Python check: the only gap stops are 15m in 2015 and 2025) |
| **2015-01-01 to 2020-12-31 (final sample)** | **922, match** | **229, match** | **62, match** | **all present** |

"Match" means: the same turning points (5,361 / 1,363 / 361 from 2013-07), the same setup events (bar, kind, setup, id, levels, cause) and the same trades in order (entry, exit bars and reasons identical; fills within 0.1 pip; gross, swap and net returns within 1e-8). Logs of the final sample: `java_USDJPY_{tf}_2015_2020.jsonl`, `python_USDJPY_{tf}_2015_2020.jsonl`.

Edge cases in the final sample (all three timeframes; `analysis.validation.edge_cases`): weekend gap 160, rollover spread spike (fill or stop on a 17:00 New York bar with an opening spread at least 3x the median) 26, entry on the activation bar 237, setup cancellation 1,165, time stop 176, stop filled on a gap 1 (15m, 2015, long, stop 123.225 filled at 122.68).

## 7.3 TICKS mode, USDJPY 4h and 1h, 2015-2020 (2026-10-08)

`java/tester/run.sh strategy=MwS1Reference instrument=USDJPY from='2015-01-01 05:00' to='2020-12-31 21:59' loading=ALL_TICKS deposit=50000 leverage=30 p.fillMode=TICKS p.timeframe={4h,1h} p.studyStartNy=2015-01-01T00:00 p.endNy=2020-12-31T17:00 ...`; summary by `uv run python -m analysis.validation ticks outputs/validation/ticks_USDJPY_{tf}_2015_2020.jsonl`. Notional 100,000 USD per trade. The first 1h attempt hung after the tester lost its server connection (22:04) and was rerun.

Per-trade return gap = TICKS net return − BARS net return, both without swaps (the tester applies its own current-rate swaps):

| TF | Orders / BARS trades | Gap mean | Gap sd | Gap min | Zero gap | Stops (BARS / tester) |
|---|---|---|---|---|---|---|
| 4h | 62 / 62 | 0 | 0 | 0 | 62 | 0 / 0 |
| 1h | 229 / 229 | −1.6e-6 | 2.3e-5 | −3.49e-4 | 227 | 3 / 3 |

The two non-zero gaps are stops the tester filled below the stop level: 103.581 against 103.583 (0.2 pip) and 111.696 against 111.735 (3.9 pips). Every other fill is identical: market orders fill at the bar's first tick, which is the bar open.

**Commission (`getCommissionInUSD()` against 18 USD per million per side):** matches on 22 of 62 (4h) and 185 of 229 (1h) trades. The others are charged 25 USD per million on one or both sides. The 1h account rose above its 50,000 USD deposit and is charged 18 from 2017 onwards; the 4h account fell below 50,000 and is charged 25 from 2019 onwards. The tester applies Dukascopy's equity tier, of which 18 USD per million is the tier for 50,000 USD (directive); the decision uses 18 throughout, as the directive fixes.

**USD P&L:** `getProfitLossInUSD()` is not reproduced to the cent by amount × (close − swap-shifted open) ÷ close: 1 of 229 (1h) and 0 of 62 (4h) match, with differences up to 2.98 and 4.15 USD per 100,000-unit trade; on the June 2019 week the tester converted at a rate about 0.11 yen below the close. USD amounts are illustrative only (spec market-data); the decision uses the unit-free returns.
