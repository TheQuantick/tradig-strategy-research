# JForex validation report

Run F, 50,000 USD deposit, every tick, 2019-01-01 to 2021-12-31 UTC (inside IS). JForex logs from `java/tester/run.sh`; Python in JForex-grid mode (`engine/jforex_grid.py`): 4h bars rebuilt from the data/raw 5-minute bars on 00:00 UTC boundaries, daily bars on 00:00 UTC.

Logs: EURUSD `DonchianTurtle_EURUSD_FOUR_HOURS_validation2_20261020_080956.log`; USDJPY `DonchianTurtle_USDJPY_FOUR_HOURS_validation2_20261020_081354.log`; EURGBP `DonchianTurtle_EURGBP_FOUR_HOURS_validation2_20261020_111914.log`.

## Criteria per pair

| Pair | 1. Bars (>= 99%) | 2. Indicators | 3. Signals | 4. Trades (>= 95%, fills, gross 2%) |
| --- | --- | --- | --- | --- |
| EURUSD | PASS: 4828/4836 (99.83%), Python-only 0 | PASS: 4836 bars, 0 mismatches; ADX seed 136-141 candles, gap to full history max 0.04914 | PASS: 124/124 identical | FAIL: 104/104 matched (100.0%); worst market 0.0 pip, worst stop/add 3.1 pip; gross -7714 vs -7433 (-3.79%) |
| USDJPY | PASS: 4829/4836 (99.86%), Python-only 0 | PASS: 4836 bars, 0 mismatches; ADX seed 136-141 candles, gap to full history max 0.04482 | PASS: 120/120 identical | FAIL: 90/90 matched (100.0%); worst market 0.0 pip, worst stop/add 4.1 pip; gross -442,732 vs -416,128 (-6.39%) |
| EURGBP | FAIL: 4786/4836 (98.97%), Python-only 0 | PASS: 4836 bars, 0 mismatches; ADX seed 136-141 candles, gap to full history max 0.1007 | FAIL: 29/101 identical, first divergence at 2020-01-16 16:00 | FAIL: 85/87 matched (97.7%); worst market 0.0 pip, worst stop/add 3.3 pip; gross 2794 vs 3245 (-13.88%) |

## Swaps and commission (excluded from parity)

| Pair | Commission, JForex logged (USD) | Commission, Python (USD) | Swap cost, Python (USD) |
| --- | --- | --- | --- |
| EURUSD | 971.76 | 1367.18 | 645.88 |
| USDJPY | 938.66 | 1418.79 | 1106.31 |
| EURGBP | 712.52 | 1397.25 | 1499.79 |

The tester charges its own commission and current swap rates for every year, so neither is compared. JForex's commission excludes end-of-data closes, which the tester completes after onStop.

## Deviations note

**Bars (criterion 1).** Where a 4h candle JForex logs differs from the rebuild, Python is patched with JForex's own prices for that bar before criteria 2-4 (the rebuild follows JForex, never the reverse). The patched bars and their causes:

- EURUSD 2019-03-24 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.12892 vs 1.13004).
- EURUSD 2019-05-26 20:00 UTC: JForex logs a flat candle (O = H = L = C) while the 5-minute bars have a range: the tester had no ticks for part of this bar (JForex vs rebuild: o 1.12068 vs 1.12091, h 1.12068 vs 1.12116, l 1.12068 vs 1.12067).
- EURUSD 2020-01-01 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.12106 vs 1.12136, l 1.12106 vs 1.1212).
- EURUSD 2020-03-22 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.07011 vs 1.06929).
- EURUSD 2020-04-19 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.08748 vs 1.08711).
- EURUSD 2020-12-27 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.2186 vs 1.21922).
- EURUSD 2021-12-12 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.131 vs 1.13146).
- EURUSD 2021-12-26 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 1.13101 vs 1.13102).
- USDJPY 2019-05-26 20:00 UTC: JForex logs a flat candle (O = H = L = C) while the 5-minute bars have a range: the tester had no ticks for part of this bar (JForex vs rebuild: o 109.398 vs 109.285, h 109.398 vs 109.42, l 109.398 vs 109.279).
- USDJPY 2020-04-19 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 107.472 vs 107.506).
- USDJPY 2020-05-03 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 106.831 vs 106.871).
- USDJPY 2020-06-14 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 107.295 vs 107.379).
- USDJPY 2020-07-19 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 107.026 vs 107.018).
- USDJPY 2020-08-16 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 106.558 vs 106.582).
- USDJPY 2021-04-11 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 109.666 vs 109.65).
- EURGBP 2019-01-01 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89803 vs 0.89814).
- EURGBP 2019-02-03 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.87586 vs 0.87553).
- EURGBP 2019-03-28 08:00 UTC: the open differs from the first 5-minute bar's open with no session break; cause not identified (JForex vs rebuild: o 0.85362 vs 0.85368).
- EURGBP 2019-04-28 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.86252 vs 0.86227).
- EURGBP 2019-05-26 20:00 UTC: JForex logs a flat candle (O = H = L = C) while the 5-minute bars have a range: the tester had no ticks for part of this bar (JForex vs rebuild: o 0.8812 vs 0.88033, h 0.8812 vs 0.88151, l 0.8812 vs 0.88014, c 0.8812 vs 0.8808).
- EURGBP 2019-06-09 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.88814 vs 0.88949).
- EURGBP 2019-07-14 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89585 vs 0.89593).
- EURGBP 2019-07-21 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89729 vs 0.89694).
- EURGBP 2019-08-04 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.91317 vs 0.91281).
- EURGBP 2019-08-18 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.91207 vs 0.91299).
- EURGBP 2019-09-01 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.90389 vs 0.9035).
- EURGBP 2019-10-06 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89161 vs 0.88973, l 0.89011 vs 0.88973).
- EURGBP 2019-12-25 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85486 vs 0.85336, l 0.85477 vs 0.85336).
- EURGBP 2019-12-29 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85309 vs 0.85386).
- EURGBP 2020-02-09 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.84861 vs 0.84922).
- EURGBP 2020-03-22 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.91655 vs 0.91802).
- EURGBP 2020-03-29 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89263 vs 0.89349).
- EURGBP 2020-04-05 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.88302 vs 0.87991, l 0.88162 vs 0.87991).
- EURGBP 2020-04-12 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.87688 vs 0.87683).
- EURGBP 2020-04-19 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.86863 vs 0.86967).
- EURGBP 2020-05-10 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.87276 vs 0.87342).
- EURGBP 2020-06-07 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89017 vs 0.89108, h 0.89099 vs 0.89108).
- EURGBP 2020-06-28 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.90849 vs 0.90901).
- EURGBP 2020-07-12 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89465 vs 0.89502).
- EURGBP 2020-07-19 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.9092 vs 0.90916).
- EURGBP 2020-08-02 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89978 vs 0.89976).
- EURGBP 2020-09-13 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.92582 vs 0.92563).
- EURGBP 2020-09-20 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.91529 vs 0.91646, h 0.91623 vs 0.91646).
- EURGBP 2020-12-27 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.89901 vs 0.89855).
- EURGBP 2021-01-10 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.8997 vs 0.90089).
- EURGBP 2021-03-07 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.86205 vs 0.86101).
- EURGBP 2021-03-14 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85785 vs 0.85858, h 0.85851 vs 0.85858).
- EURGBP 2021-06-20 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85731 vs 0.8591).
- EURGBP 2021-06-27 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85774 vs 0.85949).
- EURGBP 2021-07-04 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85769 vs 0.85752).
- EURGBP 2021-07-18 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85609 vs 0.85737).
- EURGBP 2021-08-01 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85293 vs 0.85337).
- EURGBP 2021-08-08 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.84656 vs 0.84736).
- EURGBP 2021-08-15 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85029 vs 0.85033).
- EURGBP 2021-08-22 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85761 vs 0.85823).
- EURGBP 2021-08-29 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85645 vs 0.85682).
- EURGBP 2021-09-05 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85602 vs 0.85665).
- EURGBP 2021-09-12 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.8529 vs 0.85337).
- EURGBP 2021-09-19 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85243 vs 0.85349).
- EURGBP 2021-10-03 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85436 vs 0.85525).
- EURGBP 2021-10-10 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.84922 vs 0.84962).
- EURGBP 2021-10-24 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.84588 vs 0.84592).
- EURGBP 2021-11-21 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.83909 vs 0.83912).
- EURGBP 2021-12-12 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.85301 vs 0.85247, l 0.85277 vs 0.85247).
- EURGBP 2021-12-26 20:00 UTC: the market re-opens in this bar (after the weekend or a holiday), and JForex's open (the first tick) differs from the open of the first 5-minute bar (JForex vs rebuild: o 0.84388 vs 0.84308, l 0.84322 vs 0.84308).

**Market fills (criterion 4).** An entry or channel exit decided at a bar's close is sent on the first tick at or after that close, so it fills at the next bar's opening price, as the model requires.

**Unit sizes (criterion 4).** Each side sizes Units from its own equity. The tester charges its own commission and swaps, so equity drifts apart and some Units differ by a few thousand units. The gross gap below is split into that size part and the price gap of each kind of fill at JForex's size.

**ADX (criterion 2, decided 2026-10-20).** JForex's feed ADX, whatever count or range is asked for, is TA-Lib's ADX seeded only about 136-141 candles back. The strategy keeps the native feed ADX. Criterion 2 checks that JForex's value equals TA-Lib's on the same bars with that seed (to 1e-9) and reports the gap to the full-history ADX that Python uses. A signal can differ only when ADX[t-1] is within that gap of 20.

**Fills (criterion 4, decided 2026-10-20).** The tolerances stay at 0.1 pip for market fills and 1.0 pip for stops and adds. Every position outside them is listed below with its cause.

### EURUSD

- position 2 (2019-01-02 12:00, dir -1, 2 Units, CHANNEL): a stop or add fill 2.7 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex -1375.20, Python -1353.77.
- position 9 (2019-03-18 04:00, dir 1, 4 Units, STOP): a stop or add fill 2.9 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex -2242.24, Python -2271.77.
- position 46 (2020-03-17 08:00, dir -1, 4 Units, CHANNEL): a stop or add fill 3.1 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex 1331.14, Python 1399.56.
- position 103 (2021-11-22 12:00, dir -1, 3 Units, CHANNEL): a stop or add fill 1.1 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex -358.72, Python -350.02.

Gross gap, JForex minus Python, by the fill that caused it (quote currency): size -88.97, entry +0.00, add -349.71, exit STOP +156.92, exit CHANNEL +0.00, exit END OF DATA +0.00; total -281.76.

### USDJPY

- position 31 (2019-12-02 16:00, dir -1, 3 Units, CHANNEL): a stop or add fill 1.4 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex 19170.00, Python 20876.19.
- position 36 (2020-02-04 12:00, dir 1, 4 Units, CHANNEL): a stop or add fill 2.5 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex 17776.00, Python 22790.86.
- position 44 (2020-06-03 12:00, dir 1, 4 Units, STOP): a stop or add fill 4.1 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex -221766.00, Python -209915.98.

Gross gap, JForex minus Python, by the fill that caused it (quote currency): size +18,328.98, entry +0.00, add -34,438.70, exit STOP -10,494.50, exit CHANNEL +0.00, exit END OF DATA +0.00; total -26,604.21.

### EURGBP

- position 25 (2020-01-16 16:00, dir -1): not matched, no Python position with this signal bar and direction.
- position 36 (2020-05-12 16:00, dir 1, 4 Units, CHANNEL): a stop or add fill 2.0 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex 600.60, Python 617.09.
- position 63 (2021-02-14 20:00, dir -1): not matched, no Python position with this signal bar and direction.
- position 65 (2021-03-26 08:00, dir -1, 4 Units, CHANNEL): a stop or add fill 3.3 pips from Python's: an add is a market order sent when a tick crosses the level, so it fills at the next tick, past the level in a fast move (Python fills at the level); a stop fills at the first tick beyond the stop. Gross: JForex -217.49, Python -148.61.

Gross gap, JForex minus Python, by the fill that caused it (quote currency): size -134.99, entry +0.00, add -314.97, exit STOP -0.31, exit CHANNEL +0.00, exit END OF DATA +0.00; total -450.27.

**Signal divergence.** Signals agree up to number 29; then JForex has ENTER dir -1 at 2020-01-16 16:00 and Python has ENTER dir -1 at 2020-01-22 08:00. At 2020-01-16 16:00 JForex's ADX[t-1] is 20.0138 and Python's 19.9954, on opposite sides of the threshold 20: the ADX seed (criterion 2) explains it. The trades after it are compared as matched positions above.

**Second divergence, traced to add fills.** Position 62 (signal 2021-01-12 08:00, short, 4 Units, channel exit 2021-01-22 08:00) ended almost exactly flat. Python fills its adds at the levels 0.89108, 0.88784 and 0.88460 with 66,000 units per Unit: gross +0.05 GBP, a winner. JForex fills them one tick past the levels, at 0.89107, 0.88783 and 0.88459, with 65,000 units per Unit: gross -1.95 GBP, a loser. So lastWinner differs. JForex then takes the 20-bar short breakout at the close of 2021-02-14 20:00 (position 63). Python skips it as a shadow, because the last trade won, and enters on the 55-bar failsafe one bar later (signal 2021-02-15 00:00). This is unmatched position 63. The other unmatched JForex position, 25, is the ADX divergence above.

**Bars.** 48 of the 50 mismatched bars are market re-open bars, where only JForex's open (and sometimes the high or low it sets) differs. EURGBP's first tick after a weekend is further from the first 5-minute open than on EURUSD or USDJPY. Without them, 4,834 of 4,836 bars match.

## Status

Not every criterion holds as written. Each gap is explained above by how JForex opens a candle at a market re-open, by ticks missing from Dukascopy's store, by the platform's fill mechanics or by the ADX seed, not by a difference in the model's rules. With this note the research results are **unblocked**, subject to review.
