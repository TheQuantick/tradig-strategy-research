# Phase 0 outcome: AUDUSD/USDCAD cost layers and neighbours

Jira: TMR-57 (subtask of TMR-52). OpenSpec change `statarb-kalman-study`, section 5. Date: 2026-10-23.

**Result: the gate passes (GO).** The confirmation run (sections 6 to 10) goes ahead with the base setting unchanged.

## What Phase 0 is for

The lead (AUDUSD/USDCAD, Kalman hedge, one-month windows) was found on data that had already been searched, with no commission and no swaps. Phase 0 is a cheap kill check on that same data, before any work on the four confirmation pairs. It asks two things:

- Does the lead still make money once commission and swaps are added?
- Do nearby settings make money too? A real effect should look like a plateau. A spike at exactly the chosen settings would point to luck.

Because the data has been seen, the gate is a set of kill rules on the sign of each result, fixed on 2026-10-22 before any neighbour was computed. It is not a significance test. Passing it does not confirm the lead; it only fails to rule it out.

## How it was scored

- Pair AUDUSD/USDCAD, Kalman hedge, run F rules, on 15m, 1h and 4h.
- Costs as in the spec (Section 6): bid/ask fills, a commission of 0.0035% of each leg's notional per fill, and swaps from the reconstructed tables.
- Seven settings: the base (H = 21 trading days, M = 8H, entry at 2 ≤ |z| < 3.5, T_max = 4H) and six neighbours, each changing one thing.
- Common scoring window: only trades whose signal bar is at or after bar 16 × 21 × bars per day (32,256 / 8,064 / 2,016 bars on 15m / 1h / 4h), the warm-up of the longest setting. Each setting runs from the start of the data.
- A setting is **positive** if its mean net P&L per trade, after all costs, is above 0 on at least 2 of the 3 timeframes.

The engine reproduced the discovery run exactly first: the base, on its full window with bid/ask only, gives 489 / 353 / 292 trades and 10.321324 / 11.010813 / 12.042995 bp, as in `outputs/kalman_horizons.csv`.

## Cost layers of the base setting

Mean net P&L per trade, in bp of leg A's notional.

| Timeframe | Window | Trades | Bid/ask only | + commission | + swaps |
| --- | --- | --- | --- | --- | --- |
| 15m | full | 489 | 10.32 | 8.81 | 6.15 |
| 15m | common | 467 | 9.40 | 7.89 | **5.25** |
| 1h | full | 353 | 11.01 | 9.49 | 5.64 |
| 1h | common | 333 | 9.36 | 7.84 | **3.96** |
| 4h | full | 292 | 12.04 | 10.52 | 5.84 |
| 4h | common | 276 | 11.42 | 9.89 | **5.18** |

Commission costs about 1.5 bp per trade on every timeframe. Swaps cost more: 2.6 bp per trade on 15m, 3.9 bp on 1h and 4.7 bp on 4h, because the slower timeframes hold positions for longer. Together they take about half of the bid/ask result.

## Neighbours, all costs, common window

Mean net P&L per trade in bp. A setting is positive when 2 of its 3 values are above 0.

| Setting | 15m | 1h | 4h | Positive |
| --- | --- | --- | --- | --- |
| **base** | 5.25 | 3.96 | 5.18 | yes |
| M = 4H | 1.95 | 0.95 | 0.78 | yes |
| M = 16H | 3.42 | 3.98 | 0.95 | yes |
| entry 1.5 | 2.37 | 2.49 | 0.80 | yes |
| entry 2.5 | 5.44 | 4.88 | 6.75 | yes |
| H = 10 days | −0.12 | 1.98 | 5.88 | yes |
| H = 30 days | 7.87 | 8.18 | 4.27 | yes |

## The gate

| Rule | Requirement | Result |
| --- | --- | --- |
| A, base | the base is positive | holds |
| B, plateau | at least 4 of 6 neighbours positive | holds (6 of 6) |
| C, no spike | each axis has a positive neighbour | holds (memory, entry, horizon) |

All three hold, so the gate passes. As pre-registered, no parameter changes, even though two neighbours (entry 2.5 and H = 30 days) score higher than the base.

## Caveats

- **This is not evidence that the edge is real.** Every number here comes from the data the lead was found on. The confirmation run on four new pairs is the test.
- **The margins are thin.** Several neighbours are only 0.8 to 2 bp above zero after costs, from about 220 to 900 trades each, and no test of significance was run. The H = 10 days neighbour is negative on 15m.
- **Swaps are now the largest cost**, and they come from reconstructed tables, not broker statements. An error in those tables would move every number here by a similar amount.
- **Both legs fill at the same bar open.** That is optimistic for a real two-order execution.

## Files

- `outputs/phase0/phase0_table.csv`: every setting, timeframe, cost layer and window, with the cost split.
- `outputs/phase0/gate.json`: the settings, the common window, the commit and the gate result.
- `outputs/phase0/trades_<setting>_<tf>.parquet`: the scored trades of each setting, all costs, common window.
- Code: `engine/phase0.py`; tests: `tests/test_phase0.py`.
