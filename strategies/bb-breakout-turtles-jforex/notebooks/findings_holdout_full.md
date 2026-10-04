### Decision

**H0 is not rejected.** Over the 382 positions of the 6 FULL filter-on runs on the 2014-09-01 → 2020-08-31 holdout, the mean net P&L is **+0.066 N per position** (in one-Unit N; SD 2.019 N, SE 0.103 N). The pre-registered one-sided bootstrap gives **p = 0.2702** (α = 0.025; 10,000 resamples stratified by cell, seed 20261002). 95% of resampled means lie in [−0.121, +0.281] N, and the one-sided 95% lower bound is −0.096 N.

Per design D3, **the regime filter stays closed for the BB squeeze-breakout signal, with or without pyramiding.** TSR-9's R1 decision (mean +0.0004 N, p = 0.5059) is unchanged.

### Power, pre-stated vs realised

The design expected about the same 382 positions as R1 and an SD of 1.48–1.94 N, so a minimum detectable mean of about 0.21–0.28 N at 80% power and α = 0.025. FULL opened exactly 382 positions; the SD came out slightly above the range, 2.019 N, so the realised minimum detectable mean is **0.289 N**. The observed +0.066 N is about a quarter of that: a pyramiding effect of this size could not have been detected on this holdout.

### FULL against R1 (descriptive, no p-values)

**Same entries.** All 382 FULL positions match an R1 position of the same cell on entry time (0 unmatched either way), and all but 2 exit at the same time; in those 2 (USD/JPY 4h, GBP/USD 4h) the moved-up stop closed the 2-Unit FULL position first. 42.4% of positions added at least one Unit (31–44% on 1h, 54–70% on 4h). All 277 adds submitted were filled, and the leverage cap skipped none (`skipLeverage` = 0 in every run).

**What the added Units contributed.** Pooled, pyramiding moves the mean from +0.0004 N (R1) to +0.066 N (FULL), a difference of +0.065 N per position. By units at exit:

| Units at exit | Positions | Mean d (FULL − R1) | Total d |
|---|---|---|---|
| 1 | 220 | −0.000 N | −0.04 N |
| 2 | 86 | −0.482 N | −41.49 N |
| 3 | 39 | −0.507 N | −19.77 N |
| 4 | 37 | +2.332 N | +86.27 N |

The 37 full pyramids gain +86.27 N from the added Units. The 125 positions that added one or two Units and then reversed to the middle band lose −61.26 N of it. That is the trend-following trade-off, and on these entries it nets only slightly positive.

**By cell.** The 4h cells are positive in FULL (EUR/USD +0.409, USD/JPY +0.616, GBP/USD +0.046 N), and so is EUR/USD 1h (+0.148 N). USD/JPY 1h (−0.100) and GBP/USD 1h (−0.057 N) are negative. Pyramiding raises the mean in 5 of 6 cells (d from +0.014 to +0.439 N) and lowers it in USD/JPY 1h (−0.069 N). In **every** cell the mean turns negative once its 5 best positions are removed (from −0.184 N, EUR/USD 1h, to −1.261 N, GBP/USD 4h). No cell is positive in every year.

**Costs.** Commission is 0.5–1.8% of gross absolute P&L in every run (higher on 1h), so costs do not explain the result. Spread is inside the fills and not separable.

### Disclosures

- **The R1 result on the same entries was known** before this test was specified. The test rule, α and decision were fixed in design D3 before any FULL holdout run, but this is a second look at the same trades, not a fresh discovery.
- **α = 0.025** because this is the second test on this holdout (Bonferroni over R1 and FULL). At the uncorrected 0.05 the decision would be the same (p = 0.2702).
- **Execution.** All 6 runs were headless. Before them, a headless FULL run reproduced the GUI R2 run (TSR-7 row 12) on all 146 positions, all 132 adds and all 132 stop moves, with one exit fill off by a pipette. Row 5 was restarted after a lost data connection and the rerun passed every check. Row 1 ends with one position open on 2020-08-31; open positions are not in the sample.
- **TSR-9's disclosures apply unchanged** (`findings_holdout.md`). The filter was derived on TSR-3 benchmark trades, not Turtles trades. The base signal was studied before on most of this window by `bb-breakout-standard`. The exploration's 4h bar grid differs from JForex's.

### What this cannot say

- One six-year holdout, three pairs, 4h and 1h, middle-band exit. Filter-off FULL runs were not made, so this does not say whether pyramiding helps the unfiltered signal.
- Not rejecting H0 is not proof of no effect: a pyramiding effect below about 0.29 N per position could exist undetected. The 4h cells' positive means rest on 77 positions and on each cell's 5 best trades, so they are not a basis for a follow-up on this window.
