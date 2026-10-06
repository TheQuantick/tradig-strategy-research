### Decision

**Neither test rejects H0** (design D5, α = 0.025 each):

| Test | Positions | Mean P&L, N | SD | SE | p | 95% of resampled means |
|---|---|---|---|---|---|---|
| R1, filter on | 398 | **−0.027** | 1.047 | 0.053 | **0.7081** | [−0.125, +0.077] |
| FULL, filter on | 398 | **+0.043** | 2.992 | 0.150 | **0.4069** | [−0.227, +0.341] |

The frozen regime filter shows no edge on BTC/USD and ETH/USD over 2019-07 → 2026-09, with one Unit or with pyramiding. Together with TSR-9's four FX tests, that makes six pre-registered tests on eight instruments, none of them rejected.

### Power, pre-stated vs realised

| | Positions | SD, N | Minimum detectable mean, 80% power at α = 0.025 |
|---|---|---|---|
| R1, assumed → realised | 380 → 398 | 0.72–0.82 → 1.047 | 0.11–0.13 → **0.147 N** |
| FULL, assumed → realised | 380 → 398 | 1.70–2.02 → 2.992 | 0.27–0.32 → **0.420 N** |

Crypto positions are more dispersed in N than FX ones, so both tests were less sensitive than planned. An edge below about 0.15 N (R1) or 0.42 N (FULL) per position could have been missed.

### Descriptive tables (no p-values)

**a. Filter on minus off.**
- **R1:** the pooled mean rises from −0.068 N (2,415 positions) to −0.027 N (398), a change of +0.041 N. The filter does better on BTC/USD 4h (+0.514 N) and BTC/USD 1h (+0.034 N), and worse on ETH/USD 4h (−0.096 N) and ETH/USD 1h (−0.024 N).
- **FULL:** the pooled mean rises from −0.071 N (2,416) to +0.043 N (398), a change of +0.114 N. All of that comes from BTC/USD 4h (+1.819 N); the other three cells get worse (−0.086, −0.144 and −0.030 N).
- **USD figures** are on the scaled 1e11 USD account with every Unit capped, so only their signs carry meaning.

**b. Per measure (R1 filter-off runs), next to the FX holdouts.**

| Measure (pooled) | Crypto | FX new pairs | FX original pairs |
|---|---|---|---|
| Volatility top third vs rest | −0.086 vs −0.061 N | −0.088 vs −0.027 N | −0.054 vs −0.001 N |
| With vs against the daily trend | −0.007 vs −0.132 N | −0.032 vs −0.060 N | +0.005 vs −0.037 N |
| The filter (both) vs not | −0.010 vs −0.079 N | −0.054 vs −0.044 N | −0.022 vs −0.017 N |

- **Volatility:** as on both FX sets, the high-volatility condition selects slightly worse trades.
- **Trend:** the daily-trend condition separates more on crypto than on FX.
- **The combined filter:** it separates trades for the first time (−0.010 vs −0.079 N), all of it on 4h (+0.203 N for 86 accepted vs −0.083 N for 434 rejected), and none on 1h (−0.073 vs −0.078 N).
- **Status:** these are descriptive splits of the filter-off runs, not tests.

**c. FULL vs R1 on the same trades.** All 398 filter-on positions match on entry time; 5 exit at a different time. Adding Units raised the mean from −0.027 to +0.043 N, by +0.070 N per position, entirely through BTC/USD 4h (+1.471 N per position there). By final Unit count:

| Units in FULL | Positions | R1 mean, N | FULL mean, N | Added by the adds, N |
|---|---|---|---|---|
| 1 (no add) | 223 | −0.490 | −0.490 | 0.000 |
| 2 | 80 | −0.160 | −0.840 | −0.680 |
| 3 | 41 | +0.249 | −0.781 | −1.030 |
| 4 (full pyramid) | 54 | +1.875 | +4.178 | +2.303 |

As on the FX holdouts, the adds pay only when a trade reaches four Units; 54 of the 398 positions got there.

**d. By cell and year.**
- **BTC/USD 4h is the notable cell:** with the filter on it is positive in 7 of 8 calendar years in both modes (only 2019, a half year, is negative), with totals of +22.42 N (R1) and +84.19 N (FULL) over 42 positions.
- **It depends on a few trades:** without its 5 best positions its mean is negative (−0.188 N R1, −0.493 N FULL).
- **Every crypto cell turns negative** once its 5 best positions are removed: R1 from −0.106 to −0.591 N, FULL from −0.412 to −1.204 N.

**e. Costs and adds.** Commission is 0.03–0.15% of gross absolute P&L in every run, much smaller than on FX, so costs play no part in the result. The FULL filter-on runs filled 324 adds, and the leverage cap skipped none. Across all 16 runs, 5,627 Units were capped at 100,000 coins: every entry.

**f. Context: 16 cells, filter on.** Across the 12 FX cells and the 4 crypto cells, the filter-on mean is positive in:
- **R1:** 5 of 16 cells (EUR/USD 1h, USD/JPY 4h, AUD/USD 4h, USD/CAD 4h, BTC/USD 4h);
- **FULL:** 6 of 16 cells (EUR/USD 1h and 4h, GBP/USD 4h, USD/JPY 4h, USD/CAD 4h, BTC/USD 4h).

BTC/USD 4h FULL (+2.004 N per position) is the largest of all 32 cell means. The positive cells are mostly 4h cells with 20–42 positions each.

### Reading BTC/USD 4h

BTC/USD 4h is the one place in the whole TSR-9/TSR-10 programme where the filtered trades look consistently positive over years. It is also:
- one cell of 16, chosen after seeing the results;
- 42 positions;
- negative without its 5 best trades;
- inside a pooled test that does not reject.

It is a candidate for a new pre-registered test, for example BTC/USD 4h only, on data no study has used (a later window, or another BTC venue). It is not a finding of this one.

### Which instruments have an edge? (section 5, exploratory)

Asked after the results were known, so not pre-registered. FX rows cover 2014-09 → 2020-08 and crypto rows 2019-07 → 2026-09.

**No instrument has a detectable edge, in any mode, with the filter off or on.**
- **Every edge p is 1.000 after Holm**, over the 29 instrument rows and over the 58 cells.
- **The highest instrument means** are BTC/USD FULL filter on (+0.335 N, 95% interval −0.176 to +0.903, raw p 0.115) and EUR/USD FULL filter on (+0.204 N, −0.171 to +0.665, raw p 0.181). Both turn negative without their 5 best positions (−0.254 and −0.220 N).
- **The smallest raw p of any cell** is BTC/USD 4h FULL filter on (+2.004 N, 42 positions, raw p 0.021), then BTC/USD 4h R1 filter on (+0.534 N, raw p 0.042). After Holm over 58 cells, both are 1.000.

**Two instruments lose, with the same Holm bar:**

| Instrument | Variant | Positions | Mean, N | 95% interval | Holm p (loss) |
|---|---|---|---|---|---|
| ETH/USD | R1, filter off | 1,218 | −0.096 | −0.137 to −0.053 | 0.006 |
| NZD/USD | FULL, filter on | 125 | −0.366 | −0.494 to −0.244 | 0.000 |

- **ETH/USD:** at cell level, ETH/USD 1h loses with the filter off in both modes (R1 −0.098 N, FULL −0.146 N, 955 positions each).
- **NZD/USD:** the loss sits in NZD/USD 4h with the filter on, 26 positions (R1 −0.469 N, FULL −1.040 N). That is a small cell.
- **Everything else is "no detectable edge":** an interval that includes 0 after correction, not evidence of zero.
- **Gaps and overlap:** FULL filter-off was not run on EUR/USD, USD/JPY and GBP/USD. Filter-on positions are a subset of filter-off ones, so the off and on rows are not independent.

### The base signal

With the filter off, the squeeze-breakout entry made −0.068 N per position with one Unit (2,415 positions) and −0.071 N with pyramiding (2,416) on crypto over 2019–2026. As on FX, the base signal has no edge.

### Disclosures (design D5, task 6.3)

- **The filter was found on FX only:** on 2020–2026 TSR-3 benchmark trades, six FX pairs. No crypto data shaped it.
- **Own α family:** the two tests are corrected only against each other (α = 0.025 each). The FX tests are not counted, because no crypto data had been tested.
- **A separate strategy:** the tests run on `BbTurtleBreakoutCrypto`, a port of the FX strategy at `876bbe1`. On EUR/USD 4h it reproduces the FX strategy's logs exactly, in R1 and FULL, on the final build `858f6b5`. The FX strategy was not modified.
- **Window:** 2019-07-01 → 2026-09-22, the 7-day era only. Dukascopy's BTC/USD and ETH/USD feeds traded on weekdays only until December 2018 and every day from 2019-01-05/06; the window starts at the first month ≥ 150 days after that switch.
- **Scaled and capped account:** the JForex tester accepts crypto orders of 1,000–100,000 coins only (one unit = one coin). So the account is 1e11 USD and every Unit is capped at 100,000 coins: positions are a fixed size, not 1% risk. P&L in N divides by each position's size, so the tests are unaffected; USD figures are not comparable with FX.
- **Execution:** headless, 16 runs. Rows 2 and 7 were restarted by the watchdog after lost data connections, and both completed runs passed every check. No position is open at the end of any run.

### What this cannot say

- One window (7¼ years), two instruments, 4h and 1h, middle-band exit, on one venue's CFD data in a backtest without market impact.
- Not rejecting H0 is not proof of no edge: an edge below 0.15 N (R1) or 0.42 N (FULL) per position could exist undetected. The BTC/USD 4h pattern is exactly the kind of effect this design can describe but not confirm.
