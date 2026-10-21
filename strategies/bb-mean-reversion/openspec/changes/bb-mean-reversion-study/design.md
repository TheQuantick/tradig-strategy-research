## Context

The proposal (Why) explains the motivation. The rules live in the six specs and, in full, in `docs/bb-mean-reversion-adx-spec.md` rev. 3. This document only covers how to build them.

What exists today in `strategies/bb-mean-reversion/`: the source idea and the spec in `docs/`, and this OpenSpec change. There is no code, no strategy class and no tester copy yet.

What exists elsewhere and shapes the approach:

- **The Donchian study** (`strategies/donchian-breakout-turtles/`, frozen under tag `donchian-freeze`) has the same overall shape as this study: a data gate, indicators, one numba event loop with RULE, RANDOM and FORCED modes, swaps as cumulative sums, a calibrated run R, Holm, diagnostics, a 4h JForex-grid rebuild, a log parser for parity, and a working headless tester. Its engine is about 3,100 lines.
- **Read-only inputs:** the `data/raw/` bars (5m, 15m, 1h and 4h, bid and ask, for the 12 pairs), the 11 M/W swap tables, the Donchian GBPJPY swap table, and the defect CSVs in `strategies/bb-breakout-standard/docs/`.
- **Python environment:** `numba` 0.68, `TA-Lib` 0.8 and `pytest` are installed and in the repository's `pyproject.toml`.

Constraints:

- **Path dependence.** Two halves, a fixed stop and targets that move at every close. The model cannot be vectorised over bars; it needs an event loop.
- **Four timeframes on one engine.** The traded bar can be 5m, 15m, 1h or 4h. Only on the 5-minute run is the traded bar also the intrabar bar.
- **Run R is large.** On 5m it is about 10¹¹ bar steps (10,000 replays × 12 pairs × about 9 × 10⁵ bars), roughly 48 times the Donchian run R per pair.
- **JForex must be native:** feed indicators, `onBar`, no own candle arrays.

## Goals / Non-Goals

**Goals:**

- One simulation core shared by runs F, U and R, the forced-entry test and the 4h JForex-grid mode, on all four timeframes, so the controls cannot drift from the model.
- Byte-identical outputs for identical inputs and seeds.
- A JForex strategy that a person can open in the platform and run unchanged, on any of the four periods.

**Non-Goals:**

- No parameter search, no other timeframes, no extra pairs, no RSI.
- No changes to any file outside `strategies/bb-mean-reversion/`. The Donchian study is copied from, never edited.
- No portfolio across pairs or timeframes. Each pair and timeframe is its own 50,000 USD account.
- No tick-level Python simulation and no new data download. 5-minute bars stand in for ticks; JForex measures the difference.

## Decisions

### D1. Copy the Donchian engine and adapt it

```
strategies/bb-mean-reversion/
  engine/
    bars.py         load data/raw bars for one pair and timeframe; join bid/ask; last-bar rule;
                    m5_start/m5_end ranges per traded bar (identity on 5m)
    quality.py      data-quality gate + known-defect exceptions, over all 96 files
    indicators.py   BB(20, 2) population SD, Wilder ADX(14), Wilder ATR(14), per timeframe
    swaps.py        rollover table -> per-rollover USD value per unit, by side, cumulative sums
    core.py         numba event loop: the state machine of spec Section 3.7, two halves
    run.py          per pair and timeframe driver for F / U / forced; writes logs and manifest
    controls.py     run R replays with p_w calibration; bootstrap; H2 bootstrap
    decision.py     windows, Holm over 48, verdict + robustness label
    diagnostics.py  every Section 10 diagnostic, plus the exit-outcome table
    jforex_grid.py  rebuild 4h bars on 00:00 UTC from 5-minute bars (validation only)
    validate.py     parse the JForex log, run the four parity checks, the 5m stop-first bias
  tests/            pytest; one test file per spec
  java/src/BbMeanReversionAdx.java
  java/tester/      copied from strategies/donchian-breakout-turtles/java/tester/
  notebooks/report.ipynb (+ build_report.py)
  outputs/          data-quality/, runs/<tf>/, controls/<tf>/, validation/, report/
```

The Donchian modules are copied into this folder at the start and then changed here. Nothing is imported from other strategy folders at run time.

| Module | Change from Donchian |
|---|---|
| `quality.py`, `swaps.py` | Small: more files and timeframes; swaps charged per half instead of per Unit |
| `bars.py` | Moderate: any timeframe; no daily bars; identity mapping on 5m; the last-bar rule per timeframe |
| `indicators.py` | Rewrite of the indicator set (bands, ADX at `t`, ATR at `t`); keep the lookahead logging |
| `core.py` | Rewrite of the trade logic (D3); keep the loop shape, output tables and modes |
| `controls.py` | Moderate: direction toward the middle band, ADX < 25 gate, bootstrap instead of random-direction flips |
| `decision.py`, `diagnostics.py`, `validate.py`, `jforex_grid.py` | Moderate: 48 trials, per-timeframe outputs, the new diagnostics, the half-level parity; no daily grid |

*Alternatives considered:*

- Writing from scratch. Rejected: the Donchian modules already passed validation, and most of the plumbing (gate, swaps, seeds, manifests, log parsing) carries over almost unchanged.
- A shared library imported by both studies. Rejected: the Donchian study is frozen under its tag, and the repository's rule is one self-contained folder per study.

### D2. Precompute everything that is not path dependent

Before the loop, `indicators.py` and `bars.py` build flat numpy arrays per pair and timeframe:

- bid/ask OHLC of the traded bars;
- `MID`, `UB`, `LB`, `ADX`, `ATR` at `t` (no shift: the decision at the close of `t` uses `t`);
- `V_close[t]`, `V_open[t]` and `V_rollover[r]`;
- `m5_start[t]`, `m5_end[t]`: the range of 5-minute rows inside bar `t`. On the 5-minute run this is `[t, t+1)` into the same arrays, so the core needs no special case.
- 5-minute bid/ask OHLC.

The rolling standard deviation is computed with `ddof=0`. The loop only reads these arrays at the indices the spec allows. The lookahead assertion is checked from the logged indices after the run, not inside the hot loop.

### D3. One numba core, three entry modes, two halves

`core.simulate(arrays, params, mode, draws, forced)` is one `@njit` function. It follows the pseudocode of spec Section 12.1. Per bar `t`:

1. If E4 was signalled at the close of `t-1`, close everything open at the open of `t`.
2. If a position is open, read the targets from bar `t-1` and walk the 5-minute bars of `t` in order: stop, then target 1 (half A), then target 2 (half B, and half A if still open). Each check first tests the 5-minute open (gap fill), then the extreme.
3. At the close of `t`: with a position open, decide E4 (or close at the last bar, E5). When FLAT, decide entries by mode:
   - `RULE` with `adx_filter_on` true or false: runs F and U;
   - `RANDOM`: enter if `ADX[t] < 25` and `draws[t] < p_w`, direction toward `MID[t]`;
   - `FORCED`: enter exactly at a given list of (bar, direction), for the "Same management" test.

The position state is one record: direction, size, fill price, fixed stop, frozen ATR, and an open flag and exit record for each half. Everything after the entry decision is the same code in every mode.

The gap-fill check in step 2 is what makes the "Middle band below the stop" scenario come out right: a long whose `MID[k-1]` is below its stop sees a 5-minute open above `MID[k-1]` and closes half A there, before the price can reach the stop. This case gets its own synthetic test (user decision, 2026-10-20).

The core writes fixed-size output tables (positions, halves, fills, target-level updates, skips, same-bar events, equity per close). `run.py` turns them into parquet and CSV logs with sorted columns and fixed float formatting, so the logs are byte-identical across runs.

*Alternative considered:* a pure-Python loop for F and U plus a fast loop for R. Rejected: two implementations of the same rules is exactly the drift the forced-entry test exists to catch.

### D4. Swaps per half, as cumulative sums

As in Donchian: per-rollover arrays `t_r`, `usd_long[r]`, `usd_short[r]`, with cumulative sums, and `j = searchsorted(t_r, t, 'right')`, which gives the spec's `fill < R ≤ exit` rule exactly. Each half is charged `(U/2) × (cum[j_out] − cum[j_in])` with its own exit time.

### D5. Random draws, seeds and the run R calibration

All randomness comes from `numpy.random.Generator(PCG64)` outside numba:

| Use | Seed | Draws |
|---|---|---|
| bootstrap of OOS mean R | 20261023 | 10,000 resamples per pair and timeframe |
| run R replays | 20261024 | `SeedSequence(seed).spawn(10000)`, one child per replay, one uniform per bar |
| run R calibration pilots | 20261025 | `SeedSequence(seed).spawn(1000)`, the same 1,000 pilots at every step |
| H2 bootstrap | 20261026 | 10,000 resamples per pair, timeframe and window |

These seeds are new, so no draw is shared with the Donchian study.

**Calibrating p_w (user decision, 2026-10-20).** `controls.calibrate` starts from the spec's p_w (run F's entries ÷ run F's FLAT closes with `ADX[t] < 25`, per window). It runs the 1,000 pilots and scales p_w per window by run F's entries ÷ the pilots' mean entries. It repeats until both windows are within 1%, for at most 10 steps; otherwise the run stops. The scored replays then use the calibrated p_w. Because the pilots reuse the same draws at every step, the calibration is deterministic. This is a deviation from spec rev. 3, Section 10 step 1, and it is recorded in the report's method notes.

Run R loops over replays with `numba.prange`. Each replay owns its draws and its equity, so the result does not depend on thread scheduling. On the 5-minute run the draws array is about 9 × 10⁵ floats per replay, so draws are generated in chunks of replays rather than all at once.

### D6. Bootstrap test

The verdict's p-value is a one-sided bootstrap of run F's OOS net mean R: resample positions with replacement 10,000 times and count the share of resampled means at or below 0. This replaces the Donchian random-direction flips, which spec rev. 3 rejected for this skewed payoff (register item 23). Holm runs over the 48 trials.

### D7. Run order and freeze

```
data gate (96 files) --> unit tests green --> JForex validation (3 pairs x 4 TF, IS)
   |                                                  | all four parity criteria pass
   | new defects -> originator decides                | per timeframe (or a deviations note)
   v                                                  v
 run R timing test (100 replays, one 5m pair)   freeze: commit + tag `bb-mr-freeze`
                                                      |
                              runs F, U (12 pairs x 4 TF) + bootstrap + run R + H2
                                                      v
                                           verdict table + report
```

The data gate comes first because the 5m and 15m files have never been gated, and any new defect needs the originator's decision before metrics. The run R timing test comes before the freeze so that a problem with run time is known early. The full runs refuse to start from a dirty working tree, and every output records the commit. Validation only uses IS data, so it can happen before the freeze.

### D8. JForex strategy structure

`BbMeanReversionAdx.java` is one public class with a private static inner class `Pos` holding the two orders, the fixed stop and the frozen ATR.

- **`onBar(period)`:** reads `bbands` (two values, `[t-1, t]`), `adx` and `atr` (about 1,000 values each, last taken) from feed calls anchored at `bid.getTime()`, and `C[t-1]` from the feed. With a position open it decides E4 (close both orders from `onBar`, so they fill at the first tick of `t+1`) or moves both take-profits to the new bands. When FLAT it evaluates the entry.
- **Entry:** two market orders of `(U/2)/1e6`, each with stop loss at fill ∓ 1.5 ATR set on `ORDER_FILL_OK` from the actual fill, take-profit A at `MID[t]`, take-profit B at the opposite band.
- **Moving targets:** `setTakeProfitPrice(round(level))`; if the level is already beyond the current price, `order.close()`. Every update and every rejection is logged.
- **Sizing:** `context.getAccount().getEquity()`; V from the conversion pair's mid close on the same period, read from the feed. Only the one conversion pair the instrument needs is subscribed in `onStart`.
- **Logging:** every line through `context.getConsole()` as `KEY,field=value,...`, one event per line, so that `validate.py` can parse it. The last line is `RUN_SUMMARY`.

### D9. JForex-grid mode, 4h only

`jforex_grid.py` rebuilds 4h bid/ask bars from the 5-minute bars on 00:00, 04:00, …, 20:00 UTC boundaries, as in Donchian (whose smoke run showed this rebuild equals JForex's 4h candles exactly). There are no daily bars in this model, so the daily rebuild is dropped. On 5m, 15m and 1h the validation compares against the ordinary `data/raw` run over the validation window. Grid-mode outputs go to `outputs/validation/` only.

### D10. Size from the starting equity (user decision, 2026-10-20)

The core sizes every position from the starting 50,000 USD, not from the mark-to-market equity: `U = 2000·floor(min(0.01·E_0/(D·V), 20·E_0/(C_mid·V))/2000)`. With compounding, run F ruined every 5m and 15m account within IS, so those trials would have had no OOS positions. Equity is still marked to market at every close for the equity curve and the diagnostics. Runs F, U and R and the JForex strategy (`sizingEquity`, default 50,000) all use the same rule. This is a deviation from spec rev. 3, Section 3.5, recorded in the report's method notes.

## Risks / Trade-offs

- **[JForex's feed ADX and ATR cannot match the full-history values]** In the Donchian study, JForex's feed ADX turned out to be seeded only about 136–141 candles back, whatever count was requested. It differed from the full-history ADX by up to about 0.03 points, and a 1e-6 ADX criterion could not pass. The same is expected here, and ATR uses the same kind of Wilder recursion. → The parity check uses the Donchian criterion for both (user decision, 2026-10-20): JForex's value at `t` must equal TA-Lib's value seeded k candles back, to 1e-9, for some k from 125 to 155 for ADX and from 100 to 150 for ATR (the validation runs measured ADX seeded 126–151 and ATR 100–130 candles back; user decisions, 2026-10-20). `validate.py` finds k per run and reports it, with the gap to the full-history value. Signal divergences near ADX 25 or 30 are traced to that gap. This is a deviation from spec rev. 3 and is recorded in the report's method notes.
- **[Run R is too slow on 5m]** → The core is numba-compiled and runs in parallel over replays, and 5-minute intrabar bars are only walked while a position is open (on the 5m run there is no inner walk at all). The timing test runs one 5m pair × 100 replays before the freeze. If the projected time for all four timeframes is above 2 hours, the user is asked before anything is changed. The replay count stays at 10,000.
- **[New data defects in the 5m and 15m files]** → The gate runs on all 96 files as the first task, and any new defect is listed for the originator. No engine result is reported for an undecided pair and timeframe.
- **[Take-profit update timing in JForex]** The take-profits move in `onBar`, which runs just after the bar closes. A tick in that short gap can hit the old level. Python cannot see this. → It should fall inside the 1.0-pip tolerance for target fills. Such fills are tagged in the parity report.
- **[Rejected stops or take-profits on 5m]** The stop can be under 5 pips on 5-minute bars, and a moved take-profit can be already crossed. → Every rejection and every market close of a crossed level is logged, and the validation report counts them separately so they are not mistaken for logic errors.
- **[Market fills at the next tick]** JForex fills market orders at the first tick after `onBar`, not exactly at the bar open. In Donchian this gave entries up to 1.1 pips from the 5-minute ask open. → Explained in the deviations note, not by widening the tolerances.
- **[Stop-first bias on the 5-minute run]** → A stated limitation of the spec. The 5-minute validation runs measure it, and it is reported, not used as a pass criterion.
- **[The tester serves current swap rates and a different commission]** → Both are excluded from parity and reported side by side.
- **[The data server throttles old ticks; the demo login expires]** → Copy cached ticks from the GUI cache. A 0-byte log plus `AUTH_FAILED` means new demo credentials are needed from the user. Never pipe a run into `head`. Never compile into `tester/build/` while a run is going.
- **[Low power]** One pair and timeframe's OOS window is 4.1 years, so SE(SR) ≈ 0.49, and Holm over 48 needs an annual Sharpe of about 1.5. → The verdict is worded as in the spec: a LEAD is a reason for a new pre-registered test, not a finding.

## Migration Plan

Not applicable. This is new code in one folder. To roll back, delete the new folders or drop the branch.
