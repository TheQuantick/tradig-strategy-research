### Reading (all 6 cells, in-sample, descriptive)

**On the window the filter was found on, it does not reliably select better Turtles trades.** It looks helpful in 3 cells (GBP/USD 4h and 1h, USD/JPY 4h) and harmful in 3 (EUR/USD 4h and 1h, USD/JPY 1h). Pooled over all 2,422 matched TSR-7 positions, the trades it accepts average +0.019 N and the ones it rejects −0.028 N. The gap is about one standard error, and it disappears once each group's 5 best trades are removed. In every cell, the filter-on run's result depends on its 5 best trades. This is in-sample, a setting that favours the filter, and nothing here is a test: the confirmatory test is the 2014–2020 holdout (design D5).

### Filter on vs off (section 2)

| Cell | TSR-7 R1 (off): positions, mean, total | Filter on: positions, mean, total | Signals rejected |
|---|---|---|---|
| EUR/USD 4h | 146, −0.154 N, −22.43 N | 28, −0.282 N, −7.89 N | 127 of 155 |
| EUR/USD 1h | 693, −0.031 N, −21.34 N | 95, −0.056 N, −5.36 N | 669 of 764 |
| GBP/USD 4h | 148, −0.056 N, −8.27 N | 28, +0.221 N, +6.20 N | 135 of 163 |
| GBP/USD 1h | 690, −0.026 N, −17.84 N | 106, +0.071 N, +7.51 N | 649 of 755 |
| USD/JPY 4h | 135, +0.013 N, +1.76 N | 24, +0.396 N, +9.51 N | 128 of 152 |
| USD/JPY 1h | 612, +0.028 N, +16.92 N | 81, −0.060 N, −4.89 N | 589 of 670 |

The filter rejects 82–88% of signals in every cell. With far fewer positions, drawdowns and losses shrink in every cell, so a smaller loss with the filter on (EUR/USD) mostly reflects trading less, not trading better. The mean per position is the fair comparison.

### The same trades, split by the filter's decision (section 3)

Each TSR-7 R1 position is labelled by the filter's decision on its own signal bar. 2 positions could not be labelled, because the filter-on run was in another trade at their signal.

| Cell | Accepted: n, mean, SE | Rejected: n, mean, SE | Accepted better? |
|---|---|---|---|
| EUR/USD 4h | 27, −0.298, 0.150 | 119, −0.121, 0.076 | no |
| EUR/USD 1h | 85, −0.058, 0.062 | 607, −0.027, 0.020 | no |
| GBP/USD 4h | 26, +0.243, 0.235 | 122, −0.120, 0.090 | yes |
| GBP/USD 1h | 102, +0.077, 0.070 | 587, −0.043, 0.019 | yes |
| USD/JPY 4h | 24, +0.396, 0.322 | 111, −0.070, 0.099 | yes |
| USD/JPY 1h | 77, −0.055, 0.062 | 535, +0.040, 0.022 | no |
| **Pooled** | **341, +0.019, 0.043** | **2,081, −0.028, 0.013** | gap ≈ 1 SE |

- **No accepted mean is far from zero.** The largest is USD/JPY 4h at +0.396 N, 1.2 standard errors (t = 1.23).
- **Without each group's 5 best positions, accepted and rejected look alike:** pooled −0.042 N against −0.039 N. In the three cells where the filter looks helpful, the accepted means without their top 5 are −0.220 (GBP/USD 4h), −0.041 (GBP/USD 1h) and −0.227 N (USD/JPY 4h).
- **The filter-on runs depend on a few trades.** In every cell, the filter-on run's positions other than its 5 best lose in total: from −4.26 N (GBP/USD 1h, 101 positions) to −13.33 N (EUR/USD 1h, 90 positions). In the 3 positive cells, the 5 best add +10.94, +11.77 and +13.81 N.
- **GBP/USD 1h is the strongest case for the filter:** 102 accepted positions at +0.077 N against 587 rejected at −0.043 N, and positive filter-on totals in 4 of 7 calendar years. It is one cell in six, chosen after the fact, so it is a cell to watch in the holdout, not a finding.

### The JForex filter matches the exploration's (section 4)

The combined pass/fail decision agrees with the exploration's definition on 99.2–99.7% of 1h signals (median `volPct` difference 0.000; the 1h bar grids coincide) and 94.5–97.4% of 4h signals (the exploration's 4h bars start one hour later, design D1). Trend signs agree on 98–100% of signals in every cell. The results above therefore describe the explored filter.

### What this cannot say

- In-sample: the filter was derived from 2020–2026 benchmark trades, so even a strong result here would not confirm it. The 2014–2020 holdout is the test, and its plan is unchanged.
- Six cells, one six-year window, R1 only (one Unit, 2N stop, middle-band exit). P&L is in N, net of commission, with spread inside the fills.
- USD/JPY was run first because it was the best TSR-7/TSR-8 cell; the other four cells were run without any choice between them, so the 3-for / 3-against split is not shaped by selection.
