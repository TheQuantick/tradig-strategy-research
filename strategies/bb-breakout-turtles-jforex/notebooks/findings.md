*Written 2026-09-30 from the tables above (45 PASS runs, config hash in section 0). If the
PASS set changes, re-check these statements against the regenerated tables.*

**1. Nine of 45 PASS runs are profitable, and none of them is evidence of an edge.**

- **USD/CHF 1d R0 and R1** (+725, +503): 4 positions each. Their profit comes from one
  position.
- **EUR/USD 4h and GBP/USD 4h, all three modes** (+979 to +7,314): 20 and 22 positions,
  below the spec's 30-position minimum (`INSUFFICIENT_DATA`).
- **USD/JPY 5m R2** (+4,057 on 1,101 positions): the only profitable run with enough
  positions. Its R1 is not PASS, and its R0 on the same signals lost −6,301.

Every profitable run turns negative when its five best positions are removed, and seven
of the nine are already negative without their single best position. The best Sharpe
ratio is 1.11 against a standard error of about 1.0 for a one-year sample, so no run's
Sharpe is distinguishable from zero.

**2. The loss grows as the timeframe shortens, and at 5m and 15m most of it is costs.**
Summed over PASS runs, net P&L is:

| Timeframe | Net P&L (USD) | Costs as share of the loss |
|---|---|---|
| 4h | +10,063 | profitable |
| 1d | −8,045 | 7% |
| 1h | −20,509 | 58% |
| 15m | −68,630 | 67% |
| 5m | −112,965 | 94% |

Costs are commission plus the strategy's *estimated* spread. At 5m, P&L before estimated
costs is about −6,351 across 11,403 positions. The host signal there is close to zero
edge, and costs of about 9 USD per position decide the result. 4h is the only timeframe
that is positive before and after costs, and each of its combinations has fewer than
30 positions.

**3. Pre-registered checks, per combination with PASS runs only (20 combinations, m = 20).**

- **(A) Sizing lowers loss dispersion:** holds in 9 combinations, falsified in 5, `n/a` in 6.
  - The R1/R0 ratio of loss standard deviation is 0.93-1.11 everywhere except USD/CHF 1d
    (0.51, which rests on 4 positions).
  - All five falsifications are EUR/USD 1h and USD/CHF 4h, 1h, 15m and 5m.
  - Cov(N, z) is close to zero on every R1 run, so the spec's mechanism for sizing to
    raise mean P&L (Cov(N, z) < 0) is absent.
  - R1 − R0 net P&L is mixed in sign.
- **(B) The summed P&L of added Units in R2 is positive:** holds in 6 (EUR/USD 4h and 5m,
  USD/JPY 5m, GBP/USD 4h, USD/CHF 15m and 5m), falsified in 8, `n/a` in 6.
- **Overall, R2 net P&L beats R0:** holds in 6, falsified in 7, `n/a` in 7. It holds in the
  same combinations as (B). At 5m and 15m, R2 beating R0 means losing less: all four such
  runs are still net negative except USD/JPY 5m.

**4. Consistency rule.** Only three combinations have R2 − R1 of the same sign as all their
known adjacent timeframes:

- USD/CHF 1d and 4h are both negative: pyramiding hurt.
- USD/CHF 5m is positive, but it has only one known neighbour (15m), and both lose money
  overall.

No positive pyramiding effect passes the consistency rule on a profitable combination. No
Bonferroni test was run (see open item 6).

**5. How pyramiding pays when it pays.**

- In every R2 run, positions closed at 1 Unit lose money in total.
- In most R2 runs, 3- and 4-Unit positions make money.

This pattern is expected by construction: a position only reaches 4 Units after a
favourable move of 1.5 N. On its own it is not evidence for (B). The test is the added-Unit
total in (B) above.

In the profitable R2 runs, a handful of 4-Unit positions carry the whole result:

| Run | 4-Unit positions | Their net P&L (USD) | Run net P&L (USD) |
|---|---|---|---|
| EUR/USD 4h R2 | 5 | +10,721 | +7,314 |
| GBP/USD 4h R2 | 3 | +10,182 | +5,206 |
| USD/JPY 5m R2 | 7 | +15,664 | +4,057 |

**6. The 2N stop never binds below 1d.** Every position in every PASS run on 4h, 1h, 15m and
5m closed on the host `EXIT` (0% stop exits, figure "Exit reason by run"). On 1d, stops close
25-75% of positions. Below 1d, the stop and its ratchet therefore change no exit. The sizing
and pyramiding effects there work only through position size and added Units. This matters
for (A): the spec's loss-dispersion argument assumes losses are capped near 2N, but on these
timeframes the host exit ends positions before that cap is reached.

**What could not be determined.** Some combinations are missing runs:

- EUR/USD 1d and USD/JPY 1d and 4h have no PASS run.
- GBP/USD 15m has R0 only.
- USD/JPY 1h and GBP/USD 5m have no R2.
- USD/JPY 5m has no R1.
- GBP/USD 1d has no R0.

That leaves 19 `n/a` cells in section 5 (6 for A, 6 for B, 7 overall), and the consistency
rule has gaps in its neighbours. Completing the 15 non-PASS runs fills them.
