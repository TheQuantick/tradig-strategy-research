# S2 validation evidence (tasks 3.2, 5.2, 6.1, 6.2)

## 3.2 Breakouts against the frozen S1 run, USDJPY, whole window

`uv run python -m analysis.s2_breakout_check`: `breakouts_USDJPY_<tf>.jsonl` and `breakouts_USDJPY_summary.json`. Counts are in `docs/run-sheet-s2.md`.

## 5.2 TICKS mode, one week

`ticksweek_USDJPY_15m_<version>.jsonl` (tester orders) and `ticksweek_USDJPY_15m_<version>_bars.jsonl` (the BARS run they replay). See the run sheet.

## 6.1 BARS-mode match, USDJPY 15m, 1h, 4h, 2015-01-01 to 2020-12-31 (2026-10-09)

Both implementations compute indicators from the first bar (2013-07-01), open trades from the sample start, and stop at the last bar before 2020-12-31 17:00 New York.

```
java/tester/ref-s2.sh run /media/mchiuminatto/sdisk/dukascopy USDJPY <tf> data/swaps/USDJPY_swaps.csv 2015-01-01T00:00 2020-12-31T17:00 outputs/s2/validation/java_USDJPY_<tf>_2015_2020.jsonl
uv run python -m analysis.s2_validation trades USDJPY <tf> 2015-01-01T00:00 2020-12-31T17:00 outputs/s2/validation/java_USDJPY_<tf>_2015_2020.jsonl --python-log outputs/s2/validation/python_USDJPY_<tf>_2015_2020.jsonl
```

| Timeframe | Breakouts | Crossovers (re-crosses) | S2-0 trades | S2-A trades | S2-B trades | Result |
|---|---|---|---|---|---|---|
| 15m | 1,155 | 4,093 (3) | 3,262 | 323 | 3,233 | match |
| 1h | 294 | 1,079 (0) | 874 | 90 | 868 | match |
| 4h | 75 | 269 (0) | 212 | 23 | 210 | match |

"Match" means all of the following:
- the same breakouts (bar, time, direction);
- the same crossovers, with the same counted flag and the same S2-0, S2-A and S2-B decisions;
- the same trades of each version, in order, with identical bars, ids and exit reasons;
- fills and stops within 0.1 pip, and gross, swap and net returns within 1e-8.

**Edge cases in the sample** (all versions; `analysis.s2_validation.edge_cases`):

| Case | 15m | 1h | 4h |
|---|---|---|---|
| Weekend gap held | 581 | 555 | 324 |
| Rollover spread spike (fill on a 17:00 bar with an opening spread at least 3x the median) | 143 | 125 | 134 |
| Stop filled on a gap | 44 | 2 | 2 |
| Close and reverse at the same open | 3,941 | 1,060 | 256 |
| Stop and counted crossover on the same bar | 235 | 67 | 8 |
| Rejected crossover that closes the open trade | 197 | 55 | 17 |
| Same-direction breakout on the crossover bar | 72 | 17 | 0 |
| Breakout exactly 19 bars before a crossover | 13 | 1 | 0 |
| Breakout exactly 20 bars before a crossover | 16 | 1 | 1 |
| Same-direction re-cross | 3 | 0 | 0 |

Every case the spec lists is present, so the sample is not extended. **Python results may now be used for decisions.**
