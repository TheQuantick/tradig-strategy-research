### Decision

**Neither test rejects H0** (design D3, α = 0.025 each):

| Test | Positions | Mean P&L, N | SD | SE | p | 95% of resampled means |
|---|---|---|---|---|---|---|
| R1, filter on (rows 7–12) | 383 | **−0.052** | 0.719 | 0.037 | **0.9263** | [−0.119, +0.020] |
| FULL, filter on (rows 19–24) | 383 | **−0.144** | 1.702 | 0.087 | **0.9434** | [−0.296, +0.036] |

Both means are below zero, so neither result is a near-miss. Per the D3 decision table, **the regime filter stays closed for the BB squeeze-breakout signal, now on six USD pairs**, with one Unit and with pyramiding.

### Power, pre-stated vs realised

| | Positions | SD, N | Minimum detectable mean, 80% power at α = 0.025 |
|---|---|---|---|
| R1, assumed → realised | 382 → 383 | 0.824 → 0.719 | 0.12 → **0.103 N** |
| FULL, assumed → realised | 382 → 383 | 2.019 → 1.702 | 0.29 → **0.243 N** |

The spread came in lower than assumed, so both tests were slightly more sensitive than planned. An edge below about 0.1 N (R1) or 0.24 N (FULL) per position could still have been missed. The estimates are negative, though, not small and positive.

### Descriptive tables (no p-values)

**a. Filter on minus off.**
- **R1:** the filter moves the pooled mean from −0.046 N (2,297 positions) to −0.052 N (383), a change of −0.007 N. It does better in 3 cells (USD/CAD 4h +0.341, AUD/USD 4h +0.133, NZD/USD 1h +0.010 N) and worse in 3 (NZD/USD 4h −0.313, USD/CAD 1h −0.053, AUD/USD 1h −0.003 N).
- **FULL:** the pooled mean goes from −0.080 N to −0.144 N, a change of −0.064 N. The filter does better only on USD/CAD 4h (+0.387 N) and worse in the other 5 cells.
- **Net USD** improves in every cell in both modes (R1 −47,264 → −9,401 USD), only because the filter trades about 83% less.

**b. Do the 2020–2026 rankings recur?** From the R1 filter-off runs (2,297 positions), next to TSR-9's original pairs:

| Measure | New pairs | Original pairs (TSR-9) |
|---|---|---|
| Volatility, top third vs rest | **reversed**: −0.088 vs −0.027 N; on 4h −0.191 vs +0.007 N | reversed pooled (−0.054 vs −0.001 N); held on 4h |
| Daily trend, with vs against | holds weakly: −0.032 vs −0.060 N (about 1 SE apart); on 4h +0.030 vs −0.149 N; on 1h no gap (−0.047 vs −0.040 N) | held weakly, on 1h only |
| Both (the filter) | **no gap**: −0.054 vs −0.044 N | no gap (−0.022 vs −0.017 N) |

On both sets of pairs, the high-volatility condition selects worse trades out of sample, and the combined filter separates nothing.

**c. FULL vs R1 on the same trades.** All 383 filter-on positions match on entry time (only 2 exit at a different time). Adding Units lowered the mean from −0.052 to −0.144 N, a change of −0.092 N per position. By final Unit count:

| Units in FULL | Positions | R1 mean, N | FULL mean, N | Added by the adds, N |
|---|---|---|---|---|
| 1 (no add) | 229 | −0.381 | −0.381 | 0.000 |
| 2 | 81 | +0.044 | −0.446 | −0.490 |
| 3 | 38 | +0.433 | −0.264 | −0.697 |
| 4 (full pyramid) | 35 | +1.345 | +2.230 | +0.886 |

Adds pay only when a trade runs to the full four Units. Positions that ended with two or three Units lost more with the adds than the first Unit made alone. That fits the shared stop moving up after each add: a reversal after one or two adds closes every Unit at the raised stop.

**d. By cell and year.** No cell is positive in every year in either mode. Every cell's mean is negative once its 5 best positions are removed: R1 from −0.081 N (NZD/USD 1h) to −0.662 N (NZD/USD 4h), FULL from −0.259 N (AUD/USD 1h) to −1.236 N (NZD/USD 4h). The two positive R1 cells (USD/CAD 4h +0.334 N, AUD/USD 4h +0.131 N, about 24 positions each) owe most of their total to 2020 (+6.19 N and +2.90 N).

**e. Costs and adds.** Commission is 0.5–2.1% of gross absolute P&L in every run, so costs do not explain the result. The FULL filter-on runs filled 262 adds; the leverage cap skipped none in any FULL run.

**f. Context: all 12 cells, filter on.** Across the original and new pairs, the filter-on mean is positive in 4 of 12 cells with R1 (EUR/USD 1h, USD/JPY 4h, AUD/USD 4h, USD/CAD 4h) and in 5 of 12 with FULL (EUR/USD 1h and 4h, GBP/USD 4h, USD/JPY 4h, USD/CAD 4h). The positive cells are mostly 4h cells with 20–29 positions each. No pooled test is drawn from this table.

### The base signal

With the filter off, the squeeze-breakout entry made −0.046 N per position with one Unit (2,297 positions) and −0.080 N with pyramiding, on the new pairs over 2014–2020. As on the original three pairs, the base signal has no edge, so there is little for a filter to select.

### Disclosures (design D3, task 5.3)

- **A replication of a closed decision.** TSR-9 had already closed regime filtering for this signal on EUR/USD, USD/JPY and GBP/USD, with R1 and with FULL. This change repeats both tests on three new pairs with the same frozen filter.
- **The filter's origin includes two of these pairs.** It was found on 2020–2026 TSR-3 benchmark trades, which included AUD/USD and USD/CAD. This holdout window (2014–2020) was not used for that.
- **The base signal was studied before** on these pairs by `bb-breakout-standard` (2015–2022), so the window is clean for the filter, not for the signal.
- **Own α family.** The two tests here are corrected only against each other (α = 0.025 each). The two earlier tests on the original pairs are not counted against this α, because the new pairs' holdout data had not been tested.
- **Execution.** All 24 runs were headless; the tick cache was seeded for 2013–2020 first, and smoke runs checked data and USD/CAD conversion. Row 2 was restarted by the watchdog after a lost data connection. Row 14 was cut off by a system crash and resumed from its start. Both completed runs passed every check. Eight runs end with one position open on 2020-08-31; open positions are not in either test.

### What this cannot say

- One six-year window, six pairs per mode, 4h and 1h, middle-band exit. Other exits, timeframes and instruments were not tested with the filter.
- Not rejecting H0 does not prove there is no edge. An edge below the realised minimum detectable means could exist undetected. The point estimates are negative in both tests, however, and on two sets of three pairs the filter has not separated better trades from worse ones.
