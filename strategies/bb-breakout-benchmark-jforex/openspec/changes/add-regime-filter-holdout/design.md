## Context

See proposal.md for the hypothesis and scope.

- **Strategy:** `src/BbSqueezeBreakout.java`, the TSR-3 benchmark build.
  - `onBar` fetches the bands once, ending at bar `t`, and reads them at `PREV` (bar `t-1`).
  - It tests the squeeze and the band cross, applies the 120-bar warm-up gate, then calls `openPosition`.
  - `recordClose` prints `POSITION_CLOSED` with `pnlAccountCcy` and `equityAtEntry`, but no commission.
- **Baseline trades:** `outputs/jforex-trades/*.csv`, exported from the TSR-3 HTML reports. `r_multiple = pnl_usd / (0.005 × equity_before)`. The benchmark findings note that commission was booked as separate daily events, so `pnl_usd` excludes it.
- **Exploration:** `analysis/regime_exploration.py` tags each TSR-3 trade (latest run per symbol and timeframe, 22,659 trades) with regime features computed from `data/raw/*_Bid_*.parquet`. A feature is used only once its bar has closed at or before the trade's fill time. Results are in proposal.md. The features tried were:
  - side of the 200-bar SMA;
  - side of the daily SMA50;
  - ADX(14) buckets;
  - Kaufman efficiency-ratio terciles;
  - ATR/close percentile terciles;
  - calendar year.

  Only the daily-SMA50 and volatility rankings kept their direction in both halves of 2020–2026.
- **What the holdout has already been exposed to:**
  - `strategies/bb-breakout-standard` studied a Python version of the squeeze breakout with an in-sample period of 2015-01-01 → 2022-12-31 (`config/frozen_params.yaml`), so the *base signal* has been looked at on most of this window.
  - TSR-1 and TSR-2 screened other hypotheses on 2014–2026 data.
  - The *regime filter* was derived from 2020–2026 benchmark trades only.

  The holdout is clean for the filter, not for the signal. Findings must say so.

## Goals / Non-Goals

**Goals:**
- One confirmatory test, fully specified before the first holdout run.
- A filter definition the JForex build computes the same way the exploration did, with every remaining difference stated.
- With the filter off, behaviour stays bit-for-bit that of the TSR-3 build.

**Non-Goals:**
- Choosing thresholds on holdout data, or adding features after seeing it.
- Matching the exploration to the last decimal. ATR seeding and day boundaries differ slightly (D1, D2). The JForex definition here is authoritative.

## Decisions

### D1. Volatility measure: rank of ATR14/close over the trailing 500 host bars

At the close of bar `t`:
- `a_k = ATR14[k] / close[k]` for the 500 host bars `k` ending at `t` inclusive. Both come from the platform: the bid side, `Filter.WEEKENDS`, and Wilder ATR as the benchmark already uses it.
- `volPct = count(a_k ≤ a_t) / 500`.
- `volPass = volPct > 2/3`.

*Why bar `t`, when the band rules use `t-1`:* the band rules compare bar `t` against bands that exclude it. Here the regime is a state at decision time. The entry fills at the open of `t+1`, so bar `t` is fully known, and using it is what the exploration did: a feature was eligible when its bar had closed at or before the fill time.

*Why 500 bars and 2/3:* they are the exploration's values (a trailing 500-bar rank, top tercile). Other values were not tried, and none are tried here.

*Known difference:* pandas seeded ATR with an exponential mean from the first bar; the platform uses its own seed. Over a 500-bar rank this changes no tercile except at the boundary.

*Fetch:* one `indicators.atr(..., 500, barTime, 0)` call, and one `history.getBars(..., Filter.WEEKENDS, 500, barTime, 0)` call for the closes. The two arrays must have equal length and their last bar times must match. If not, the regime is unavailable (D4).

### D2. Daily trend: SMA50 of daily closes, Sunday folded into Monday

- Take the last daily bar completed at or before the close of bar `t`.
- `trendSign = sign(dailyClose − SMA50)`, where SMA50 is taken over the 50 merged daily closes ending at that bar.
- `trendPass` requires `trendSign = +1` for a long and `−1` for a short. If they are equal, neither direction passes.

*Why merge Sundays:* `Filter.WEEKENDS` drops only the flat Saturday bar. Plain `DAILY` keeps the ~3h Sunday session as its own bar (found in TSR-4, `TurtleMath.mergeSundays`). The exploration's daily bars come from Dukascopy NY-close data with 5 bars per week. Folding Sunday into Monday gives 5 bars per week here too. The same approach is used: fetch raw daily bars (80, enough for 50 after merging), merge, and keep the newest 50.

*Known difference:* JForex daily bars end at 00:00 GMT, and the exploration's at 21:00/22:00 GMT (NY close). On a 1h host, about 2–3 bars per day see a different "last completed daily bar". Accepted. SMA50 changes slowly, so few signals flip.

### D3. Where the gate sits, and what the filter-off mode does

The regime is computed only on bars where `longEntry || shortEntry` is true and the warm-up gate is open. That is after the existing tests and before `openPosition`. Both modes log the `REGIME` line.
- `regimeFilter=false`: `openPosition` is called as today, whatever `pass` is.
- `regimeFilter=true`: if `pass` is false, log `REGIME_REJECTED` and return. No position is opened, and the slot stays free for later signals.

Counters: `regimeEvaluated`, `regimeRejected` and `regimeUnavailable` go into `RUN_SUMMARY`.

*Why also compute it with the filter off:* one filter-off run per cell then serves three purposes: it is the unfiltered baseline, it gives the per-feature replication (D5 secondary b), and it shows how many trades the filter would remove.

*Check:* one regression run with the filter off on the new build (EUR/USD 4h, the TSR-3 canonical run's settings). Its `POSITION_OPENED` and `POSITION_CLOSED` lines must match the TSR-3 log field for field, ignoring the new fields.

### D4. Missing regime data

If either measure can't be computed (short history, misaligned arrays, a non-finite value), log `REGIME_UNAVAILABLE` with the reason and set `pass = false`. The run assertion `regimeAvailabilityAssertion` passes only if `regimeUnavailable = 0`. Dukascopy history for these pairs reaches well before 2014-09, so none is expected. A failure is a bug to fix before the runs count.

### D5. Hypothesis test (pre-registered)

**Unit.** `rNet = (pnlAccountCcy − commissionUsd) / (0.005 × equityAtEntry)` per closed position, as logged.
- `pnlAccountCcy` is `IOrder.getProfitLossInAccountCurrency()`.
- `commissionUsd` is `IOrder.getCommissionInUSD()`.
- The account is in USD, so the two are in the same currency.

*Check:* over each run, `Σ(pnl − commission)` reconciles with `endingEquity − startingEquity` to within 1 USD per position.

**Primary (the only confirmatory test).**
- Sample: all positions from the 12 filter-on runs (6 instruments × {4h, 1h}).
- H0: μ ≤ 0. H1: μ > 0.
- Statistic: mean `rNet`.
- p-value: one-sided bootstrap of the mean, 10,000 resamples, stratified by cell (resample within each cell, keeping its size), seed `20261002`. p is the share of resampled means ≤ 0.
- α = 0.05. No multiplicity correction, because there is one test.

**Power, stated in advance.** The 2020–2026 analogue has 629 positions with SD(R) = 1.42. At that size, the smallest true mean detectable with 80% power is about **+0.14R** (2.49 × 1.42 / √629). A smaller true edge would probably be missed. Since the 2020–2026 analogue was −0.027R, a pass would have to come from a period that differs, not from more data.

**Decision.**
- **Reject H0:** the filter has a positive mean on the holdout. Because 2020–2026 was negative, the result supports "regime-dependent over years", not "a stable edge". The next change would test what separates the periods, with a fresh holdout. It does not go to sizing or live trading.
- **H0 not rejected:** close regime filtering for the BB squeeze-breakout signal. No further feature search on this signal.

**Secondary, descriptive only (no p-values claimed):**
- a. Filter on minus filter off: mean `rNet` and net USD per cell and pooled.
- b. Replication from the filter-off runs: mean `rNet` for `volPass` true vs false, and for `trendPass` true vs false, pooled and by timeframe. Does each ranking from 2020–2026 recur?
- c. Per cell and per year: mean `rNet`, trade count, and the mean after removing the 5 best positions.
- d. P&L before commission, so the cost share is visible.

### D6. Runs, folder and run sheet

- **24 runs:** EUR/USD, GBP/USD, USD/JPY, USD/CHF, AUD/USD and USD/CAD × 4h and 1h × `regimeFilter` false/true.
  - Window: tester range 2014-09-01 → 2020-08-31.
  - Account: 100,000 USD (the TSR-3 runs used 50,000 by mistake; R is unaffected).
  - Leverage and commission: as TSR-3.
  - One regression run (D3), on the TSR-3 window, saved separately.
- **Logs:** saved to `outputs/messages-holdout/`. The run sheet is `docs/run-sheet-holdout.md`, with the `.jfx` sha256 and a header check expecting `regimeFilter=<value> volWindow=500 volThreshold=0.6667 dailySma=50`.
- **Order:** all filter-off runs before any filter-on run. Results aren't read until all 24 logs pass validation.

## Risks / Trade-offs

- **[The holdout was already seen for the base signal (bb-breakout-standard IS 2015–2022)]** → Disclosed in findings. The filter itself was not derived from it.
- **[Low power: MDE about +0.14R]** → Stated in advance (D5). A non-rejection closes the line of work because an edge below that size, at 1h/4h, is within cost uncertainty, not because it proves no edge exists.
- **[Definitions differ from the exploration (ATR seed, day boundary)]** → Listed in D1 and D2. The JForex build is authoritative, and the regression run shows the filter-off path is untouched.
- **[`getProfitLossInAccountCurrency` may already include commission on some account types]** → The D5 reconciliation check catches double counting before results are read.
- **[Operator settings drift across 25 GUI runs]** → Run sheet header check plus `RUN start` fields, as in TSR-7 and TSR-8.
- **[Temptation to retune after a near-miss]** → Non-goal, stated in proposal and here. Any new threshold is a new change with a new holdout.

## Migration Plan

The default `regimeFilter=false` keeps today's behaviour. Existing TSR-3 reports and trade CSVs stay valid. The new log lines are additive. Rollback is to revert the commit.
