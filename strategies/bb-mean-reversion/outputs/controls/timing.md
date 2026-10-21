# Run R timing test (task 8.2, 2026-10-20)

One pair (EURUSD), 100 replays per timeframe, 16 cores, timed on the IS-only run (no OOS seen before the
freeze) and scaled by the full bar count (x1.52). The JForex validation runs were using the machine at the
same time, so these numbers are slightly pessimistic.

Projection per timeframe: time for 100 replays x 1.52 x (10,000 scored + about 3 calibration rounds of 1,000
pilots) / 100 x 12 pairs.

| Timeframe | 100 replays (IS) | Projected, 12 pairs |
| --- | --- | --- |
| 5m | 2.2 s | 85.3 min |
| 15m | 0.6 s | 25.6 min |
| 1h | 0.1 s | 5.4 min |
| 4h | 0.1 s | 2.3 min |
| **All** | | **1.98 h** |

Under the 2-hour limit of design (Risks), with little margin: more calibration rounds would push it over.
The replay count stays at 10,000.
