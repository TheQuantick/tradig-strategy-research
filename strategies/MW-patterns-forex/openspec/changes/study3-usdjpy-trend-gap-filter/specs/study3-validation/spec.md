## Purpose

Defines how study 3's new code is checked before it is trusted: shared hand-made test vectors, an independent Java check of the gap filter, a tick-by-tick run in the JForex tester, and the freeze `mw-s3-freeze` that must come before any test statistic or performance summary.

## ADDED Requirements

### Requirement: Shared test vectors

Study 3 SHALL have hand-made test vectors, with expected results worked out by hand from `docs/directive-s3.md`. The Python tests and the Java reference SHALL both read them. There SHALL be at least one vector for each of these cases:
- an MA gap below 0.042 (skip), and one exactly at 0.042 (take);
- a skipped crossover that still closes the previous trade at the next open;
- the opposite-direction outcome of a long entry: a short filled at the bid, with its stop 3 × ATR(14) above its own fill;
- the opposite-direction outcome of a short entry, stopped out on a gap at the bar's open;
- an opposite-direction outcome that runs to the end of data;
- a trade entering on the last bar before a stability-period boundary, and one on the first bar after it;
- a trade entering on either side of 2021-03-01 00:00 New York.

#### Scenario: Both sides pass
- **WHEN** the Python tests and the Java self-check run on the vectors
- **THEN** both reproduce every expected value

### Requirement: Java check of the gap filter

A Java strategy SHALL compute the MA gap and the S2-0G decision independently, written from `docs/directive-s3.md` and the study 3 specs, not translated from the Python code. It SHALL be one self-contained JForex strategy file that runs both in the local tester and manually in the JForex platform, and SHALL NOT depend on the S1 or S2 Java references. It SHALL:
- take its 1h bid and ask bars from JForex, not build them;
- use JForex's built-in SMA and ATR indicators for SMA20, SMA50 and ATR(14);
- count a crossover when SMA20 > SMA50 changes, compared as doubles.

The check runs on USDJPY 1h, 2015-01-01 to 2020-12-31, in BARS mode (fills at the next 1h candle's open, no orders). It has two parts, because the Java strategy reads JForex's 1h candles and Python reads the exported bars, and the two sources can differ on a few candles.

**Same candles.** With Python's engine run on the candles the Java strategy used, Python and Java SHALL agree on:
- every counted crossover, with the MA gap within 1e-9;
- every skip-or-take decision;
- every S2-0G trade: entry and exit bars, exit reason, fills within 0.1 pip and net return within 1e-8.

**Exported bars.** With Python on the exported bars:
- every skip-or-take decision on a crossover both sides count SHALL agree;
- every other difference SHALL be traced to a candle the two sources disagree on (a candle only one side has, or a bid candle that differs), at most 400 bars earlier;
- the differing candles and the crossovers and trades they change SHALL be listed in `docs/deviations-s3.md`. Neither side is changed to make them agree.

Every crossover whose MA gap is within 1e-6 of 0.042 SHALL be listed in the validation output with both implementations' values.

Tie rule: Python's frozen S2-0 compares whole-number sums and Java compares decimal averages. A crossover found by only one side SHALL NOT fail validation if, at that bar or at the bar before it, Python's `50 × sum20` and `20 × sum50` differ by at most 1,000 points (SMA20 and SMA50 within one price step, 0.001). The bar before is included because a tie can move the same crossover by one bar: one side crosses on the tie bar, the other on the next. Each such case, and the trades it changes, SHALL be logged in `docs/deviations-s3.md`. Any other crossover disagreement fails validation.

#### Scenario: Near-tie crossover
- **WHEN** Java counts a crossover on a bar where Python's SMA20 and SMA50 differ by 0.0004, and Python does not
- **THEN** validation does not fail, and the case is logged as a deviation

#### Scenario: Crossover moved by a tie
- **WHEN** Python's sums tie exactly on bar t, Java counts a long crossover on t, and Python counts the same long crossover on t+1
- **THEN** validation does not fail, and the case and the trade it changes are logged as deviations

#### Scenario: Candle difference
- **WHEN** JForex has a 1h candle the exported bars don't have, and the MA gaps after it differ by up to 0.09 for a few weeks while every decision agrees
- **THEN** the same-candles check decides the pass, and the candle and its effect are logged as a deviation

#### Scenario: Disagreement stops the study
- **WHEN** Python and Java disagree on one skip-or-take decision
- **THEN** validation fails, and the freeze cannot be tagged until the cause is found and fixed

#### Scenario: Near the cut-off
- **WHEN** a crossover's MA gap is 0.0420004 in Python and 0.0420004 in Java
- **THEN** it is listed in the validation output, and both take the trade

### Requirement: TICKS-mode run

After the freeze, the Java strategy SHALL run S2-0 and S2-0G on USDJPY 1h in the JForex tester with tick-by-tick fills, over the whole window, on its own signals from JForex's candles, with the warm-up from 2013-07-01. Each trade SHALL then be re-priced with the historical swap table. The report SHALL show, next to the Python result for each strategy:
- the number of trades;
- the net mean per trade;
- the total net P&L.

If the TICKS run has the opposite sign from Python's net mean per trade for any test's strategy, the findings summary SHALL say so. The TICKS run SHALL NOT change any pass or fail.

#### Scenario: Sign change flagged
- **WHEN** S2-0G's net mean per trade is +0.010% in Python and −0.004% in TICKS mode
- **THEN** the findings summary states that the tick-fill result has the opposite sign

### Requirement: Freeze before measuring

Before the tag `mw-s3-freeze` exists:
- no test statistic (p_rd, p_rf or the power statement) and no performance summary SHALL be computed on the study window;
- trade lists MAY be produced and compared field by field for correctness checks, such as the Python vs Java match and the check that S2-0 equals the frozen S2 run, but SHALL NOT be summarised into returns, P&L or any performance figure.

The study script SHALL refuse to compute tests or summaries when the tag is missing or when the working tree under the study's code folders is not clean. The freeze commit SHALL contain:
- `docs/directive-s3.md` and the study 3 specs;
- the study 3 code and vectors;
- the validation evidence;
- the run sheet, with the commit hash.

#### Scenario: Run before the freeze
- **WHEN** the study script is asked to compute the tests and the tag `mw-s3-freeze` does not exist
- **THEN** it stops before computing any statistic

#### Scenario: Dirty tree
- **WHEN** the tag exists but a file under `engine/` or `analysis/` has uncommitted changes
- **THEN** the study script stops before reading the bars

#### Scenario: Freeze hash recorded
- **WHEN** the study script runs after the freeze
- **THEN** every output file records the commit hash it ran from

### Requirement: Deviations log

Any change to the rules, code, data or seeds after `mw-s3-freeze` SHALL be written in `docs/deviations-s3.md` before the affected result is re-run, with the date, what changed, why, and which results it affects. The findings SHALL list every deviation.

#### Scenario: Bug found after the freeze
- **WHEN** a bug in the swap lookup is found after the run
- **THEN** it is logged in `docs/deviations-s3.md` before the fix is run, and the findings list it
