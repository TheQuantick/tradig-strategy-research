# engine/

Python research engine for the statistical-arbitrage Kalman study (OpenSpec change `statarb-kalman-study`, spec `docs/statarb-kalman-spec.md` rev. 2).

## Where the code came from

Some modules started as copies of the BB mean-reversion study's engine (design D1). They were copied, not imported, so the BB study stays frozen and this folder stays self-contained.

- Source: `strategies/bb-mean-reversion/engine/{quality,swaps,bars,controls,decision}.py`
- Tag: `bb-mr-freeze`, commit `5283e98279bc86f30d5209b950a822093bf167fd`
- Copied on 2026-10-23 with `git show bb-mr-freeze:<path>`.

What was copied:

| Module | What it holds from the tag |
|---|---|
| `quality.py` | the whole file, byte for byte |
| `swaps.py` | the whole file, byte for byte |
| `bars.py` | the file layout, raw reads, pip sizes, the bid/ask join and the USD conversion; the 5-minute ranges, the last-bar rule and `load_pair` were left out |
| `controls.py` | `BootResult` and `bootstrap_p` only |
| `decision.py` | `holm`, `cross_pair_overlap` and `cross_timeframe_overlap` only |

The kept functions are unchanged from the tag. Only the module docstrings and the import lists are new. The BB constants that the copied code still carries (12 pairs, 48 trials, seed 20261023) are replaced when each module is adapted, in the tasks named in its docstring.

Every change since then is made here. Nothing under `strategies/bb-mean-reversion/` is modified, and `research/statarb.py` (the discovery code) is not modified either: it is the reference for the reproduction tests (design D2).

## Modules

| Module | Role |
|---|---|
| `quality.py` | data-quality gate over the bid/ask files, with the known-defect exceptions |
| `bars.py` | raw-file access, pip sizes and the USD conversion |
| `swaps.py` | rollover tables to per-rollover values and cumulative sums |
| `controls.py` | the i.i.d. bootstrap p-value |
| `decision.py` | Holm and the cross-pair and cross-timeframe overlap |
| `run.py` | the run driver's data access, with the guard that keeps the confirmation pairs blind until `statarb-freeze` (design D8) |
