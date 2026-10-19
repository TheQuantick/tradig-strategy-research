## Context

See `proposal.md` for the motivation, and the specs for the rules. The full rule set, with its ambiguity register, is `docs/breakout-trend-filter-spec.md`.

Study 1's engine (`strategies/MW-patterns-forex/engine/`) already implements the pattern detector, fills, costs and swaps, and it was validated trade by trade against Java. It is frozen at tag `mw-s1-freeze` (commit `68f9e78`). The engine files used here are identical between the tag and HEAD. That project must not be modified.

Two things differ from study 1 and shape the design:


- Bars are stamped in UTC and 1h/4h follow the JForex feed's **UTC boundaries** (4h at 00, 04, ... UTC). Study 1 aggregated 15m bars at 17:00 New York.

- The JForex side is a **native** strategy (platform feed, built-in indicators, real orders, single module), not a reference that keeps its own candle arrays.

## Goals / Non-Goals

**Goals:**

- Reuse study 1's detector with provably unchanged logic.
- Keep the Python engine and the JForex strategy driven by the same bar sequence, so that they can be compared trade by trade.
- Produce every member's result from one deterministic pipeline: run → calibrate → freeze → OOS run → controls → report.

**Non-Goals:**

- No 1d timeframe, no pooling across pairs, no tuning of any parameter except the one calibrated `min_gap` per pair and timeframe.
- No confirmatory claim. Fresh-data confirmation is a later study.
- No changes to `strategies/MW-patterns-forex`.

## Decisions

### D1. Copy the engine from the tag, with a provenance record

The files are copied from `git show mw-s1-freeze:<path>`, not from the working tree. `engine/PROVENANCE.md` lists, for each file, its source path, the tag and commit, its sha256 at the tag, and whether it is verbatim or adapted (with the change).

| Source file | Treatment |
|---|---|
| `swings.py`, `setups.py` | Verbatim |
| `costs.py` | Verbatim (its `NY` import is still served by the new `bars.py`) |
| `swaps.py` | Not copied: only the table is needed, and `costs.py` already reads it. The swap table files are copied verbatim into `data/swaps/`. |
| `bars.py` | Adapted: loads per-timeframe bar files, drops invalid bars, keeps `NY` and `sha256` |
| `build_bars.py` | Adapted: reads the 15m CSVs, writes 15m parquet and 1h/4h parquet aggregated on UTC boundaries from the valid 15m candles |
| `execution.py` | New module following the same step order, with the trend and gap steps added |
| `s3.py` | Adapted: the study start becomes a UTC constant |
| `quality.py` | Adapted to per-timeframe bars |
| `tests/vectors/*` | Verbatim, as the detector's regression set |

A test re-hashes every verbatim file and compares it with `PROVENANCE.md`, so silent drift fails CI.

*Alternatives considered:*

- Importing from `MW-patterns-forex`: rejected, because later edits there would leak in.
- Rewriting the detector: rejected, because study 1's Java validation would be lost.

### D2. Step order within a bar

`execution.py` keeps study 1's step order and inserts the filters at the signal step:

```
1. fills at the open: scheduled exit, then scheduled entry
2. stop inside the bar
3. turning point at the close
4. close-based exits: opposite turning point, time stop
5. cancellations: stop close, new turning point
6. activations (or discard if a position stays open)
7. breakouts: take the first; trend check -> gap check -> study start
   -> schedule entry or log the rejection; remove all broken-out setups
8. expiry
```

Indicators (SMA20, SMA50, ATR14, gap) are precomputed as arrays over the valid bars and read at index t only. The look-ahead assertion checks this per trade.

### D3. One engine function, three rule variants

A single run function takes a filter mode: `none` (the unfiltered benchmark), `trend`, or `trend+gap` with a `min_gap`. This guarantees that the benchmark, the gap-off and the gap-on versions share every other line of code. The 4b pools come straight from the `none` and `trend` runs.

### D4. Bars and time


- **Source:** JForex's own 15m bid/ask CSVs (study 1's export, byte-identical, sha256 in the manifest).
- **1h and 4h:** aggregated from the valid 15m candles (both volumes > 0), each side separately, on UTC boundaries (1h: whole hours; 4h: 00, 04, 08, 12, 16, 20 UTC). A probe on USDJPY, Feb-Mar 2016 (both daylight-saving changes), found JForex's own 1h and 4h candles equal to this aggregation on every price of every valid candle (1,057 1h, 272 4h).
- **Check on a sample of pairs:** a single-module `CandleExporter` strategy reads JForex 1h and 4h candles from history in the headless tester; `engine/check_aggregation.py` compares them with the aggregated files and records the result in the manifest. A mismatch blocks the pair. Six pairs passed exactly (Feb-Mar 2016); the other five are recorded as not checked: the data server throttled old-data downloads (tick server 202, fallback 429) after the first runs.
- **Validity:** drop bars where either side's volume is 0, and log the weekday ones.
- **Time:** every comparison uses UTC milliseconds. The only New York clock is the swap rollover, which `costs.py` already handles.

*Alternative considered:* exporting 1h and 4h CSVs from JForex directly. Not needed once the check shows the aggregation is exact, and it keeps the 15m inputs byte-identical to study 1's.


### D5. Calibration and freeze pipeline

```
run gap-off (all pairs, TFs) --> IS gaps --> min_gap.json (+ n, warnings)
        |                                          |
        |                       commit = FREEZE <--+-- specs, engine, swaps, validation
        v                                          v
   OOS gap-off results                  run gap-on with frozen min_gap --> OOS gap-on
        \______________________  controls 4a/4b, Holm per pair  _________/
                                         |
                                       report
```

The gap-off run must exist before calibration, and calibration reads only IS trades. To keep OOS unseen, the pipeline writes gap-off OOS metrics only after the freeze commit exists. Before then, it writes only IS gaps and trade counts.

### D6. Native JForex strategy

There is one class, `java/jforex/MwBreakoutTrend.java`:

- **Events.** `onBar` for the tested period, skipping zero-volume bars.

- **Indicators.** `indicators.sma` and `indicators.atr` on `OfferSide.BID`, with the configurable candle filter (default `Filter.WEEKENDS`; `ALL_FLATS` is deprecated and equals it), at shift 0 of the closed bar. ATR uses a 1,000-bar window.

- **σ and detector.** σ comes from `history.getBars` (101 bars). The detector keeps running state only: the running extremes and the last five turning points.
- **Orders.** Real orders, plus a bar-model ledger in the event log (see spec `reference-validation`).
- **Parameters.** `gap_filter_enabled` and `min_gap` are `@Configurable`.

It is run with the existing headless tester pattern, through a new `java/tester/run-breakout-trend.sh`.

*Alternatives considered:*

- A BARS-mode reference with its own ledger and no orders, as in study 1: rejected, because the user requires a strategy that also trades in the platform.

### D7. Controls are vectorised over replications

- **4a** needs per-trade re-simulation from the entry bar. It reuses one trade simulator (the exits only) over precomputed turning-point arrays.
- **4b** is pure resampling of trade returns.

Both use `numpy.random.Generator(PCG64(seed))` with the spec's seeds.

## Risks / Trade-offs


- **[UTC-aligned 1h/4h bars differ from study 1's New York-aligned ones]** Pattern counts and the 70% trend-acceptance estimate will shift. → Report the actual counts. The decision rules do not depend on the estimates.

- **[Built-in SMA floating point]** JForex SMA and numpy's mean may differ in the last bits, which can flip an exact near-tie. → Allowed by spec `reference-validation` within 1e-9 of price, and logged.
- **[4h underpowered]** About 23 to 38 OOS trades per pair are expected. → The `INSUFFICIENT` label and the small-sample warning make this visible instead of hiding it.
- **[Window already seen]** Study 1 used the same 2014-2026 data. → The study is labelled exploratory, and passes are leads only.
- **[Swaps in JForex differ]** The tester applies current swap rates. → Validation compares gross returns, and the tick report shows the swap difference.
- **[Copy drift]** Someone could edit a verbatim file. → The provenance hash test fails.

## Migration Plan

Not applicable. This is a new, self-contained project with nothing to migrate or roll back.

## Open Questions


- The exact USDJPY validation sample period is chosen once the bar files exist, by the rule "the shortest window from 2015-01-01 that contains every listed edge case on all three timeframes".

