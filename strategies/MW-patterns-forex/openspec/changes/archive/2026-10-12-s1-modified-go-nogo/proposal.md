## Why

The reference note (`docs/Merrill's M and W Patterns.html`, §8–9) reports one M/W rule set that passed out of sample: the S1 neckline breakout on daily USDJPY, with 40 trades, +1.50% net per trade and a random-direction p of 0.005. Its rules were frozen on that single instrument, so it is unknown whether the edge carries over to other currency pairs and to shorter bars, and whether the patterns add anything beyond plain swing-following. `docs/directive.md` asks for a GO/NO-GO on a modified version of S1, "S1, modified (directive v1)", on the note's FX basket, with every ambiguity in the note resolved in advance.

## What Changes

- **New study folder content** under `strategies/MW-patterns-forex/` (no other strategy folder is touched):
  - a **Python research engine** that runs S1-modified, the S3 benchmark (always-in swing following), the random-direction controls, the statistics and the GO decision on bid/ask bars exported from JForex;
  - a **Java reference implementation** of S1-modified for JForex, with a bars-only fill mode (default) and a tick-fill mode, used only to validate the Python engine on a USDJPY sample;
  - a **bar exporter** (15-minute bid/ask bars, 2013-07-01 onwards, all eleven pairs) and a **swap probe** (historical rollover adjustments from the JForex tester), both in Java;
  - a report with the GO/NO-GO per timeframe.
- **Rules under test (directive v1):** swings on bid high/low; double tops/bottoms with a P3 neckline and a stop at P4; head-and-shoulders with a flat P4 neckline and a stop at P5; strict ties; cancellation at the stop level; one position per pair; frozen parameters otherwise (θ = 5σ, σ over 100 bars, 0.5θ tolerance, 60-bar expiry and time stop).
- **Timeframes:** 15m, 1h, 4h and 1d, each built from the 15-minute bars anchored at 17:00 New York.
- **Data split:** USDJPY is the development pair (all engineering, never in the pooled test). The ten other pairs from 2014-01-01 to a fixed end date are the confirmatory, out-of-sample data, run once after the rules and engine are frozen.
- **GO rule per timeframe:** net mean per trade > 0, the random-direction test (re-simulation) rejects, and S1-modified beats S3 on net mean per trade and Sharpe in a paired block bootstrap; one p-value per timeframe as the maximum of the three, with Holm across the four timeframes at α = 0.05.

**Non-goals:**
- A replication of the USDJPY study: the stop and neckline rules and the non-daily timeframes differ, so a result supports this rule set only.
- S2 (trend strategy with pattern filter) and S4 (early-entry fade) from the note.
- Any tuning of the frozen parameters, other asset classes, live trading or sizing decisions.
- Changes to `strategies/bb-breakout-turtles-jforex`, `strategies/bb-breakout-turtles-crypto-jforex` or any other existing folder. Their tooling may be copied, never edited.

## Capabilities

### New Capabilities

- `market-data`: the 15-minute bid/ask export, aggregation to 1h/4h/1d anchored at 17:00 New York, weekend and empty-bar removal, the swap table from the probe, and the unit-free trade-return and cost model.
- `swing-pattern-detection`: σ and θ, confirmed turning points on bid high/low with tie rules, and the four setups (double top, double bottom, head-and-shoulders, inverse head-and-shoulders) with their activation, necklines and cancellation.
- `trade-execution`: entry, stop, exits, one position per pair, same-bar exit and entry, the bars-only fill model with stop trigger sides, the S3 benchmark, and the start and end rules.
- `go-decision`: the random-direction controls (re-simulation, sign-flip cross-check), the paired block bootstrap against S3, the per-timeframe p-value, Holm across timeframes, power and secondary reporting.
- `reference-validation`: the Java/JForex reference, the BARS-mode trade-by-trade match on the USDJPY sample, the TICKS-mode run, and the freeze that gates the confirmatory run.

### Modified Capabilities

None. The folder's OpenSpec root has no specs yet.

## Impact

- **New code and data**, all under `strategies/MW-patterns-forex/`: Java sources (reference strategy, exporter, swap probe, headless runner copy), a Python package for the engine and analysis, exported bars and swap tables, run logs and a report notebook.
- **Shared resources, read-only:** the JForex libraries and tick cache, and the demo credentials in `~/.config/jforex-tester/credentials.env` (never read or printed).
- **Dependencies:** the root `pyproject.toml` already provides numpy, pandas and pyarrow; no new runtime dependency is planned.
- **Compute:** the export and swap probe need tick downloads for eleven pairs from 2013-07; the confirmatory run is bar-based and needs no ticks.
