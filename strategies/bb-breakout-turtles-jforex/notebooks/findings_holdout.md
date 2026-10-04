### Decision

**H0 is not rejected.** Over the 382 positions of the 6 filter-on runs on the 2014-09-01 → 2020-08-31 holdout, the mean net P&L is **+0.0004 N per position** (SD 0.824 N, SE 0.042 N). The pre-registered one-sided bootstrap gives **p = 0.5059** (α = 0.05; 10,000 resamples stratified by cell, seed 20261002). 95% of resampled means lie in [−0.079, +0.084] N, and the one-sided 95% lower bound is −0.067 N.

Per design D5, **regime filtering for the BB squeeze-breakout signal is closed: no further feature search on this signal.**

### Power, pre-stated vs realised

The design expected about 330 filter-on positions with SD 0.63 N, so a minimum detectable mean of about +0.09 N at 80% power. The holdout gave 382 positions but a larger SD than assumed, 0.824 N, so the realised minimum detectable mean is **0.105 N**. A true edge below about 0.1 N per position could have been missed. The point estimate, however, is essentially zero, not a near-miss.

### Secondaries (descriptive, no p-values)

**a. Filter on minus filter off.** Pooled, the filter moves the mean from −0.017 N (2,460 positions) to +0.000 N (382), a difference of +0.018 N, well inside the test's own uncertainty. The filter does better in 2 of 6 cells (USD/JPY 4h +0.236 N, EUR/USD 1h +0.098 N) and worse in 4 (EUR/USD 4h −0.119, GBP/USD 1h −0.025, USD/JPY 1h −0.015, GBP/USD 4h −0.010 N). Net USD rises in 4 of 6 cells and pooled (−19,446 → −43 USD), mostly because the filter trades about 85% less, not because its trades are better.

**b. Do the two 2020–2026 rankings recur?** From the filter-off runs, where every position carries its signal's regime tag:

| Measure | 2020–2026 ranking | Holdout, pooled (2,460 positions) |
|---|---|---|
| Volatility (top third vs rest) | high better | **reversed**: −0.054 N (748) vs −0.001 N (1,712); on 4h it holds (+0.064 vs +0.008), on 1h it reverses (−0.080 vs −0.003) |
| Daily trend (with vs against) | with better | **holds**: +0.005 N (1,167) vs −0.037 N (1,293), about 1.6 standard errors apart, all on 1h (+0.000 vs −0.051); on 4h equal (+0.026 vs +0.023) |
| Both (the filter) | both better | **no difference**: −0.022 N (355) vs −0.017 N (2,105) |

The trend ranking is the only part of the explored pattern that recurs out of sample, and only on 1h; combined with volatility it adds nothing.

**c. By cell and year.** Filter-on totals by cell: EUR/USD 1h +8.55 N, USD/JPY 4h +5.74 N, EUR/USD 4h −0.86 N, GBP/USD 4h −2.22 N, USD/JPY 1h −2.64 N, GBP/USD 1h −8.42 N. In **every** cell the mean turns negative once its 5 best positions are removed (from −0.035 N, EUR/USD 1h, to −0.581 N, GBP/USD 4h). No cell is positive in every year.

**d. Costs.** Commission is 0.5–1.8% of gross absolute P&L in every run (higher on 1h), so costs do not explain the result. Spread is inside the fills and not separable.

### Context: the base signal

With the filter off, the squeeze-breakout entry made −0.017 N per position over 2,460 holdout positions: positive on EUR/USD 4h (+0.088) and USD/JPY 4h (+0.051), negative in the other 4 cells. As in 2020–2026 (TSR-3, TSR-7, TSR-8), the base signal shows no edge, so there was little for a filter to select.

### Disclosures (design D5)

- **The filter was derived on benchmark trades**, from the TSR-3 benchmark strategy over 2020–2026, not on Turtles trades. Both take the same entries (2,450 vs 2,424 trades on this grid in 2020–2026). In-sample on Turtles R1 (design D7, `findings_insample.md`), the filter helped in 3 cells and hurt in 3, with no consistent edge.
- **The base signal was studied before on most of this window** by `bb-breakout-standard` (in-sample 2015–2022). The holdout is clean for the filter and for the Turtles host, not for the signal.
- **4h bar grid.** The exploration's 4h bars start one hour later than JForex's. On the holdout the combined filter decision agrees with the exploration's on 93.5–95.4% of 4h signals and 99.6–99.8% of 1h signals (trend sign 97.7–100%), so the test is of the explored filter on the strategy's own bars.
- **Execution.** All 12 runs were headless (JForex tester engine without the GUI; the regression reproduced TSR-7 row 10 on all 146 positions, one fill off by a pipette). Rows 1 and 3 were restarted after lost data connections; each restart replayed cached data from the window start, and the completed runs passed every check. Rows 1, 3 and 7 end with one position open on 2020-08-31; open positions are not in the sample.

### What this cannot say

- One six-year holdout, three pairs, 4h and 1h, R1 only (one Unit, 2N stop, middle-band exit). Pyramiding, other exits and other instruments were not tested with the filter.
- Not rejecting H0 is not proof of no edge: an edge below about 0.1 N per position could exist undetected. At that size, on 1h and 4h, it would sit within cost and execution uncertainty, which is why the design closes the line of work here.
