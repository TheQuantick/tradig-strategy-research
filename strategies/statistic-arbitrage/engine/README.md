# engine/

Python research engine for the statistical-arbitrage Kalman study (OpenSpec change `statarb-kalman-study`, spec `docs/statarb-kalman-spec.md` rev. 3).

## Where the code came from

Some modules started as copies of the BB mean-reversion study's engine (design D1). They were copied, not imported, so the BB study stays frozen and this folder stays self-contained.

- Source: `strategies/bb-mean-reversion/engine/{quality,swaps,bars,controls,decision}.py`
- Tag: `bb-mr-freeze`, commit `5283e98279bc86f30d5209b950a822093bf167fd`
- Copied on 2026-10-23 with `git show bb-mr-freeze:<path>`.

What was copied:

| Module | What it holds from the tag |
|---|---|
| `quality.py` | the whole file, byte for byte (since adapted: 10 instruments, 3 timeframes) |
| `swaps.py` | the whole file, byte for byte (since adapted: legs, pips, coverage) |
| `bars.py` | the file layout, raw reads, pip sizes, the bid/ask join and the USD conversion; the 5-minute ranges, the last-bar rule and `load_pair` were left out |
| `phase0.py` | Phase 0: the base setting's cost layers and the six neighbours on AUDUSD/USDCAD, the common scoring window and the A/B/C gate (design D7) |
| `controls.py` | `BootResult` and `bootstrap_p` only |
| `decision.py` | `holm`, `cross_pair_overlap` and `cross_timeframe_overlap` only |

At the copy (commit `84dce7b`) the kept functions were unchanged from the tag; only the module docstrings and the import lists were new. Each module has been adapted since, in the task named in its docstring, and `git log` on the file shows how.

Every change since then is made here. Nothing under `strategies/bb-mean-reversion/` is modified, and `research/statarb.py` (the discovery code) is not modified either: it is the reference for the reproduction tests (design D2).

## Modules

| Module | Role |
|---|---|
| `quality.py` | data-quality gate over the 60 bid/ask files, with the known-defect exceptions, and the coverage check of the confirmation set |
| `bars.py` | raw-file lookup (exactly one file per pair, timeframe and side), pip sizes, and the USD conversion with the last-earlier-bar fallback (design D11) |
| `indicators.py` | `Params` and the window lengths, the Kalman hedge (a copy of `research/statarb.py: kalman_beta`), the rolling-regression hedge, α, σ, z and the diagnostic correlation with the discovery expressions (design D3), and the lookahead assertion |
| `core.py` | the numba event loop: the state machine of spec Section 3.6 with its legality check, fills and costs in one shared function, cost switches for the Phase 0 layers, modes RULE and TRACE (design D4, D5) |
| `swaps.py` | swap tables as per-leg, per-side cumulative pips, the per-bar rollover index (design D5) and the coverage check |
| `controls.py` | the seeds (design D9), the H1 bootstrap, run R with its pilot calibration and parallel replays, run D, and the H2 joint month bootstrap |
| `freeze_check.py` | the spec's frozen-parameter table against the engine's constants (task 8.2) |
| `study.py` | the full-study driver: refuses a dirty or untagged tree, runs F, S, R, D, H1 and H2 on the 12 cells and the development pair, the verdict table, the study verdict and the diagnostics |
| `timing.py` | the run R / run D timing on the development pair and the projection of the frozen run (task 6.4) |
| `decision.py` | Holm over 12, the cell verdicts and robustness labels, H2 support, the study verdict with the replication trigger, the pooled per-timeframe means, and the cross-pair and cross-timeframe overlap |
| `account.py` | the reporting-only USD account: units with flooring, the 20x cap, conversion, equity, drawdown, turnover, hedge-ratio error (design D6) |
| `diagnostics.py` | every spec Section 10 diagnostic per cell and run, each a value or a stated reason, plus the cross-cell overlaps |
| `run.py` | the run driver's data access: the guard that keeps the confirmation pairs blind until `statarb-freeze` (design D8), the pair frame, the conversion of each leg, the run inputs (`prepare`), and the per-run driver for runs F and S with its trades and manifest (`run_cell`, design D10) |
