## Context

- **Motivation and scope:** see `proposal.md`. Every rule decision is in `docs/directive.md` and the five specs; this design only covers how to build and run them.
- **Folder state:** `strategies/MW-patterns-forex/` holds only `docs/` (the reference note and the directive) and an empty OpenSpec root. Nothing is committed yet.
- **Existing data:** `data/raw/` at the repository root has 15-minute bid/ask parquet files for the eleven pairs (plus GBPJPY) from 2014-09-01 to 2026-09-01, with UTC timestamps and volume. They start 14 months after the 2013-07-01 the directive needs, and their export settings (filters, flat bars) are not recorded. They are not used as study data (spec `market-data`); they serve only as an independent cross-check of the new export.
- **Reusable tooling:** `strategies/bb-breakout-turtles-jforex/tester/` has a validated headless runner (`HeadlessRunner.java`, `run.sh`) using demo credentials from `~/.config/jforex-tester/credentials.env`. It may be copied, never edited. Its `src/BbTurtleBreakout.java:1627` shows that the tester applies overnight interest by shifting a position's open price.
- **Python environment:** the root `pyproject.toml` (Python ≥ 3.11, numpy, pandas, pyarrow, run with `uv`). Earlier studies kept their analysis as plain modules inside the strategy folder.

## Goals / Non-Goals

**Goals:**
- Two independent implementations of the same rules (Python and Java) that agree exactly in BARS mode, so the GO decision rests on code checked twice.
- A confirmatory run that cannot see pooled-pair results before the freeze, and that records which commit produced it.
- A full confirmatory run (ten pairs × four timeframes × S1-modified and S3, with 10,000 random-direction replications and 10,000 bootstrap resamples per timeframe) that finishes in hours on one machine, with no tick downloads.

**Non-Goals:**
- Running the confirmatory study in the JForex tester.
- A general-purpose backtesting library: the engine implements exactly these specs.
- Performance work beyond what the confirmatory run needs.

## Decisions

### D1. Folder layout

```
strategies/MW-patterns-forex/
  docs/        directive.md, reference note, run-sheet.md, deviations.md, findings.md
  java/
    src/       MwS1Reference.java   (strategy: BARS / TICKS)
               BarExporter.java     (15m bid/ask export)
               SwapProbe.java       (rollover adjustments)
    tester/    HeadlessRunner.java, run.sh   (copied from the FX strategy, adapted)
  engine/      bars.py, costs.py, swings.py, setups.py, execution.py, s3.py
  analysis/    controls.py (random direction B, sign flip A), bootstrap.py, decision.py, report.py
  tests/       test vectors (shared JSON), pytest tests
  data/        exported bars and swap tables (parquet), git-ignored, with a manifest of sha256 sums
  outputs/     run logs, validation results, confirmatory results
  notebooks/   report notebook
```

- *Why separate `engine/` and `analysis/`:* the engine is what the Java reference must match; the analysis (controls, bootstrap, Holm) has no Java twin. Keeping them apart makes the validation boundary obvious.
- *Why data is git-ignored:* it is large and reproducible from the exporter; the manifest of checksums is committed, so the freeze pins the exact data.
- *Tests:* run with `uv run --with pytest pytest`, so the root `pyproject.toml` is not changed.

### D2. Shared test vectors as the contract between implementations

The vectors required by spec `reference-validation` are stored once as JSON (bars in, expected turning points, setup events and trades out) under `tests/vectors/`. The Python tests and a Java self-check both read the same files.

- *Why:* writing both implementations from the specs alone leaves room for two different readings of the same sentence. Vectors pin each tricky rule (equal highs, activation-bar entry, same-bar reversal, spread-triggered stop, multi-day rollover) before either engine sees real data, and they are cheaper to debug than a full-data mismatch.
- *Alternative considered:* validating only on the USDJPY sample. Rejected as the first line of defence: a sample may not contain every edge case, and a mismatch there is slow to localise.

### D3. Bar export: a Java exporter on JForex history

**Outcome (2026-10-08, run sheet 3.1):** the history API could not deliver 2013-2014: Dukascopy's datafeed rate-limited this machine's address. The user exported JForex's 15-minute bid/ask candles to CSV (`/media/mchiuminatto/sdisk/dukascopy`), and `engine/build_bars.py` converts them unchanged; the Java reference reads the same CSVs. A 1-minute export summed to 15 minutes was tried first and dropped: minutes without ticks carry the previous price, which JForex's tick-built 15-minute candles ignore. `BarExporter` stays as the tool behind the 2.1 check. The rest of this section is the original plan.


`BarExporter` runs as a short headless tester job. In `onStart` it reads 15-minute bid and ask candles through the history API with no filter, month by month, from 2013-07-01 to the end date, and writes one CSV per pair, side and year with UTC open times. A Python step converts them to parquet and writes the checksum manifest. Filtering (weekends, zero volume) is done afterwards by the shared rule in spec `market-data`, so the raw export keeps everything.

- *Why history candles rather than tester-built bars:* the candles are the same source the Java reference will read (D5), and fetching history needs no tick download for the whole range.
- *Why not reuse `data/raw/`:* it starts at 2014-09-01 and its filters are unknown. The new export is compared with it over their overlap as a data-quality check.

### D4. Swap probe

`SwapProbe` holds one position per run (hedging off): 1,000 units long or 1,000 units short. At each daily bar it logs the order's open price; the change in open price across a rollover, in pips and signed for the side, is that rollover's adjustment. 22 runs (11 pairs × 2 sides) from 2013-07-01 to the end date, using the coarsest tick-loading method the tester accepts, since only the daily rollover matters.

- **Spike first (USDJPY):** one month in 2014 and one in 2023, both sides. Pass condition is in spec `reference-validation`. The spike also checks the adjustment's resolution: if a 1,000-unit position shows rounding (identical small values day after day), the probe size is raised and the directive updated before the freeze.
- **Outcome (2026-10-08, run sheet 2.3):** the tester applies current rates to every year. Swaps are rebuilt from BIS policy rates plus a per-pair markup (spec `market-data`), and the probe shrinks to one cached month per pair, giving each pair's markup and triple-swap weekday. Probing 2013-2026 is neither needed nor feasible: old ticks are not cached and Dukascopy throttles their download.
- *Why the tester:* Dukascopy publishes only current swap rates. The tester is the only Dukascopy source of historical ones, and it is what the TICKS-mode run will be charged.

### D5. Java reference reads candles, not tester-built bars

`MwS1Reference` uses the tester's 15-minute bar event only as a clock. On each event it fetches the just-closed 15-minute bid and ask candles through the history API, applies the filter, and aggregates them itself. In TICKS mode the tester's tick feed drives the fills; in BARS mode it keeps its own ledger.

- *Why:* the Python engine reads exported history candles. If the Java reference used tester-built bars, the two could differ for reasons unrelated to the rules. The bar spike (spec `reference-validation`) checks whether tester-built and history bars differ at all; this decision holds either way.

### D6. Python engine: bar-by-bar state machine per pair and timeframe

The engine walks the bars of one pair and timeframe in order, with explicit state (σ window, swing search, active setups, open position). It emits event logs in the same format as the Java reference, so the validation compares logs line by line. S3 runs on the same turning-point stream.

- *Why not vectorised:* the rules are path-dependent (running extremes, cancellation, one position at a time). A loop mirrors the Java code and the specs one-to-one, which is what makes the trade-by-trade match feasible. At about 330,000 15-minute bars per pair, a pure-Python loop takes seconds per run.

### D7. Random-direction replications from pre-computed outcomes

For each S1-modified entry, the trade is simulated once as a long and once as a short (stop at the mirrored distance, exits by spec). This gives each entry two fixed outcomes: exit bar and net return. A replication is then a walk over the entries in time order, drawing a direction and skipping entries that fall before its previous exit fill (same-open allowed, per spec `trade-execution`). The 10,000 replications run together as numpy arrays.

- *Why:* the outcome of a replicated trade depends only on its entry and direction, never on the replication's history. Pre-computing turns 10,000 full re-simulations into 2 simulations per entry plus cheap array work.
- *Check:* a direct re-simulation of a few replications must give the same statistics.

### D8. Validation sample on USDJPY

- **Trade-by-trade match (BARS mode):** USDJPY on 15m, 1h and 4h, 2019-01-01 to 2020-12-31. That period includes year-end gaps and the March 2020 volatility, so stops on gaps and rollover spread spikes are likely.
- **Bars:** aggregated 1h, 4h and 1d bars compared over the whole USDJPY window. 1d has too few trades for a trade-level match, but its rules are the same code as the other timeframes.
- **Edge-case rule:** after the first run, the logs are checked for each edge case listed in spec `reference-validation`. If one is missing, the sample is extended by one calendar year earlier (2018, then 2017, …) until all are present. The extension rule is fixed now so the sample is not chosen by results.
- **TICKS mode:** the same sample on 4h and 1h.

### D9. Freeze and the confirmatory run

- **Freeze commit:** contains the directive, specs, engine, analysis code, the swap table, the data manifest, the validation evidence and the data-quality reports, tagged `mw-s1-freeze`. `docs/run-sheet.md` records the end date and the tag's hash.
- **Confirmatory script:** checks that the working tree is clean for `engine/` and `analysis/`, writes the hash into every output, runs S1-modified and S3 on the ten pairs × four timeframes, then the controls, the bootstrap and the decision.
- **Seeds:** one fixed base seed (`20261007`), with per-timeframe seeds derived from it, recorded in the run sheet.
- *Why a script rather than a notebook:* a single non-interactive entry point is what makes "run once" checkable. The notebook only reads its outputs.

### D10. Report

A notebook built by a script (as in the Turtles studies) reads the confirmatory outputs and shows: the GO table per timeframe; p_rd, p_A, p_S3mean, p_S3sharpe and p_TF; the power statement; long/short and per-pair secondaries; USDJPY; the TICKS-mode gap; and every deviation. `docs/findings.md` summarises it.

## Risks / Trade-offs

- **[History candles and tester bars differ]** → The bar spike measures it first. D5 makes both implementations read candles, so the difference cannot cause a validation mismatch. It shows up only as part of the TICKS-mode gap, which is reported.
- **[The tester applies current, not historical, swaps]** → The USDJPY spike detects it, and the policy-rate fallback in spec `market-data` takes over, disclosed in the report.
- **[Swap resolution too coarse at 1,000 units]** → Checked in the spike (D4); the probe size is raised before the freeze if needed.
- **[Python and Java share a misreading of a spec]** → Two implementations cannot catch an error they both make. The test vectors are derived by hand from the specs, not from either engine's output, and each is reviewed against the directive.
- **[Looking at pooled pairs before the freeze]** → Only the export, data-quality checks and swap probe touch them. The confirmatory script refuses a dirty tree and records the freeze hash.
- **[Low power on 1d]** → Stated in the report per spec `go-decision`, so a 1d NO-GO is not read as proof of no edge.
- **[Tick downloads for the probe and TICKS runs are slow]** → The probe uses coarse tick loading; TICKS mode runs only on the two-year USDJPY sample. The confirmatory run needs no ticks.
- **[Cross-pair correlation, especially the four JPY pairs]** → Handled in the tests by resampling days jointly across pairs; per-pair results are secondary.

## Migration Plan

Nothing migrates. All new files are under `strategies/MW-patterns-forex/`, plus a `.gitignore` entry for its `data/` folder. Rollback is deleting the folder's new files and reverting the change's commits. Before each commit, `git status` of the other strategy folders must be empty.

## Open Questions

- The exact end date, fixed at the freeze (directive): expected to be the last complete month before the freeze.
- The tester's coarsest tick-loading method that still applies daily rollovers: found during the swap spike; it changes only run time.
