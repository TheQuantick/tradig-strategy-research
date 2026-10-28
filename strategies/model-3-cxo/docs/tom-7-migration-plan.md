# TOM-7: Move model 3 to its own folder (strategies/model-3-cxo)

## Context

Model 3 is the study 3 strategy: a 20/50 moving-average crossover on USDJPY 1h, in two versions (S2-0 takes every crossover, S2-0G skips crossovers whose MA gap is below 0.042). The native JForex version is `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.java`. Today it lives inside the M/W patterns folder, mixed with unrelated studies. The ticket asks to give it its own folder so it is easy to find and to improve.

`strategies/model-3-cxo/` already exists and is empty. Branch `TOM-7-move-model-3-to-its-own-repo` is created.

Acceptance criteria from the ticket:
1. Headless run of the migrated strategy gives the same results as the original.
2. A Python pipeline in the new folder gives the same results as the new JForex strategy, the original JForex strategy, and the original Python pipeline.
3. A manual (GUI) run of the migrated strategy gives the same results as the migrated headless run and the original manual run.

## Decision to confirm: copy, not move

The title says "move", but the criteria compare against the "original", so the original has to keep working. Study 3 is also frozen and its tests and findings point at the old paths. I recommend we copy and leave `MW-patterns-forex` untouched. This is the same rule used for `MW-with-trend_filter` (`engine/PROVENANCE.md` records the source tag and a sha256 per verbatim file, and a test re-hashes them). If you really want the old files deleted, that is a small last step after all three criteria pass.

## What gets copied

Java (into `model-3-cxo/java/`):
- `jforex/MwStudy3Native.java`, `.xml`, `.jfx` (the strategy)
- `tester/HeadlessRunner.java`, `run.sh`, and a new `ref-native.sh` adapted from `ref-study3-native.sh` (it computes its root from its own location, so only the output folder and strategy path change)

Python (into `model-3-cxo/`), the minimum that study 3 needs:
- `engine/`: `study3.py`, `s2.py`, `bars.py`, `costs.py`, `execution.py`, `swaps.py`, `s2_daily.py`, `__init__.py`, plus whatever `s2.py` imports (to be confirmed by tracing imports, not guessed)
- `analysis/`: `study3_run.py`, `study3_ticks.py`, `study.py` (for `BAR_MS`, `END_NY`, etc.). `study3_tests.py` and its helpers (`decision`, `s2_controls`, `bootstrap`) only if we want the statistical tests in the new folder; they are not needed for the equivalence checks, so I would leave them out.
- `tests/`: `test_study3_engine.py`, `study3_state_machine.py`, `study3_vectors.py`, `vectors/study3/`
- `data/`: only the USDJPY inputs study 3 reads (bars, rates, swaps, manifest). The folder is 146 MB for all pairs, so I will check what is needed and whether it is git-tracked before copying.
- `docs/`: `Mode-3-Rules.md`, `findings-s3.md`, `deviations-s3.md`, `run-sheet-s3.md`
- `PROVENANCE.md` in the style of `MW-with-trend_filter/engine/PROVENANCE.md`, naming the source commit/tag and hashing the verbatim files. Study 3 has no freeze tag of its own that I have seen, so I will record the commit hash.

## Steps

0. **Plan saved** here, in `strategies/model-3-cxo/docs/`.
1. **Trace dependencies.** Follow imports from `study3_run.py`, `study3_ticks.py` and the engine files to get the exact file list above. Check git-tracking of `data/` and `outputs/`.
2. **Copy and wire up.** Copy the files, add `pyproject`/`pytest.ini` as in `donchian-breakout-turtles`, fix any hard-coded `MW-patterns-forex` paths, write `PROVENANCE.md` and a short README. Confirm `pytest` passes in the new folder.
3. **Criterion 1: headless parity (Java vs Java).** Run the original `ref-study3-native.sh` and the new `ref-native.sh` over the same window for both `S2_0` and `S2_0G`. Compare the trade logs line by line: entry time, direction, entry price, exit price, exit reason, P&L. The existing logs in `MW-patterns-forex/outputs/study3/native/` give a reference to start from. Needs the demo credentials in `~/.config/jforex-tester/credentials.env`. All ticks and 2014–2026 is a long run, so I would run it in the background.
4. **Criterion 2: Python parity.** Run the new Python pipeline (`study3_run.py`) and the original one on the same window and compare trades exactly. Then compare Python against the Java headless logs with `read_java` and `study3_ticks.py`. Differences caused by tick versus bar fills were already found in study 3 (see `deviations-s3.md`), so the target is "same as the existing study 3 comparison", with any gap explained, not bit-for-bit equality across Java and Python.
5. **Criterion 3: manual run.** This needs the JForex GUI, so you run it: load the migrated `MwStudy3Native.jfx` in the platform on the same window and settings, and export the result. I then compare it with the migrated headless log and with the original manual run (`docs/MwStudy3Native S2_0G · USD_JPY · 2014–2026.html`).
6. **Write-up and Jira.** Record the three comparisons in a short `docs/migration-check.md` (what was compared, window, counts, any differences and why). Move TOM-7 as the work progresses.

## Risks

- Java and Python will not match to the cent, because of tick fills, swap rates and rounding. The ticket says "same results", so I need your tolerance. I suggest: identical trade count and timestamps, prices within the tester's 0.1 pip step.
- Swaps in the tester are current-rate, not historical (known from study 1), so I must compare like with like.
- Data throttle on the Dukascopy server: copying the GUI cache, as in the trend-filter study, avoids long re-downloads.
- Criterion 3 depends on you running the GUI.

## Verification

- `pytest` green in `strategies/model-3-cxo`.
- `PROVENANCE.md` hash test passes.
- Three comparison results recorded in `docs/migration-check.md`, each with trade count and any differences.
- `git status` shows no changes under `strategies/MW-patterns-forex`.
