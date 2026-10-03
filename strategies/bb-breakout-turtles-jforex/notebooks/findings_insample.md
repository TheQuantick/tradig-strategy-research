### Reading (USD/JPY only, in-sample, descriptive)

**On USD/JPY, the window the filter was found on shows no sign that it selects better Turtles trades.** It looks good on 4h and bad on 1h, and the 4h result rests on two trades. These are in-sample figures for the best TSR-7/TSR-8 pair, a setting that favours the filter, and they still show nothing consistent. Nothing here is a test; the confirmatory test is the 2014–2020 holdout (design D5).

### Filter on vs off (section 2)

| Cell | Run | Positions | Mean P&L, N | Total, N | Net USD | Max drawdown, USD |
|---|---|---|---|---|---|---|
| USD/JPY 4h | TSR-7 R1 (off) | 135 | +0.013 | +1.76 | +537.53 | 5,170.49 |
| | filter on | 24 | +0.396 | +9.51 | +4,803.67 | 1,619.39 |
| USD/JPY 1h | TSR-7 R1 (off) | 612 | +0.028 | +16.92 | +8,540.95 | 7,645.59 |
| | filter on | 81 | −0.060 | −4.89 | −2,392.81 | 3,818.75 |

The filter rejects most signals: 128 of 152 on 4h and 589 of 670 on 1h. Fewer positions mean a smaller drawdown in both cells, so the drawdown figures say little about the filter's quality.

### The same trades, split by the filter's decision (section 3)

Every TSR-7 R1 position could be matched to the filter's decision on its own signal bar (0 not evaluated).

| Cell | Filter | n | Mean, N | SE | t | Mean without the 5 best |
|---|---|---|---|---|---|---|
| USD/JPY 4h | accepted | 24 | +0.396 | 0.322 | +1.23 | −0.227 |
| | rejected | 111 | −0.070 | 0.099 | −0.70 | −0.234 |
| USD/JPY 1h | accepted | 77 | −0.055 | 0.062 | −0.89 | −0.159 |
| | rejected | 535 | +0.040 | 0.022 | +1.77 | +0.011 |
| Pooled | accepted | 101 | +0.052 | 0.091 | +0.57 | −0.112 |
| | rejected | 646 | +0.021 | 0.025 | +0.83 | −0.009 |

- **4h:** the accepted mean of +0.396 N is 1.2 standard errors from zero. Without its 5 best positions it is −0.227 N, the same as the rejected group's −0.234 N.
- **4h, filter-on run:** its total is +9.51 N, and its two best trades, both longs (entered 2021-10-06, +4.59 N; 2022-03-17, +5.28 N), add up to +9.87 N. The other 22 positions lose in total. By year, the run made +4.08 N in 2021 and +5.76 N in 2022, and between −0.85 and +0.32 N in every later year.
- **1h:** the filter keeps the worse trades. Accepted positions average −0.055 N, rejected ones +0.040 N, over 612 positions. The filter-on run loses in 4 of its 6 years.
- **Pooled:** accepted +0.052 N, rejected +0.021 N. The gap is well inside one standard error of the accepted mean (0.091).

### The JForex filter matches the exploration's (section 4)

The combined pass/fail decision agrees with the exploration's definition on 668 of 670 1h signals (99.7%; median `volPct` difference 0.000, since the 1h bar grids coincide) and on 148 of 152 4h signals (97.4%). The 4h difference comes from the exploration's bars starting one hour later (design D1). The results above therefore describe the explored filter, not a different one.

### What this cannot say

- One pair, chosen first because it was the best TSR-7/TSR-8 cell. EUR/USD and GBP/USD follow in task 4A.3. An earlier regression-log split for EUR/USD 4h also went against the filter, but that is outside this notebook.
- In-sample: the filter was derived from 2020–2026 benchmark trades, so even a strong result here would not confirm it. The 2014–2020 holdout is the test, and its plan is unchanged.
- R1 only (one Unit, 2N stop, middle-band exit). P&L is in N, net of commission, with spread inside the fills.
