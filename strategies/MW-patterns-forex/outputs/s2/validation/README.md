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

## 6.2 TICKS mode, USDJPY 4h and 1h, 2015-2020 (2026-10-09)

The Java reference replays each version's BARS trades with real tester orders, one tester run per version and timeframe, all ticks:

```
java/tester/run.sh strategy=MwS2Reference instrument=USDJPY period=<FOUR_HOURS|ONE_HOUR> loading=ALL_TICKS from='2015-01-01 05:00' to='2020-12-31 22:00' p.fillMode=TICKS p.timeframe=<tf> p.version=<v> p.studyStartNy=2015-01-01T00:00 p.endNy=2020-12-31T17:00 p.out=outputs/s2/validation/ticks_USDJPY_<tf>_<v>_2015_2020.jsonl
uv run python -m analysis.s2_validation ticks outputs/s2/validation/ticks_USDJPY_*_2015_2020.jsonl
```

The gap is the per-trade return in TICKS mode minus BARS mode, both without swaps (the tester's own swaps are not used).

| Timeframe | Version | Orders = BARS trades | BARS stops (all tester stops) | Zero gap | Mean gap | SD of gap | Largest gap |
|---|---|---|---|---|---|---|---|
| 4h | S2-0 | 212 | 83 | 129 | −1.01e-5 | 3.45e-5 | 3.27e-4 |
| 4h | S2-A | 23 | 5 | 18 | −4.73e-6 | 1.38e-5 | 5.33e-5 |
| 4h | S2-B | 210 | 82 | 128 | −9.96e-6 | 3.45e-5 | 3.27e-4 |
| 1h | S2-0 | 874 | 341 | 533 | −1.13e-5 | 5.49e-5 | 8.79e-4 |
| 1h | S2-A | 90 | 34 | 56 | −9.75e-6 | 2.75e-5 | 1.62e-4 |
| 1h | S2-B | 868 | 340 | 528 | −1.14e-5 | 5.51e-5 | 8.79e-4 |

- **Entries:** every order fills at its BARS entry price.
- **Where the gaps come from:** all non-zero gaps are stop exits. Each tester stop is placed at the BARS stop rounded to 0.1 pip, and the tester fills it at the tick that crosses it, while the bar model fills at the stop level (or the open on a gap).
- **Size:** the mean gap is about −0.1 pip per trade. The largest stop gaps are 3.9 pips (4h) and 10.1 and −9.2 pips (1h), on fast moves.
- **Decision:** the gaps are reported and do not enter the decision.
