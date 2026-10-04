## Context

- **Strategy:** `src/BbTurtleBreakout.java` at `876bbe1`, unchanged. R1 (`UNITS_ONLY`) holds one Unit per position. FULL adds a Unit every N/2 in the trade's favour, up to 4, with one shared 2N stop moved after every add. Both use the regime filter (when on) and the middle-band exit.
- **Currency conversion:** a Unit is sized so that a 1 N move is 1% of equity, through `dv = N × quoteToUsdRate()`. AUD/USD and NZD/USD are USD-quoted, so the rate is 1, as for EUR/USD and GBP/USD. USD/CAD is USD-based, so the rate is 1/price, as for USD/JPY. Both paths have run in TSR-9, but not on these pairs.
- **Data:** the GUI cache (`~/JForex4/.cache`) holds AUDUSD from 1993 and NZDUSD and USDCAD from 2003, all years through 2026. The headless cache (`~/JForex4/.cache-headless`) holds only EURUSD, GBPUSD and USDJPY. `tester/seed-cache.sh <INST> <years…>` copies one instrument across. The two caches must not be written at the same time.
- **Earlier results on this window** (EUR/USD, USD/JPY, GBP/USD; 382 filter-on positions in each mode):

  | Mode | Mean per position | SD | p | α |
  |---|---|---|---|---|
  | R1 | +0.0004 N | 0.824 N | 0.5059 | 0.05 |
  | FULL | +0.066 N | 2.019 N | 0.2702 | 0.025 |

  The filter-off R1 runs gave 2,460 positions with SD 0.656 N.
- **Where the new pairs have been before:**
  - The filter was found on TSR-3 benchmark trades over 2020–2026. Those trades included AUD/USD and USD/CAD, but not NZD/USD.
  - `bb-breakout-standard` studied the base signal on all three pairs over 2015–2022.
  - No Turtles run has used any of the three pairs, and none has used the filter on them.
- **Tooling:**
  - The driver and watchdog take `HOLDOUT_SHEET` and `HOLDOUT_OUT`, and run row commands from the sheet in order.
  - In a regime study, `validation_table` expects one mode for every run (`Study.mode`).
  - `regime_holdout.load_runs` splits runs by filter only. Both modes in one sheet need selection by mode as well.

## Goals / Non-Goals

**Goals:**
- Two confirmatory tests, R1 and FULL on the new pairs' filter-on positions, fully specified before the first holdout run on these pairs.
- Every holdout run on a new pair made only after its data and USD conversion are checked outside the holdout.

**Non-Goals:**
- Pooling the new pairs with EUR/USD, USD/JPY and GBP/USD in a test. That data has had its two tests.
- Any change to the filter, the strategy, the exit or the window.

## Decisions

### D1. Runs

- **24 runs:** AUD/USD, NZD/USD and USD/CAD × 4h and 1h × `regimeFilter` false/true × `mode` `UNITS_ONLY`/`FULL`. Settings: `exitMode=MIDDLE_BAND`, `riskPerN=0.01`, `fixedUnits=0`, `startingEquity=50000`, `stopNTest=2.0`, `deposit=50000`, `leverage=30`, 2014-09-01 00:00 → 2020-08-31 23:59. These are TSR-9's settings.
- **Order in the sheet:** four blocks of 6 rows: R1 off (rows 1–6), R1 on (7–12), FULL off (13–18), FULL on (19–24). Within each block, 4h before 1h, and AUD/USD, NZD/USD, USD/CAD in that order. Tags are `row<N>-OFF` / `row<N>-ON`. Row numbers are unique, so the watchdog finds each row's log by tag as before.
- **Execution:** headless, one run at a time, through `tester/run-holdout.sh` under `tester/holdout-watchdog.sh`. The sheet is `docs/run-sheet-holdout-new-pairs.md` and the logs go to `outputs/messages-holdout-new-pairs/`.
- **Build check:** as TSR-9 D6. `src/` and `tester/` clean before each run, and the `.java` sha256 equal to the sheet's (`c52ff11e…`).
- **Acceptance per run:**
  - `ASSERTIONS PASS`, including `REGIME_AVAILABLE`, plus `FULL_FILL` on FULL rows.
  - `HEADLESS_DONE complete=true`.
  - The header's `mode`, `regimeFilter`, `instrument` and `period` match the row.
  - The full window: `rangeStart` 2014-09-01, `rangeEnd` no later than 2020-08-31.
  - On rows with the filter on, `regimeRejected` equals the number of `REGIME` lines with `pass=false`. On rows with it off, `regimeRejected` is 0.

### D2. Data and conversion check before the grid

1. **Seed the headless cache:** run `tester/seed-cache.sh` for AUDUSD, NZDUSD and USDCAD with years 2013–2020. 2013 is the history before the window: the 500-bar volatility rank, the 150-day N window and the daily SMA50 all reach back before 2014-09-01. Do this with no headless run going.
2. **Smoke runs:** one R1, filter-off, 4h run per pair over **2020-09-01 → 2020-11-30**. That is outside the holdout, in the window where the filter was found. Accept it if:
   - `ASSERTIONS PASS` and `REGIME_AVAILABLE` pass;
   - every `ENTER` has a finite `dv > 0`;
   - for USD/CAD, `dv` equals `N / price` within 0.5% at the entry bar.

   These runs are not in any result.

*Why not a full regression against a GUI run, as in the earlier changes:* headless R1 and FULL already reproduced the GUI on EUR/USD (TSR-9 D3, and the FULL change's D2). What is new here is the pair, which is covered by the data load and the conversion path, not the engine.

### D3. Hypothesis tests (pre-registered)

- **Unit:** `pnl_n = net / (unitSize × dv)` per closed position, net of commission, all Units included. This is the definition used in both earlier tests. Positions still open at the end of a run are not in the sample.
- **Primary R1:** all closed positions of the 6 R1 filter-on runs (rows 7–12). H0: μ ≤ 0. H1: μ > 0.
- **Primary FULL:** all closed positions of the 6 FULL filter-on runs (rows 19–24). H0: μ ≤ 0. H1: μ > 0.
- **Statistic and p-value:** pooled mean `pnl_n`, and a one-sided bootstrap of the mean. Each cell's positions are resampled with replacement at the cell's own size, 10,000 times, seed `20261002`. p is the share of resampled pooled means ≤ 0. This is identical to TSR-9 D5.
- **α = 0.025 for each test.** Bonferroni over the two keeps the family-wise false-positive rate of this change at 5%. The two tests share their entries, so they are positively correlated and Bonferroni is conservative here.
- **This change is its own family:** the new pairs' data has not been tested, so the two earlier tests on EUR/USD, USD/JPY and GBP/USD are not counted against this α. Findings must say so.

**Power, stated in advance.** Assume about the same number of filter-on positions as on the original three pairs (382) and the same SDs (R1 0.824 N, FULL 2.019 N). Then the smallest true mean detectable with 80% power at α = 0.025 (2.80 × SD / √n) is:
- **R1: about 0.12 N per position.**
- **FULL: about 0.29 N per position.**

If n differs, both scale by √(382 / n).

**Decision.**

| R1 | FULL | Conclusion |
|---|---|---|
| H0 not rejected | H0 not rejected | The regime filter stays closed for this signal, now on six USD pairs. |
| rejected | either | The filter has a positive mean with one Unit on these three pairs on this holdout. |
| not rejected | rejected | Pyramiding the filter's trades has a positive mean on these three pairs on this holdout. |

The original three pairs did not show either effect, so an effect here would be pair-dependent. The next change would then confirm it for these pairs on a window no study has used (2008-09 → 2014-08, where data exists for all three) before anything moves to sizing or live trading.

### D4. Descriptive tables (no p-values)

- **a. Filter on minus off,** per cell and pooled, for R1 and FULL separately: positions, mean `pnl_n`, net USD. This is TSR-9 secondary a.
- **b. Per-measure split** from the R1 filter-off runs: mean `pnl_n` by `volPass`, `trendPass` and `pass`, pooled and by timeframe. Shown next to TSR-9's holdout values for the original pairs. This is TSR-9 secondary b.
- **c. FULL vs R1 pairing** on the filter-on runs, matched on entry time per cell, as the FULL change's D4.
- **d. Per cell and year** for each primary's runs, with the mean after removing each cell's 5 best positions.
- **e. Costs:** gross vs net and commission share per run. **Adds and leverage skips** per FULL run.
- **f. Context:** the 6 new cells' filter-on means next to the 6 original cells', per mode, with no pooled test.

### D5. Tooling

- **Per-row mode:** `Study.mode` may be `None`, meaning the sheet row's mode column is the expected mode. `validation_table` then checks each header against its row. Runs are labelled with their mode, so the R1 and FULL rows of a cell stay distinct.
- **Selection by mode:** `regime_holdout.load_runs(study, mode=…)` returns (off, on) for one mode. With no mode it behaves as now, so TSR-9's and the FULL change's notebooks rebuild unchanged.
- **Driver and watchdog:** unchanged. They already take the sheet and the log folder, and they derive the last row from the sheet.
- **Notebook:** `notebooks/build_notebook_holdout_new_pairs.py` builds `holdout_new_pairs_analysis.ipynb`, with findings in `notebooks/findings_holdout_new_pairs.md`.

*Alternative considered:* two sheets, one per mode, each a single-mode study. That needs no tooling change, but splits one grid and one validation step in two, and the FULL-vs-R1 pairing would need two studies. Rejected.

## Risks / Trade-offs

- **[Reopening a closed decision]** → Both earlier designs closed the regime filter for this signal. This change tests only the same frozen filter on pairs not yet tested, with α and decisions fixed here before any run, and findings report it as a replication.
- **[The filter was found partly on AUD/USD and USD/CAD]** → The 2020–2026 benchmark trades it came from included those two pairs, but in a different window. Disclosed. NZD/USD was not in that exploration, so findings report its cells on their own too, descriptively.
- **[The base signal was studied on these pairs]** → `bb-breakout-standard` covered 2015–2022. Disclosed, as in TSR-9.
- **[Fewer positions than assumed]** → n depends on each pair's signal count. The power statement scales with √(382 / n), and findings report the realised MDE.
- **[A seeding gap leaves a pair without history]** → `REGIME_AVAILABLE` and the D2 smoke runs catch it before the grid.
- **[A data connection resets mid-run]** → The watchdog restarts a stalled row, as in both earlier grids.
- **[Leverage cap binds with up to 4 Units]** → Skipped adds are logged (`skipLeverage`) and reported per run.
