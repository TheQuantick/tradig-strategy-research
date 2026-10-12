# Idea: trend following on USDJPY

Status: idea only, not part of any study. For future analysis. Raised on 2026-10-09 after the S2 report (`docs/findings-s2.md`, `notebooks/s2_report.ipynb`).

## What we saw

In the S2 study, the plain 20/50 moving-average crossover (S2-0, the yardstick, which ignores the patterns) made money on USDJPY and lost on almost every other pair.

| | 15m | 1h |
|---|---|---|
| USDJPY, cumulative net P&L 2014-2026 (% of the 100,000 USD notional) | +38.1% | +46.3% |
| USDJPY, net mean per trade | 0.0055% | 0.0264% |
| USDJPY, Sharpe | 0.371 | 0.441 |
| Other ten pairs, cumulative net P&L | −79.2% to −246.4% | −107.6% to +16.9% (only EURJPY positive) |

The net figures are after spread, commission (18 USD per million per side) and swaps. Source: the USDJPY development run (`outputs/s2/usdjpy/`) and the confirmatory run (`outputs/s2/confirmatory/`).

## Why it is not an edge yet

- **The profit is all on the long side.** On 15m, longs made +54.0% and shorts lost −16.0%. On 1h, longs made +68.3% and shorts lost −22.0%. USDJPY rose for most of 2014-2026, most of all in 2016 and in the 2021-2024 yen sell-off. A trend follower that is long during a long rally makes money even if its timing is no better than chance.
- **Carry does not explain it.** Longs earned about +9% in swaps and shorts paid about −11% to −12%, so swaps were a small net cost overall.
- **The profit is uneven over time.** On 15m it comes mostly from 2016 (+21.7%) and 2022-2025. The years 2015 and 2018-2021 lost money.
- **It is statistically weak on its own.** A Sharpe of about 0.4 over 12.75 years is roughly 1.3 to 1.6 standard errors from zero, not significant at 5%.
- **It was picked after looking at eleven pairs.** If none of them had a real edge, the best of eleven would look this good about half the time.
- **The other yen pairs do not back it up.** On 15m, EURJPY, AUDJPY and NZDJPY all lost heavily. On 1h, only EURJPY was also positive.
- **USDJPY was the development pair.** No S2 rule was tuned on it, but it was run many times while the code was built.

## The idea, stated so it can be tested

A trend-following rule on USDJPY captures the pair's trends better than simply holding it, after all costs.

Two things must be fixed before any test:

1. **The rule.** The simplest choice is the S2-0 rule exactly as frozen in `mw-s2-freeze`: 20/50 crossover on bid closes, entry at the next open, fixed 3 × ATR(14) stop, exit at the opposite crossover. No re-tuning, so the test is of what we saw and not of a new rule fitted to it.
2. **The timeframes.** Only those where the effect was seen, 15m and 1h, with a Holm correction over the two.

Whether to also test a long-only version must be decided before looking at new data, not after. A long-only rule chosen because the longs made money in 2014-2026 would be fitted to the result.

## The control that matters most

The key question is whether the rule adds anything over just holding USDJPY. So the main benchmark is not "zero" but **buy-and-hold USDJPY over the same period, with the same costs and swaps**, scaled to the same average exposure as the rule.

- If the rule's gain mostly disappears against that benchmark, the "edge" was the trend of the pair, not the timing of the rule.
- A random-direction control (same entries and exits, direction by coin flip), as in S1, tests whether the rule picks the direction better than chance.

## Data: it must be new

The 2014-2026 USDJPY data has already been seen, so it cannot confirm the idea. Options:

- **Earlier USDJPY data,** for example 2004-2013. It has different regimes: a falling USDJPY in 2007-2011 is a good test of the short side. The Dukascopy feed rate-limited this machine during S1, so the download needs planning.
- **A forward period,** for example 12 to 24 months from the freeze. This is slow but the cleanest.
- **Another broker's feed** for the same years is not new data for the price path. It only checks the cost model.

The other yen pairs could be reported as extra results. They should not be added to the verdict after the fact.

## Questions to settle before testing

- The rule: the frozen S2-0, or a long-only variant (decided before seeing new data).
- The timeframes: 15m and 1h only, or all four.
- How to scale the buy-and-hold benchmark: same average exposure, or always-in.
- The new data window and its end date, fixed in advance.
- A freeze before the first run on the new data, with a deviations log, as in S1 and S2.
- Whether to test the 1h minimum-MA-gap filter alongside it (`docs/idea-usdjpy-ma-gap-filter.md`), with its cut-off of 0.042 ATR fixed in advance.

## What to report

- Net mean per trade, Sharpe and maximum drawdown, against buy-and-hold and against random direction.
- Longs and shorts separately, and P&L per year, to show whether one regime carries the result.
- The share of P&L from swaps.
- Whether the result holds in a period where USDJPY fell. That is the strongest evidence that it is timing, not drift.
