*Written 2026-10-02 from the tables above (27 PASS runs, config hash in section 0). If the
PASS set changes, re-check these statements against the regenerated tables.*

**1. Five of 27 runs are profitable, all on USD/JPY 4h and 1h, and none of them is evidence of an edge.**

- **USD/JPY 1h** is profitable in all three modes: R0 +3,647, R1 +8,541 and R2 +2,642, on 612 positions.
- **USD/JPY 4h** is profitable in R1 (+538) and R2 (+340), on 135 positions. Its R0 loses −836.
- Four of the five turn negative when their five best positions are removed. The exception is
  USD/JPY 1h R1, which keeps +460.
- USD/JPY 4h R2's result rests on its 31 four-Unit positions (+42,080), against +340 for the run.
- The best Sharpe ratio is 0.54 (USD/JPY 1h R1), against a standard error of about 0.41 for a
  six-year sample. That is about 1.3 standard errors, and it is the best of 27 runs.
- No run changes sign when its open P&L at the end is added.

Every EUR/USD and GBP/USD run loses money, in every mode and on every timeframe.

**2. Over six years, 4h no longer stands out. The loss shrinks as the timeframe shortens, and at 1h most of it is costs.**
Summed over the nine runs of each timeframe:

| Timeframe | Positions | Net P&L (USD) | P&L before estimated costs (USD) | Costs as share of the loss |
|---|---|---|---|---|
| 1d | 254 | −62,303 | −57,434 | 8% |
| 4h | 1,287 | −51,864 | −40,994 | 21% |
| 1h | 5,985 | −46,322 | −4,807 | 90% |

Costs are commission plus the strategy's *estimated* spread. At 1h, P&L before estimated costs
is close to zero across 5,985 positions, so the host signal has about no edge there, and
costs decide the result. 1d and 4h lose money before costs too. The TSR-4 one-year window had
EUR/USD 4h and GBP/USD 4h profitable in every mode (TSR-4 findings); over six years, all six of
those runs lose.

**3. Pre-registered checks, per combination (9 combinations, m = 9).** Section 6 holds the full table.

- **(A) Sizing lowers loss dispersion:** holds in 7, falsified in 2 (USD/JPY 1d and GBP/USD 1d,
  both with an R1/R0 ratio of 1.02).
  - The R1/R0 ratio of the standard deviation of losing positions is 0.81-1.02, so the reduction is small.
  - Cov(N, z) is between −0.04 and 0.10 on every run, so the spec's mechanism for sizing to raise
    mean P&L (Cov(N, z) < 0) is absent.
  - R1 − R0 net P&L is positive in 5 combinations and negative in 4. It ranges from −1,544
    (GBP/USD 1h) to +4,894 (USD/JPY 1h).
- **(B) The summed P&L of added Units in R2 is positive:** holds only in GBP/USD 4h (+1,709),
  falsified in the other 8. The other added-Unit totals range from −13,268 (GBP/USD 1d) to −336 (USD/JPY 4h).
- **Overall, R2 net P&L beats R0:** holds in 2 (USD/JPY 4h +1,176, GBP/USD 4h +2,909) and is
  falsified in 7. R2 − R0 reaches −12,155 on GBP/USD 1d.
- **`INSUFFICIENT_DATA`:** all three 1d combinations, with 26-30 positions per run. Six years did
  not lift 1d to 30 positions in every run (design risk "1d still below 30 positions").

**4. Consistency rule (both parts, on the sign of R2 − R1).** R2 − R1 is negative in 8 of 9 combinations.

- **Adjacent timeframes:** every EUR/USD and USD/JPY cell has the same (negative) sign as its
  neighbours, so 6 of 9 cells are consistent. No GBP/USD cell is consistent, because GBP/USD 4h is
  positive (+2,122) while 1d and 1h are negative.
- **Related instrument (EUR/USD ↔ GBP/USD):** the sign agrees on 1d and 1h (both negative) and
  disagrees on 4h. USD/JPY has no related instrument, so its cells are `n/a`.
- The only positive pyramiding effect, GBP/USD 4h, fails both parts.
- The negative effect is consistent on both parts for EUR/USD 1d and 1h.

So no positive effect of pyramiding passes the consistency rule. The negative effect passes it
widely. Neither result is a Bonferroni result.

**5. How pyramiding pays when it pays.**

- In every R2 run, positions closed at 1 Unit and at 2 Units lose money in total.
- 4-Unit positions make money in every R2 run. GBP/USD 1d's are about flat (+15).
- 3-Unit positions make money only on 1h.

This is expected by construction: a position only reaches 4 Units after a favourable move of
1.5 N. On its own it is not evidence for (B). The test is the added-Unit total in (B) above,
and it is negative in 8 of 9 combinations.

**6. The 2N stop barely binds below 1d.**

| Timeframe | Exits by stop | Positions reaching 4 Units (R2) |
|---|---|---|
| 1d | 17-43% | 33-52% |
| 4h | 0.7-3.0% | 15-23% |
| 1h | 0-0.16% | 3.6-4.6% |

Below 1d, almost every position closes on the host `EXIT`. The sizing and pyramiding effects
there therefore work through position size and added Units, not through the stop. As in TSR-4,
this undercuts the spec's loss-dispersion argument for (A), which assumes losses are capped near 2N.

**What could not be determined.**

- **Significance:** the spec defines no test statistic for its Bonferroni threshold
  (0.05/9 ≈ 0.0056), so no finding is claimed to pass it.
- **1d:** every 1d combination is `INSUFFICIENT_DATA`, so its checks are descriptive only.
- **Whether USD/JPY 1h is an edge or chance:** it is one of nine combinations, on one sample,
  with no out-of-sample period.
- **Build identity per log:** the run header carries no build identifier. That all 27 runs used
  the same `.jfx` rests on the run-sheet procedure, not on the logs.
