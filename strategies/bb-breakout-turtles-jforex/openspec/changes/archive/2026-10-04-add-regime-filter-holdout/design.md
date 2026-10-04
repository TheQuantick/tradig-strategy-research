## Context

See proposal.md for the hypothesis and scope.

- **Strategy:** `src/BbTurtleBreakout.java`, the TSR-8 build.
  - `onBar` skips zero-volume bars, then calls `signal()`. That fetches the bands once, ending at bar `t`, and reads them at `PREV` (bar `t-1`).
  - `signal()` returns `ENTER_LONG` / `ENTER_SHORT` only while flat. An entry cross while positioned is logged as `ENTRY_IGNORED`.
  - `onBar` then applies the 120-bar host warm-up gate and calls `onEntrySignal`. That computes N from Sunday-merged daily bars (`TurtleMath.mergeSundays`), sizes the Unit, applies the leverage cap and submits the order. It can still skip with `WARMUP_DAILY`, `U_ZERO` or `LEVERAGE`.
  - `POSITION_CLOSED` logs `pnl`, `commission` and `net` (fill-to-fill, after commission). `analysis/tester_logs.py` derives `pnl_n = net / (unitSize × dv)` from it and the `ENTER` line (TSR-8 task 2.3).
- **Headless runner:** `tester/run.sh` compiles `src/BbTurtleBreakout.java` with `tester/HeadlessRunner.java` and runs one backtest in the JForex tester engine without the GUI, with a demo login. Commit `50967bd` made it usable: the strategy defers the deposit capture to the first host bar when the headless account reads 0 at `onStart` (`ACCOUNT_READY`), and the runner ends the run when the tester thread dies after `onStop`. On 2026-10-02 a headless EUR/USD 4h R1 run of that build reproduced TSR-7 row 10 (a GUI run) on all 146 positions and every `RUN_SUMMARY` count. The one difference: position 146's exit fill was 1.15967 headless and 1.15966 in the GUI (0.76 USD), from tick data downloaded on a different date. Accepted.
- **Baseline:** the TSR-7 R1 runs (`docs/run-sheet-reduced-scope.md`), 2020-09-01 → 2026-09-22. On 3 pairs × 4h/1h they hold 2,424 positions with mean `pnl_n` −0.021 N and SD 0.63 N.
- **Exploration:** `analysis/regime_exploration.py` (moved here from `bb-breakout-benchmark-jforex`) tags each TSR-3 benchmark trade (latest run per symbol and timeframe, 22,659 trades) with regime features computed from `data/raw/*_Bid_*.parquet`. A feature is used only once its bar has closed at or before the trade's fill time. Results are in proposal.md. The features tried were:
  - side of the 200-bar SMA;
  - side of the daily SMA50;
  - ADX(14) buckets;
  - Kaufman efficiency-ratio terciles;
  - ATR/close percentile terciles;
  - calendar year.

  Only the daily-SMA50 and volatility rankings kept their direction in both halves of 2020–2026.
- **Why benchmark trades can stand in for Turtles entries:** both strategies take the same squeeze-breakout entry, one position at a time, with the middle-band exit (R1). On 2020–2026, EUR/USD, GBP/USD and USD/JPY × 4h/1h, the benchmark logged 2,450 trades and Turtles R1 2,424 positions. Sizing and the 2N stop change the outcome of a trade, not which bars produce a signal.
- **What the holdout has already been exposed to:**
  - `strategies/bb-breakout-standard` studied a Python version of the squeeze breakout with an in-sample period of 2015-01-01 → 2022-12-31 (`config/frozen_params.yaml`), so the *base signal* has been looked at on most of this window.
  - TSR-1 and TSR-2 screened other hypotheses on 2014–2026 data.
  - No Turtles run has used any date before 2020-09-01 (TSR-4: 2025–2026; TSR-7, TSR-8: 2020–2026).
  - The *regime filter* was derived from 2020–2026 benchmark trades only.

  The holdout is clean for the filter and for the Turtles host, not for the signal. Findings must say so.

## Goals / Non-Goals

**Goals:**
- One confirmatory test, fully specified before the first holdout run.
- A filter definition the JForex build computes the same way the exploration did, with every remaining difference stated.
- With the filter off, behaviour stays bit-for-bit that of the TSR-8 build.

**Non-Goals:**
- Choosing thresholds on holdout data, or adding features after seeing it.
- Re-deriving the filter on Turtles trades.
- Matching the exploration to the last decimal. ATR seeding, the 4h bar grid and day boundaries differ (D1, D2). The JForex definition here is authoritative; agreement is measured on pass/fail decisions, not on `volPct` values.

## Decisions

### D1. Volatility measure: rank of ATR14/close over the trailing 500 host bars

At the close of bar `t`:
- `a_k = ATR14[k] / close[k]` for the 500 host bars `k` ending at `t` inclusive. Both come from the platform: the bid side and `Filter.WEEKENDS` (the strategy's `SIDE` and `FILTER`), and the platform's Wilder ATR.
- `volPct = count(a_k ≤ a_t) / 500`.
- `volPass = volPct > 2/3`.

*Why bar `t`, when the band rules use `t-1`:* the band rules compare bar `t` against bands that exclude it. Here the regime is a state at decision time. The entry is submitted at the close of `t` and fills at the next price, so bar `t` is fully known, and using it is what the exploration did: a feature was eligible when its bar had closed at or before the fill time.

*Why 500 bars and 2/3:* they are the exploration's values (a trailing 500-bar rank, top tercile). Other values were not tried, and none are tried here.

*Known differences:*
- **ATR seed:** pandas seeded ATR with an exponential mean from the first bar; the platform uses its own seed.
- **4h bar grid (the larger one):** the exploration's 4h parquet bars start at 01:00, 05:00, … GMT (NY-close aligned); JForex's start at 00:00, 04:00, …. They are different bars, so `a_k` differs bar by bar, most on bars that hold a scheduled release (for example a 16:00–20:00 bar with an 18:00 FOMC decision, whose exploration counterpart closed at 17:00). 1h grids coincide.

*Measured* (TSR-9 regression run, EUR/USD 4h, 146 signals, `analysis/regime_crosscheck.py`): `volPct` within 0.02 on 49/146 (median difference 0.047, correlation 0.91); `volPass` agrees on 134/146; the **combined filter decision agrees on 140/146 (96%)**: 27 passes here, 23 on the exploration's bars, 22 in both. The holdout therefore tests the filter on the bars the strategy trades, which make the same decision as the explored filter on about 96% of 4h signals. Findings must say so (D5).

*Fetch:* one `indicators.atr(instrument, period, SIDE, 14, FILTER, 500, barTime, 0)` call, and one `history.getBars(instrument, period, SIDE, FILTER, 500, barTime, 0)` call for the closes. The two arrays must have equal length and the last bar's time must be `barTime`. If not, the regime is unavailable (D4).

*Pure helper:* `TurtleMath.volPct(double[] a)` returns the rank of the last element. It gets a start-up self-check beside the existing ones (known 6-value series; a tie with the newest value counts as ≤; exactly 2/3 does not pass).

### D2. Daily trend: SMA50 of daily closes, Sunday folded into Monday

- `signalClose = barTime + period.getInterval()`. Take the last daily bar completed at or before `signalClose`: the bar starting at `history.getPreviousBarStart(DAILY, signalClose)`.
- Fetch 80 raw daily bid bars ending at that bar with `FILTER`, merge with `TurtleMath.mergeSundays`, and keep the newest 50 (`.last(50)`).
- `trendSign = sign(dailyClose − SMA50)`, where `dailyClose` is the newest merged close and SMA50 is the mean of the 50 merged closes.
- `trendPass` requires `trendSign = +1` for a long and `−1` for a short. If they are equal, neither direction passes.

*Pure helper:* `TurtleMath.trendSign(double[] close)` with a self-check (above, below, equal).

*Why a different day boundary from N:* N uses `getPreviousBarStart(DAILY, barTime)`, the last daily bar ended before the signal bar *starts*. The trend uses the last one ended by the signal bar's *close*, because that is the exploration's rule. They differ only for a host bar that ends exactly at 00:00 GMT (the 23:00 1h bar, the 20:00 4h bar). Both are free of lookahead: the newest daily bar must end at or before `signalClose`, and a violation makes the regime unavailable (D4).

*Why merge Sundays:* `Filter.WEEKENDS` drops only the flat Saturday bar. Plain `DAILY` keeps the ~3h Sunday session as its own bar (found in TSR-4). The exploration's daily bars come from Dukascopy NY-close data with 5 bars per week. Folding Sunday into Monday gives 5 bars per week here too, and reuses the helper N already relies on.

*Known difference:* JForex daily bars end at 00:00 GMT, and the exploration's at 21:00/22:00 GMT (NY close). On a 1h host, about 2–3 bars per day see a different "last completed daily bar". Accepted. SMA50 changes slowly, so few signals flip.

### D3. Where the gate sits, and what the filter-off mode does

In `onBar`, after the host warm-up check and before `onEntrySignal`. `signal()` returns an entry only while flat, so the regime is evaluated once per entry signal that clears warm-up, and never while a position is open. Both modes log one `REGIME` line.
- `regimeFilter=false`: `action=ACCEPTED`, and `onEntrySignal` is called as today, whatever `pass` is.
- `regimeFilter=true`: if `pass` is true, `action=ACCEPTED` and `onEntrySignal` is called. Otherwise `action=REJECTED` and `onBar` returns. No order is sent, and the next signal can open a position.

`ACCEPTED` means the regime gate let the signal through. `onEntrySignal` can still skip it for its own reasons (`WARMUP_DAILY`, `U_ZERO`, `LEVERAGE`), and those keep their `SKIP` lines.

Counters: `regimeEvaluated`, `regimeRejected` and `regimeUnavailable` go into `RUN_SUMMARY`.

*Why also compute it with the filter off:* one filter-off run per cell then serves three purposes: it is the unfiltered baseline, it gives the per-feature replication (D5 secondary b), and it shows how many entries the filter would remove.

*Check:* one headless regression run with the filter off on the new build: EUR/USD 4h R1 `MIDDLE_BAND` on TSR-7's window and settings. Two tiers:
- **(a) Exact, against the headless baseline** `outputs/headless/regression/EURUSD_FOUR_HOURS_UNITS_ONLY_tsr7-row10_20261002_122257.log` (build `50967bd`, same machine and tick cache): every `POSITION_CLOSED` field and every shared `RUN_SUMMARY` field identical. This is the test that the filter-off path is untouched.
- **(b) Against the GUI**, TSR-7 row 10: side, cause, units, N, unit size, commission and exit time identical on every position. P&L, net and z may differ only through a fill price within 1 pipette, and each such difference is listed. Position 146 is the known one.

### D4. Missing regime data

If either measure can't be computed, log `REGIME_UNAVAILABLE` with the reason and set `pass = false`. Reasons:
- `volWindow`: fewer than 500 host bars, arrays of different length, or a last bar time other than `barTime`;
- `dailyWindow`: fewer than 50 merged daily bars;
- `dailyLookahead`: the newest daily bar ends after `signalClose`;
- `nonFinite`: a non-finite ATR, close or SMA.

A new run assertion `REGIME_AVAILABLE` passes only if `regimeUnavailable = 0`, and it is part of the `ASSERTIONS` verdict. Dukascopy history for these pairs reaches well before 2014-09, so none is expected. A failure is a bug to fix before the runs count.

### D5. Hypothesis test (pre-registered)

**Unit.** `pnl_n = net / (unitSize × dv)` per closed position, as parsed by `analysis/tester_logs.py`:
- `net` is `POSITION_CLOSED net`: fill-to-fill P&L after commission, with the spread inside the fills.
- `unitSize` and `dv` (the USD value of a 1 N move per unit at entry) come from the position's `ENTER` line.
- In R1 a position is one Unit, so a stop-out is about −2 N before costs.

P&L in N does not depend on equity or the drawdown-scaled Unit size, so filter-on and filter-off runs are comparable even though their equity paths differ. Positions still open at the end of a run (`OPEN_AT_END`) are left out.

**Primary (the only confirmatory test).**
- Sample: all closed positions from the 6 filter-on runs (3 instruments × {4h, 1h}).
- H0: μ ≤ 0. H1: μ > 0.
- Statistic: mean `pnl_n`.
- p-value: one-sided bootstrap of the mean, 10,000 resamples, stratified by cell (resample within each cell, keeping its size), seed `20261002`. p is the share of resampled means ≤ 0.
- α = 0.05. No multiplicity correction, because there is one test.

**Power, stated in advance.**
- Expected sample: on 2020–2026, 13.5% of the benchmark's 4h/1h trades on these 3 pairs passed both filters (2,450 trades; 12–14% on 1h, 16–18% on 4h). The holdout is the same length as TSR-7's window, whose R1 runs hold 2,424 positions on this grid. So about **330** filter-on positions are expected.
- SD: 0.63 N, the TSR-7 R1 pooled SD on this grid (0.50–0.52 N on 1h, 0.82–1.16 N on 4h).
- The smallest true mean detectable with 80% power is about **+0.09 N** per position (2.49 × 0.63 / √330). Filtered positions lean towards 4h, whose SD is larger, so the real figure may be somewhat higher. A smaller true edge would probably be missed.

**Decision.**
- **Reject H0:** the filter has a positive mean on the holdout. Because 2020–2026 was negative for the benchmark analogue, the result supports "regime-dependent over years", not "a stable edge". The next change would test what separates the periods, with a fresh holdout. It does not go to sizing, pyramiding or live trading.
- **H0 not rejected:** close regime filtering for the BB squeeze-breakout signal. No further feature search on this signal.

**Secondary, descriptive only (no p-values claimed):**
- a. Filter on minus filter off: positions, mean `pnl_n` and net USD per cell and pooled. Filter-on positions are not a subset of filter-off ones (a rejected signal leaves the slot free for a later one), so this is a comparison of runs, not a paired test.
- b. Replication from the filter-off runs: mean `pnl_n` for `volPass` true vs false, and for `trendPass` true vs false, pooled and by timeframe. Does each ranking from 2020–2026 recur?
- c. Per cell and per year: mean `pnl_n`, position count, and the mean after removing the 5 best positions.
- d. P&L before commission (`pnl`), so the cost share is visible.

**Disclosures in findings:** the filter was derived on benchmark trades; the base signal was studied on 2015–2022 by bb-breakout-standard; and on 4h the JForex volatility rank is computed on a bar grid one hour off the exploration's (combined decision agreement 96% on the regression run, D1).

### D6. Runs, folder and run sheet

- **12 runs:** EUR/USD, GBP/USD and USD/JPY × 4h and 1h × `regimeFilter` false/true.
  - Window: tester range 2014-09-01 00:00 → 2020-08-31 23:59.
  - Tester settings as TSR-7, passed as `tester/run.sh` arguments: every tick (the runner's `ALL_TICKS`), USD account, `deposit=50000`, `leverage=30`, the engine's default commission and spread (the accepted regression shows they match the GUI's).
  - Strategy: `mode=UNITS_ONLY`, `exitMode=MIDDLE_BAND`, `riskPerN=0.01`, `fixedUnits=0`, `startingEquity=50000`, `stopNTest=2.0`, traces off.
  - One regression run (D3), on TSR-7's window, in its own table.
- **Execution:** headless, through `tester/run.sh` with every argument explicit (`out=outputs/messages-holdout`). One JVM at a time; `git status src/ tester/` clean before each run; nothing compiled into `tester/build/` while a run is going (the JVM loads classes from there lazily).
- **Build identity:** the git commit and the sha256 of `src/BbTurtleBreakout.java`. `tester/run.sh` compiles that source, so no GUI `.jfx` is involved.
- **Logs:** saved to `outputs/messages-holdout/`. Headless logs carry no `timestamp,` prefix; the parser handles both forms (task 2.1). The run sheet is `docs/run-sheet-holdout.md`, in the TSR-7 10-column format so `load_run_sheet` parses it; the run column holds `OFF` or `ON`, and each row records its `tester/run.sh` command. It records the build identity and a header check expecting `mode=UNITS_ONLY riskPerN=0.01 fixedUnits=0 exitMode=MIDDLE_BAND regimeFilter=<value>` with `accountEquity=0.0`, then `ACCOUNT_READY accountEquity=50000.0`, and `RUN_PARAMS … volWindow=500 volThreshold=0.6667 dailySma=50 atrPeriod=14`.
- **Analysis:** a `HOLDOUT` `Study` in `analysis/tester_logs.py` (window above, 3 instruments, 4h/1h, `messages=outputs/messages-holdout`), and `analysis/regime_holdout.py` for D5.
- **Order:** the regression run first, then all filter-off runs before any filter-on run. Results aren't read until all 12 logs pass validation.

### D7. In-sample check on 2020–2026 (descriptive only)

- **Runs:** `regimeFilter=true` on TSR-7's window (2020-09-01 → 2026-09-22) for EUR/USD, GBP/USD and USD/JPY × 4h and 1h, with every other setting as D6. Logs go to `outputs/messages-insample/`. The filter-off counterpart is the TSR-7 R1 run of the same cell, which the D3 regression reproduces headless.
- **Question:** on the window the filter was found on (with benchmark trades), does it also sort Turtles R1 positions? Per cell: positions, mean `pnl_n`, net USD and max drawdown, filter on vs TSR-7 R1; and from the filter-on runs' `REGIME` lines, how many signals were rejected.
- **Status:** in-sample and descriptive. No p-value, and it cannot change the frozen filter, the holdout grid or the D5 decision rule. Findings report it in its own section, apart from the holdout test.
- **Order:** USD/JPY 4h and 1h first, chosen by the user as the best TSR-7/TSR-8 cell; its analysis comes before the other 4 runs. Starting from the best performer is a selection, so a USD/JPY-only reading is not generalised.
- **Side use:** the 1h filter-on log also serves the 1h cross-check of tasks 1.3/3.2.

## Risks / Trade-offs

- **[The holdout was already seen for the base signal (bb-breakout-standard IS 2015–2022)]** → Disclosed in findings. The filter itself was not derived from it.
- **[The filter was derived on the benchmark host, not Turtles]** → Same entry signal and position rule (counts within 1%); disclosed in findings. Re-deriving on Turtles trades would add a second post hoc search, so it is not done.
- **[Low power: about 330 positions, MDE about +0.09 N]** → Stated in advance (D5). A non-rejection closes the line of work because an edge below that size, at 1h/4h, is within cost uncertainty, not because it proves no edge exists. Dropping USD/CHF, AUD/USD and USD/CAD halves the sample; that was chosen before any holdout data was seen.
- **[Definitions differ from the exploration (ATR seed, 4h bar grid, day boundary)]** → Listed and measured in D1 and D2: the combined decision agrees on 96% of 4h signals, and the check is repeated on 1h. The JForex build is authoritative, the regression run shows the filter-off path is untouched, and findings disclose the difference.
- **[Tick data revised between runs]** → All 12 holdout runs use the same headless cache in one session, so every cell sees the same ticks. The 2014–2020 data is old and unlikely to change; the only accepted difference so far is in the newest month.
- **[Settings drift across 13 runs]** → Smaller than with GUI runs, because every setting is a scripted argument. The run sheet header check plus `RUN_HEADER` and `RUN_PARAMS` fields still apply.
- **[Temptation to retune after a near-miss]** → Non-goal, stated in proposal and here. Any new threshold is a new change with a new holdout.

## Migration Plan

The default `regimeFilter=false` keeps the TSR-8 behaviour. TSR-7 and TSR-8 logs stay parseable: they have no `REGIME` lines, and a missing `regimeFilter` header field reads as `false`. The new log lines are additive. Rollback is to revert the commit.
