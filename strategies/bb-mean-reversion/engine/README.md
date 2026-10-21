# engine/

Python research pipeline for the BB mean-reversion + ADX study (OpenSpec change `bb-mean-reversion-study`, spec `docs/bb-mean-reversion-adx-spec.md` rev. 3).

## Where the code came from

The modules here started as copies of the Donchian Turtle study's engine (design D1). They were copied, not imported, so the Donchian study stays frozen and this folder stays self-contained.

- Source: `strategies/donchian-breakout-turtles/engine/*.py` and `java/tester/{HeadlessRunner.java,run.sh}`
- Tag: `donchian-freeze`, commit `15a19cde790f397faf8561a57fd266457a16b0ca`
- Copied on 2026-10-20 with `git show donchian-freeze:<path>`, so the copy matches the frozen tag byte for byte.

Every change since then was made here. Nothing under `strategies/donchian-breakout-turtles/` is modified.

## Modules

| Module | Role |
|---|---|
| `quality.py` | data-quality gate over the 96 bid/ask files, with the known-defect exceptions |
| `bars.py` | load one pair and timeframe, join bid/ask, last-bar rule, 5-minute ranges per traded bar, USD conversion |
| `swaps.py` | rollover tables to per-rollover USD values, cumulative sums, charged per half |
| `indicators.py` | Bollinger Bands (population SD), Wilder ADX(14) and ATR(14), the lookahead assertion |
| `core.py` | numba event loop: the state machine of spec Section 3.7, two halves, modes RULE / RANDOM / FORCED |
| `run.py` | per pair and timeframe driver for runs F and U; writes logs and the manifest |
| `legality.py` | state-legality check over the transition log |
| `controls.py` | run R with the p_w calibration, the bootstrap p-value, the H2 bootstrap |
| `decision.py` | windows, Holm over 48, verdict and robustness label |
| `diagnostics.py` | spec Section 10 diagnostics plus the exit-outcome table |
| `jforex_grid.py` | 4h bars rebuilt on 00:00 UTC boundaries (validation only) |
| `validate.py` | parse the JForex log and run the parity checks |
| `study.py` | full-study driver from a clean, tagged tree |
