## Why

S1-modified, the M/W neckline breakout traded on its own, was NO-GO on all four timeframes (`docs/findings.md`). The reference note (`docs/Merrill's M and W Patterns.html`, §9) suggests a second use for the same patterns: as a filter that helps a trend strategy choose which signals to take. `docs/directive-s2.md` asks for a GO or NO-GO on that idea, "S2, trend with pattern filter (directive-s2 v1)". The question is not whether patterns make money, but whether a 20/50 moving-average crossover does better when it only takes crossovers that a recent pattern breakout confirms.

## What Changes

- **New study code** under `strategies/MW-patterns-forex/`, next to S1's (no other strategy folder is touched):
  - a **Python S2 engine** that runs three versions of the same trend strategy on the bid/ask bars already exported for S1:
    - **S2-0**, the plain 20/50 crossover, used only as the yardstick;
    - **S2-A, "confirm"**, which takes a crossover only if a same-direction breakout happened in the 20-bar window ending on the crossover bar;
    - **S2-B, "veto"**, which skips a crossover if the most recent breakout in that window pointed the other way;
  - **S2 analysis**: the paired bootstrap against S2-0, the random-filter control, the matched momentum control, Holm across timeframes, the power statement and the extra results;
  - a **Java reference** of S2-0, S2-A and S2-B for JForex, with bars-only and tick fill modes, used only to validate the Python engine on USDJPY;
  - a report and `docs/findings-s2.md` with the verdict.
- **Pattern signals come from the frozen S1-modified engine** (tag `mw-s1-freeze`) with no code change. The breakout list is every S1 signal, one per bar.
- **Rules under test (directive-s2 v1):**
  - crossovers on bid closes, compared in integer points;
  - a crossover counts only if it points the opposite way from the previous one;
  - entry at the next open;
  - a fixed stop at 3 × ATR(14), where ATR(14) is Wilder's 14-bar average true range;
  - exit at the opposite crossover or the stop, with no take-profit and no time limit.
- **Verdict:** S2-A only, on 15m, 1h and 4h, on the ten pairs other than USDJPY, for trades entered from 2014-01-01 to 2026-09-30. A timeframe is GO only if all of these hold:
  - S2-A's net mean per trade is above 0;
  - S2-A beats S2-0 on Sharpe (p_sharpe);
  - S2-A beats random filters that take the same number of longs and shorts (p_rf).

  The two tests combine as p = max(p_sharpe, p_rf), and Holm runs across the three timeframes at α = 0.05.
- **Extra results only:** S2-B on all timeframes, and S2-0 and S2-A on 1d. Also reported: the matched momentum control, longs and shorts separately, each pair on its own, and USDJPY on its own.
- **A new freeze**, tag `mw-s2-freeze`, before any S2 run on the ten pairs.

**Non-goals:**
- Changing S1-modified in any way. Its engine, data and outputs stay as frozen.
- Re-tuning anything: the 20/50 averages, the 20-bar window, 3 × ATR(14) and the S1 detector parameters are fixed.
- A Donchian-channel yardstick, a trailing or parametric stop (`docs/idea-s2-parametric-stop.md`), or entering on the breakout with a trend filter (`docs/idea-s2c-breakout-with-trend-filter.md`).
- New data, other instruments or asset classes, live trading or sizing.
- Changes to any other folder under `strategies/`.

## Capabilities

### New Capabilities

- `s2-pattern-signals`: the breakout list taken from the frozen S1-modified engine (one entry per bar and direction, including warm-up breakouts), when a breakout becomes usable, and the assertions that guard it.
- `s2-trade-execution`: the moving averages and crossover rule (integer comparison, same-direction re-cross ignored), the filter window and the S2-0, S2-A and S2-B filters, entry, ATR and the stop, close and reverse, the study window and the end-of-data close.
- `s2-go-decision`: the confirmatory sample, the paired bootstrap against S2-0, the random-filter control, the per-timeframe p-value, Holm across 15m, 1h and 4h, the power statement, the matched momentum control and the extra results.
- `s2-reference-validation`: the Java reference for S2, the shared test vectors, the bar-by-bar match on USDJPY, the tick-fill run, and the `mw-s2-freeze` that gates the confirmatory run.

### Modified Capabilities

None. `openspec/specs/` is empty, because the S1 change has not been archived. S2 reuses S1's `market-data` rules (bars, aggregation, costs, swaps, trade return and the daily series) and S1's `swing-pattern-detection` rules as they stand, without changing them.

## Impact

- **New code**, all under `strategies/MW-patterns-forex/`:
  - S2 modules in `engine/` and `analysis/`;
  - S2 test vectors in `tests/vectors/`;
  - a Java S2 reference in `java/src/`;
  - S2 outputs, a report notebook and S2 docs (run sheet, deviations, findings).
- **Frozen S1 code is imported, never edited:** `engine/bars.py`, `costs.py`, `swaps.py`, `swings.py`, `setups.py` and `execution.py`, and `analysis/bootstrap.py`. Any bug found in them is logged as a deviation, not silently fixed.
- **Data:** the same exported 15-minute bars, swap table and checksum manifest as S1. No new export, and no tick download except for the USDJPY tick-fill check.
- **Dependencies:** none new. numpy, pandas and pyarrow are already in the root `pyproject.toml`.
- **Data honesty:** the ten pairs and dates were already used to judge S1. The pattern signals on them are therefore not fresh; the trend strategy and the filter's interaction with it are. The report says so.
