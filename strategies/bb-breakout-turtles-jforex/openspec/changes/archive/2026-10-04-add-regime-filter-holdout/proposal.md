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

That split was post hoc: 6 features and about 20 buckets were tried before the best two were combined. 2020–2026 therefore can't confirm it. This change freezes the combined filter, adds it to the Turtles strategy `BbTurtleBreakout`, and tests it once on **2014-09-01 → 2020-08-31**, a window no Turtles run has used (TSR-9).

The filter was found on benchmark trades, not Turtles trades. Both strategies take the same squeeze-breakout entries, one position at a time: on 2020–2026, 3 pairs × 4h/1h, the benchmark logged 2,450 trades and Turtles R1 2,424 positions. The filter is a statement about the entry signal, so it is kept as found and not re-derived on Turtles trades.

## What Changes

- **New strategy parameter `regimeFilter`:** `false` (default, today's behaviour) or `true`. With `true`, a squeeze-breakout entry is taken only when both of these hold at the close of the signal bar `t`:
  - **Volatility:** `ATR14[t] / close[t]` ranks above 2/3 of the trailing 500-bar window ending at `t`.
  - **Daily trend:** the trade direction matches the sign of `dailyClose − SMA50(dailyClose)` on the last daily bar completed at or before `t`'s close, with Sunday sessions merged into Monday (`TurtleMath.mergeSundays`).
- **Regime tags on every signal, in both modes:** each entry signal that clears the host warm-up logs a `REGIME` line with `volPct`, `dailyClose`, `dailySma50`, `volPass`, `trendPass` and `pass`. With the filter off, the holdout also tests each filter on its own, using the same runs.
- **Run header and summary:** `RUN_HEADER` and `RUN_SUMMARY` gain `regimeFilter=`. `RUN_PARAMS` gains the frozen filter constants. `RUN_SUMMARY` gains regime counters, and `ASSERTIONS` gains `REGIME_AVAILABLE`.
- **Holdout runs:** 12 headless runs through `tester/run.sh` (the JForex tester engine without the GUI), launched by Claude: EUR/USD, GBP/USD and USD/JPY × 4h and 1h × filter off and on, over 2014-09-01 → 2020-08-31. Every run is R1 (`mode=UNITS_ONLY`) with `exitMode=MIDDLE_BAND`, the TSR-7 R1 configuration. One regression run checks that the new build with the filter off reproduces TSR-7 row 10.
- **In-sample check (design D7, descriptive only):** 6 filter-on runs on TSR-7's window, 2020-09-01 → 2026-09-22, compared with the TSR-7 R1 runs. They show whether the benchmark-derived filter also sorts Turtles positions on the window it was found on. USD/JPY first; the other pairs after its analysis. Not a test and no p-value.
- **Pre-registered test (design D5):**
  - H0: μ ≤ 0, where μ is the mean P&L in N per position, net of commission, over the 6 filter-on runs pooled.
  - H1: μ > 0.
  - One-sided bootstrap, stratified by cell, α = 0.05. This is the only confirmatory test. Everything else is descriptive.

**Non-goals:**
- Tuning the filter. The thresholds (2/3, 500 bars, SMA50) are frozen here and are not revisited on holdout results.
- Re-deriving the filter on Turtles trades. It stays as found on the benchmark (see Why).
- Pyramiding (R2 `FULL`), fixed size (R0) and the exit-inside rule. Adds and the earlier exit would mix with the filter's effect. The holdout fixes R1 with the middle-band exit.
- 1d, 15m and 5m. 15m and 5m are dominated by costs. 1d gives a handful of filtered positions per instrument over six years.
- USD/CHF, AUD/USD and USD/CAD. The grid is the TSR-7/TSR-8 Turtles instruments. This choice is made before any holdout data is seen.
- Changing default behaviour. With `regimeFilter=false`, the build trades exactly as the TSR-8 build does.

## Capabilities

### New Capabilities

- `regime-filter`: the two regime measures, the combined entry gate, its behaviour when data is missing, and the `regimeFilter` parameter.

### Modified Capabilities

- `run-diagnostics`: the run header names the filter state; `RUN_PARAMS` names the filter constants; `REGIME` lines on every evaluated signal; regime counters in `RUN_SUMMARY`; a `REGIME_AVAILABLE` run assertion.

## Impact

- **Strategy:** `src/BbTurtleBreakout.java`:
  - a new `@Configurable` `regimeFilter` field;
  - the regime computation in `onBar`, after the host warm-up gate and before `onEntrySignal`;
  - two pure helpers in `TurtleMath` (volatility rank, trend sign) with start-up self-checks;
  - `RUN_HEADER`, `RUN_PARAMS`, `RUN_SUMMARY` and the assertions in `reportDiagnostics`.

  The build is identified by its git commit and the sha256 of `src/BbTurtleBreakout.java`, both recorded in the new run sheet.
- **Analysis:** `analysis/tester_logs.py` gains a `HOLDOUT` study and parses `REGIME` lines; a new `analysis/regime_holdout.py` holds the test; a notebook builder for the holdout. `analysis/regime_exploration.py`, moved here from `bb-breakout-benchmark-jforex`, is kept as the filter's provenance.
- **Docs:** new `docs/run-sheet-holdout.md`.
- **Run time:** no manual runs. 13 headless runs (12 plus 1 regression), one at a time, about 1h45m each: roughly a day in total.
