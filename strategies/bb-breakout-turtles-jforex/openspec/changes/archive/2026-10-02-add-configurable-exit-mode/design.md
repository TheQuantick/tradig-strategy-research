## Context

See proposal.md for the hypothesis and scope.

- **Strategy:** `src/BbTurtleBreakout.java` (unchanged since `fadd977`; the TSR-7 runs used that build). `signal()` fetches the bands once per bar, ending at bar `t`, and reads them at `PREV` (bar `t-1`). The exit is `close < middle` (long) / `close > middle` (short), tested only while `positionSide != 0`. `positionSide` is set when the entry is submitted, so the entry bar itself never reaches the exit test.
- **Host-exit execution:** `closeOnHostExit` sets `closing` and either sends the closes or defers them to the reopen (`closePending`). After `MAX_ORDER_RETRIES` rejected closes it clears `closing` and relies on "the next host EXIT" to try again. Under the middle-band rule that happens whenever a later bar still closes through the middle.
- **Baseline logs:** the 9 TSR-7 R1 `UNITS_ONLY` runs in `docs/run-sheet-reduced-scope.md`, built from `.jfx` sha256 `3e048aa0…`, logs in `outputs/messages/`. Their `RUN_HEADER` has no `exitMode`.
- **Analysis:** `analysis/tester_logs.py` parses `key=value` lines, so a new header key is backward-compatible. Each closed position yields `entry_time` (Unit 1 fill), `net`, `n`, `unitSize` and `z`. `load_run_sheet` falls back to `outputs/messages/` when a sheet path is missing.
- **Exploration evidence:** a pandas probe over 2014–2026 bid data (EURUSD, USDJPY, GBPUSD 4h and EURUSD 1h; about 2,260 entries) found that the specified crossover fires on the first close at or inside the band on 100% of entries. Median holds were 2 bars, against about 12 for the middle band. The same probe showed that comparing both closes with `upper[t-1]`, or comparing `close[t-1]` with `upper[t]`, misses the first inside close on 25–56% of entries.

## Goals / Non-Goals

**Goals:**
- A behaviour-preserving default: the new build with `exitMode=MIDDLE_BAND` is bit-for-bit the TSR-7 strategy on the same data.
- A comparison that isolates the exit rule from sizing and pyramiding.
- A statistic that matches the stated hypothesis (difference in cumulative P&L) and can actually be tested for significance.

**Non-Goals:**
- Rerunning the middle-band baseline.
- Adding a build identifier to the run header. As in TSR-7, the run sheet's sha256 is the build record.

## Decisions

### D1. Implement the specified crossover as the equivalent state test, with a latch

While a position is open, every bar since the entry closed strictly outside its reference band. The entry bar did so by the entry rule (`close > upper[t-1]`, strict), and each later bar did so because otherwise it would have exited (`<=` on the inside side). So the "was outside" half, `close[t-1] > upper[t-2]`, is always true when the test runs, and the rule reduces to `close[t] <= upper[t-1]`, which is already in hand at `PREV`. No second band fetch or `t-2` index is needed, so this introduces no new source of the ~1e-9 jitter between calls noted in TSR-3.

A per-position flag, `insideExitSeen`, is set the first time the condition holds, and `EXIT` is returned on every bar while it is set. This implements the spec's retry rule. Without it, a `CLOSE_ABANDONED` position would never get another host `EXIT`, because the crossover cannot recur. In practice `close[t] <= upper[t-1]` usually stays true on later bars anyway; the latch removes the dependence on that.

*Alternative:* evaluate the literal two-sided crossover with a second band read at `t-2`. Rejected: it gives the same answer on every reachable state, costs an extra band read, and has no retry.

*Alternative:* a state rule without a latch. Rejected: after an abandoned close, a later bar that closes back outside the band would skip the retry and leave the position to the stop.

### D2. No middle-band backstop in `FIRST_CLOSE_INSIDE`

`middle < upper`, so any close below the middle is also at or below the upper band. The inside exit has therefore always fired by then. A backstop would never fire and would only add a code path to test.

### D3. `exitMode` as an enum parameter, default `MIDDLE_BAND`

It is a `@Configurable` enum next to `mode`. With the default, the exit expression and every log line are unchanged except the header's new `exitMode=MIDDLE_BAND` field.

*Check:* one regression run, EUR/USD 4h R1 `MIDDLE_BAND` on the new build. Its `POSITION_CLOSED` lines (entry, exit time, net, z) and `RUN_SUMMARY` must match the TSR-7 row-10 log exactly. The fastest cell with enough trades is the choice; 1d has too few positions to exercise the exit.

### D4. Runs, folder and run sheet

- 9 runs: EUR/USD, USD/JPY, GBP/USD × 1d, 4h, 1h. All R1 `UNITS_ONLY`, `exitMode=FIRST_CLOSE_INSIDE`, riskPerN 0.01, with TSR-7's window and tester settings. Plus the D3 regression run, 10 in total.
- Logs are saved to `outputs/messages-exit-inside/`, the regression log included, so `outputs/messages/` holds only TSR-4/TSR-7 logs.
- `docs/run-sheet-exit-inside.md` keeps the TSR-7 10-column table format, so `load_run_sheet` parses it unchanged. It records the new `.jfx` sha256. The header check expects `exitMode=FIRST_CLOSE_INSIDE` (or `MIDDLE_BAND` for the regression row).
- The `Study` gets a `messages` field, defaulting to `outputs/messages`. The exit-inside study sets it to `outputs/messages-exit-inside`, so the path fallback never crosses folders.

*Why R1:* `UNITS_ONLY` never adds and has a fixed 2N stop. Each position is one Unit, so the per-trade difference is purely the exit (plus the stop, identical in both). In R2 the earlier exit would also remove most adds, mixing the two effects.

### D5. Hypothesis test: paired bootstrap of the cumulative-P&L difference

**Pairing.** Within each cell, positions from the TSR-7 R1 log and the new log are matched on `entry_time`, the Unit 1 fill. Because the new exit is never later (spec scenario), the two runs share the same entries up to the first point where an early exit lets a new entry fire that the baseline, still in its position, ignored. Such unmatched positions are reported per cell (count and net) and excluded from the test.

**Per-trade difference in N.** `d_i = net_inside_i / (units_i × dv_i) − net_middle_i / (units_i × dv_i)`, each run using its own `units` and `dv`. Here `dv` is the account-currency value of a 1 N move for one unit, as logged on the `ENTER` line (`n=`, `dv=`, `units=`), which precedes the position's Unit 1 `FILL`. P&L is then expressed in N, net of commission. Both runs use the same `U` for a matched entry unless their equity paths differ. Normalising by `units × dv` removes that drift, so Δ isn't contaminated by sizing.

**Statistic and test.**
- `Δ = Σ_i d_i`, which equals the difference in cumulative P&L (in N) over the matched trades: the doc's statistic.
- H0: E[d] ≤ 0; H1: E[d] > 0.
- Primary: a pooled, one-sided paired bootstrap (10,000 resamples of `d_i`, stratified by cell) at α = 0.05.
- Per-cell: Δ, its bootstrap 95% CI and p-value, with a Holm correction across the 9 cells. Reported as descriptive results, not as the decision.
- Secondary, descriptive only, for the variance claim: per-trade P&L standard deviation, P5 and P95, max drawdown, win rate and mean hold, for each exit.

*Alternative:* compare the two runs' final `netPnl`. Rejected: one number per run has no sampling distribution, so "significant" can't be assessed. It also mixes in the equity-path sizing drift that D5 normalises away.

*Alternative:* treat the 9 cells as 9 observations (sign test or Wilcoxon). Rejected as primary: n = 9 has little power. It is kept as a robustness line.

### D6. Analysis artefacts

- A third `Study` (`EXIT_INSIDE`) for the new run sheet.
- A builder `notebooks/build_notebook_exit_inside.py` that writes `notebooks/exit_inside_analysis.ipynb`.
- Outputs under `outputs/figures/exit-inside/` and `outputs/metrics/exit-inside/`, plus `notebooks/findings_exit_inside.md`.
- The TSR-4 and TSR-7 notebooks must rebuild with unchanged metrics.

## Risks / Trade-offs

- **[Costs dominate 2-bar trades, especially on 1h]** → Expected, and part of what is being tested. d_i is net of commission, so the effect is reported, not hidden.
- **[The baseline was built from a different `.jfx`]** → D3's regression run proves the new build reproduces TSR-7 with the default.
- **[Some cells have fewer than 30 positions (1d)]** → Flagged as `INSUFFICIENT_DATA` as in TSR-7. Stratification keeps them in the pooled test without letting them dominate.
- **[Matched-entry pairing drops re-entries]** → They are reported separately. If they are numerous and profitable, the test understates the new exit's total effect. Findings must say so.
- **[Multiple trials on the same six years]** → One primary test, declared here before the runs. Per-cell results are Holm-corrected and descriptive.
- **[Tester settings drift from TSR-7]** → The run sheet repeats TSR-7's fixed-settings tables, and the header check rejects mismatches.

## Migration Plan

The default keeps today's behaviour, so existing run sheets, logs and notebooks stay valid. TSR-7 logs, which have no `exitMode` key, are read as `MIDDLE_BAND`. Rollback is to revert the commit. Logs in `outputs/messages-exit-inside/` are independent of everything else.
