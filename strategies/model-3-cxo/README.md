# Model 3 (CXO)

The study 3 strategy on its own: a crossover of a 20-bar and a 50-bar moving average of the bid close, on USDJPY 1h, with a stop at 3 x ATR(14).

- **S2-0** takes every counted crossover.
- **S2-0G** skips a crossover whose MA gap, |SMA20 - SMA50| / ATR(14), is below 0.042.

The rules are in `docs/Mode-3-Rules.md`. The migration from `strategies/MW-patterns-forex` is tracked in Jira as TOM-7; see `docs/tom-7-migration-plan.md`. Where each copied file came from is in `PROVENANCE.md`.

## Layout

- `java/jforex/MwStudy3Native.java`: the native JForex strategy (`.jfx` and `.xml` are the JForex export and its settings).
- `java/tester/ref-native.sh`: runs it in the headless JForex tester; logs go to `outputs/native/`.
- `engine/`, `analysis/`: the Python pipeline. `uv run python -m analysis.study3_run` writes to `outputs/study3/`.
- `tests/`: `uv run pytest` from this folder.
- `data/`: USDJPY bars, swaps and rates. Only `manifest.json` is tracked; the rest is copied from `MW-patterns-forex/data`.
