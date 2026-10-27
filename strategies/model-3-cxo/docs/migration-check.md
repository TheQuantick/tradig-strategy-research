# TOM-7 migration check

What each acceptance criterion compared, and what came out. Written as the checks are done.

## 1. Headless, migrated vs original (Java against Java)

Window: 2020-07-20 00:00 to 2020-07-31 00:00 UTC, USDJPY 1h, all ticks, real orders in the headless tester. This is a short window on purpose, to prove the copy is faithful; it is not the full 2014–2026 study window.

Run with `java/tester/ref-native.sh` (migrated) and `MW-patterns-forex/java/tester/ref-study3-native.sh` (original), JForex libs 4.9.8. Logs are in `outputs/parity/` (migrated) and `outputs/parity/original/`. Compared with `tools/compare_events.py`, which checks every `MW_EVENT` line field by field, including the decision timestamps.

| Version | Events | Trades | Result |
|---|---|---|---|
| S2-0 | 12 / 12 | 6 / 6 | identical |
| S2-0G | 10 / 10 | 4 / 4 | identical |

Caveat: one 11-day window shows that the two copies of the strategy behave the same, since the Java file is byte-identical. It says nothing new about the strategy itself.

## 2. Python pipeline, migrated vs original, and against Java

**Python against Python.** `uv run python -m analysis.study3_run check` in the new folder writes the study 3 validation files. Compared with the ones committed in `MW-patterns-forex/outputs/study3/validation/`:

- `s20_trades_15m.csv`, `s20_trades_1h.csv`, `outcomes_15m.csv`, `outcomes_1h.csv` and `gaps_1h.csv` are byte-identical (1752 S2-0 trades on 1h, 1821 counted crossovers, 1068 S2-0G trades, 684 skipped).
- `check.json` is identical up to its `java_1h` block. That block exists in the original only because a Java bars log of the older `MwStudy3Strategy` sits in the original folder; the new folder has no such log.
- The Python check against the frozen S2 run passes (`equal: true`, differences 0.0).

**Python against Java (native).** Over the same window as check 1 (2020-07-20 to 2020-07-31, S2-0), with `tools/compare_python_java.py`:

- The same six trades appear in both, in the same direction and with the same entry bar and exit bar. Entry fills differ by at most 0.2 pip (for example 107.182 vs 107.180) and stop exits by under 0.4 pip (for example 106.8655 vs 106.863), because Python fills at the bar open and the stop level while JForex fills at the first tick and at the stop order's 0.1 pip rounding. Both crossover exits match exactly (105.054, 104.788).
- Python lists one extra trade at the window start (a short opened at 2020-07-20 00:00 UTC): the Java run starts with no position, so it cannot carry it in. The last Java trade ends 104.671 on the strategy stop at the end of the window, where Python's runs on.

This is the same kind of agreement the study 3 freeze already accepted between the Python run and the Java run (`docs/deviations-s3.md`). It is a reading of the table, not an exact-equality test, because exact equality across bar and tick fills is not possible.

Not done here: the full 2014–2026 window for Java against Python. It needs a very long all-ticks run, and the migrated Java file is byte-identical to the original, so I have not run it.
