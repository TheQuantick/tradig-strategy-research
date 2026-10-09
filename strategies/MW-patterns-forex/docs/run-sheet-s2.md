# Run sheet: S2, trend with pattern filter (directive-s2 v1)

Record of the runs, checks and decisions of OpenSpec change `s2-trend-pattern-filter-go-nogo`, in the order they happen. Times are UTC unless stated.

## Breakouts from the frozen S1 engine (tasks 3.1, 3.2)

### 3.2 Check against the frozen S1 run, USDJPY (2026-10-09)

- **Run:** `uv run python -m analysis.s2_breakout_check`. Whole USDJPY window, up to 2026-09-30 17:00 New York. Outputs: `outputs/s2/validation/breakouts_USDJPY_<tf>.jsonl` and `breakouts_USDJPY_summary.json`.
- **Checks, all passed on 15m, 1h, 4h and 1d:**
  - the breakout list equals the frozen engine's "signal" events, one per bar;
  - zero "position_open" discards, and no bar with breakouts in both directions;
  - each breakout whose next bar opens on or after 2014-01-01 matches one trade in the frozen `outputs/usdjpy/<tf>/s1_trades.csv`, by signal bar and direction, in order.

| Timeframe | Bars | Breakouts | Long | Short | Before 2014 | Matched S1 trades |
|---|---|---|---|---|---|---|
| 15m | 330,403 | 2,047 | 1,032 | 1,015 | 77 | 1,970 |
| 1h | 82,606 | 520 | 272 | 248 | 19 | 501 |
| 4h | 20,658 | 131 | 76 | 55 | 5 | 126 |
| 1d | 3,448 | 28 | 16 | 12 | 0 | 28 |

No timeframe has a breakout on the last bar.

## Java reference (tasks 5.1, 5.2)

- **5.1 (2026-10-09):** `java/src/MwS2Reference.java` written from the S2 specs. It calls the frozen `MwS1Reference` classes for bars, θ and breakouts, unchanged. Self-check: all 15 vectors in `tests/vectors/s2/` pass (`java/tester/ref-s2.sh selfcheck tests/vectors/s2`, and at start-up in the tester).
- **5.2 TICKS mode (2026-10-09):** USDJPY 15m, week of 2019-02-03 17:00 to 2019-02-08 17:00 New York, all ticks, one tester run per version (`java/tester/run.sh strategy=MwS2Reference ... p.fillMode=TICKS p.version=<v>`). The week was chosen for its 4 S2-A trades.
  - **Orders:** S2-0 15, S2-A 4, S2-B 15. They match the reference's own BARS trades in count and direction, and every BARS stop exit is a tester stop.
  - **Fill gaps:** entry gap 0 on every order. Exit gaps are at most 0.18 pip (stop fills), and 0 on crossover and end-of-week closes.
  - **Two TICKS-only adjustments** (they don't touch BARS mode or the decision):
    1. The tester accepts stop-loss prices only in 0.1-pip steps, so the order's stop is the BARS stop rounded to the nearest 0.1 pip, at most 0.05 pip away. Both are logged (`bars_stop`, `order_stop`). Without this, 3 of the 4 S2-A orders were rejected ("Invalid price format").
    2. A trade closed at the end of data in BARS mode is closed in the window's last minute. Closing it in `onStop` logged no close price.
  - **Note:** the first attempt failed because the CSV disk (`/media/mchiuminatto/sdisk`) was not mounted. The HTTP 429 messages in the tester log are Dukascopy rate-limiting candle downloads; they are not fatal, because the week's ticks are cached.

## Validation (tasks 6.1, 6.2)

- **6.1 (2026-10-09):** BARS-mode match on USDJPY 15m, 1h and 4h, 2015-01-01 to 2020-12-31, the S1 sample. Python and Java agree on every breakout, crossover, filter decision and trade of S2-0, S2-A and S2-B. Every edge case the spec lists is in the sample, so it is not extended. Details and logs in `outputs/s2/validation/README.md`.

## Controls, statistics and the development run (tasks 7.1-7.3)

- **7.1, 7.2 (2026-10-09):** `analysis/s2_controls.py` (random filter, matched momentum control) and `analysis/s2_decision.py` (paired bootstrap, p = max(p_sharpe, p_rf), Holm over 15m, 1h and 4h, power). Tests check:
  - every random draw keeps each pair's long and short counts;
  - five random filters re-simulated from the trades with the frozen `daily_series` give the same Sharpe on USDJPY 4h;
  - the momentum tie rule, and the spec's Holm scenarios;
  - reproducibility with a fixed seed;
  - p_sharpe averages 0.5 when S2-A and S2-0 have the same distribution.
- **7.3 USDJPY, development pair (2026-10-09):** `uv run python -m analysis.s2_study usdjpy`, outputs in `outputs/s2/usdjpy/`. The pre-freeze guard refuses EURUSD. USDJPY never enters the decision.

| Timeframe | S2-0 trades | S2-A trades (share) | S2-B trades | p_sharpe | p_rf | p |
|---|---|---|---|---|---|---|
| 15m | 6,980 | 684 (9.8%) | 6,909 | 0.9490 | 0.7565 | 0.9490 |
| 1h | 1,752 | 174 (9.9%) | 1,735 | 0.4337 | 0.0975 | 0.4337 |
| 4h | 449 | 44 (9.8%) | 446 | 0.2877 | 0.3982 | 0.3982 |
| 1d | 73 | 6 (8.2%) | 71 | 0.7325 | 0.4618 | 0.7325 |
- **6.2 (2026-10-09):** TICKS mode on USDJPY 4h and 1h, 2015-2020, for each version. The tester's orders reproduce the BARS trades in count and direction: 4h 212 / 23 / 210, 1h 874 / 90 / 868 (S2-0 / S2-A / S2-B). Every BARS stop is a tester stop. Mean return gap is about −1e-5 per trade (about −0.1 pip). All non-zero gaps are stop fills, the largest 3.9 pips on 4h and 10.1 pips on 1h. Details in `outputs/s2/validation/README.md`.

## Freeze (task 8.1)

- **Date:** 2026-10-09. **End date: 2026-09-30**, the same as S1. The last bar is the one ending 2026-09-30 17:00 New York, and the bars already end there.
- **Frozen commit:** tagged `mw-s2-freeze`. It holds:
  - `docs/directive-s2.md` and the OpenSpec change `s2-trend-pattern-filter-go-nogo` (proposal, four specs, design, tasks);
  - the S2 Python code: `engine/s2.py`, `engine/s2_signals.py`, `engine/s2_daily.py`, and `analysis/s2_controls.py`, `s2_decision.py`, `s2_study.py`, `s2_validation.py`, `s2_breakout_check.py`, `s2_confirmatory.py`;
  - the frozen S1 code it imports, unchanged since `mw-s1-freeze`;
  - the Java reference `java/src/MwS2Reference.java`, the S2 test vectors (`tests/vectors/s2/`) and the tests;
  - the data manifest (all 34 entries checked against the files on disk on 2026-10-09);
  - the validation evidence (`outputs/s2/validation/`) and the USDJPY development run (`outputs/s2/usdjpy/`).
- **Seeds:** base 20261009. Timeframe k of (15m, 1h, 4h, 1d) uses base + 100k for the bootstrap, + 1 for S2-A's random filters and + 2 for S2-B's. The per-pair tests add 10 + the pair's index.
- **Before the freeze, S2 code ran on USDJPY only.** The guard in `analysis/s2_study.py` refuses any other pair until the tag exists.
- The tag's hash is recorded below after tagging, and in every output of the confirmatory run.
