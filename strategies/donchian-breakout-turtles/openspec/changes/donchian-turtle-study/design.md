## Context

The proposal (Why) explains the motivation. The rules live in the six specs and, in full, in `docs/donchian-breakout-spec.md` rev. 5. This document only covers how to build them.

What exists today in `strategies/donchian-breakout-turtles/`:

- **Data inputs:**
  - `data/swaps/GBPJPY_swaps.parquet` (built by `tools/build_swaps.py`);
  - the copied headless tester (`java/tester/run.sh`, `HeadlessRunner.java`);
  - `java/src/SwapProbe.java`.
- **No code yet:** there is no Python engine and no strategy class.

Inputs from elsewhere are all read-only:

- the `data/raw/` bars at the repository root (4h, daily, hourly, 15m and 5m, bid and ask, for the 12 pairs);
- the 11 swap tables in `strategies/MW-with-trend_filter/data/swaps/`;
- the defect CSVs in `strategies/bb-breakout-standard/docs/`.

The swap tables have one row per rollover (`time_ms`, `days`, `long_pips`, `short_pips`). The pips already include the day count, so a Wednesday row already holds the triple.

Constraints that shape the design:

- **Path dependence.** The model is path dependent: skip rule, shadows, pyramiding, and a stop that moves with each add. So it cannot be vectorised over bars. It needs an event loop.
- **Run R is large.** It is about 4 × 10¹⁰ 5-minute steps (10,000 replays × 12 pairs). The spec says pure pandas is too slow.
- **Python environment.** It has pandas 3, numpy 2 and pyarrow. `numba` and `TA-Lib` are not installed.
- **JForex must be native** (feed indicators, `onBar`/`onTick`, no own candle arrays). The headless tester has known traps, listed under Risks below and in spec Section 12.2.

## Goals / Non-Goals

**Goals:**

- One simulation core shared by runs F, U and R, the forced-entry test and the JForex-grid mode, so the controls cannot drift from the model.
- Run R at 10,000 replays × 12 pairs in well under an hour on one machine.
- Byte-identical outputs for identical inputs and seeds.
- A JForex strategy that a person can open in the platform and run unchanged.

**Non-Goals:**

- No parameter search, no other timeframes, no extra pairs.
- No changes to any file outside `strategies/donchian-breakout-turtles/`.
- No portfolio across pairs. Each pair is its own 50,000 USD account.
- No tick-level Python simulation. 5-minute bars stand in for ticks; JForex measures the difference.

## Decisions

### D1. Layout

```
strategies/donchian-breakout-turtles/
  engine/
    bars.py         load data/raw 4h, daily, 5m; join bid/ask; drop last 4h row; 5m→4h index ranges
    quality.py      data-quality gate + known-defect exceptions
    indicators.py   channels (shift 1), Wilder ADX(14), N per daily index, daily→4h lookup
    swaps.py        rollover table → per-rollover USD value per unit, by side
    core.py         numba event loop (the state machine of spec Section 3.7)
    run.py          per-pair driver for F / U / forced; writes trade, unit and event logs
    controls.py     random-direction flips, run R replays, bootstrap for H2
    decision.py     windows, Holm, verdict + robustness label
    diagnostics.py  every Section 10 diagnostic
    jforex_grid.py  rebuild 4h (00:00 UTC) and daily bars for validation
    validate.py     parse the JForex log, run the four parity checks
  tests/            pytest; one test file per spec
  java/src/DonchianTurtle.java
  notebooks/report.ipynb (+ build_report.py)
  outputs/          data-quality/, runs/, controls/, validation/, report/
```

Nothing is imported from other strategy folders at run time. The only exception is a cross-check test (D6), which reads `MW-with-trend_filter`'s `SwapTable`.

*Alternative considered:* reusing the M/W engine's `costs.py` and `bars.py`. Rejected: their bar model, clock and trade shape differ (15m, single fill, UTC aggregation), and adapting them would cost more than writing small focused modules.

### D2. Precompute everything that is not path dependent

Before the loop, `indicators.py` and `bars.py` build flat numpy arrays per pair:

- 4h bid/ask OHLC;
- `HH/LL` 10, 20 and 55 and `MID55`, all `rolling(n).max/min().shift(1)`;
- `ADX[t-1]`;
- `didx[t]`: the index of the last daily bar closed at or before the open of `t`;
- `N_by_daily[d]`: N over the 150 daily bars ending at `d`. It is re-seeded for every `d`, because the spec fixes the window rather than running one long recursion. That is about 3,300 × 150 steps, which is negligible.
- `V_close[t]`, `V_open[t]` and `V_rollover[r]`;
- `m5_start[t]`, `m5_end[t]`: the range of 5-minute rows inside 4h bar `t`;
- 5-minute bid/ask OHLC.

The loop only reads these arrays at the indices the spec allows. The lookahead assertion (spec `indicators`) is checked from the logged indices after the run, not inside the hot loop.

### D3. One numba core, three entry modes

`core.simulate(arrays, params, mode, draws, forced)` is one `@njit` function. It implements the state machine of spec Section 3.7 and the intrabar order of Section 3.6, in the same order as the pseudocode of spec Section 12.1. The `mode` argument chooses how entries are decided:

- `RULE` with `filters_on` = true or false: runs F and U;
- `RANDOM`: run R. At each FLAT close it enters if `draws[t, 0] < p_w` and picks the direction from `draws[t, 1]`. There are no filters and no skip rule.
- `FORCED`: enters exactly at a given list of (bar, direction). It is used by test 14(c) to prove that R's management equals F's.

Everything after the entry decision is the same code in every mode. The core writes fixed-size output arrays (positions, units, fills, shadow events, `lastWinner` changes, skips, equity per 4h close). `run.py` turns them into parquet and CSV logs, with sorted columns and fixed float formatting so the logs are byte-identical across runs.

*Alternatives considered:*

- A pure-Python loop for F/U plus a separate fast loop for R. Rejected: two implementations of the same rules is exactly the drift that test 14(c) exists to catch.
- Cython. Rejected: it adds a build step; numba is enough.

### D4. Swaps as cumulative sums

`swaps.py` turns each pair's table into per-rollover arrays `t_r`, `usd_long[r]` and `usd_short[r]`, where `usd = pips × pip_size × V_rollover[r]` per unit of base. It then builds their cumulative sums. A Unit filled at `t_in` and closed at `t_out` is charged `U × (cum[j_out] − cum[j_in])`, where:

- `j_in = searchsorted(t_r, t_in, 'right')`;
- `j_out = searchsorted(t_r, t_out, 'right')`.

That gives the spec's rule `fill < R ≤ exit` exactly. The rule is O(log n) per Unit, so the R replays stay cheap. The same arrays serve the random-direction flips, which simply use the other column.

### D5. Random draws and seeds

All randomness comes from `numpy.random.Generator(PCG64)` outside numba:

| Use | Seed | Draws |
|---|---|---|
| random-direction flips | 20261019 | one fair coin per OOS position, per draw |
| run R replays | 20261020 | `SeedSequence(seed).spawn(10000)`, one child per replay, a `(n_bars, 2)` uniform array |
| run R calibration pilots | 20261022 | `SeedSequence(seed).spawn(1000)`, the same 1,000 pilots at every calibration step |
| H2 bootstrap | 20261021 | 10,000 resamples per pair and window |

Run R loops over replays with `numba.prange`. Each replay owns its draws and its equity, so the result does not depend on thread scheduling. The seeds are written into every output.

**Calibrating p_w (added 2026-10-20, user decision).** The spec's p_w (run F's entries ÷ run F's FLAT closes) gives replays 11–16% more entries than run F on every pair over IS, because random entries are held for less time. So `controls.calibrate` scales p_w per window on 1,000 pilot replays (seed 20261022, the same draws at every step) by run F's entries ÷ the pilots' mean entries, until both windows are within 1% (at most 10 steps; otherwise the run stops). The scored replays then use the calibrated p_w with seed 20261020. Reusing the same pilot draws makes the calibration deterministic. The added time is about one tenth of run R per step.

### D6. Random-direction flip at the same instants

For each run F position, the run log keeps every fill's instant, price and the bid/ask spread at that instant:

- for 4h-open market fills: `O_ask − O`;
- for 5-minute fills: that 5-minute bar's open spread;
- for 4h-only fallback fills: the 4h open spread.

A flipped fill takes the same instant and the opposite side, which is the original price ± that spread. For example, a long entry at `O_ask` becomes a short sale at `O`. Unit sizes, commission notional and initial risk are kept. Swaps use the other side's column (D4). The draw's net mean R is computed from the flipped fills.

This is how this design reads the spec's "redo every fill at the same instant on the opposite side". It is exact for market fills. For stop and add fills, it approximates the opposite side's price with the spread at the start of the 5-minute bar. The approximation is recorded in the report's method notes.

A test also loads `MW-with-trend_filter`'s `costs.SwapTable` for one EURUSD Unit and checks that both give the same pips. This catches a misread table format.

### D7. Run order and freeze

```
quality gate ──> unit tests green ──> JForex validation (3 pairs, 2019–2021, IS)
                                              │ all four parity criteria pass
                                              │ (or a deviations note is written)
                                              v
                                 freeze: commit + tag `donchian-freeze`
                                              │
                         runs F, U (12 pairs) + flips + run R + bootstrap
                                              v
                                  verdict table + report
```

Nothing is tuned, so the freeze mainly protects against changing the engine after OOS results have been seen. The full runs refuse to start from a dirty working tree, and every output records the commit. Validation only uses IS data (2019–2021), so it can happen before the freeze.

### D8. JForex strategy structure

`DonchianTurtle.java` is one public class with private static inner classes `Pos` and `Shadow`:

- **`onBar(4h)`:**
  - reads the indicators from feed calls anchored at `bid.getTime()`, taking element `[len-2]` for `t-1` values and asking ADX for 1,000 values;
  - updates the shadow;
  - evaluates E2 or entries.

  An E2 close is sent from `onBar` itself, so it fills at the first tick of `t+1`. That is the platform's version of "the open of `t+1`". A pending shadow exit is booked on the first tick after the bar.
- **`onTick`:** checks the add level on the matching side and submits a market order. On `ORDER_FILL_OK` in `onMessage`, every Unit's SL is moved to `fill ∓ 2N`, rounded to the instrument's pip precision. The re-arm flag after a rejected add is kept per level.
- **Stops:** server-side SL on every Unit. When the last Unit's `ORDER_CLOSE_OK` arrives, `lastWinner` is set from the summed gross P&L in quote currency, so commission and swaps cannot leak in.
- **N:** `history.getBars(DAILY, BID, Filter.WEEKENDS, 150, getPreviousBarStart(DAILY, t), 0)` with the recursion of spec Section 3.2, in a static helper.
- **Leverage cap and sizing:** use `context.getAccount().getEquity()`. V is the mid close of the conversion pair's 4h candle `t`, read from the feed (`history.getBars` on bid and ask), the same definition as in Python. Only the instrument and the one conversion pair it needs are subscribed in `onStart` (see spec `jforex-validation`).
- **Logging:** every log line goes through `context.getConsole()` as `KEY,field=value,...`, one event per line, so that `validate.py` can parse it. The last line is `RUN_SUMMARY`.

### D9. JForex-grid mode for validation

`jforex_grid.py` rebuilds 4h bid/ask bars from the `data/raw` 5-minute bars on 00:00, 04:00, …, 20:00 UTC boundaries. It does the same for daily bars, using the daily boundaries JForex serves with `Filter.WEEKENDS`.

That daily boundary is taken from the strategy's own log: each daily window's first and last bar time is logged. It is not assumed. The pipeline then runs the same core on these arrays.

If bar parity is below 99%, only the rebuild changes, never the JForex side. Grid-mode outputs go to `outputs/validation/` only.

### D10. Dependencies

The following are added to the repository's `pyproject.toml`:

- `numba`, for the core;
- `TA-Lib`, the PyPI wheel with the bundled C library, only as the ADX reference in tests;
- `pytest`, if it is not already there.

If the TA-Lib wheel cannot be installed on this machine, the ADX test falls back to a hand-written reference that follows TA-Lib's seeding (the sum of the first 14 values, then Wilder's recursion). JForex parity (ADX within 1e-6) then serves as the second, independent check. Either way, the fallback is noted in the report.

## Risks / Trade-offs

- **[Run R is too slow]** → The core is numba-compiled and runs in parallel over replays, and 5-minute bars are only touched while a position is open. A timing test on one pair × 100 replays runs before the full run. If the projected time is above 2 hours, the user is asked before anything is changed. The replay count stays at 10,000, as frozen.
- **[Fill instants differ in JForex]** The first tick of `t+1` is not exactly the bar open. → The spec allows 0.1 pip on market fills and 1.0 pip on stop and add fills. Any divergence is traced before signal parity is judged. The smoke run (EURUSD, Q1 2019) showed entries up to 1.1 pips from the 5-minute ask open and adds 2.5–2.9 pips past the level in fast moves, because JForex fills market orders at the next tick; gross P&L still agreed within 0.07%. These are explained in the deviations note, not by widening the tolerances.
- **[JForex's ADX is not full-history TA-Lib]** Its feed ADX is seeded about 136–141 candles back, so it differs from the full-history ADX by up to about 0.03 points (smoke run). → Validated as TA-Lib with that seed; the gap is reported; signal divergences near ADX = 20 are traced to it.
- **[The tester serves current swap rates and a different commission]** → Both are excluded from parity and reported side by side (spec `jforex-validation`).
- **[The data server throttles old ticks; the demo login expires]** → Copy cached ticks from the GUI cache. A 0-byte log plus `AUTH_FAILED` means new demo credentials are needed from the user. Never pipe a run into `head`. Never compile into `tester/build/` while a run is going.
- **[Zero-volume candles when ticks fail]** → The strategy does not drop bars by volume. Validation compares the 4h bar counts per run with grid mode, and a shortfall means a rerun.
- **[Stop fills on 5-minute bars are a little optimistic in fast markets]** → This is a stated limitation of the spec. The JForex tick run measures the difference on the 3 validation pairs.
- **[Low power]** One pair's OOS window is 4.1 years, so SE(SR) ≈ 0.49. → The verdict is worded as in the spec: a LEAD is a reason for a new pre-registered test, not a finding.
- **[The D6 approximation for flipped stop and add fills]** → It is exact for market fills, which open and close most Units. The size of the approximation (the mean spread at 5-minute opens) is reported.

## Migration Plan

Not applicable. This is new code in one folder. To roll back, delete the new folders or drop the branch.

## Open Questions

- ~~The exact daily-bar boundary JForex uses with `Filter.WEEKENDS`.~~ **Settled 2026-10-20 by the smoke run:** daily candles start at 00:00 UTC (a short 2019-01-01 holiday candle is kept), and JForex's 4h candles over the 1,100-candle warm-up equal the rebuild exactly.
