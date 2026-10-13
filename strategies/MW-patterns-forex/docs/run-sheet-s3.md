# Run sheet: study 3, S2-0 trend following on USDJPY with a minimum-gap filter (directive-s3 v1)

Record of the runs, checks and decisions of OpenSpec change `study3-usdjpy-trend-gap-filter`, in the order they happen. Times are UTC unless stated.

## Setup (tasks 1.1, 1.2)

- **1.1:** `docs/directive-s3.md` and the OpenSpec change were committed in `b1bc1e2` (PR #24), before any study 3 code. The Java design was revised in `061ac9e` (PR #25): one self-contained JForex strategy with JForex's built-in SMA and ATR.
- **1.2 (2026-10-13):** study 3 folders and docs created on branch `TSR-37-implement-gap-filter-usdjpy`.
- **Frozen-file check:** `git diff mw-s2-freeze --stat -- engine analysis ...` also lists `analysis/manual_run_usdjpy.py`. It was added after `mw-s2-freeze` for the manual JForex runs (PR #22) and is not a study 3 file. Study 3 doesn't import it: `buy_and_hold` is copied (design D6).

## Test vectors (task 2.1, 2026-10-13)

- `tests/vectors/study3/make_vectors_study3.py` writes three vectors, with every expectation worked out by hand and re-checked in exact fractions (README in the same folder). All the cases in the spec's "Shared test vectors" list are covered.
- **The gap at exactly 0.042.** The gap is a small difference of two averages near 100, so in double precision it carries a rounding error of about 1e-13. At most price levels an exact 0.042 computes as 0.04199999999997 and would be skipped. The vector sits at 99.908, where numpy means, plain sums and TA-Lib running sums (JForex's SMA) all give 0.04200000000003. On real data, crossovers within 1e-6 of 0.042 are listed in the validation output.

## Python strategies and outcomes (tasks 3.1-4.2, 2026-10-13)

- `engine/study3.py`, tests `tests/test_study3_engine.py` (vectors) and `tests/test_study3_usdjpy.py` (real bars). All pass.
- **3.3:** the bar-by-bar S2-0G state machine (`tests/study3_state_machine.py`) gives exactly the mask's trades on every vector and on USDJPY 1h, whole window.
- **3.4:** S2-0's trades equal the frozen S2 run's (`outputs/s2/usdjpy/<tf>/trades.csv`, read with exact float parsing) in every field.

| Timeframe | S2-0 trades | Counted crossovers | S2-0G kept | S2-0G skipped |
|---|---|---|---|---|
| 15m | 6,980 | 7,266 | – | – |
| 1h | 1,752 | 1,821 | 1,068 | 684 |

- **4.2:** for every 15m and 1h crossover, the outcome in S2-0's own direction is identical to the real trade (difference 0).

## Statistics (tasks 5.1-5.4, 2026-10-13)

- `analysis/study3_tests.py`, tests `tests/test_study3_tests.py` on synthetic data only. All pass, including the spec's Holm scenarios, the H2 "filter only reduces losses" case, the power value (2.970 × 0.010% = 0.0297%), the scaled buy-and-hold (+20.0% × 95% = +19.0%) and the falling-year rule.
- `tests/test_study3_smoke.py` runs the whole study function once on a synthetic random walk over the same calendar (20 replications), so a crash or a malformed output shows up before the freeze. It never reads the USDJPY export.
- **Power quantiles:** the spec's rounded values, 2.128 and 0.842, are used as written.

## Java strategy (tasks 6.1, 6.2)

- **6.1 (2026-10-13):** `java/jforex/MwStudy3Strategy.java`, one file. It compiles alone with only the JForex jars on the classpath. SMA20, SMA50 and ATR(14) come from JForex's `IIndicators.getIndicator("SMA" / "ATR")`, fed with the strategy's 1h candle arrays. ATR is computed over the last 1,000 candles, so its seed weighs about 1e-32. Self-check in the headless tester (`java/tester/ref-study3.sh selfcheck`): both vectors with bars pass for S2-0 and S2-0G. The period vector has no bars and is checked by Python only.
- **ATR bug found on real data (2026-10-13):** the first BARS run asked JForex's ATR for its last value only (`calculate(n-1, n-1)`). JForex then seeds Wilder's recursion just 14 bars back, which gives a plain 14-bar mean, so stops and gaps were off. Now it calculates over the whole 1,000-candle window and takes the last value. The vectors had missed it, because all their true ranges were equal. The new vector `atr_wilder_from_first_bar` guards it, and Python and Java both pass it.
- **Warm-up start:** the Java runs start at the export's first bar, 2013-07-01 00:00 UTC (`p.warmupFromNy=2013-06-30T20:00`).
- **6.2 TICKS mode (2026-10-13):** `java/tester/ref-study3.sh ticks <version> '2020-07-19 21:00' '2020-07-24 20:59'`, one USDJPY week, all ticks, warm-up from 2013-07-01 00:00 UTC. Logs are in `outputs/study3/ticks/`.
  - **Trades:** S2-0G 4, S2-0 5. They match the BARS trades in count, direction, crossover and entry hour.
  - **Fills:** entry fills are identical. Stop fills are within 0.1 pip of the BARS stop (the tester's 0.1-pip price step).
  - **The week's last trade:** in each version it was closed by the end of the tester window (`strategy_stop`). In BARS mode it runs to the next crossover.

## Validation (task 7.1, 2026-10-13)

- **Run:**
  - `java/tester/ref-study3.sh bars S2_0G p.logBars=true` → `outputs/study3/validation/MwStudy3Strategy_USDJPY_ONE_HOUR_bars_S2_0G_20261013_160138.log`;
  - then `uv run python -m analysis.study3_run check --java <that log>` → `outputs/study3/validation/check.json`.
  - The S2-0 BARS log (`..._bars_S2_0_20261013_193202.log`) is kept for task 6.2.
- **Result: passed** (spec `study3-validation` as revised in deviation D-1).
  - **Same candles** (Python's engine on Java's candles), 2015-2020: 873 common counted crossovers. Every gap agrees within 1.2e-12, every decision agrees, and every S2-0G trade agrees. The one exception is the 2015-10-09 tie (D-2), excused by the tie rule.
  - **Exported bars:** every decision agrees. Every other difference traces to a candle difference (D-3).
  - **Near the cut-off:** no crossover has a gap within 1e-6 of 0.042.

## Freeze (task 7.2, 2026-10-13)

- **Tag:** `mw-s3-freeze` on commit `1bb2a598aa3cc50f863279e28dccd4e95c4189b2` ("TSR-37: Study 3 freeze").
- **Window:** trades entered from 2014-01-01 00:00 New York; the data ends at the last bar before 2026-09-30 17:00 New York. Indicators start at the export's first bar, 2013-07-01 00:00 UTC.
- **Seeds:** base 20261013. p_rd: 15m 20261014, 1h 20261015. p_rf: 20261016. Extra H2 from 2021-03-01: 20261017. 10,000 replications each.
- **Guard:** `uv run python -m analysis.study3_run run` stops unless the tag exists, `HEAD` is at or after it, and `engine/`, `analysis/` and `tests/vectors/study3/` are clean. Every output file records the commit hash.
- **Evidence:** the four Java logs (BARS S2-0G with every candle, BARS S2-0, and the two one-week TICKS runs) are in the freeze commit, added with `git add -f` because the repository ignores `*.log`. `check.json` can be rebuilt from the BARS S2-0G log.
- **Checks:** before tagging, `run` stopped with "the tag mw-s3-freeze does not exist". After tagging, with a scratch line in `analysis/study3_tests.py`, it stopped with "uncommitted changes under engine, analysis, tests/vectors/study3"; the line was then reverted. The tag exists and the tree is clean.

## Study run (task 8.1, 2026-10-13)

- **Run:** `uv run python -m analysis.study3_run run`, once, from commit `c957ea4` (the run-sheet commit right after the tag; `engine/`, `analysis/` and `tests/vectors/study3/` identical to `mw-s3-freeze`). Outputs are in `outputs/study3/run/`, each with the commit hash.
- **Reproducible:** a second run into a scratch folder gave an identical `results.json`, p-values included.
- **No problem was found** and nothing was re-run.

| Test | p-value | Holm threshold | Own checks | Result |
|---|---|---|---|---|
| H1-15m | 0.0004 (p_rd) | 0.0167 | mean +0.0055% per trade > 0 | pass |
| H1-1h | 0.0148 (p_rd) | 0.025 | mean +0.0264% per trade > 0 | pass |
| H2 | 0.0345 (p_rf) | 0.05 | S2-0G +0.0528% > 0 and > S2-0 +0.0264% | pass |

- **Extra H2 from 2021-03-01** (no Holm): p_rf = 0.155; its two checks hold.

## Tick-by-tick run (task 8.2)

- **Probe (2026-10-13):** ticks before 2014-08 were not cached. A one-day run on 2014-02-03 showed they do load, through Dukascopy's fallback server (CFG), after many rate-limit retries. So the whole window was run.
- **First attempt (stopped):** a start at 2014-01-01 05:00 UTC (00:00 New York, New Year's Day) made the tester search backwards hour by hour through the Christmas 2013 holidays for an earlier tick, with every fallback download failing. It was stopped by PID after reaching 2013-12-23, and its partial logs were deleted.
- **Run:** `java/tester/ref-study3.sh ticks S2_0 '2014-01-02 00:00' '2026-09-30 20:59'`, then the same for `S2_0G`. The start is 2014-01-02 00:00 UTC (2014-01-01 19:00 New York). A 6-hour probe from there loaded its ticks and placed the first S2-0 order, entered 2014-01-02 03:00 UTC as Python's first trade. No trade of the window opens before the start.
