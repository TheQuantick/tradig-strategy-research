## Why

The follow-up to directive 1 (Jira TMR-51) found one lead. It trades the spread between AUDUSD and USDCAD with one-month windows and a Kalman-filter hedge ratio, and made +10 to +12 bp per trade after bid/ask. But it came from a search over 48 combinations, it had no commission or swaps, and its five timeframes share one price history. So it is a hypothesis, not a result.

`docs/statarb-kalman-spec.md` (rev. 2, rev. 3 after the run R calibration change of design D13) now pre-registers a confirmation test on four pairs the lead has never traded. `docs/directive-2.md` sets a cheap kill check first (Phase 0) and then asks for the engine to be built and frozen (Phase 3) and run once (Phase 4). This change covers all three.

## What Changes

- **A new research engine** under `strategies/statistic-arbitrage/engine/`. It implements the spec's model exactly. In the order of a trade:
  - **Pair frame:** the bid and ask bars of both legs, joined on exact timestamps.
  - **Indicators:** a Kalman hedge ratio β (the slope of log A on log B, updated a little at every bar) with memory M = 8H, where H is one month of bars (2,016 / 504 / 126 on 15m / 1h / 4h). The spread's mean α and standard deviation σ come from the H bars before the signal bar, and the z-score uses the signal bar's close.
  - **Entry:** short the spread at 2 ≤ z < 3.5, long at −3.5 < z ≤ −2. The fill is at the next bar's open, on bid/ask, and α, β and σ are frozen at the signal bar.
  - **Exits** on the frozen z-score, checked in this order: target (s·ẑ ≥ 0), stop (s·ẑ ≤ −3.5), then time (4H bars). The fill is at the next open. A position still open at the end of the data closes at the open of the last bar.
  - **Costs:** bid/ask fills, a commission of 0.0035% of each leg's notional per fill, and swaps from this repository's reconstructed tables.
  - **Statistic:** the net P&L per trade in bp of leg A's notional. A 100,000 USD non-compounding account is kept for reporting only.
- **Phase 0 gate** (dev pair AUDUSD/USDCAD, on 15m, 1h and 4h). It does two things:
  - It adds the cost layers to the lead one at a time (bid/ask, then commission, then swaps) and checks that the discovery numbers still come out.
  - It scores the base setting and 6 one-at-a-time neighbours on a common window: M = 4H and 16H, entry at 1.5 and 2.5, H = 10 and 30 trading days.
  The gate rules A, B and C of the directive are applied as written. **If the gate fails, the change stops there:** TMR-12 closes with a NO-GO and nothing after Phase 0 is built (user decision, 2026-10-23).
- **Runs per pair and timeframe:**
  - **F:** the model. Its 12 cells (4 pairs × 3 timeframes) are the trials.
  - **S:** the same system with a rolling-regression hedge, for H2.
  - **R:** a random-entry control. Its entry probability is calibrated on pilot replays. It only labels a CONFIRMED cell.
  - **D:** a random-direction control. Diagnostic only.
- **Pre-registered decision:**
  - The test is a one-sided i.i.d. bootstrap of run F's net P&L per trade, with Holm over 12.
  - Each cell gets CONFIRMED, FAIL or INSUFFICIENT (fewer than 100 trades). A CONFIRMED cell gets a run R robustness label.
  - H2 (run F against run S) uses a joint calendar-month bootstrap, with its own Holm family of 12.
  - The study verdict: GO if any cell is CONFIRMED. On a NO-GO, the count of positive cells decides what follows: 7 or more opens one replication study on 2004–2014, and 6 or fewer closes TMR-12.
- **All diagnostics of spec Section 10**, and the acceptance tests of Section 11. The first acceptance test is the reproduction of `outputs/kalman_horizons.csv` trade for trade.
- **Freeze:** spec review 002 (J-001 to J-007, wording only) is settled and applied first. Then the engine, the spec and the seeds are tagged `statarb-freeze`, before any indicator touches a confirmation pair. Then one frozen run, a report notebook and an outcome memo.

## Capabilities

### New Capabilities

- `market-data`: the pair frame, the data-quality gate with its known-defect exceptions, USD conversion through USDCAD and USDJPY, and the swap tables with the rollover window.
- `spread-indicators`: the Kalman hedge ratio, the rolling-regression hedge, the spread mean, standard deviation and z-score, the diagnostic correlation, the warm-up, and the lookahead assertion.
- `signal-state-machine`: entry, the frozen-z exits and their order, end of data, re-entry, and the legal state transitions.
- `trade-accounting`: the P&L of a trade in bp, gross and net, the cost split, and the reporting-only USD account (units, flooring, 20x cap).
- `phase0-gate`: the cost layers and the neighbour check on AUDUSD/USDCAD, the common scoring window, and the A/B/C kill rules.
- `study-decision`: runs F, S, R and D, the bootstrap tests, Holm, verdicts and labels, H2, the NO-GO trigger, the freeze, and the diagnostics.

### Modified Capabilities

None. This project has no existing specs.

## Impact

- **New code**, all under `strategies/statistic-arbitrage/`: `engine/`, new tests in `tests/`, `outputs/phase0/`, `outputs/runs/`, `outputs/controls/`, `outputs/report/`, and a report notebook.
- **`research/statarb.py` is not changed.** It is the discovery code and the reference for the reproduction test.
- **Read-only inputs:**
  - `data/raw/` bars for NZDUSD, USDCAD, EURUSD, GBPUSD, AUDJPY, NZDJPY, EURJPY, GBPJPY, USDJPY and AUDUSD on 15m, 1h and 4h (60 files);
  - the swap tables in `strategies/MW-with-trend_filter/data/swaps/` and `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet`;
  - `strategies/bb-breakout-standard/docs/raw-data-*.csv` (known data defects);
  - `strategies/bb-mean-reversion/engine/` at tag `bb-mr-freeze`, copied as a starting point for the quality gate, swaps, conversion, Holm and overlap code.
  None of these is modified.
- **Dependencies:** `numpy`, `pandas`, `numba` and `pytest` are already used here. Nothing new is needed.
- **Out of scope:** the 2004–2014 download (directive Phase 2), any JForex code (Phase 5), and the portfolio of all 12 accounts.
- **Jira:** subtasks under TMR-12, one per section of `tasks.md` (directive Phase 3).
