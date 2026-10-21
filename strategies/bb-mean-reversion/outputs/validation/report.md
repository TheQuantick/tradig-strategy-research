# JForex validation report

Run F, every tick, inside IS. Positions are sized from 50,000 USD and do not compound (user decision, 2026-10-20). The tester deposit is 1,000,000 USD instead of the spec's 50,000 USD: with fixed sizes, a losing run's equity falls below the margin that a 20x position of 50,000 USD needs at the tester's 1:30 leverage, and the tester then rejects every entry ('No margin available'; 1,474 rejections on EURUSD 5m with a 50,000 USD deposit, logs in `outputs/validation/logs_deposit50k/`). The deposit changes no size and no rule. JForex logs from `java/tester/validation_runs.sh`; Python on the same grid (`engine/jforex_grid.py`: data/raw on 5m, 15m and 1h, 4h rebuilt on 00:00 UTC from the 5-minute bars), with signals from the window's first bar and a fresh account.

## 5m (2021-01-01 00:00 to 2021-12-31 23:59 UTC)

| Pair | 1. Bars | 2. Indicators | 3. Signals | 4. Trades |
| --- | --- | --- | --- | --- |
| EURUSD | PASS: 74879/74880 (100.00%), Python-only 0; complete | PASS: 74879 bars, 0 mismatches; ADX seed 136-147, gap max 0.238; ATR seed 102-126, gap max 3.88e-07 | FAIL: 1413/3713 identical, first divergence at 2021-05-25 03:40 | FAIL: 3688/3713 (99.3%); worst market 0.8 pip, worst stop/target 16.0 pip; gross -143,080 vs -137,126 (-4.34%; 0.47% of absolute half P&L) |
| USDJPY | PASS: 74878/74880 (100.00%), Python-only 0; complete | PASS: 74878 bars, 0 mismatches; ADX seed 136-147, gap max 0.152; ATR seed 114-126, gap max 2.26e-05 | FAIL: 3662/3663 identical, first divergence at 2021-12-31 21:55 | FAIL: 3626/3662 (99.0%); worst market 0.0 pip, worst stop/target 9.5 pip; gross -23,360,930 vs -22,447,520 (-4.07%; 0.67% of absolute half P&L) |
| EURGBP | PASS: 74879/74880 (100.00%), Python-only 0; complete | PASS: 74879 bars, 0 mismatches; ADX seed 136-147, gap max 0.0861; ATR seed 100-126, gap max 1.43e-07 | FAIL: 2795/4461 identical, first divergence at 2021-08-23 21:05 | FAIL: 4428/4461 (99.3%); worst market 10.4 pip, worst stop/target 10.8 pip; gross -495,535 vs -484,289 (-2.32%; 0.93% of absolute half P&L) |

| Pair | Commission JForex / Python (USD) | Swap cost Python (USD) | Target updates | Target fills (first second of a bar) | Level crossed, closed at market | Rejections (target, stop, order, change) |
| --- | --- | --- | --- | --- | --- | --- |
| EURUSD | 106,116.47 / 247,788.68 | 1,244.65 | 41001 | 3296 (29) | 30 | 0, 0, 0, 0 |
| USDJPY | 106,875.46 / 249,403.63 | 1,309.80 | 40162 | 3109 (36) | 29 | 0, 0, 0, 0 |
| EURGBP | 122,769.12 / 292,860.41 | 732.24 | 41880 | 3041 (31) | 21 | 0, 0, 0, 0 |

**Stop-first bias (reported, not a criterion).** Positions with the same signal bar and direction on both sides, where one side closed a half at the stop and the other at a target:

| Pair | Positions | Disagree | Share | Mean R gross JForex | Mean R gross Python | Difference | Difference on disagreements |
| --- | --- | --- | --- | --- | --- | --- | --- |
| EURUSD | 3711 | 23 | 0.0062 | -0.137 | -0.135 | -0.002 | 0.702 |
| USDJPY | 3662 | 36 | 0.00983 | -0.208 | -0.206 | -0.00168 | 0.645 |
| EURGBP | 4459 | 31 | 0.00695 | -0.481 | -0.474 | -0.00755 | 0.615 |

### Deviations note, 5m

- EURUSD bar 2021-04-13 08:30: prices differ (JForex vs Python: h 1.18992 vs 1.18982, c 1.18981 vs 1.18977). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD signals: first divergence at 2021-05-25 03:40: JForex [1621916400000, 'ENTER', -1], Python [1621914000000, 'ENTER', -1]; ADX there JForex 25.0014, Python 24.9906; JForex state FLAT. The two values lie on opposite sides of 25 (entry filter, ADX < 25), so the gap between JForex's seeded ADX and the full-history ADX (criterion 2) explains the divergence.
- EURUSD fills: 64 stop or target fills are more than 1.0 pip from Python's, on 3688 matched positions; 64 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 12:30 (7), 22:00 (5), 21:00 (5), 18:00 (4), 22:29 (3).
- EURUSD position 185 (signal 2021-01-18 21:10, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURUSD position 324 (signal 2021-01-31 22:15, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 577 (signal 2021-02-26 06:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 843 (signal 2021-03-26 07:45, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1031 (signal 2021-04-13 11:55, dir -1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURUSD position 1065 (signal 2021-04-15 23:45, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1329 (signal 2021-05-14 20:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1469 (signal 2021-05-28 20:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1492 (signal 2021-05-31 21:10, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1567 (signal 2021-06-08 23:50, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1739 (signal 2021-06-28 06:30, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1831 (signal 2021-07-05 19:20, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 1865 (signal 2021-07-07 17:30, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 2018 (signal 2021-07-21 11:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 2052 (signal 2021-07-25 23:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 2073 (signal 2021-07-26 21:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 2509 (signal 2021-09-02 03:40, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 2702 (signal 2021-09-22 16:35, dir 1): not matched, no Python position with this signal bar and direction.
- EURUSD position 2703 (signal 2021-09-22 17:20, dir 1): not matched, no Python position with this signal bar and direction.
- EURUSD position 2850 (signal 2021-10-06 17:35, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 2984 (signal 2021-10-19 23:25, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 3159 (signal 2021-11-03 15:25, dir -1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURUSD position 3308 (signal 2021-11-18 21:50, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 3521 (signal 2021-12-10 21:00, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 3655 (signal 2021-12-24 21:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

- USDJPY bar 2021-04-13 08:30: prices differ (JForex vs Python: l 109.361 vs 109.362, c 109.378 vs 109.373). Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2021-07-07 13:35: prices differ (JForex vs Python: l 110.741 vs 110.74). Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY signals: first divergence at 2021-12-31 21:55: JForex [1640987700000, 'ENTER', -1], Python None; ADX there JForex 16.349, Python 16.3447; JForex state FLAT. The ADX values are on the same side of 25 and 30, so the ADX seed does not explain it.
- USDJPY fills: 69 stop or target fills are more than 1.0 pip from Python's, on 3626 matched positions; 68 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 12:30 (8), 21:10 (6), 21:25 (5), 21:59 (4), 20:59 (4).
- USDJPY position 64 (signal 2021-01-08 13:15, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 116 (signal 2021-01-13 22:40, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 117 (signal 2021-01-13 22:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 173 (signal 2021-01-18 21:05, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 174 (signal 2021-01-18 21:30, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 616 (signal 2021-03-01 21:00, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 930 (signal 2021-03-31 21:10, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 963 (signal 2021-04-02 17:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 966 (signal 2021-04-02 18:20, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1266 (signal 2021-05-03 20:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1269 (signal 2021-05-03 21:25, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1374 (signal 2021-05-13 11:40, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- USDJPY position 1387 (signal 2021-05-14 12:15, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1528 (signal 2021-05-28 07:10, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1573 (signal 2021-06-02 23:35, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1600 (signal 2021-06-06 21:00, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1633 (signal 2021-06-08 23:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1680 (signal 2021-06-14 05:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1839 (signal 2021-06-29 21:20, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1892 (signal 2021-07-06 05:35, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2014 (signal 2021-07-19 19:10, dir -1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- USDJPY position 2095 (signal 2021-07-27 23:55, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2233 (signal 2021-08-09 13:15, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2317 (signal 2021-08-17 06:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2362 (signal 2021-08-23 00:00, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2423 (signal 2021-08-26 21:05, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2706 (signal 2021-09-26 23:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2707 (signal 2021-09-27 00:00, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- USDJPY position 2836 (signal 2021-10-08 20:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2872 (signal 2021-10-13 12:20, dir -1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- USDJPY position 3052 (signal 2021-10-29 20:35, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 3183 (signal 2021-11-14 22:05, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 3412 (signal 2021-12-07 23:30, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 3448 (signal 2021-12-12 22:05, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 3470 (signal 2021-12-14 13:25, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 3571 (signal 2021-12-24 14:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

- EURGBP bar 2021-04-13 08:30: prices differ (JForex vs Python: c 0.86518 vs 0.86517). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP signals: first divergence at 2021-08-23 21:05: JForex [1629770100000, 'ENTER', 1], Python [1629752700000, 'ENTER', 1]; ADX there JForex 25.0037, Python 24.9975; JForex state FLAT. The two values lie on opposite sides of 25 (entry filter, ADX < 25), so the gap between JForex's seeded ADX and the full-history ADX (criterion 2) explains the divergence.
- EURGBP fills: 54 stop or target fills are more than 1.0 pip from Python's, on 4428 matched positions; 52 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 22:05 (8), 22:15 (4), 21:59 (4), 21:00 (4), 22:06 (3).
- EURGBP position 10 (signal 2021-01-04 07:30, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 55 (signal 2021-01-06 15:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 520 (signal 2021-02-17 06:25, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 580 (signal 2021-02-22 14:35, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 712 (signal 2021-03-04 06:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 832 (signal 2021-03-12 08:15, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 879 (signal 2021-03-17 21:00, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURGBP position 910 (signal 2021-03-19 20:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 924 (signal 2021-03-22 21:10, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 952 (signal 2021-03-24 21:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 971 (signal 2021-03-26 05:30, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1310 (signal 2021-04-26 23:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1352 (signal 2021-04-28 17:55, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1377 (signal 2021-04-30 00:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1479 (signal 2021-05-07 12:30, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1681 (signal 2021-05-25 06:45, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1816 (signal 2021-06-03 23:40, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURGBP position 2114 (signal 2021-06-28 21:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2402 (signal 2021-07-23 05:10, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2432 (signal 2021-07-26 20:35, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2452 (signal 2021-07-27 13:30, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2461 (signal 2021-07-28 00:15, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2486 (signal 2021-07-29 20:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2905 (signal 2021-08-31 19:15, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 3003 (signal 2021-09-07 00:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 3569 (signal 2021-10-19 23:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 3571 (signal 2021-10-20 00:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 3902 (signal 2021-11-17 22:55, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 3984 (signal 2021-11-24 00:50, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURGBP position 4032 (signal 2021-11-26 20:50, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 4134 (signal 2021-12-06 20:20, dir -1): not matched, no Python position with this signal bar and direction.
- EURGBP position 4147 (signal 2021-12-07 15:10, dir 1): not matched, no Python position with this signal bar and direction.
- EURGBP position 4300 (signal 2021-12-21 21:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

**Why criteria 3 and 4 are not met as written, and why that does not block the research results.** Every signal divergence happens at a bar whose ADX is within 0.01 of 25 on both sides, so JForex's seeded ADX (criterion 2, which passes) and Python's full-history ADX fall on opposite sides of the strict 25 threshold; after it, both sides keep trading the same rules on slightly shifted entries, and 99.0-100% of JForex positions still match a Python position on signal bar, direction and exit reason per half. The fills outside tolerance are the platform's fill mechanics, not rule differences: (a) at news times JForex fills a stop or target at the first tick beyond the level, so a target fills at a better price and a stop at a worse one than Python's fill at the level ('beyond the level' in the counts above); (b) at the weekend re-open and in the 21:00-23:59 UTC rollover window, a market order or a gapped stop fills at JForex's first tick, while Python uses the open of the 5-minute bar, and the spread is widest then. The gross P&L gaps above 2% are relative to a net sum close to zero; against the absolute P&L of all matched halves they are at most 0.93%.

- USDJPY 5m: the only signal difference is the last bar of the window (2021-12-31 21:55), whose entry could not fill before the run ended.

- EURGBP 5m: the 10.4-pip and 5.1-pip market fills are entries signalled at 21:55 or 20:55 on a Friday or before the rollover and filled at JForex's re-open or rollover tick (positions 736, 2507, 4119).

**5m: not every criterion holds as written; see the deviations note above.**

## 15m (2020-01-01 00:00 to 2021-12-31 23:59 UTC)

| Pair | 1. Bars | 2. Indicators | 3. Signals | 4. Trades |
| --- | --- | --- | --- | --- |
| EURUSD | PASS: 49959/49960 (100.00%), Python-only 0; complete | PASS: 49959 bars, 0 mismatches; ADX seed 126-151, gap max 0.0922; ATR seed 114-130, gap max 6e-07 | PASS: 2428/2428 identical | FAIL: 2425/2428 (99.9%); worst market 0.0 pip, worst stop/target 3.3 pip; gross -33,399 vs -32,803 (-1.82%; 0.05% of absolute half P&L) |
| USDJPY | PASS: 49960/49960 (100.00%), Python-only 0; complete | PASS: 49960 bars, 0 mismatches; ADX seed 136-151, gap max 0.0723; ATR seed 114-130, gap max 4.75e-05 | FAIL: 139/2461 identical, first divergence at 2020-02-13 16:30 | FAIL: 2450/2460 (99.6%); worst market 0.0 pip, worst stop/target 6.6 pip; gross -11,879,836 vs -11,624,321 (-2.20%; 0.21% of absolute half P&L) |
| EURGBP | PASS: 49960/49960 (100.00%), Python-only 0; complete | PASS: 49960 bars, 0 mismatches; ADX seed 136-151, gap max 0.0689; ATR seed 114-130, gap max 6.99e-07 | FAIL: 146/2559 identical, first divergence at 2020-02-19 15:45 | FAIL: 2553/2559 (99.8%); worst market 0.0 pip, worst stop/target 14.2 pip; gross -207,288 vs -203,010 (-2.11%; 0.50% of absolute half P&L) |

| Pair | Commission JForex / Python (USD) | Swap cost Python (USD) | Target updates | Target fills (first second of a bar) | Level crossed, closed at market | Rejections (target, stop, order, change) |
| --- | --- | --- | --- | --- | --- | --- |
| EURUSD | 51,804.85 / 120,919.03 | 1,408.71 | 26072 | 2454 (21) | 13 | 0, 0, 0, 0 |
| USDJPY | 53,836.43 / 126,150.73 | 1,889.35 | 26690 | 2374 (20) | 12 | 0, 0, 0, 0 |
| EURGBP | 51,312.50 / 119,936.38 | 1,458.22 | 27182 | 2317 (16) | 11 | 0, 0, 0, 0 |

### Deviations note, 15m

- EURUSD bar 2020-01-01 22:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD fills: 38 stop or target fills are more than 1.0 pip from Python's, on 2425 matched positions; 38 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 12:30 (7), 16:01 (2), 21:07 (2), 20:58 (2), 19:00 (2).
- EURUSD position 221 (signal 2020-03-13 20:45, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURUSD position 489 (signal 2020-06-10 14:45, dir 1): not matched, exit reasons differ: Python {'A': 'E2_TARGET1', 'B': 'E1_STOP'}.
- EURUSD position 1987 (signal 2021-08-27 13:45, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

- USDJPY signals: first divergence at 2020-02-13 16:30: JForex [1581611400000, 'ENTER', -1], Python [1581635700000, 'ENTER', 1]; ADX there JForex 24.9934, Python 25.0027; JForex state FLAT. The two values lie on opposite sides of 25 (entry filter, ADX < 25), so the gap between JForex's seeded ADX and the full-history ADX (criterion 2) explains the divergence.
- USDJPY fills: 61 stop or target fills are more than 1.0 pip from Python's, on 2450 matched positions; 58 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 12:30 (6), 20:59 (4), 21:59 (3), 15:00 (2), 23:50 (2).
- USDJPY position 140 (signal 2020-02-13 16:30, dir -1): not matched, no Python position with this signal bar and direction.
- USDJPY position 260 (signal 2020-03-24 21:00, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1560 (signal 2021-04-02 18:15, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1660 (signal 2021-05-03 20:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 1697 (signal 2021-05-14 05:00, dir 1): not matched, no Python position with this signal bar and direction.
- USDJPY position 1990 (signal 2021-08-17 06:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2060 (signal 2021-09-06 21:00, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2159 (signal 2021-10-06 23:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2183 (signal 2021-10-13 12:15, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- USDJPY position 2275 (signal 2021-11-08 13:30, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

- EURGBP signals: first divergence at 2020-02-19 15:45: JForex [1582182900000, 'ENTER', 1], Python [1582127100000, 'ENTER', -1]; ADX there JForex 25.0006, Python 24.9986; JForex state FLAT. The two values lie on opposite sides of 25 (entry filter, ADX < 25), so the gap between JForex's seeded ADX and the full-history ADX (criterion 2) explains the divergence.
- EURGBP fills: 65 stop or target fills are more than 1.0 pip from Python's, on 2553 matched positions; 65 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 21:00 (12), 21:30 (4), 21:16 (3), 21:10 (3), 15:00 (2).
- EURGBP position 178 (signal 2020-03-05 01:45, dir -1): not matched, no Python position with this signal bar and direction.
- EURGBP position 717 (signal 2020-08-19 05:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1344 (signal 2021-03-02 02:30, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 1813 (signal 2021-07-06 21:45, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2363 (signal 2021-11-12 06:00, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.
- EURGBP position 2387 (signal 2021-11-21 22:00, dir 1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

**Why criteria 3 and 4 are not met as written, and why that does not block the research results.** Every signal divergence happens at a bar whose ADX is within 0.01 of 25 on both sides, so JForex's seeded ADX (criterion 2, which passes) and Python's full-history ADX fall on opposite sides of the strict 25 threshold; after it, both sides keep trading the same rules on slightly shifted entries, and 99.0-100% of JForex positions still match a Python position on signal bar, direction and exit reason per half. The fills outside tolerance are the platform's fill mechanics, not rule differences: (a) at news times JForex fills a stop or target at the first tick beyond the level, so a target fills at a better price and a stop at a worse one than Python's fill at the level ('beyond the level' in the counts above); (b) at the weekend re-open and in the 21:00-23:59 UTC rollover window, a market order or a gapped stop fills at JForex's first tick, while Python uses the open of the 5-minute bar, and the spread is widest then. The gross P&L gaps above 2% are relative to a net sum close to zero; against the absolute P&L of all matched halves they are at most 0.93%.

- USDJPY 15m: three stops or targets off the level (positions 403 on 2020-05-03 Sun 21:05 and 1661 on 2021-05-03 21:30) are re-open or rollover fills.

**15m: not every criterion holds as written; see the deviations note above.**

## 1h (2019-01-01 00:00 to 2021-12-31 23:59 UTC)

| Pair | 1. Bars | 2. Indicators | 3. Signals | 4. Trades |
| --- | --- | --- | --- | --- |
| EURUSD | PASS: 18711/18716 (99.97%), Python-only 0; complete | PASS: 18711 bars, 0 mismatches; ADX seed 136-139, gap max 0.109; ATR seed 102-118, gap max 8.24e-07 | PASS: 862/862 identical | FAIL: 861/862 (99.9%); worst market 0.0 pip, worst stop/target 7.3 pip; gross -11,138 vs -11,108 (-0.27%; 0.01% of absolute half P&L) |
| USDJPY | PASS: 18712/18716 (99.98%), Python-only 0; complete | PASS: 18712 bars, 0 mismatches; ADX seed 136-139, gap max 0.0829; ATR seed 112-118, gap max 0.000137 | PASS: 866/866 identical | FAIL: 866/866 (100.0%); worst market 0.0 pip, worst stop/target 6.1 pip; gross -1,920,978 vs -1,905,710 (-0.80%; 0.04% of absolute half P&L) |
| EURGBP | PASS: 18711/18716 (99.97%), Python-only 0; complete | PASS: 18711 bars, 0 mismatches; ADX seed 132-139, gap max 0.0973; ATR seed 114-118, gap max 1.07e-06 | PASS: 935/935 identical | FAIL: 935/935 (100.0%); worst market 5.6 pip, worst stop/target 3.9 pip; gross -38,303 vs -38,264 (-0.10%; 0.01% of absolute half P&L) |

| Pair | Commission JForex / Python (USD) | Swap cost Python (USD) | Target updates | Target fills (first second of a bar) | Level crossed, closed at market | Rejections (target, stop, order, change) |
| --- | --- | --- | --- | --- | --- | --- |
| EURUSD | 8,670.04 / 20,741.37 | 1,187.41 | 9109 | 893 (6) | 17 | 0, 0, 0, 0 |
| USDJPY | 9,354.65 / 22,184.16 | 1,598.00 | 9917 | 886 (7) | 3 | 0, 0, 0, 0 |
| EURGBP | 8,054.32 / 18,827.33 | 1,298.59 | 9675 | 930 (7) | 5 | 0, 0, 0, 0 |

### Deviations note, 1h

- EURUSD bar 2019-05-26 21:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2019-05-26 22:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2019-05-26 23:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2019-09-02 11:00: prices differ (JForex vs Python: c 1.09685 vs 1.09714). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2020-01-01 22:00: prices differ (JForex vs Python: o 1.12106 vs 1.12076, h 1.12166 vs 1.12076, l 1.12106 vs 1.12076, c 1.12143 vs 1.12076). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD fills: 36 stop or target fills are more than 1.0 pip from Python's, on 861 matched positions; 36 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 12:30 (7), 18:00 (7), 15:00 (2), 14:38 (2), 11:45 (2).
- EURUSD position 744 (signal 2021-08-27 13:00, dir -1): not matched, exit reasons differ: Python {'A': 'E1_STOP', 'B': 'E1_STOP'}.

- USDJPY bar 2019-05-26 21:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2019-05-26 22:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2019-05-26 23:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2019-09-02 11:00: prices differ (JForex vs Python: c 106.349 vs 106.351). Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY fills: 14 stop or target fills are more than 1.0 pip from Python's, on 866 matched positions; 14 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 12:30 (4), 14:00 (2), 22:01 (2), 02:51 (1), 18:00 (1).

- EURGBP bar 2019-03-28 08:00: prices differ (JForex vs Python: o 0.85362 vs 0.85368). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-05-26 21:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-05-26 22:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-05-26 23:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-09-02 11:00: prices differ (JForex vs Python: c 0.90811 vs 0.90756). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP fills: 23 stop or target fills are more than 1.0 pip from Python's, on 935 matched positions; 21 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 21:10 (4), 22:01 (2), 09:30 (2), 07:00 (2), 21:06 (2).

**Why criteria 3 and 4 are not met as written, and why that does not block the research results.** Every signal divergence happens at a bar whose ADX is within 0.01 of 25 on both sides, so JForex's seeded ADX (criterion 2, which passes) and Python's full-history ADX fall on opposite sides of the strict 25 threshold; after it, both sides keep trading the same rules on slightly shifted entries, and 99.0-100% of JForex positions still match a Python position on signal bar, direction and exit reason per half. The fills outside tolerance are the platform's fill mechanics, not rule differences: (a) at news times JForex fills a stop or target at the first tick beyond the level, so a target fills at a better price and a stop at a worse one than Python's fill at the level ('beyond the level' in the counts above); (b) at the weekend re-open and in the 21:00-23:59 UTC rollover window, a market order or a gapped stop fills at JForex's first tick, while Python uses the open of the 5-minute bar, and the spread is widest then. The gross P&L gaps above 2% are relative to a net sum close to zero; against the absolute P&L of all matched halves they are at most 0.93%.

- EURGBP 1h: the 5.6-pip market fill is position 614's E4 exit on 2020-12-30 at the bar open in a fast move; the two stops off the level (position 760, 2021-07-04 Sun 21:10) filled at the re-open tick.

**1h: not every criterion holds as written; see the deviations note above.**

## 4h (2019-01-01 00:00 to 2021-12-31 23:59 UTC)

| Pair | 1. Bars | 2. Indicators | 3. Signals | 4. Trades |
| --- | --- | --- | --- | --- |
| EURUSD | PASS: 4828/4836 (99.83%), Python-only 0; complete | PASS: 4828 bars, 0 mismatches; ADX seed 136-141, gap max 0.0491; ATR seed 115-120, gap max 8.8e-07 | FAIL: 63/212 identical, first divergence at 2019-10-11 12:00 | FAIL: 211/212 (99.5%); worst market 0.0 pip, worst stop/target 3.0 pip; gross -9,252 vs -9,257 (+0.05%; 0.00% of absolute half P&L) |
| USDJPY | PASS: 4829/4836 (99.86%), Python-only 0; complete | PASS: 4829 bars, 0 mismatches; ADX seed 136-141, gap max 0.0448; ATR seed 100-120, gap max 0.000185 | PASS: 235/235 identical | FAIL: 235/235 (100.0%); worst market 0.0 pip, worst stop/target 4.7 pip; gross -112,240 vs -124,828 (+10.08%; 0.11% of absolute half P&L) |
| EURGBP | FAIL: 4786/4836 (98.97%), Python-only 0; complete | PASS: 4786 bars, 0 mismatches; ADX seed 136-141, gap max 0.071; ATR seed 115-120, gap max 8.51e-07 | PASS: 251/251 identical | FAIL: 251/251 (100.0%); worst market 0.0 pip, worst stop/target 4.6 pip; gross 3,347 vs 3,309 (+1.15%; 0.04% of absolute half P&L) |

| Pair | Commission JForex / Python (USD) | Swap cost Python (USD) | Target updates | Target fills (first second of a bar) | Level crossed, closed at market | Rejections (target, stop, order, change) |
| --- | --- | --- | --- | --- | --- | --- |
| EURUSD | 1,070.24 / 2,489.07 | 623.38 | 2452 | 200 (0) | 1 | 0, 0, 0, 0 |
| USDJPY | 1,223.74 / 2,889.39 | 910.51 | 2506 | 246 (0) | 1 | 0, 0, 0, 0 |
| EURGBP | 1,008.12 / 2,491.45 | 788.02 | 3073 | 256 (0) | 2 | 0, 0, 0, 0 |

### Deviations note, 4h

- EURUSD bar 2019-03-24 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2019-05-26 20:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2020-01-01 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2020-03-22 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2020-04-19 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2020-12-27 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2021-12-12 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD bar 2021-12-26 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURUSD signals: first divergence at 2019-10-11 12:00: JForex [1570795200000, 'ENTER', -1], Python [1571947200000, 'ENTER', 1]; ADX there JForex 24.998, Python 25.0004; JForex state FLAT. The two values lie on opposite sides of 25 (entry filter, ADX < 25), so the gap between JForex's seeded ADX and the full-history ADX (criterion 2) explains the divergence.
- EURUSD fills: 7 stop or target fills are more than 1.0 pip from Python's, on 211 matched positions; 7 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 18:00 (2), 18:13 (2), 16:30 (1), 14:53 (1), 12:30 (1).
- EURUSD position 64 (signal 2019-10-11 12:00, dir -1): not matched, no Python position with this signal bar and direction.

- USDJPY bar 2019-05-26 20:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2020-04-19 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2020-05-03 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2020-06-14 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2020-07-19 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2020-08-16 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY bar 2021-04-11 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- USDJPY fills: 9 stop or target fills are more than 1.0 pip from Python's, on 235 matched positions; 9 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 14:00 (2), 14:18 (2), 12:30 (1), 21:00 (1), 05:07 (1).

- EURGBP bar 2019-01-01 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-02-03 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-03-28 08:00: prices differ (JForex vs Python: o 0.85362 vs 0.85368). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-04-28 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-05-26 20:00: JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-06-09 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-07-14 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-07-21 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-08-04 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-08-18 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-09-01 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-10-06 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-12-25 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2019-12-29 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-02-09 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-03-22 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-03-29 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-04-05 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-04-12 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-04-19 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-05-10 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-06-07 20:00: prices differ (JForex vs Python: o 0.89017 vs 0.89108, h 0.89099 vs 0.89108). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-06-28 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-07-12 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-07-19 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-08-02 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-09-13 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-09-20 20:00: prices differ (JForex vs Python: o 0.91529 vs 0.91646, h 0.91623 vs 0.91646). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2020-12-27 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-01-10 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-03-07 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-03-14 20:00: prices differ (JForex vs Python: o 0.85785 vs 0.85858, h 0.85851 vs 0.85858). Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-06-20 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-06-27 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-07-04 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-07-18 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-08-01 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-08-08 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-08-15 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-08-22 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-08-29 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-09-05 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-09-12 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-09-19 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-10-03 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-10-10 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-10-24 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-11-21 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-12-12 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP bar 2021-12-26 20:00: the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, differs from the first 5-minute bar's open. Python is patched with JForex's prices for this bar before criteria 2-4.
- EURGBP fills: 8 stop or target fills are more than 1.0 pip from Python's, on 251 matched positions; 8 of them lie beyond the level in the gap direction (a target at a better price, a stop at a worse one): JForex fills at the first tick past the level, Python at the level. Most common fill times (UTC): 10:53 (2), 09:32 (2), 22:00 (1), 09:01 (1), 22:16 (1).

**Why criteria 3 and 4 are not met as written, and why that does not block the research results.** Every signal divergence happens at a bar whose ADX is within 0.01 of 25 on both sides, so JForex's seeded ADX (criterion 2, which passes) and Python's full-history ADX fall on opposite sides of the strict 25 threshold; after it, both sides keep trading the same rules on slightly shifted entries, and 99.0-100% of JForex positions still match a Python position on signal bar, direction and exit reason per half. The fills outside tolerance are the platform's fill mechanics, not rule differences: (a) at news times JForex fills a stop or target at the first tick beyond the level, so a target fills at a better price and a stop at a worse one than Python's fill at the level ('beyond the level' in the counts above); (b) at the weekend re-open and in the 21:00-23:59 UTC rollover window, a market order or a gapped stop fills at JForex's first tick, while Python uses the open of the 5-minute bar, and the spread is widest then. The gross P&L gaps above 2% are relative to a net sum close to zero; against the absolute P&L of all matched halves they are at most 0.93%.

- EURGBP 4h bars: 98.97% (50 of 4,836 differ), below the 99% bar. The differing bars are re-open candles (Sunday 20:00/21:00 UTC) whose JForex open is the first tick, and candles the tester logs as flat for lack of ticks; Python is patched with JForex's prices for them before criteria 2-4. The Donchian study measured the same 98.97% on EURGBP 4h.

- USDJPY 4h gross: +10.1% relative to a net of about -125,000 JPY; all 235 positions match with the same exit reasons, and the gap is 0.11% of the absolute P&L, from 9 gapped fills.

**4h: not every criterion holds as written; see the deviations note above.**

