---
title: "AUDUSD/USDCAD Spread Mean Reversion with a Kalman Hedge Ratio"
subtitle: "How the strategy trades: logic, entry, exit, position management and risk"
date: "2026-10-30 (rev. 3)"
---

*Sources: the trades tested in `notebooks/research-2-kalman-horizons.ipynb` (Jira TMR-51), implemented in `research/statarb.py` and in the engine under `engine/`. Paths that start with `strategies/` or `data/` are relative to the repository root; all others are relative to `strategies/statistic-arbitrage/`.*

*Revision history:*

- *rev. 1 (2026-10-30): formal specification written from the notebook.*
- *rev. 2 (2026-10-30): pre-registered out-of-sample test on 2004–2014, run once: FAIL.*
- *rev. 3 (2026-10-30): rewritten as an explanation of how the strategy trades. The rules, parameters and the test record are unchanged. Section 9 keeps the pre-registered decision rule of the out-of-sample test.*

**Status: closed, do not trade.** The strategy was found in-sample on 2015–2026, after a search over 48 combinations. It then failed twice:

- on four new pairs (confirmation study, `docs/statarb-outcome.md`): 0 of 12 cells confirmed, NO-GO;
- on AUDUSD/USDCAD's own earlier history, 2004–2014 (`docs/oos-2004-2014-outcome.md`): −8.2 bp per trade after all costs on 15m, and negative even before costs.

This document records what the strategy does, so the result can be understood and nobody rebuilds it by accident.

# 1. The idea

AUDUSD and USDCAD usually move in opposite directions. When the US dollar strengthens, AUDUSD falls (it takes fewer US dollars to buy one Australian dollar) and USDCAD rises (one US dollar buys more Canadian dollars). Both pairs also share a strong commodity flavour: Australia and Canada are both resource exporters.

So a suitable mix of the two pairs, called the **spread**, cancels most of the US dollar's moves and wanders around a slowly changing level. The strategy's bet is simple:

> When the spread has moved unusually far from its recent average, it will tend to come back.

The strategy waits for such a stretch, takes the position that profits if the spread returns to its average, and closes when it does. If instead the spread keeps moving away, a stop closes the position at a fixed loss limit.

**What the spread really is.** The hedge ratio on this pair is usually about −1.2 (Section 2). With a hedge ratio of exactly −1 the spread would be $\ln \text{AUDUSD} + \ln \text{USDCAD} = \ln \text{AUDCAD}$. So in practice the strategy trades the AUD/CAD cross rate, plus a small extra position in USDCAD. Its bet is that AUDCAD, adjusted this way, mean-reverts over days to weeks.

**Family.** This is textbook pairs trading (Gatev, Goetzmann and Rouwenhorst 2006; Vidyamurthy 2004), with a Kalman-filter hedge ratio as in Chan (2013, ch. 3). Nothing in the logic is new. Only the window lengths were chosen by the search.

# 2. Building blocks

Everything is computed at the **close of each bar**, on **mid prices** (the average of bid and ask). Three things are needed: a hedge ratio, a spread, and a z-score.

## 2.1 The windows

Every window is set in calendar time, then counted in bars. One **horizon** H is one month of trading: 21 trading days.

| Timeframe | Bars per day | H (z-score window) | M = 8H (hedge memory, warm-up) | T_max = 4H (time stop) |
| --- | --- | --- | --- | --- |
| 15 minutes (primary) | 96 | 2,016 bars (1 month) | 16,128 bars (8 months) | 8,064 bars (4 months) |
| 1 hour | 24 | 504 | 4,032 | 2,016 |
| 4 hours | 6 | 126 | 1,008 | 504 |

## 2.2 Hedge ratio (beta)

The hedge ratio says how much USDCAD to trade against one unit of AUDUSD, so that the two legs offset each other's US dollar moves.

It comes from a **Kalman filter**: an estimator that keeps a running guess of the line $\ln \text{AUDUSD} = a + b \cdot \ln \text{USDCAD}$ and nudges the intercept $a$ and the slope $b$ a little at every bar. The slope is the hedge ratio, $\beta = b$.

- *Why a Kalman filter.* A rolling regression refits on a window and drops old bars all at once, so its hedge ratio jumps and, on this pair, even flipped to the wrong sign 2.5% to 5% of the time. At the one-month setting the Kalman hedge moves about 5 times less, and it never had the wrong sign here. In the notebook, the same rules with the rolling regression lost money; the smoother hedge was the only difference.
- *Memory.* The filter's noise settings make it forget old bars over about $M$ = 8 months. It starts from a least-squares fit on the first $M$ bars of data, and gives no hedge ratio before that.
- *No lookahead.* The hedge ratio used at bar $t$ is the filter's estimate *before* it sees bar $t$.

The exact filter equations are in `engine/indicators.py: kalman_beta` (a copy of `research/statarb.py: kalman_beta`). On the 15m trades, $\hat\beta$ had a median of −1.21 in 2015–2026 (90% of trades between −1.52 and −0.76) and −1.13 in 2004–2014 (between −1.66 and −0.12).

## 2.3 Spread and z-score

With $y = \ln(\text{AUDUSD mid close})$ and $x = \ln(\text{USDCAD mid close})$:

$$\Large \text{spread}_t = y_t - \beta_t\, x_t$$

The **z-score** says how many standard deviations the spread is from its average over the last month:

$$\Large z_t = \frac{\text{spread}_t - \alpha_t}{\sigma_t}$$

where $\alpha_t$ and $\sigma_t$ are the mean and standard deviation of the spread over the H bars *before* bar $t$, using today's $\beta_t$ for the whole window.

- $z = 0$: the spread is at its one-month average.
- $z = +2$: AUDUSD is expensive relative to USDCAD, by two standard deviations.
- $z = -2$: AUDUSD is cheap relative to USDCAD.

There is no correlation filter, no trend filter and no session filter. The z-score is the only signal.

# 3. Entry signal

## 3.1 When to enter

While no position is open, at the close of each bar $t$ (from bar $M$ onward):

| Condition at the close of bar t | Action | Why |
| --- | --- | --- |
| $2 \le z_t < 3.5$ | **Short the spread** | AUDUSD is rich against USDCAD; bet that it cheapens back |
| $-3.5 < z_t \le -2$ | **Long the spread** | AUDUSD is cheap against USDCAD; bet that it richens back |
| $|z_t| < 2$ | Nothing | Not stretched enough |
| $|z_t| \ge 3.5$ | Nothing | Already beyond the stop level (below) |

The last row matters. Without it, a jump straight past 3.5 would open a trade already beyond its own stop: it would stop out at once and reopen on the next bar, again and again.

## 3.2 How the entry fills

- The signal is formed at the **close** of bar $t$.
- Both legs are bought or sold **at market at the open of the next bar**, $t+1$. Buys fill at the ask, sells at the bid.
- At the signal bar the strategy **freezes** three numbers for the life of the trade: the hedge ratio $\hat\beta = \beta_t$, the mean $\hat\alpha = \alpha_t$ and the standard deviation $\hat\sigma = \sigma_t$.

## 3.3 Which legs to trade

| Position | AUDUSD (leg A) | USDCAD (leg B), with $\hat\beta < 0$ |
| --- | --- | --- |
| Long the spread | Buy 1 unit of notional | Buy $|\hat\beta|$ units |
| Short the spread | Sell 1 unit of notional | Sell $|\hat\beta|$ units |

In general leg B's side is $-s \cdot \operatorname{sign}(\hat\beta)$, where $s$ = +1 for long and −1 for short. Because $\hat\beta$ is negative on this pair, both legs always go the **same direction**. That still hedges the US dollar: buying AUDUSD sells USD, and buying USDCAD buys USD. What is left is a bet on AUD against CAD.

# 4. Exit signals

Exits are separate rules, not "the entry in reverse". They use the trade's own **frozen z-score**, recomputed at each bar close $j$ with the values frozen at entry:

$$\Large \hat z_j = \frac{y_j - \hat\alpha - \hat\beta\, x_j}{\hat\sigma}$$

So "back to zero" means back to the average the trade was opened against. The live indicators keep moving, but they never change an open trade.

At the close of each bar, starting at the close of the entry fill bar, the strategy checks these in order and takes the first that holds:

| # | Exit | Condition (long: s = +1, short: s = −1) | In plain words |
| --- | --- | --- | --- |
| 1 | **Target** | $s \cdot \hat z_j \ge 0$ | The spread is back at or past its entry-time average. Take the profit. |
| 2 | **Stop** | $s \cdot \hat z_j \le -3.5$ | The spread has moved to 3.5 standard deviations against the trade. Cut the loss. |
| 3 | **Time stop** | the trade has been open $T_{\max}$ = 4H bars (4 months) | It has neither worked nor failed. Close it anyway. |

When an exit holds at the close of bar $j$, both legs close **at market at the open of bar $j+1$**.

How often each exit fired, in-sample (2015–2026, 15m / 1h / 4h):

| Exit | Share of trades | Mean net P&L per trade |
| --- | --- | --- |
| Target | 28% / 32% / 36% | about +140 to +146 bp |
| Stop | 71% / 67% / 63% | about −47 to −75 bp |
| Time stop | under 1% | (2 trades or fewer per timeframe) |

So the strategy loses on most trades and relies on the winners being two to three times larger than the losers. A low win rate is built into the geometry: at a typical entry of $|z| = 2.5$, the target is 2.5 standard deviations away and the stop only 1. Even with no edge at all, the target would be hit first only about $1/(1 + 2.5) \approx 29\%$ of the time. The time stop almost never fires, so it matters little.

# 5. Position management

- **One position at a time**, per timeframe. No pyramiding, no adding to a winner or a loser, no partial exits.
- **No direct reversal.** A long position never flips straight to short; it closes first.
- **Re-entry.** After an exit fills at the open of bar $j+1$, a new signal can form at the close of that same bar and fill at the next open. There is no cool-down, even after a stop.
- **Nothing is adjusted during the trade.** The hedge ratio, the leg sizes, the target and the stop are fixed at entry. The hedge is not rebalanced while the trade is open.
- **Weekends and holidays.** Positions are held through them. If a weekend gap jumps past the stop, the exit fills at the first open of the new week, gap included.
- **Warm-up.** No trades during the first $M$ bars (8 months) of data, while the hedge ratio is being learned.

## 5.1 Position size

Sizes do **not** compound. Every trade uses the same reference notional, whatever the account balance.

- **Account:** 100,000 USD.
- **Leg A (AUDUSD):** about 100,000 USD of notional. Units of AUD: $u_A = 1000 \lfloor 100{,}000 / (1000 \times \text{AUDUSD mid}) \rfloor$.
- **Leg B (USDCAD):** $|\hat\beta| \times 100{,}000$ USD of notional. USD is USDCAD's base currency, so $u_B = 1000 \lfloor |\hat\beta| \times 100{,}000 / 1000 \rfloor$.
- **Rounding:** both legs are rounded **down** to 1,000 units (JForex `amount` 0.001), so the real exposure never exceeds the plan. The hedge ratio actually traded is off by about 0.003 on average because of this.
- **Leverage cap:** gross notional at most 20 times equity. With $|\hat\beta| \approx 1.3$ the gross notional is about 2.3 times equity, so the cap never binds in practice.

*Example (illustrative prices).* Long the spread at $z = -2.4$, with $\hat\beta = -1.31$, AUDUSD at 0.6600 and USDCAD at 1.3700:

- buy 151,000 AUD of AUDUSD (about 99,700 USD);
- buy 131,000 USD of USDCAD;
- gross notional about 230,700 USD, 2.3 times equity;
- the stop is $(3.5 - 2.4) = 1.1$ standard deviations away.

# 6. Risk

## 6.1 The stop is a z-score, not a price

There is no resting stop order with the broker. The stop is checked only at bar closes, and the exit is a market order at the next open. At entry the stop is $3.5 - |z|$ standard deviations away, so at most 1.5 $\hat\sigma$. The real loss is usually larger:

- the spread can keep moving between the close that crossed 3.5 and the next open;
- a weekend gap can jump well past the level.

In-sample, a stopped trade lost a median of 0.5 / 0.9 / 1.1 $\hat\sigma$ beyond the entry level on 15m / 1h / 4h, and 1.5 to 1.7 $\hat\sigma$ at the 90th percentile.

## 6.2 Size of the losses

| | In-sample 2015–2026 (15m / 1h / 4h) | Out-of-sample 2004–2014 (15m / 1h / 4h) |
| --- | --- | --- |
| Mean net P&L per trade | +6.1 / +5.6 / +5.8 bp | −8.2 / −10.6 / −13.7 bp |
| Average losing trade | −47 / −63 / −75 bp | −67 / −86 / −107 bp |
| Worst trades | — | −300 to −457 bp, all in Aug–Oct 2008 |
| Max drawdown of the 100,000 USD account | 15.9% / 10.4% / 15.5% | 46.9% / 43.7% / 47.4% |
| Time in market | 73% / 76% / 73% | 80% / 78% / 77% |

## 6.3 The risks that matter

- **Regime risk, the main one.** The strategy assumes the two currencies stay linked. When they decouple, the spread does not come back: it trends, and the strategy keeps opening new trades against the trend after each stop. In August–October 2008, when AUDUSD lost more than a third of its value, 31 trades on 15m lost 2,882 bp together. The one-month correlation of the two pairs was −0.66 in 2015–2026 but only −0.40 in 2004–2014. The strategy has no rule that detects this.
- **Cost risk.** Bid/ask, commission and swaps cost 7 to 10 bp per trade in-sample, about half of the gross edge (Section 8). A small change in spreads or financing can remove the whole edge.
- **Concentration.** In-sample, the 5 best trades made 61% (15m) to more than 100% (4h) of the total P&L. Losing a few big winners turns the result negative.
- **Leg risk.** The two legs are separate market orders. A backtest fills them at the same open; a live fill does not, and the gap between them is unmodelled risk.
- **A fading hedge.** In 2004–2014 the hedge ratio drifted close to zero at times (the smallest traded value was −0.007). Then leg B is tiny, and the trade is close to an unhedged position in AUDUSD.
- **Exposure.** About 2.3 times equity in gross notional, held 73% to 80% of the time.

# 7. A trade from start to finish

1. **Warm-up.** For the first 8 months of data the Kalman filter learns the hedge ratio. No trades.
2. **Each bar close.** Update the hedge ratio from the previous bars, compute the spread and its one-month mean and standard deviation from the previous H bars, then the z-score at this close.
3. **Signal.** The z-score closes at −2.4, inside $(-3.5, -2]$. AUDUSD is cheap against USDCAD. Freeze $\hat\alpha$, $\hat\beta$ and $\hat\sigma$.
4. **Entry fill.** At the next bar's open, buy AUDUSD (at the ask) and buy $|\hat\beta|$ units of USDCAD (at the ask).
5. **Holding.** At each close, recompute the frozen z-score.
6. **Exit**, whichever comes first:
   - the frozen z-score reaches 0 or above: target, a typical win of about +140 bp;
   - it reaches −3.5 or below: stop, a typical loss of about −50 to −75 bp;
   - four months pass: time stop.
7. **Exit fill.** At the next bar's open, sell both legs (at the bid). The strategy is flat and can take a new signal at that bar's close.

# 8. Costs

| Cost | Rule | In-sample per trade (15m / 1h / 4h) |
| --- | --- | --- |
| Bid/ask spread | Paid through fills: buys at the ask, sells at the bid, both legs, entry and exit | 2.8 / 2.8 / 3.9 bp |
| Commission | 0.0035% of each leg's notional per fill | 1.5 bp |
| Swaps | Overnight financing of both legs at 17:00 New York, Wednesday or Thursday triple per the swap table | 2.7 / 3.8 / 4.7 bp |
| **Total** | | **7.0 / 8.2 / 10.1 bp**, against a gross edge of 13.2 / 13.8 / 16.0 bp |

On this pair both legs pay swap on most days, whichever side is held. A trade that runs to the four-month time stop pays about 55 bp in swaps.

# 9. Test record

| Test | Data | Result |
| --- | --- | --- |
| Discovery (notebook, TMR-51) | AUDUSD/USDCAD, 2014–2026, 48 combinations searched | +10 to +12 bp per trade after bid/ask only; in-sample |
| Phase 0 (`docs/phase0-outcome.md`) | Same data, all costs, six neighbouring settings | All positive; a kill check only, not evidence |
| Confirmation (`docs/statarb-outcome.md`) | Four new pairs, 2014–2026, 12 cells | NO-GO: 0 confirmed, 2 of 12 positive |
| Out-of-sample (`docs/oos-2004-2014-outcome.md`) | AUDUSD/USDCAD, 2004–2014 | **FAIL**: −8.2 bp per trade on 15m after all costs, p 0.90 |

## 9.1 Out-of-sample test on 2004–2014 (pre-registered 2026-10-30)

This rule was written, and its data decision taken, before any indicator was computed on the 2004–2014 data. The strategy's rules and parameters are those of this document, unchanged.

- **Data.** Dukascopy bid and ask bars of AUDUSD and USDCAD on 15m, 1h and 4h, 2004-01-01 to 2014-08-31, from `/media/mchiuminatto/sdisk/data/dukascopy`, converted unchanged to `data/raw-2004-2014/`. It ends the day before the in-sample data starts. The Kalman filter burns in on the first 8 months, so the first signal falls on 2004-08-23.
- **Data gate.** No duplicate timestamps; bid and ask timestamps identical; `low ≤ min(open, close)` and `max(open, close) ≤ high`; `ask close ≥ bid close`. The run stops if bid and ask timestamps differ or more than 0.01% of any file's bars fail. *Result:* the gate stopped on AUDUSD's crossed quotes (ask close below bid close on 239 / 85 / 20 bars of 15m / 1h / 4h, all in 2007–2010). **Originator decision: keep them unchanged and list them.** Duplicates, OHLC errors and differing timestamps still stop the run.
- **Swaps.** Rebuilt for 2004–2014 from BIS central-bank policy rates, with the method and markup of the existing tables (`strategies/MW-patterns-forex/engine/swaps.py`). The rebuild matches the existing tables exactly on their overlap. It applies today's broker markup to 2004–2013, so swap figures are estimates.
- **Decision rule (one trial: 15m, all costs):**
  1. INSUFFICIENT if fewer than 100 closed trades;
  2. FAIL if the mean net P&L per trade is at or below 0 bp;
  3. CONFIRMED if it is above 0 bp and the one-sided i.i.d. bootstrap p-value (10,000 resamples, seed 20261030) is below 0.05;
  4. NOT CONFIRMED otherwise.

  1h and 4h, the bid/ask-only and no-swap means, and the diagnostics are reported without a verdict.
- **Power.** About 430 trades were expected on 15m, with a standard error of about 4.7 bp per trade. At the in-sample edge the test would have confirmed about 37% of the time and failed about 10% of the time.
- **Result:** 443 trades, −8.23 bp per trade, p 0.898: **FAIL**. Without swaps −5.82 bp; with bid/ask only −4.41 bp; before any cost −0.16 bp.

# 10. Implementation

- **Python:** `engine/` (the event loop is `engine/core.py`, the indicators `engine/indicators.py`); the out-of-sample run is `research/oos_2004_2014.py` and its chart `research/plot_oos_pnl.py`.
- **JForex:** `java/src/StatArbKalman.java` implements these rules as one native strategy, for leg A = AUDUSD, leg B = USDCAD, `hDays` = 21, `mMult` = 8. Platform points:
  - signals use closed bars only (shift 1), and wait until both legs' bars of the same time have closed;
  - JForex has no Kalman filter and no two-instrument statistics, so that arithmetic is coded in the strategy on feed data;
  - `amount` is in millions of base currency: 0.001 = 1,000 units;
  - the stop is a z-score level, so it is checked at bar closes and closed with market orders, not a resting stop;
  - 4h bars must use `barTimeZone = EET` to match the research data's bars, which close at 17:00 New York.

# References

- `notebooks/research-2-kalman-horizons.ipynb`, `research/statarb.py`: where the strategy was found.
- `docs/statarb-kalman-spec.md`: the formal specification of the confirmation study (same rules, four other pairs).
- `docs/statarb-outcome.md`, `docs/phase0-outcome.md`, `docs/oos-2004-2014-outcome.md`: the test results.
- `docs/FOREX Statistical Arbitrage Trading.md`: the reference document for the entry, exit and stop levels.
- Chan, E. (2013). *Algorithmic Trading: Winning Strategies and Their Rationale*, ch. 3. Wiley.
- Gatev, E., Goetzmann, W., Rouwenhorst, K. G. (2006). Pairs trading: performance of a relative-value arbitrage rule. *Review of Financial Studies* 19(3).
- Vidyamurthy, G. (2004). *Pairs Trading: Quantitative Methods and Analysis*. Wiley.
