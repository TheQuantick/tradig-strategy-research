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
