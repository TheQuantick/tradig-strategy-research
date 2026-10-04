## Why

TSR-9 (`2026-10-04-add-regime-filter-holdout`) and its follow-up (`2026-10-04-add-regime-filter-holdout-full`) tested the frozen regime filter on the 2014-09-01 → 2020-08-31 holdout for EUR/USD, USD/JPY and GBP/USD. Neither rejected H0: R1 averaged +0.0004 N per position (p = 0.5059), FULL +0.066 N (p = 0.2702). Both runs used the same three pairs, so a filter that works on other USD pairs would have gone unseen. AUD/USD, NZD/USD and USD/CAD have never been run with the filter on this window. This change runs the same pre-registered test on those three pairs, with the test rule fixed before any run.

## What Changes

- **Runs:** 24 headless runs. AUD/USD, NZD/USD and USD/CAD × 4h and 1h × `regimeFilter` off/on × `mode` `UNITS_ONLY` (R1) / `FULL`. All with `exitMode=MIDDLE_BAND` over 2014-09-01 → 2020-08-31, every other setting as TSR-9.
- **Data first:** seed the headless cache from the GUI cache for the three pairs, then a short smoke run per pair outside the holdout. This confirms that the data loads and that sizing converts to USD for a USD-quote pair (AUD/USD, NZD/USD) and a USD-base pair (USD/CAD).
- **Pre-registered test (design D3):** two primaries, both on the filter-on positions of the 6 new cells.
  - **R1:** H0 μ ≤ 0 vs H1 μ > 0, μ the pooled mean P&L in N per position of the 6 R1 filter-on runs.
  - **FULL:** the same hypotheses for the 6 FULL filter-on runs.
  - Same bootstrap as TSR-9 D5: stratified by cell, 10,000 resamples, seed 20261002, p = share of resampled means ≤ 0.
  - **α = 0.025 each:** Bonferroni over the two tests in this change.
- **Descriptive, no p-values:** filter on minus off (R1 and FULL), the per-measure split (volatility, trend) from the filter-off runs, the FULL-vs-R1 pairing, results per cell and year, and costs. The new pairs are also shown next to the original three in tables, without a pooled test.
- **Tooling:** one run sheet now holds both modes, so the analysis reads each run's expected mode from its sheet row and selects runs by mode as well as by filter.

**Non-goals:**
- Changing the filter or its thresholds, the exit, the window or the strategy.
- A pooled test over all 6 pairs, or any new test on EUR/USD, USD/JPY or GBP/USD. Their two holdout tests stand.
- Other instruments, timeframes or windows.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The strategy's behaviour does not change; this change is a run grid, a test and its tooling. `.openspec.yaml` sets `skip_specs: true`.

## Impact

- **Strategy:** none. Build `876bbe1` (`src/BbTurtleBreakout.java` sha256 `c52ff11e…`), as TSR-9. `quoteToUsdRate()` already covers USD-quote and USD-base pairs.
- **Data:** `~/JForex4/.cache-headless/` gains AUDUSD, NZDUSD and USDCAD, seeded with `tester/seed-cache.sh` from the GUI cache, which already holds 2014–2020 for all three.
- **Tooling:** `analysis/tester_logs.py` gains a `HOLDOUT_NEW_PAIRS` study and per-row expected mode. `analysis/regime_holdout.py` selects runs by mode. A new notebook builder and findings file.
- **Docs:** new `docs/run-sheet-holdout-new-pairs.md`.
- **Run time:** 24 headless runs on cached data, about 10 minutes each, so about 4–5 hours under the driver and watchdog.
- **Reopens a closed question:** both earlier designs closed the regime filter for this signal. This change reopens it only as a replication of the same frozen filter on new pairs, not as a new feature search. Findings must say so.
