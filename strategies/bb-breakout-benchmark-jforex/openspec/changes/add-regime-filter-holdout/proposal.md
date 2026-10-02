## Why

Over 2020-09 → 2026-09, no part of the BB squeeze-breakout work found an edge (TSR-3 benchmark, TSR-4/TSR-7 Turtle sizing, TSR-8 exit-inside). An exploratory split of the 22,659 TSR-3 benchmark trades by market regime at entry (`analysis/regime_exploration.py`) found two regimes whose ranking held in both halves of that window:

| Regime at entry | Trades | Mean R | 2020-09 → 2023-08 | 2023-09 → 2026-09 |
|---|---|---|---|---|
| All trades | 22,659 | −0.157 | | |
| Trade direction matches the daily trend (close vs daily SMA50) | 11,467 | −0.140 | −0.147 | −0.131 |
| Against the daily trend | 11,192 | −0.174 | −0.161 | −0.190 |
| High relative volatility (ATR14/close in the top third of its trailing 500 bars) | 5,897 | −0.109 | −0.100 | −0.121 |
| Low relative volatility | 10,145 | −0.184 | −0.198 | −0.169 |
| **Both filters, all timeframes** | 2,963 | **−0.085** | | |
| **Both filters, 1h and 4h** | 629 | **−0.027** | | |

That split was post hoc: 6 features and about 20 buckets were tried before the best two were combined. 2020–2026 therefore can't confirm it. This change freezes the combined filter and tests it once on **2014-09-01 → 2020-08-31**, a window the benchmark strategy has never been run on (TSR-9).

## What Changes

- **New strategy parameter `regimeFilter`:** `false` (default, today's behaviour) or `true`. With `true`, a squeeze-breakout entry is taken only when both of these hold at the close of the signal bar `t`:
  - **Volatility:** `ATR14[t] / close[t]` ranks above 2/3 of the trailing 500-bar window ending at `t`.
  - **Daily trend:** the trade direction matches the sign of `dailyClose − SMA50(dailyClose)` on the last daily bar completed at or before `t`'s close, with Sunday sessions merged into Monday.
- **Regime tags on every signal, in both modes:** each `LONG`/`SHORT` signal logs a `REGIME` line with `volPct`, `dailyClose`, `dailySma50`, `volPass`, `trendPass` and `pass`. With the filter off, the holdout also tests each filter on its own, using the same runs.
- **Net-of-commission R per position:** `POSITION_CLOSED` gains `commissionUsd` and `rNet`. The benchmark booked commission as separate daily events, so its per-trade R excludes it.
- **Run header:** the `RUN start` line gains `regimeFilter=` and the frozen filter constants.
- **Holdout runs:** 24 Historical Tester runs: EUR/USD, GBP/USD, USD/JPY, USD/CHF, AUD/USD and USD/CAD × 4h and 1h × filter off and on, over 2014-09-01 → 2020-08-31 at 100,000 USD. One regression run checks that the new build with the filter off reproduces a TSR-3 log.
- **Pre-registered test (design D5):**
  - H0: μ ≤ 0, where μ is the mean `rNet` per position over the 12 filter-on runs pooled.
  - H1: μ > 0.
  - One-sided bootstrap, stratified by cell, α = 0.05. This is the only confirmatory test. Everything else is descriptive.

**Non-goals:**
- Tuning the filter. The thresholds (2/3, 500 bars, SMA50) are frozen here and are not revisited on holdout results.
- 5m, 15m and 1d. 5m and 15m are dominated by costs (−0.17R and −0.19R before filtering). 1d gives about 4 filtered trades per instrument over six years.
- Turtle sizing, pyramiding or the exit-inside rule. The filter is tested on the benchmark host alone, so its effect is not mixed with theirs.
- Changing default behaviour. With `regimeFilter=false`, the build trades exactly as the TSR-3 benchmark build does.

## Capabilities

### New Capabilities

- `regime-filter`: the two regime measures, the combined entry gate, its behaviour when data is missing, and the `regimeFilter` parameter.

### Modified Capabilities

- `benchmark-run-report`: the run header names the filter state and constants; `REGIME` lines on every signal; commission and net R on `POSITION_CLOSED`; a regime-availability assertion in `RUN_SUMMARY`.

## Impact

- **Strategy:** `src/BbSqueezeBreakout.java`:
  - a new `@Configurable` `regimeFilter` field;
  - the regime computation, called after the entry test passes and before `openPosition`;
  - `recordClose`, the `RUN start` line and `onStop`.

  The `.jfx` is rebuilt, and its sha256 is recorded in the new run sheet.
- **Analysis:** a tester-log parser for the new lines, and a notebook builder for the holdout test. `analysis/regime_exploration.py` is kept as the provenance of the filter.
- **Docs:** new `docs/run-sheet-holdout.md`.
- **Operator workload:** 25 manual GUI runs (24 plus 1 regression).
