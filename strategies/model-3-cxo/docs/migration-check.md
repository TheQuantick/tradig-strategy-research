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

## 3. Manual GUI run, migrated vs headless and vs the original manual run

The migrated `MwStudy3Native` (S2-0G, USDJPY 1h, all ticks, 100,000 USD notional, 5 pip slippage) was run by hand in the JForex platform on 2026-10-27, in two parts:

- Part 1, `outputs/manual-run/messages/MwStudy3Native_27102026_100201.csv`, runs from 2014-01-02 to 2024-03-11 14:00. The run died there because the tick data for Monday 2024-03-11 never loaded: every hour from 00:00 was logged as a candle with no ticks. No position was open at that point.
- Part 2, `MwStudy3Native_27102026_231335.csv`, runs from 2024-03-04 to 2026-09-30 and finished normally. The strategy rebuilds its state from 2,000 candles of history, so restarting while flat loses nothing. Its only candles without ticks are the Christmas and New Year holidays.

The two parts together hold 1,753 crossovers and 1,054 trades. That is the same as the original manual run's summary (`MW-patterns-forex/outputs/study3/messages/MwStudy3Native_14102026_004419.csv`).

**Against the headless run (check 1).** Over the 2020-07-20 to 2020-07-31 window, the manual run has the same 6 crossovers, with the same moving averages, ATR, gap and decision timestamps. The first 3 trades are identical, fills and P&L included. The 4th trade is identical up to the end of the headless window, where the headless run closes it on the strategy stop. In the manual run it stays open and later exits on its stop. Both runs were made on the same day, so they use the same swap rates.

**Against the original manual run.** Compared crossover by crossover with `MW_EVENT` lines, over both parts:

| What | Result |
|---|---|
| Crossovers | 1,753 in both. Direction, "counted", take/skip and decision time agree on all of them. |
| Trades | 1,054 in both. Direction, entry time, exit time, exit reason and size agree on all of them. |
| Entry fills | Identical on 1,053. One differs by 0.1 pip. |
| Exit fills | Identical on 1,052. The other two differ by 0.5 pip (a stop on 2022-08-04, two neighbouring ticks 51 ms apart) and 0.1 pip (a crossover exit on 2026-09-28). |
| Rejected orders | The same 13 orders rejected with "System offline" at Friday 21:00. |
| Net P&L | 56,045.48 vs 57,140.96 USD, a difference of −1,095.48. |

The net P&L differs because of swaps, not the strategy:

- The tester charges today's swap rates on every past year. The two runs were made 13 days apart, on 2026-10-14 and 2026-10-27.
- The difference grows with the nights a trade is held, by about −0.45 USD per night on both longs and shorts.
- Commission accounts for +7.70 USD of it: 8 trades in 2014–15 were charged 4.30 or 5.00 instead of 3.60.

ATR, the average bar range used for the stop and the gap filter, differs very slightly on most crossovers, by at most 0.00012 yen. On 6 crossovers the gap ratio moves by up to 0.0022, from moving-average differences of about 0.0004 yen. That points to small differences in the candle data downloaded on each date. I haven't confirmed this, and the Java file is byte-identical. No take/skip decision changed: the closest affected gap to the 0.042 cutoff was 0.00009 away. The rounded stop order is the same on 1,038 of 1,054 trades.

**Against Python (S2-0G, `outputs/study3/validation/s20_trades_1h.csv`).**

- **Matching trades.** 1,052 of the 1,054 Java trades match a Python trade on entry time and direction.
- **Exit times.** 1,039 of those exit in the same hour. Exit fills differ by a median of 0.1 pip. Python fills at bar prices, JForex at ticks.
- **13 exits in a different hour:**
  - 6 are weekend crossover exits, which Java stamps at Friday 21:00 and Python at Sunday 21:00.
  - 1 is a one-hour difference on 2018-09-24.
  - 3 are stops one hour apart.
  - 3 hit the stop in Java on a tick, where Python exited later on the crossover: 2018-02-06, 2020-03-17 and 2023-04-04.
- **16 trades only in Python:**
  - 13 are the orders the tester rejected; Python enters them at the Sunday open instead.
  - 1 is the 2015-10-09 tie (deviation D-2).
  - 2 (2018-09-24 and 2019-12-26) I haven't traced. They look like the candle differences of D-3.
- **2 trades only in Java:** 2019-05-27 and 2019-05-28, both stopped out. Also not traced.
- **Gross return per trade:** Java and Python differ by about 0.003 percentage points (0.0416% vs 0.0449% in part 1, 0.1155% vs 0.1177% in part 2).

This is the same kind of agreement study 3 already accepted between Python and Java (`docs/deviations-s3.md`). The manual run is decision-for-decision identical to the original manual run, so it inherits those differences unchanged.

Caveat: the manual run is in two parts. The restart on 2024-03-04 is safe because no position was open and the strategy warms up from history, and the combined counts match the original exactly.
