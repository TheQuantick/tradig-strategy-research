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
