## Why

The S2 study and the manual JForex runs left two ideas about USDJPY (`docs/idea-usdjpy-trend-following.md`, `docs/idea-usdjpy-ma-gap-filter.md`):
- the plain 20/50 moving-average crossover (S2-0) seemed to time USDJPY's direction on 1h and 15m;
- on 1h, crossovers taken while the two averages were still close together seemed to do worse.

Both were noticed after looking at the data, so neither has been measured properly. `docs/directive-s3.md` sets out "study 3 (directive-s3 v1)". It is an exploratory study on USDJPY 2014-2026 with fixed rules and exact tests. Its job is to decide whether either idea deserves a confirmatory study on new data.

## What Changes

- **New study code** under `strategies/MW-patterns-forex/`, next to S1's and S2's. No other strategy folder is touched.
  - **Gap filter.** A Python S2-0G: S2-0 as frozen at `mw-s2-freeze`, minus the crossovers whose MA gap, |SMA20 − SMA50| ÷ ATR(14), is below 0.042. ATR(14) is Wilder's 14-bar average true range. S2-0G runs on 1h only.
  - **H1, timing.** A random-direction test for S2-0 (p_rd). It computes the long and the short outcome of every counted crossover once, then draws directions by coin flip.
  - **H2, the filter.** A random-filter test for S2-0G against S2-0 (p_rf), reusing S2's random-filter code.
  - **Decision and reporting.** Holm across the three tests, the power statement, and the stability periods P1, P2 and P3. Also buy-and-hold, longs and shorts, P&L per year, the swap share, years where USDJPY fell, and H2 on trades from 2021-03-01.
  - **Java strategy.** One self-contained JForex strategy for S2-0 and S2-0G. It runs in the local tester and, later, manually in the JForex platform. It takes 1h candles from JForex and uses JForex's built-in SMA and ATR. It is used for two things:
    - in BARS mode, to check the Python gap and skip decisions;
    - in TICKS mode (tick-by-tick fills), to compare fills over the whole window.
  - **Close-out.** A report notebook, a run sheet, `docs/deviations-s3.md` and `docs/findings-s3.md`.
- **Rules under test**, all taken unchanged from `mw-s2-freeze` except the gap filter:
  - 20/50 crossover on bid closes, compared in integer points;
  - only crossovers that point the opposite way from the previous one count;
  - entry at the next open;
  - a fixed stop at 3 × ATR(14);
  - exit at the next counted crossover or the stop.
- **Window:** USDJPY trades entered from 2014-01-01 to 2026-09-30, on the existing export. There is no in-sample/out-of-sample split.
- **Test family:** H1-15m and H1-1h (S2-0, p_rd) and H2 (S2-0G vs S2-0 on 1h, p_rf), with Holm at an overall 5%.
  - A test passes only if its own checks hold and its p-value passes its Holm step.
  - A pass means "worth a confirmatory study on new data", not "edge found".
- **A new freeze**, tag `mw-s3-freeze`, before any test statistic or performance summary is computed.

**Non-goals:**
- Any change to S1 or S2 code, specs or results. Everything frozen at `mw-s1-freeze` and `mw-s2-freeze` stays as it is.
- Re-tuning anything: the averages, 3 × ATR(14) and the 0.042 cut-off are fixed.
- Other pairs in the tests, a long-only version, 4h and 1d, S2-A 1h, higher-timeframe averages, and parametric or trailing stops.
- New data, a confirmatory run, live trading or sizing.
- Changes to any other folder under `strategies/`.

## Capabilities

### New Capabilities

- `study3-strategies`: S2-0 reused from the frozen S2 engine, and the S2-0G gap filter with its MA gap and cut-off. Also the USDJPY data, window, warm-up, end of data and costs, and the stability periods.
- `study3-tests`: the test family, the random-direction test (H1), the random-filter test (H2), Holm, what a pass means, and the power statement. Also buy-and-hold and the reported results, including H2 from 2021-03-01 and the years where USDJPY fell.
- `study3-validation`: the shared test vectors, the Java check of the gap filter, the TICKS-mode run, the freeze `mw-s3-freeze` and the order of work, and the deviations log.

### Modified Capabilities

None. The S2 specs (`s2-trade-execution`, `s2-go-decision` and the others) describe S2 as frozen. Study 3 uses S2-0 exactly as they define it and does not change any of their requirements.

## Impact

- **New code**, all under `strategies/MW-patterns-forex/`:
  - study 3 modules in `engine/` and `analysis/`;
  - test vectors in `tests/vectors/study3/`;
  - a Java strategy in `java/jforex/`;
  - outputs in `outputs/study3/`;
  - a report notebook and the study 3 docs.
- **Frozen code is imported, never edited:** S2's `engine/s2.py`, `engine/s2_daily.py` and `analysis/s2_controls.py`, S1's bars, costs and swaps modules, and `java/src/MwS2Reference.java`. A bug found in them is logged as a deviation and worked around in new code.
- **Data:** the same exported 15-minute bars, swap table and checksum manifest as S1 and S2. There is no new export. Ticks are downloaded by the JForex tester for the TICKS-mode run only.
- **Dependencies:** none new.
- **Data honesty:** both hypotheses came from this data, and the 0.042 cut-off was chosen on part of it (2015-09 to 2021-03). The study is labelled exploratory, and the findings must say so first.
