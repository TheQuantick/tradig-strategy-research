# Deviations: study 3 (directive-s3 v1)

Every departure from `docs/directive-s3.md` and the study 3 specs, with the date, what changed, why, and which results it affects. The findings list all of them (spec `study3-validation`, "Deviations log").

## Before the freeze

### D-1. Validation rules: tie rule extended, and agreement judged on the same candles (2026-10-13)

- **What changed:** spec `study3-validation`, "Java check of the gap filter", decided with the user on 2026-10-13 after the first real-data comparison:
  - the tie rule also excuses a one-sided crossover when Python's sums tie (within 1,000 points) on the bar before it;
  - exact agreement is checked with both sides on the candles the Java strategy used. On the exported bars, every decision on a common crossover must agree, and every other difference must trace to a candle the two sources disagree on.
- **Why:** the Java strategy reads JForex's 1h candles, which differ from the CSV export on a few candles (D-3). And a tie can move the same crossover by one bar (D-2), which the first wording of the tie rule didn't cover.
- **Affects:** the validation verdict only. No rule of S2-0 or S2-0G, and no test, changes.

### D-2. Tie on 2015-10-09: the same crossover one bar apart (2026-10-13)

- **What:** at 02:00 New York, Python's whole-number sums tie exactly (`50 × sum20 = 20 × sum50`), so Python's long crossover comes at 03:00. Java's decimal averages differ by rounding at 02:00, so Java's comes at 02:00.
- **Trade it changes:** on Java's bar the averages are tied, so the gap is about 0 and S2-0G skips it. On Python's bar (03:00) the gap is above 0.042, so Python's S2-0G takes a long entered at the 04:00 open. Java has no S2-0G trade there. S2-0 takes it on both sides, one hour apart.
- **Affects:** nothing in the tests, which use Python only. It is the one difference between the two implementations on the same candles.

### D-3. JForex 1h candles differ from the exported bars (2026-10-13)

Found by comparing every candle the Java strategy used (BARS log with `p.logBars=true`) with Python's 1h bars, 2013-07-01 to 2021-03-01:

- **Two candles only JForex has:** 2013-12-25 16:00 and 2014-12-31 17:00 New York, a Christmas hour and the New Year's Eve rollover hour. The export has no 15-minute bars in those hours at all, and they are not listed in `docs/data-quality-exceptions.csv`. Today JForex serves a 1h candle with volume for each.
- **Bid candles that differ:** 2016-11-22 14:00 (up to 0.109) and 15:00 (0.093), 2017-07-12 07:00 (0.037), and 2019-09-02 07:00 (0.002).
- **31 ask-only differences in July 2013,** before any trade.

**Effect on the exported bars, 2015-2020:**
- every skip-or-take decision on the 873 common counted crossovers agrees;
- 17 crossovers have MA gaps that differ by more than 1e-9: up to 0.087 just after 2015-01-01, and fading by Wilder's smoothing over 1 to 3 weeks after each differing candle;
- 2 S2-0G trades have different stop fills, through ATR: the long entered 2015-01-01 21:00 (stop fill 119.6786 in Python, 119.7048 in Java) and the short entered 2015-01-09 08:00 (a difference of 1.6e-6 in price).

Neither side is changed. The study's tests use the exported bars (spec `study3-strategies`, "Data and window").

## After the freeze

### D-4. The tick-run re-pricing script was written after the freeze (2026-10-13)

- **What:** `analysis/study3_ticks.py` reads the TICKS-mode logs, re-prices each trade with the study's commission and the historical swap table, and sets the result next to Python's. Design D9 planned this step, but the script itself was written after `mw-s3-freeze`. So were the report builder (`notebooks/build_notebook_study3.py`, task 9.1) and the findings.
- **Why:** they read outputs only, and the plan put them after the run.
- **Affects:** the tick-by-tick comparison and the report. No test statistic, check or pass/fail, and none of the frozen code, rules, data or seeds.
