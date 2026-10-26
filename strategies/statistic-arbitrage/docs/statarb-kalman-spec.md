---
title: "Model Specification: FX Spread Mean Reversion with a Kalman Hedge Ratio (confirmation test)"
subtitle: "One-month z-score windows, an eight-month Kalman hedge, entry at 2 <= |z| < 3.5, exit at z = 0, stop at |z| >= 3.5, four-month time stop; four new FX pairs on 15-minute, 1-hour and 4-hour Dukascopy bars"
date: "2026-10-23 (rev. 3)"
---

*Source: `docs/directive-2.md` (Phase 1). The rules come from the lead found in `notebooks/research-2-kalman-horizons.ipynb` (Jira TMR-51), implemented in `research/statarb.py`. Every value below is stated there, settled by the originator on 2026-10-22, or listed as a proposal in the Ambiguity Register (Section 8). Paths that start with `strategies/` or `data/` are relative to the repository root; all other paths are relative to `strategies/statistic-arbitrage/`.*

*Revision history:*

- *rev. 1 (2026-10-22): first version from directive 2, Phase 1.*
- *rev. 2 (2026-10-22): H2 compares the full Kalman and regression systems (run O dropped); the null outcome shape corrected; run R kept as written, its justification corrected; commission settled; a pre-registered action after a NO-GO (criterion 6); the Phase 0 gate fixed in the directive; exact-17:00 rollover tests; the fixes of spec reviews 001 and 002.*
- *rev. 3 (2026-10-23): run R's calibration may take at most 25 steps instead of 10 (originator's decision, before the freeze and before any indicator was computed on a confirmation pair). The update rule, the 1% tolerance, the pilot count and the seeds are unchanged. On the development pair the 10-step rule had needed 8, 6 and 7 steps on 15m, 1h and 4h. The change can only affect run R's label, never a verdict.*

*Decisions settled by the originator on 2026-10-22, before this spec was written:*

- *Confirmation pairs: NZDUSD/USDCAD, EURUSD/GBPUSD, AUDJPY/NZDJPY and EURJPY/GBPJPY.*
- *Each pair is tested on its own, with a Holm correction over all tests. The pairs are not pooled.*
- *Three primary timeframes: 15 minutes, 1 hour and 4 hours. That makes 12 trials (4 pairs x 3 timeframes).*
- *History: the existing `data/raw` files only (2014-09 to 2026-09). The older 2004–2014 download (directive Phase 2) is not part of this test.*

**Precondition.** This spec is run only if the directive's Phase 0 gate has passed and its result is recorded. Phase 0 adds commission and swaps and checks six neighbouring settings on AUDUSD/USDCAD (15m, 1h and 4h), with exactly the costs of Section 6. Its gate, rules A to C in `docs/directive-2.md`, was fixed before any neighbour was computed. Its results do not change any parameter here: if a neighbour looks better than the current settings, the current settings are still the ones tested.

# 1. Summary

The model trades the spread between two correlated FX pairs. The spread is the log price of pair A minus a hedge ratio times the log price of pair B. The hedge ratio comes from a Kalman filter that updates a little at every bar. When the spread is 2 to 3.5 standard deviations away from its one-month mean, the model bets that it will come back to the mean. It exits when the spread is back at the mean, at a stop 3.5 standard deviations out, or after four months.

The bet is that the spread between two strongly correlated FX pairs, measured with a smoothly updated hedge ratio, comes back toward its one-month mean more often and further than a random walk would. The bet has to be large enough to pay the bid/ask spread, commission and the overnight financing of both legs.

The holding period is set by the exit rules. In the discovery run on AUDUSD/USDCAD, the median hold was:

| Timeframe | Median hold (bars) | About | Maximum hold (4 months) |
| --- | --- | --- | --- |
| 15 minutes | 170 | 1.8 trading days | 8,064 bars |
| 1 hour | 72 | 3 trading days | 2,016 bars |
| 4 hours | 24 | 4 trading days | 504 bars |

The distribution has a long right tail, because trades that never revert run until the stop or the time limit. Section 10 measures it on the new pairs.

**Terminology.**

- *Leg A, leg B*: the two FX pairs of a spread, in the order written (for NZDUSD/USDCAD, A = NZDUSD and B = USDCAD).
- *Timeframe (TF)*: the bar length a run uses for everything: indicators, signals, fills and the time stop.
- *H (horizon)*: one month of bars on the traded timeframe, H = 21 trading days x bars per day. H = 126 on 4h, 504 on 1h and 2,016 on 15m.
- *Hedge ratio, beta*: how much of leg B is traded for one unit of leg A, so that the two legs offset each other's moves.
- *Kalman filter*: a recursive estimator. Here it tracks a slowly drifting intercept and slope of log A against log B, and updates both a little at every bar instead of refitting a regression on a rolling window.
- *Spread z-score, z*: how many standard deviations the spread is from its recent mean.
- *Long the spread*: buy leg A and take beta units of leg B on the opposite side. *Short the spread* is the mirror. A negative beta puts both legs on the same side.
- *Swap*: the overnight financing an FX position pays or earns at the daily rollover (17:00 America/New_York).
- *bp*: basis point, 0.01%. *pip*: 0.0001, or 0.01 for JPY-quoted pairs.
- *Holm correction*: a step-down adjustment of p-values that keeps the chance of any false positive across all trials at or below 5%.
- *Cell*: one pair on one timeframe, for example EURUSD/GBPUSD on 1h. The study has 12 cells, and each cell is one trial.
- *Runs F, S, R and D*: F is the model itself; S is the same model with the rolling-regression hedge (for H2); R and D are control runs with random entries and random directions. Section 9 defines them.

## 1.1 Structural non-novelty

This is textbook pairs trading. It is the z-score spread trade of Gatev, Goetzmann and Rouwenhorst (2006) and Vidyamurthy (2004), with a Kalman-filter hedge ratio as in Chan (2013, ch. 3). The entry, exit and stop levels (2, 0 and 3.5) are the usual textbook values, taken from the reference document `docs/FOREX Statistical Arbitrage Trading.md`. Nothing in the signal logic is new.

What is particular to this study is only the window sizing (one month for the z-score, eight months of filter memory, four months maximum hold) and the confirmation design. The rolling-regression hedge is the most common alternative, and this spec measures the Kalman system against the rolling-regression system directly (H2, Section 2).

The correlation regimes of directive 1 play no part in these rules. At a one-month horizon the regimes hardly ever change, so this is a plain spread mean-reversion trade. It is not the "correlated, then decorrelated, then correlated again" trade of directive 1.

# 2. Hypothesis and null

**Claims.** Two claims, each of which can be false on its own. Both are tested per pair and per timeframe.

- **H1 (system edge).** The complete system has a positive mean net P&L per trade, after bid/ask, commission and swaps: $E[\pi^{\text{net}}] > 0$.
- **H2 (hedge value).** The complete Kalman system (run F) has a higher mean net P&L per trade than the complete rolling-regression system with the same window lengths (run S). Each system uses its own hedge ratio for the z-score, the signals and the legs, so each has its own trades: $E[\pi^{\text{net}}_{F}] - E[\pi^{\text{net}}_{S}] > 0$.

  *Why the systems are compared whole.* In this model the hedge ratio decides when the z-score reaches 2, so it sets the timing as well as the legs. Legging run F's trades with the regression hedge would favour the Kalman hedge by construction, because those trades were chosen where the Kalman spread was extreme. Comparing the two complete systems avoids that bias.

  *What H2 can and cannot say.* The Kalman filter's gain is about $1/M$, which weights past bars like an exponential average with a mean age of about $M$ bars. Its effective memory is therefore longer and smoother than an $M$-bar rolling regression. A supported H2 means "this Kalman system beats this regression system". It does not show that the Kalman filter as such beats a regression of matching smoothness.

**The P&L of one trade.** A trade $i$ has side $s_i \in \{+1, -1\}$ (+1 = long the spread), a frozen hedge ratio $\beta_i$, an entry fill at bar $e_i$ and an exit fill at bar $x_i$. In units of leg A's notional, its gross P&L on mid prices is:

$$\Large \pi_i = s_i\left[\ln\frac{A_{x_i}}{A_{e_i}} - \beta_i \ln\frac{B_{x_i}}{B_{e_i}}\right]$$

**Null.** Entry and exit are decided only from prices that have already happened (stopping times), and every hold ends at the latest at the last bar. If the hedged spread $\ln A - \beta \ln B$ is a martingale for the hedge ratio frozen at entry (its expected next value is its current value), the optional stopping theorem gives:

$$\Large E\left[\pi_i \mid \mathcal{F}_{e_i}\right] = 0 \;\Rightarrow\; E[\pi_i] = 0 \text{ gross}, \qquad E[\pi^{\text{net}}_i] = -\,\text{costs}_i < 0 \text{ net}$$

where $\mathcal{F}_{e_i}$ is everything known at the entry fill. Under this null, the z-score extreme carries no information about the next move of the spread. The target (z = 0) and the stop (|z| = 3.5) only shape the outcomes, with the same zero mean. At a typical entry of $|z| = 2.5$ the target is $2.5\hat\sigma$ away and the stop only $1\hat\sigma$ away, so under the null the target is reached first on only about $1/(1 + 2.5) \approx 29\%$ of trades: few, larger wins and many, smaller losses.

For H2, the null is that the Kalman system is no better per trade than the regression system: $E[\pi^{\text{net}}_F] - E[\pi^{\text{net}}_S] \le 0$. Under the martingale null above, both gross means are zero, and the net difference is only the difference in costs. Costs scale with $(1 + |\beta|)$ and with the holding time, so the cost split of both runs is reported (Section 10).

**Why the win rate is not evidence.** The target is 2 to 3.5 standard deviations away at entry, and the stop at most 1.5. So a low win rate is expected even under the null, and a win rate below 50% is not evidence against H1. In the discovery run (15m, 1h and 4h) the win rate was 29% to 36% and the stop share 63% to 71%. Only the mean net P&L tests H1.

**What would falsify it (stated before any run).**

- H1 is not confirmed on a pair and timeframe unless its net mean P&L per trade is above zero with a Holm-adjusted one-sided p-value below 0.05 over the 12 trials (Section 9).
- H1 is contradicted on a pair and timeframe if its net mean is at or below zero. Section 9 also counts the cells with a positive net mean. That count gives no verdict on H1, but after a NO-GO it decides whether one replication study follows (criterion 6).
- H2 is not supported on a pair and timeframe unless the difference between run F's and run S's net mean per trade is above zero with a Holm-adjusted one-sided p-value below 0.05 over its own 12 tests.

# 3. Signal and position definition

## 3.1 Notation

All series live on the **pair frame**: the bid and ask bars of legs A and B, joined on exact bar-open timestamps (inner join). Row $t$ is the bar that opens at timestamp $t$. Rows are counted from 0 at the first common bar.

- $A^{b}_t, A^{a}_t$: bid and ask **open** of leg A at bar $t$; likewise for B.
- $\bar A_t = (A^{b,\text{close}}_t + A^{a,\text{close}}_t)/2$: the mid **close** of leg A; likewise $\bar B_t$.
- $y_t = \ln \bar A_t$, $\; x_t = \ln \bar B_t$.
- $H$ = 21 x bars per day (bars per day: 96 on 15m, 24 on 1h, 6 on 4h). $M = 8H$. $T_{\max} = 4H$.

| Timeframe | H | M = 8H (filter memory, warm-up) | T_max = 4H |
| --- | --- | --- | --- |
| 15 minutes | 2,016 | 16,128 | 8,064 |
| 1 hour | 504 | 4,032 | 2,016 |
| 4 hours | 126 | 1,008 | 504 |

## 3.2 Indicators

Every indicator is on mid closes. "Bars up to $t-1$" means the indicator does not use bar $t$.

**1. Kalman hedge ratio $\beta_t$ (bars up to $t-1$).** The filter models $y_t = a_t + b_t \tilde x_t + \varepsilon_t$, where the intercept $a$ and the slope $b$ each follow a random walk. The observation noise variance is fixed at 1, so only the ratio of state noise to observation noise matters. The steps below copy `research/statarb.py: kalman_beta` exactly.

1. *Centre x.* $\tilde x_t = x_t - \frac{1}{M}\sum_{k=0}^{M-1} x_k$, using the first $M$ bars of the pair frame.
2. *Initial state.* $(a_0, b_0)$ is the least-squares fit of $y_k$ on $(1, \tilde x_k)$ over $k = 0 \ldots M-1$.
3. *State noise.* $q_a = 1/M^2$ and $q_b = q_a / \max(\operatorname{var}(\tilde x_{0..M-1}), 10^{-12})$, with the population variance (divide by $M$). For small $q$ the filter's gain is about $\sqrt{q}$, so it forgets old bars over about $M$ bars.
4. *Initial covariance.* $P_{00} = q_a M$, $P_{11} = q_b M$, $P_{01} = 0$.
5. *Loop for $t = M, M+1, \ldots$:*
   - Predict: $P_{00} \mathrel{+}= q_a$, $P_{11} \mathrel{+}= q_b$.
   - Output: $\beta_t = b$ (the slope before bar $t$ is seen).
   - Update with bar $t$: $e = y_t - a - b\tilde x_t$; $S = P_{00} + 2P_{01}\tilde x_t + P_{11}\tilde x_t^2 + 1$; $k_0 = (P_{00} + P_{01}\tilde x_t)/S$; $k_1 = (P_{01} + P_{11}\tilde x_t)/S$; $a \mathrel{+}= k_0 e$; $b \mathrel{+}= k_1 e$; then $h_0 = P_{00} + \tilde x_t P_{01}$, $h_1 = P_{01} + \tilde x_t P_{11}$, and $P_{00} \leftarrow P_{00} - k_0 h_0$, $P_{01} \leftarrow P_{01} - k_0 h_1$, $P_{11} \leftarrow P_{11} - k_1 h_1$.
6. $\beta_t$ is undefined (NaN) for $t < M$.

The filter's state depends on where the data starts. The data start is fixed by the files (Section 7), so the result is deterministic.

**2. Spread mean $\alpha_t$ and standard deviation $\sigma_t$ (bars $t-H \ldots t-1$, with $\beta_t$).** Over the $H$ bars before $t$, take the means $m_y, m_x$, the population variances $v_y, v_x$ and the population covariance $c_{xy}$ of $y$ and $x$. Then:

$$\Large \alpha_t = m_y - \beta_t\, m_x, \qquad \sigma_t = \sqrt{\max\left(v_y + \beta_t^2 v_x - 2\beta_t c_{xy},\; 0\right)}$$

This is the mean and standard deviation of the spread $y - \beta_t x$ over those $H$ bars, with today's hedge ratio applied to the whole window.

**3. z-score at the close of bar $t$:**

$$\Large z_t = \frac{y_t - \beta_t x_t - \alpha_t}{\sigma_t}$$

$z_t$ uses the close of bar $t$ and nothing later. It is not finite when $\sigma_t = 0$ or any input is NaN; such a bar gives no entry.

**4. Rolling-regression hedge $\beta^{O}_t$ (bars $t-M \ldots t-1$).** Used only by run S, for H2 (Section 9): $\beta^{O}_t = \operatorname{cov}(y, x)/\operatorname{var}(x)$ over the $M$ bars before $t$, both population. It is defined from $t = M$, the same bar as $\beta_t$.

**5. Rolling correlation (diagnostic only).** The correlation of capped log returns over $H$ bars, as in `research/statarb.py: indicators` (each return capped at 4 rolling standard deviations of the $H$ returns before it). **It is not a filter.** It is reported in Section 10 and never gates an entry, which is how the discovery run worked.

**Warm-up.** The first bar where $z_t$ can be finite is $t = M$. On every timeframe that is 168 trading days into the data:

| Timeframe | First legal signal bar (open time, UTC) |
| --- | --- |
| 15 minutes | 2015-04-24 17:00 |
| 1 hour | 2015-04-24 17:00 |
| 4 hours | 2015-04-24 13:00 |

## 3.3 Entry

While FLAT, at the close of bar $t \ge M$:

- **E-short** (short the spread): $2 \le z_t < 3.5$.
- **E-long** (long the spread): $-3.5 < z_t \le -2$.

The two conditions cannot both hold. Entry fills at the **open of bar $t+1$** (Section 4).

At the signal bar, freeze $\hat\alpha = \alpha_t$, $\hat\beta = \beta_t$ and $\hat\sigma = \sigma_t$ for the life of the position.

No entry at $|z_t| \ge 3.5$: that trade would open already past its own stop.

**Legs.** Leg A: side $s$ (+1 buy, -1 sell), 1 unit of notional. Leg B: $|\hat\beta|$ units of notional, side $d_B = -s \cdot \operatorname{sign}(\hat\beta)$. If $\hat\beta = 0$ exactly, leg B is not traded.

## 3.4 Exits

Exits are not "the opposite of the entry". They use the position's own **frozen** z-score, computed at the close of each bar $j$ from the entry fill bar onward ($j = t+1, t+2, \ldots$):

$$\Large \hat z_j = \frac{y_j - \hat\alpha - \hat\beta x_j}{\hat\sigma}$$

At the close of bar $j$, check in this order and take the first that holds:

1. **X-target:** $s \cdot \hat z_j \ge 0$. The spread is back at or past its entry-time mean.
2. **X-stop:** $s \cdot \hat z_j \le -3.5$. The spread has moved to 3.5 frozen standard deviations against the position.
3. **X-time:** $j - (t+1) \ge T_{\max}$. The position has been open for $T_{\max}$ bars since its entry fill.

If one holds at the close of bar $j$, both legs close at the **open of bar $j+1$**.

4. **X-end:** if the position is still open at the close of the second-to-last bar of the pair frame, it closes at the open of the last bar, $n-1$. It is tagged `end` and included in all statistics, as in `research/statarb.py: simulate`.

X-target and X-stop cannot both hold on the same close. X-time is checked only if neither holds.

**Note on the frozen values.** The exit uses the alpha, beta and sigma of the signal bar, not the current ones. So "z = 0" means "back to the mean the position was opened against". The live indicators keep moving, but they do not affect an open position.

## 3.5 Flat, re-entry and reversal

- FLAT is reachable and is the start state.
- After an exit fill at the open of bar $j+1$, the model is FLAT. The earliest new signal is at the close of that same bar $j+1$, with a fill at the open of $j+2$. So there is always at least one bar between two positions.
- **No direct reversal.** A position never flips from long to short without passing through FLAT.
- One position at a time per pair and timeframe. No pyramiding. Each pair and timeframe is an independent run.

## 3.6 State table

| State | Event at the close of bar t | Next state | Order at the open of bar t+1 |
| --- | --- | --- | --- |
| WARMUP | t < M | WARMUP | none |
| WARMUP | t = M | FLAT, then apply the FLAT rows at the same close | as FLAT |
| FLAT | E-short | PENDING_SHORT | sell A, trade beta of B (side d_B) |
| FLAT | E-long | PENDING_LONG | buy A, trade beta of B (side d_B) |
| FLAT | neither, or z not finite | FLAT | none |
| PENDING_x | fill at the open of t+1 | LONG or SHORT | (the fill itself) |
| LONG / SHORT | X-target, X-stop or X-time | PENDING_EXIT | close both legs |
| LONG / SHORT | none of them | unchanged | none |
| PENDING_EXIT | fill at the open of t+1 | FLAT | (the fill itself) |
| LONG / SHORT | close of bar n-2 with no exit | PENDING_EXIT (end) | close both legs at the open of bar n-1 |

Any other transition is illegal and must raise an error (Section 11). In particular: FLAT to PENDING_EXIT, LONG to SHORT, or an entry while LONG or SHORT.

# 4. Timing and execution semantics

| Field | Specification |
| --- | --- |
| Bar indexing | Row $t$ = the bar opening at timestamp $t$ (UTC). Indicators use closed bars only. $\beta_t$, $\alpha_t$ and $\sigma_t$ use bars up to $t-1$. $z_t$ adds the close of bar $t$. |
| Signal timestamp | The close of bar $t$, which is the open time of bar $t$ plus one bar length. |
| Fill timestamp | Both legs at the **open of bar $t+1$**, at the same timestamp. Buys fill at the ask open, sells at the bid open. Exits are the same, one bar after the exit condition. |
| Return accrual | From the entry fill (open of bar $e$) to the exit fill (open of bar $x$), on fill prices for net P&L and on mid opens for gross P&L. Swaps accrue for the rollovers $R$ with entry fill time < $R$ ≤ exit fill time. |
| Partial bars | Never used. The last bar of the pair frame is only an exit-fill bar (X-end). No signal is formed at its close. |
| Weekend and session gaps | Bars are exactly those in the files. No session filter. Positions are held over weekends and holidays. The fill after a weekend is the first bar of the new week, at its open, gap included. $H$, $M$ and $T_{\max}$ count bars, not calendar time. |
| Missing bars in one leg | Dropped by the inner join. The pair frame has only bars that exist for both legs. |
| Warm-up | No signal before bar $M$ (Section 3.2). The Kalman burn-in uses bars $0 \ldots M-1$. |

# 5. Position sizing and risk

The test statistic (Section 9) is the **P&L per trade in bp of leg A's notional**, the same unit as the discovery run. It does not depend on account size. The USD account below is only there to report equity, drawdown and turnover, and to prepare a JForex implementation.

**Account.** Each pair and timeframe is its own USD account, starting at **100,000 USD**. Sizes do **not** compound: every trade uses the same reference notional $N = 100{,}000$ USD in leg A. This follows the BB mean reversion study's decision against compounding.

**Units.** At the signal bar $t$, with $V$ the USD value of a 1.0 price move per unit of base currency:

$$\Large u_A = 1000\left\lfloor \frac{N}{1000\,\bar A_t V^A_t} \right\rfloor, \qquad u_B = 1000\left\lfloor \frac{|\hat\beta|\,N}{1000\,\bar B_t V^B_t} \right\rfloor$$

| Quote currency | Pairs | $V_t$ |
| --- | --- | --- |
| USD | NZDUSD, EURUSD, GBPUSD | 1 |
| CAD | USDCAD | 1 / USDCAD mid close |
| JPY | AUDJPY, NZDJPY, EURJPY, GBPJPY | 1 / USDJPY mid close |

USDJPY bars of the same timeframe are loaded for conversion only. P&L in the quote currency is converted to USD with $V$ at the exit fill bar's mid open.

**Quantisation.** Floor each leg to 1,000 units (JForex `amount` 0.001), so realised exposure stays at or below the plan. With $N = 100{,}000$ USD, the drag on leg A is below 1.5%. On leg B it is below $1000/u_B$, which is larger when $|\hat\beta|$ is small. Flooring changes the realised hedge ratio slightly. The developer reports the mean and maximum realised-versus-planned hedge ratio error. If $u_B = 0$, the USD account trades leg A alone and the case is counted. The test statistic always uses the exact $\hat\beta$.

**Risk per trade.** There is no price stop. The stop is a z-score level checked at bar closes. At entry the distance to the stop is $(3.5 - |z_t|)\hat\sigma$, which is at most $1.5\hat\sigma$ in log units of leg A's notional. The realised loss can be larger, for two reasons:

- the exit fills at the next open, after the close that crossed 3.5;
- prices can gap over a weekend.

The developer reports the loss on stopped trades in units of $\hat\sigma$ (Section 10).

**Exposure and leverage.** Gross notional is $(1 + |\hat\beta|)N$, about 1.4x to 2.5x equity for the hedge ratios measured on these pairs (Section 6). Cap: 20x equity, applied by scaling $N$ down for that trade. The cap binds only if $|\hat\beta| > 19$. Maximum concurrent exposure: one position per account. The four pairs share currencies, so a portfolio of all 12 accounts would be far more concentrated than 12 independent accounts. That portfolio is not part of this test.

**Worked example.** EURJPY/GBPJPY, 4h, short the spread at $z_t = 2.3$ with $\hat\beta = 0.84$. Mid closes: EURJPY 160.00, GBPJPY 190.00, USDJPY 150.00, so $V = 1/150$.

- $u_A = 1000\lfloor 100{,}000 / (1000 \times 160 / 150) \rfloor = 93{,}000$ EUR, sold.
- $u_B = 1000\lfloor 84{,}000 / (1000 \times 190/150) \rfloor = 66{,}000$ GBP, bought ($d_B = -(-1) \cdot \operatorname{sign}(0.84) = +1$).
- Gross notional is about 99,200 + 83,600 = 182,800 USD, 1.8x equity.
- Distance to the stop at entry: $(3.5 - 2.3)\hat\sigma = 1.2\hat\sigma$.

# 6. Cost model

| Component | Rule |
| --- | --- |
| Spread | Paid through fills on the `data/raw` bid and ask opens: buys at the ask, sells at the bid, for each leg at entry and exit. |
| Commission | 0.0035% of each leg's notional per fill (35 USD per 1,000,000 USD, Dukascopy's entry tier, frozen in this repository's FX specs). Per trade in leg-A units: $2 \times 0.000035 \times (1 + |\hat\beta|)$. *Settled, register item 9.* |
| Slippage | None beyond the fill rules. Market orders fill at the bar open on the correct side. Both legs fill at the same open, which is optimistic for a real two-order execution (Section 12). |
| Swaps | The reconstructed per-pair swap tables of this repository's FX studies, through `strategies/bb-mean-reversion/engine/swaps.py`. Sources (read-only): GBPJPY from `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet`, every other leg from `strategies/MW-with-trend_filter/data/swaps/<PAIR>_swaps.parquet`. A rollover at time $R$ is charged when entry fill time < $R$ ≤ exit fill time. Wednesday triples follow the table. |

**Net P&L of one trade, in leg-A units.** With buys at the ask and sells at the bid:

$$\Large \pi^{\text{net}}_i = s_i\left[\ln\frac{A^{\text{fill}}_{x}}{A^{\text{fill}}_{e}} - \hat\beta_i \ln\frac{B^{\text{fill}}_{x}}{B^{\text{fill}}_{e}}\right] + \frac{p_A\,\Sigma^A_i}{\bar A^{o}_{e}} + |\hat\beta_i|\,\frac{p_B\,\Sigma^B_i}{\bar B^{o}_{e}} - 0.00007\,(1 + |\hat\beta_i|)$$

where $\Sigma^A_i$ is the sum of leg A's swap pips over the rollovers held, for leg A's side (positive = credit), $p_A$ is leg A's pip size, and $\bar A^{o}_e$ is leg A's mid open at the entry fill bar. Leg B is the same, for side $d_B$. Dividing the swap by the entry price turns it into a return on that leg's notional, the same unit as the log P&L.

The research engine's `net` (fills only) is the first term. The discovery run had no commission or swaps.

**Measured costs.** Measured on the full `data/raw` files: spreads, return volatility and a full-sample level regression for the size of beta. No signal or P&L was computed. The one-way cost of the pair trade, in leg-A units, is $c = (\tfrac12\text{spread}_A + 0.35\text{ bp}) + |\beta|(\tfrac12\text{spread}_B + 0.35\text{ bp})$, with median half-spreads at the bar open. $\sigma_{\text{bar}}$ is the standard deviation of the per-bar change in the spread $y - \beta x$. $T$ is the discovery run's median hold (170, 72 and 24 bars).

| Pair | beta (level) | Half-spread A / B (bp) | $c$ one-way (bp) | Round trip (bp) | $C/\sigma(T)$ 15m | 1h | 4h |
| --- | --- | --- | --- | --- | --- | --- | --- |
| NZDUSD/USDCAD | -1.49 | 0.87 / 0.44 | 2.4 | 4.8 | 0.028 | 0.022 | 0.020 |
| EURUSD/GBPUSD | +0.40 | 0.14 / 0.35 | 0.8 | 1.5 | 0.014 | 0.011 | 0.010 |
| AUDJPY/NZDJPY | +1.18 | 0.46 / 0.75 | 2.1 | 4.2 | 0.031 | 0.026 | 0.025 |
| EURJPY/GBPJPY | +0.84 | 0.29 / 0.55 | 1.4 | 2.8 | 0.023 | 0.019 | 0.017 |
| *AUDUSD/USDCAD (discovery)* | *-1.31* | *0.71 / 0.44* | *2.1* | *4.2* | *0.028* | *0.022* | *0.021* |

$$\Large \frac{C}{\sigma(T)} = \frac{c_{\text{one-way}}}{\sigma_{\text{bar}}\sqrt{T}}$$

**Reading the costs.**

- **Against volatility, costs are second-order.** $C/\sigma(T)$ is 0.010 to 0.031 on every pair and timeframe, below the 0.05 line. So costs cannot explain a large loss on their own.
- **Against the claimed edge, costs are first-order.** A round trip costs 1.5 to 4.8 bp in bid/ask, and 2.5 to 6.5 bp with commission. The discovery edge was +13 to +16 bp gross per trade (+10 to +12 bp after its own bid/ask). At half size the gross edge is about 6.6 to 8.0 bp, so bid/ask and commission alone can take a third to nearly all of it. A negative net result with a positive gross result points to costs. The developer reports both gross and net for that reason (Section 10).
- **Swaps are the largest unknown.** Median swap per day of holding, in bp of the leg's price (2014–2026 tables):

| Leg | Long (bp/day) | Short (bp/day) |
| --- | --- | --- |
| NZDUSD | -0.17 | -0.27 |
| USDCAD | -0.15 | -0.20 |
| EURUSD | -0.36 | +0.10 |
| GBPUSD | -0.16 | -0.13 |
| AUDJPY | +0.35 | -0.72 |
| NZDJPY | +0.35 | -0.76 |
| EURJPY | -0.09 | -0.16 |
| GBPJPY | +0.07 | -0.32 |

On most legs and sides both legs pay at the rollover, so a typical trade pays about 0.3 to 0.5 bp per day in total. On the JPY crosses the sign depends on direction, because AUD and NZD earned carry against JPY for most of the period. At the median hold that is about 1 to 3 bp per trade. A trade that runs to the four-month time stop pays tens of bp. Because the hold distribution has a long tail, **swaps could be first-order** and must be reported separately by side and by exit reason.

# 7. Data requirements

| Item | Requirement |
| --- | --- |
| Instruments | Legs: NZDUSD, USDCAD, EURUSD, GBPUSD, AUDJPY, NZDJPY, EURJPY, GBPJPY. Conversion only: USDJPY. Development only: AUDUSD (with USDCAD). |
| Timeframes | 15 minutes, 1 hour, 4 hours. |
| Files | `data/raw/<PAIR>_<TF>_{Bid,Ask}_<start>_2026.09.01.parquet`, `<TF>` = `15 Mins`, `Hourly`, `4 Hours`. Columns used: `timestamp` (UTC, bar open), `open`, `close`. Rows per pair frame: 299,300 (15m), 74,825 (1h), 18,712 (4h). |
| Last bar of the pair frame | 15m: 2026-09-02 02:45; 1h: 2026-09-02 02:00; 4h: 2026-09-02 01:00 (UTC, bar open). |
| Price side | Indicators on **mid** closes $(\text{bid} + \text{ask})/2$. Fills on bid and ask **opens**. Gross P&L and swap scaling on mid opens. Conversion on mid closes. |
| History | The whole file. Signals from bar $M$ (2015-04-24) to the second-to-last bar: about 11.4 years per pair and timeframe. |
| Tick data | Not needed. Every signal and exit is a closed-bar event, filled at the next bar open. Nothing happens inside a bar. |
| Data-quality gate | Before any indicator on a confirmation pair, run the gate of `strategies/bb-mean-reversion/engine/quality.py` on every file used: no duplicate timestamps; bid and ask timestamps identical; `low ≤ min(open, close)` and `max(open, close) ≤ high`; `ask close ≥ bid close`. Known, accepted defects are excluded by exact-value match (`strategies/bb-breakout-standard/docs/raw-data-ohlc-defects.csv` and `raw-data-negative-spread-exceptions.csv`). A new defect stops the run and goes to the originator. |
| Swap tables | Rollovers from 2013-07-01 (2014-09-01 for GBPJPY) to at least 2026-09-02, so they cover the whole test window. |

# 8. Ambiguity Register

Items 1, 3, 4, 5, 9, 17, 21 and 26 were settled by the originator on 2026-10-22 (items 9, 17, 21 and 26 in rev. 2). All other items were proposed in this spec and confirmed by the originator, unchanged, in spec review 001 (2026-10-22).

| # | Ambiguity in the directive | Interpretation chosen | Rationale | Impact if chosen otherwise |
| --- | --- | --- | --- | --- |
| 1 | Which pairs form the confirmation set | **Originator:** NZDUSD/USDCAD, EURUSD/GBPUSD, AUDJPY/NZDJPY, EURJPY/GBPJPY | Not traded before; one-month correlation 0.61, 0.68, 0.86 and 0.75 on 4h | NZDUSD/USDCAD shares USDCAD with the discovery pair, and AUD and NZD move together. Its trades partly repeat the discovery trades, so it is not fully out of sample. Section 10 measures the overlap |
| 2 | Which pair is leg A | Proposed: the first pair as written (NZDUSD, EURUSD, AUDJPY, EURJPY) | Matches AUDUSD/USDCAD, where A is the non-USDCAD leg | The regression of A on B is not symmetric. Swapping the legs gives different betas, z-scores and trades |
| 3 | Pooled or per-pair test | **Originator:** per pair, Holm over all trials | Set by the originator | Pooling would have given about 1,150 trades in one test. Per pair, each test has about 275–460 trades and far less power (Section 9) |
| 4 | Primary timeframe | **Originator:** 15m, 1h and 4h, all primary: 12 trials | Set by the originator | 4h alone would have been 4 trials, with a looser Holm threshold. 5m and 1d are not run |
| 5 | Add the 2004–2014 history | **Originator:** no; `data/raw` only (2014–2026) | Data already checked; no download | About half the trades a longer history would give. There is also no out-of-sample replication on AUDUSD/USDCAD |
| 6 | "Correlation window of one month" | Proposed: computed and reported, **not used as a filter** | The discovery rules never gated on correlation (`simulate` ignores it) | Adding a correlation filter would be a new rule, not the lead being tested |
| 7 | Exit z-score: live or frozen | Proposed: frozen alpha, beta and sigma from the signal bar | Exactly the discovery rule | A live z-score moves the target and stop with the market and gives different trades |
| 8 | Equality at thresholds | Proposed: entry $2 \le |z| < 3.5$; target $s\hat z \ge 0$; stop $s\hat z \le -3.5$; time $j - e \ge T_{\max}$ | Discovery code | Only matters on exact ties, which are rare in floating point. Section 11 tests them |
| 9 | Costs: "bid/ask plus swaps"; commission? | **Originator (rev. 2):** include commission, 0.0035% per leg per fill, in the primary statistic and in Phase 0 | All FX specs in this repository include it; a real account pays it | About 0.7 x (1 + abs(beta)) bp per trade, 1 to 1.7 bp. Leaving it out flatters the result |
| 10 | P&L unit | Proposed: log-return P&L in bp of leg A's notional, with exact $\hat\beta$; swaps divided by the entry mid | The unit of the discovery run and of the power calculation | A USD P&L would mix in exchange-rate effects and quantisation. It is reported as a diagnostic |
| 11 | When exit checks start | Proposed: at the close of the entry fill bar | Discovery code | Starting one bar later would hold some trades one bar longer |
| 12 | Position open at the end of data | Proposed: closed at the open of the last bar, tagged `end`, included | Discovery code | Leaving them out would bias the mean slightly toward trades that closed in time |
| 13 | Re-entry after an exit | Proposed: allowed from the close of the exit fill bar, no cool-down | Discovery code | A cool-down would cut trades after stops |
| 14 | Kalman definition | Proposed: exactly `research/statarb.py: kalman_beta`, burn-in on the first M bars of the file | It is the filter that produced the lead | Any change (noise ratio, burn-in, centring) is a different hedge |
| 15 | H, M and T_max in calendar or bar time | Proposed: bars: H = 21 x bars per day, fixed per timeframe | Discovery code | Calendar-time windows would vary in bars around holidays |
| 16 | Significance test | Proposed: one-sided i.i.d. bootstrap of the trades' net P&L, 10,000 resamples, fixed seed; p = share of resampled means at or below 0 | Trades within one run never overlap; same method as the BB study (`strategies/bb-mean-reversion/engine/controls.py`) | A block bootstrap by calendar month would allow for slow regimes and give wider intervals |
| 17 | H2: what "the same signals" means | **Originator (rev. 2):** system against system. Run F against run S, each with its own signals, legs and trades; the statistic is the difference of the net means per trade, with a joint calendar-month bootstrap | The hedge ratio sets the timing, so the two cannot be separated. Legging F's trades with $\beta^O$ (the rev. 1 run O) favours the Kalman hedge by construction | The rev. 1 paired design would be biased toward Kalman whenever spreads revert, and its difference would partly be a cost difference from $|\beta|$ |
| 18 | H2 multiplicity | Proposed: its own Holm family of 12, separate from H1. H2 does not decide GO or NO-GO | H1 is the primary claim | Merging both into a family of 24 would make H1 stricter |
| 19 | Study-level verdict | Proposed: GO to Phase 5 if at least one of the 12 cells is CONFIRMED; NO-GO otherwise | Holm controls the chance of any false positive, so one confirmed cell is a valid finding | Requiring more cells, or a whole pair, would be stricter and lower the already low power |
| 20 | Minimum trades | Proposed: 100 trades per cell, otherwise INSUFFICIENT | Same floor as the BB and Donchian studies | About 275 or more are expected per cell, so it should not bind |
| 21 | Random-entry control | **Originator (rev. 2):** run R as written in Section 10 (random timing, direction toward the mean, same exits, p calibrated on pilots); labels a CONFIRMED cell only. Section 10 states that it is a weak bar | Same structure as the earlier studies' run R | A control on different timing would answer a different question |
| 22 | Development and test data | Proposed: AUDUSD/USDCAD (all timeframes, already seen) for implementation checks and the reproduction test. Confirmation pairs untouched until the freeze tag | Keeps the confirmation data blind | Developing on a confirmation pair would leak information into the test |
| 23 | USD account | Proposed: 100,000 USD, non-compounding, N = 100,000 USD in leg A, 1,000-unit floor, 20x cap | Reporting only; matches the BB decision against compounding | Does not change the test statistic |
| 24 | Pair frame | Proposed: inner join of both legs' bid and ask bars on exact timestamps | Discovery code | Forward-filling missing bars would add stale prices |
| 25 | JForex | Proposed: not part of this test; a native JForex strategy only in Phase 5, if the study passes | Directive Phase 5 | — |
| 26 | What follows a NO-GO | **Originator (rev. 2):** 6 or fewer positive cells closes TMR-12; 7 or more opens one replication study on the 2004–2014 history with the frozen rules (criterion 6) | The Holm test has little power, so a NO-GO alone cannot tell "absent" from "too small to confirm". The count can, roughly (Section 9). Fixing the action now avoids deciding it after seeing the data | Always closing on a NO-GO would very probably drop a real half-size effect. A lower trigger would fire more often with no effect |

# 9. Pre-registration block

**Frozen parameters (single values, no search):**

| Parameter | Value |
| --- | --- |
| Pairs (A/B) | NZDUSD/USDCAD, EURUSD/GBPUSD, AUDJPY/NZDJPY, EURJPY/GBPJPY |
| Timeframes | 15 minutes, 1 hour, 4 hours (three separate runs per pair) |
| H (z-score and correlation window) | 21 trading days of bars: 2,016 / 504 / 126 |
| Kalman memory M | 8H: 16,128 / 4,032 / 1,008 bars; $q_a = 1/M^2$, $q_b = q_a/\operatorname{var}(\tilde x)$, observation noise 1 |
| Entry | $2 \le |z_t| < 3.5$, toward the mean |
| Exit target | frozen $s\hat z_j \ge 0$ |
| Stop | frozen $s\hat z_j \le -3.5$ |
| Time stop | $T_{\max} = 4H$: 8,064 / 2,016 / 504 bars |
| Fills | Next bar open, bid/ask, both legs at the same open |
| Commission | 0.0035% of each leg's notional per fill |
| Swaps | Reconstructed tables, per leg and side |
| Warm-up | M bars |
| Seeds | H1 bootstrap 20261022 (10,000 resamples); run R scored replays 20261023 (10,000); run R pilots 20261024 (1,000); H2 bootstrap 20261025 (10,000); run D 20261026 (10,000) |

**Runs per pair and timeframe (Python):**

- **F (the model).** As specified. These are the 12 trials.
- **S (rolling-regression system).** The full model with $\beta^O$ in place of $\beta$ everywhere: alpha, sigma, the z-score, the frozen exit values and the legs. It has its own trades. Its swaps and commission use $|\beta^O|$. Used for H2 only; never an H1 trial.
- **R (random-entry control).** Section 10. Labels a CONFIRMED cell; never a trial.
- **D (direction control).** Section 10. Diagnostic only.

**Windows.**

- **Development set:** AUDUSD/USDCAD on all three timeframes, full history. It was used to find the lead, so it is not evidence. It is used for the reproduction test (Section 11), for Phase 0 and for checking the engine.
- **Confirmation set:** the four pairs, signals from the first legal bar (2015-04-24, Section 3.2) to the second-to-last bar of each pair frame (Section 7). There is no in-sample/out-of-sample split inside it: all 11.4 years are out of sample for these pairs. A trade belongs to the run where its signal bar lies.
- **Freeze.** The engine, this spec's parameters and the seeds are committed and tagged `statarb-freeze` **before** any indicator is computed on a confirmation pair. The frozen run is executed once. Any later change is a new study.

**Accept/reject criteria (run F, per pair and timeframe):**

1. **INSUFFICIENT**, with no verdict, if the cell has fewer than **100 closed trades**.
2. **CONFIRMED** if the net mean P&L per trade is above 0 **and** its one-sided bootstrap p-value is below 0.05 after Holm adjustment over the **12** cells.
3. **FAIL** otherwise.
4. **Robustness label.** Run R is run on all 12 cells, and Holm is applied over its 12 p-values. A CONFIRMED cell is labelled **CONFIRMED (robust)** if its adjusted run R p-value is below 0.05, and **CONFIRMED (timing not confirmed)** otherwise. The label never turns a FAIL into a CONFIRMED, or the reverse.
5. **H2** (per cell): the difference of the net means per trade, $\bar d = \bar\pi^{\text{net}}_F - \bar\pi^{\text{net}}_S$. Its one-sided p-value comes from a joint calendar-month bootstrap, because runs F and S trade the same prices at overlapping times:
   1. List the calendar months (UTC) from the first legal signal bar to the last bar. Each trade belongs to the month of its signal bar.
   2. Draw that many months with replacement (10,000 resamples, seed 20261025). Each resample takes all of run F's and all of run S's trades in the drawn months, counting a month once per draw.
   3. Compute $\bar d$ on each resample. The p-value is the share of resampled $\bar d$ at or below 0.

   Holm over its own 12 cells. H2 is **supported** on a cell if $\bar d > 0$ and the adjusted p is below 0.05. H2 does not decide GO or NO-GO.
6. **Study verdict and next step:**
   - **GO** to Phase 5 if at least one cell is CONFIRMED.
   - **NO-GO, 6 or fewer positive cells** (run F's net mean above 0, out of 12; an INSUFFICIENT cell counts as not positive): TMR-12 is closed with that outcome.
   - **NO-GO, 7 or more positive cells:** TMR-12 stays open for one replication study. It runs the frozen engine, parameters and seeds of this spec, unchanged, on the 2004–2014 history of the same four pairs (directive Phase 2), under its own pre-registration. No rule may be changed between the two studies.

   The trigger is a decision about further work, not evidence for H1. A NO-GO is reported as a NO-GO in either case.
7. **Descriptive, no verdict on H1:** the number of the 12 cells with a positive net mean (used by criterion 6), and the four pairs' trades taken together per timeframe. Under the null every expected net mean is negative (costs), and only about 1 or 2 cells come out positive by chance, so many positive cells point toward an effect that this design is too small to confirm. Few positive cells point away from it.

**Trial count.** Parameter axis: 1. Timeframe axis: 3. Instrument axis: 4. Total: **12 trials**, Holm over 12. The three timeframes trade the same calendar windows on the same prices, and the four pairs share USD, CAD, JPY, EUR, GBP, AUD and NZD. So the 12 cells are strongly dependent. Holm is still valid under dependence; it is just conservative. The 48 combinations searched in the discovery run were on other pairs and do not enter this count, but they are why the expected effect is smaller than the discovery figure.

**Prior use of the data.** No signal, trade or P&L has been computed on the four confirmation pairs. Directive 1 measured their return correlations, and this spec measured their spreads, return volatility, a full-sample level beta (for the cost table only) and the warm-up timestamps. The same files were used by earlier studies with other mechanisms.

**Power statement.** The Sharpe ratio's standard error over $y$ years is about:

$$\Large SE(SR) \approx \frac{1}{\sqrt{y}} = \frac{1}{\sqrt{11.4}} \approx 0.30$$

whatever the timeframe or trade count. Holm over 12 needs the smallest p-value below 0.05/12 ≈ 0.0042, about **2.64 standard errors**. That is an annual Sharpe of about **0.78** for one pair and timeframe. The discovery edge, if it held at full size, had an annual Sharpe of only 0.49 (4h), 0.53 (1h) and 0.67 (15m) (before commission and swaps).

"Power" here is the chance of passing the first Holm step on one cell. Per trade, taking the discovery standard deviations and trade rates over 11.4 years:

| Timeframe | Trades per cell | SE of the mean (bp) | Power, full effect | Power, half effect | Mean needed for 80% power |
| --- | --- | --- | --- | --- | --- |
| 15 minutes | about 460 | 4.6 | 35% (10.3 bp) | 6% | 16 bp |
| 1 hour | about 330 | 6.1 | 20% (11.0 bp) | 4% | 21 bp |
| 4 hours | about 275 | 7.2 | 16% (12.0 bp) | 3.5% | 25 bp |

These effects are the discovery means before commission and swaps, so the table is optimistic. Starting from the discovery gross means and charging each pair's own bid/ask, commission and about 2 bp of swaps per trade, the full-effect power per cell is roughly 4% to 23%, and below 2% at half effect. The chance that at least one of the 12 cells is CONFIRMED (a GO) is roughly 40% to 50% at full effect and 4% to 5% at half effect (same simulation as the trigger below).

Plainly: **this design can falsify the lead but is unlikely to confirm it, even if the effect is real.** After commission and swaps, a cell has roughly a 4% to 23% chance of passing if the edge is real at the discovery size, and below 2% at half size, which is the realistic case after a search. The chance of a GO is roughly 40% to 50% and 4% to 5%. A NO-GO from this study therefore means "not confirmed", not "shown to be absent", unless the net means also come out at or below zero on most cells. Criterion 7 reports exactly that.

**The NO-GO trigger (criterion 6).** The count of positive cells has far more power than the Holm test, because it only asks for the sign. A rough simulation (normal errors; the standard errors above; each pair's own spread and commission; a flat 2 bp of swaps per trade) gave the chance of 7 or more positive cells:

| Scenario | Mean count | Cross-pair correlation 0 | Cross-pair correlation 0.5 |
| --- | --- | --- | --- |
| No effect (null) | 1.6 | 1.0% | 5.9% |
| Half the discovery effect | 6.3 | 45% | 49% |
| Full discovery effect | 10.7 | 98% | 93% |

The dependence between cells came from a calendar-month bootstrap on the two development pairs. The three timeframes of one pair have cell means correlated about 0.88, so the 12 cells behave like about 4 results counted 3 times each. The two development pairs were uncorrelated with each other; 0.5 is a stress case for pairs that share currencies. These figures are rough and only set the scale of the trigger.

# 10. Diagnostics the developer must emit

Every diagnostic is per pair and per timeframe, for run F, and for run S where it applies. AUDUSD/USDCAD (development) is shown next to them, clearly labelled.

- **Exit binding rates:** the share of trades closed by X-target, X-stop, X-time and X-end. An exit binding on under about 10% of trades cannot change the system much; in particular, if X-time binds on under 10%, the four-month limit is close to redundant. The discovery stop share was 63% to 71% on 15m, 1h and 4h.
- **P&L by exit reason:** count, mean gross, mean net and mean swap per reason.
- **Lookahead assertion:** for every signal, log the last bar index used by $\beta_t$ (must be $t-1$), by $\alpha_t$ and $\sigma_t$ ($t-1$), and by $z_t$ ($t$). Assert that every fill is at bar $t+1$ or later and that every exit fill is one bar after its exit condition.
- **Cost split per trade and per year:** spread, commission and swap, separately, in bp of leg A's notional and as a percentage of the USD account. Swaps split by side and by leg.
- **Gross versus net:** mean gross P&L (mid opens, no costs) next to mean net, so the cost share of any loss is visible.
- **Turnover:** USD notional traded per year over mean equity.
- **Time in market, trades and holding:** the fraction of bars with an open position; trade count and trades per year; holding median, 90th percentile and maximum, in bars and calendar days.
- **P&L distribution:** mean, median, standard deviation, win rate, average win and loss; the mean without the 5 best trades; the share of total P&L from the 5 best trades; positive years out of all years; mean in the first and second half of the trades. These repeat the discovery checks.
- **Stop overshoot:** for X-stop trades, the realised loss in units of $\hat\sigma$, median and 90th percentile (the planned maximum is 1.5).
- **Hedge ratio:** the share of signal bars where $\operatorname{sign}(\beta_t)$ differs from the sign of the pair's full-window return correlation; the median absolute change of $\beta_t$ over H bars; the same for $\beta^O_t$.
- **Correlation:** median and 10th percentile of the rolling H-bar correlation over the test window, and over the bars with an open position.
- **Overlap with the discovery pair:** for NZDUSD/USDCAD, the share of its trades whose holding window overlaps a same-direction AUDUSD/USDCAD trade on the same timeframe. This shows how far that pair is a repeat of the discovery data.
- **Cross-pair and cross-timeframe overlap:** reuse `strategies/bb-mean-reversion/engine/decision.py: cross_pair_overlap` and `cross_timeframe_overlap`, with "currency" taken from both legs.
- **USD account:** equity curve, maximum drawdown, the realised-versus-planned hedge ratio error from flooring, and the count of trades with $u_B = 0$ or a capped N.
- **Benchmark 1, random-entry control (run R).** *Why:* run R asks whether entering at an extreme of the z-score is worth more than a bet toward the mean at a random moment. Its trades are not shaped like run F's. On the development pair, 94–98% of the bars where run R may enter have $|z| < 2$, and more than half have $|z| < 1$; run F enters at a median $|z|$ of about 2.5. So most run R trades start close to the target and far from the stop, are short, and earn little gross. Under the martingale null both runs have a mean net P&L of minus their own costs, so the comparison is fair there. But if the spread reverts at all, run F should beat run R almost by construction. A "robust" label is therefore a weak bar: it rules out that the result comes from any bet toward the mean, but it does not show that the threshold of 2 is special. *How,* per pair and timeframe:
  1. At each close $t \ge M$ where the replay is FLAT and $z_t$ is finite with $0 < |z_t| < 3.5$, enter with probability $p$. Direction: toward the mean (short if $z_t > 0$, long if $z_t < 0$). Freeze $\alpha_t, \beta_t, \sigma_t$, then manage exactly as run F, costs included.
  2. Start from $p$ = run F's entries / run F's FLAT closes that meet the condition in step 1. Run 1,000 pilot replays (seed 20261024) and scale $p$ by run F's entries over the pilots' mean entries, until they are within 1%, for at most 25 steps (rev. 3). If they are not within 1% after 25 steps, the run stops and the case goes to the originator.
  3. Run 10,000 scored replays (seed 20261023). The p-value is the share of replays whose net mean P&L per trade is at or above run F's.
- **Benchmark 2, direction control (run D).** Run F's entry instants and holding lengths, held fixed, with the direction drawn at random (+1 or -1 with equal probability, 10,000 replays, seed 20261026). Costs and swaps are recomputed for the drawn side. This tests whether the *direction* of the bet, toward the mean, carries the result. It is reported, with the share of replays at or above run F's mean, but gives no label.
- **Buy-and-hold** is not a meaningful benchmark for a market-neutral spread and is not reported.

# 11. Acceptance tests

The developer runs all of these before the freeze tag.

1. **Reproduction.** With commission and swaps set to zero, run F on AUDUSD/USDCAD reproduces `outputs/kalman_horizons.csv`, rows `1M` / `kalman`: 489 trades and 10.321324 bp net (15m), 353 trades and 11.010813 bp (1h), 292 trades and 12.042995 bp (4h). Run S, under the same settings, reproduces rows `1M` / `ols`: 417 trades and -2.593187 bp (15m), 354 trades and -0.284260 bp (1h), 297 trades and -5.488206 bp (4h). Trade lists must match `research/statarb.py: simulate` trade for trade, with P&L equal to a relative tolerance of 1e-9.
2. **Warm-up.** No signal before bar $M$ on any run. $\beta_t$ is NaN for $t < M$ and finite from $t = M$.
3. **No lookahead.** Changing the close of bar $t$ does not change $\beta_t$, $\alpha_t$ or $\sigma_t$. Changing any bar after $t$ does not change $z_t$. Changing the open of bar $t+1$ changes only fills, never a signal.
4. **Determinism.** Two runs with identical inputs and seeds give identical trade lists, p-values and control results.
5. **State legality.** Every transition is in the state table (Section 3.6). The engine raises on any other transition. Trades never overlap within one run, and there is at least one bar between an exit fill and the next entry fill.
6. **Boundaries.** Synthetic z-series with exact values: $z = 2.0$ enters; $z = 3.5$ does not; $z = -2.0$ enters long; $s\hat z = 0$ exactly exits on target; $s\hat z = -3.5$ exactly exits on the stop; $j - e = T_{\max}$ exits on time; $j - e = T_{\max} - 1$ does not.
7. **Hedge sign.** With $\hat\beta < 0$ (as on AUDUSD/USDCAD), a long spread buys both legs; with $\hat\beta > 0$, a long spread buys A and sells B.
8. **Cost accounting.** Over a run, total commission equals $0.000035 \times \sum(\text{fill notionals})$, and spread cost equals the sum of (fill − mid open) over every fill, both to floating-point tolerance. Swap totals equal the per-rollover sums from `swaps.py` for each leg and side.
9. **Swap window.** A trade filled at 16:59 New York time and closed at 17:01 pays exactly one rollover. A trade filled and closed between two rollovers pays none. A Wednesday rollover counts three days. On real 4h bar timestamps, in both summer and winter time: a trade whose entry fill is at exactly 17:00 New York does not pay that rollover, and a trade whose exit fill is at exactly 17:00 New York does.
10. **Kalman replay.** A hand-computed five-step filter (M = 3, toy series) matches `kalman_beta` to 1e-12.
11. **Five-bar toy replay.** A hand-computed z-score, entry, frozen exit and P&L on a short synthetic pair frame (H = 2, M = 4, then five tradable bars) matches the implementation exactly.
12. **Controls.** Run R's calibrated mean entries are within 1% of run F's. Run S on a frame where $\beta^O = \beta$ gives run F's trade list exactly, and $\bar d = 0$ on every bootstrap resample.
13. **Data gate.** The quality gate passes on every file of the confirmation pairs and USDJPY, or the run stops.

# 12. Reference pseudocode

## 12.1 Python, one pair and timeframe

```python
# Pair frame: row t = bar opening at t (UTC). y, x = log mid closes of legs A and B.
# beta[t]  : Kalman prior slope after bars <= t-1          (kalman_beta, Section 3.2)
# alpha[t], sigma[t] : spread stats over bars t-H .. t-1 using beta[t]
# z[t] = (y[t] - beta[t]*x[t] - alpha[t]) / sigma[t]  -> uses the CLOSE of bar t.
# LOOKAHEAD GUARD: a decision made at the close of t fills at the OPEN of t+1, never at t.
H = 21 * BARS_PER_DAY[tf]; M = 8 * H; T_MAX = 4 * H
trades, i = [], M
while i < n - 1:                                     # bar n-1 is only an exit-fill bar
    if not np.isfinite(z[i]) or not (2.0 <= abs(z[i]) < 3.5):
        i += 1; continue
    s = -1 if z[i] > 0 else +1                       # bet toward the mean
    a_, b_, sg = alpha[i], beta[i], sigma[i]         # frozen for the whole position
    e = i + 1                                        # entry fill bar (its open)
    j, reason = e, "end"
    while j < n - 1:                                 # exit checks at closes, from bar e
        zf = (y[j] - a_ - b_ * x[j]) / sg
        if s * zf >= 0.0:     reason = "target"
        elif s * zf <= -3.5:  reason = "stop"
        elif j - e >= T_MAX:  reason = "time"
        if reason != "end": break
        j += 1
    xb = min(j + 1, n - 1)                           # exit fill bar (its open)
    buy_a, buy_b = s > 0, s * b_ < 0                 # b_ < 0: both legs on the same side
    fills = log_ret(A, e, xb, buy_a) - b_ * log_ret(B, e, xb, buy_b)   # ask for buys, bid for sells
    swap = sw_A.pips(+1 if buy_a else -1, t_open[e], t_open[xb]) * pip_A / mid_open_A[e] \
         + abs(b_) * sw_B.pips(+1 if buy_b else -1, t_open[e], t_open[xb]) * pip_B / mid_open_B[e]
    net = s * fills + swap - 0.00007 * (1 + abs(b_))
    trades.append((s, i, e, j, xb, reason, b_, z[i], net))
    i = xb                                           # earliest new signal: close of the exit fill bar
```

`log_ret(A, e, xb, buy)` is $\ln(\text{exit fill}/\text{entry fill})$, with the entry at the ask if `buy` and at the bid otherwise, and the exit on the other side. `s * fills` gives the side-adjusted log P&L of Section 6, because `fills` is written for a long spread.

## 12.2 JForex notes (Phase 5 only)

None of this is needed for the confirmation test. It is listed so that Phase 5 does not change the model by accident.

- **Closed bars only.** In `onBar`, read the just-closed bar with `history.getBar(instr, period, side, 1)` (shift 1, the `OFFSET_1` convention). `onBar` fires once per instrument, so the strategy must wait until both legs' bars with the same timestamp have closed before it updates the filter.
- **Kalman state.** The filter is a recursive state ($a$, $b$, three covariance terms), updated once per bar. That fits the native-strategy rule, which forbids keeping its own candle arrays. The burn-in, though, needs a least-squares fit over the first M bars. A native design must either fetch that history once at start or seed the state from the Python run. This is a Phase 5 design decision, and it changes the hedge ratio until the two runs converge.
- **Rolling statistics.** The z-score needs the mean, variance and covariance of *log* mid prices over H bars. `IIndicators` works on prices, not log prices, and has no covariance of two instruments' logs. Phase 5 must show its method matches Python to a stated tolerance.
- **Order size.** `amount` is in **millions of base currency**: 0.001 = 1,000 units. Each leg is its own market order. The two legs are not filled atomically, so a real fill has leg risk that this spec does not model.
- **Stops.** The stop is a z-score level, not a price. It cannot be a resting stop order or a `setTrailingStep`; it is checked at bar closes and closed with market orders.

# 13. Open questions for the originator

1. **Power.** *Answered (rev. 2): yes.* The low power is accepted. A NO-GO with 7 or more positive cells leads to one replication study on the 2004–2014 history (criterion 6).
2. **Commission (item 9).** *Answered (rev. 2): yes.* 0.0035% per leg per fill is part of the primary statistic, and of Phase 0.
3. **Phase 0.** *Answered (rev. 2): yes.* Phase 0 uses exactly this spec's costs, commission included, and its gate is written in `docs/directive-2.md`.

# References

- `docs/directive-2.md`: this study's directive.
- `docs/directive-1-research.md`, `notebooks/research.ipynb`: directive 1 (TMR-50).
- `notebooks/research-2-kalman-horizons.ipynb`, `outputs/kalman_horizons.csv`, `research/statarb.py`: the discovery of the lead (TMR-51).
- `docs/FOREX Statistical Arbitrage Trading.md`: the reference document.
- `strategies/bb-mean-reversion/engine/`: swaps, controls, decision and quality modules reused here.
- Chan, E. (2013). *Algorithmic Trading: Winning Strategies and Their Rationale*, ch. 3. Wiley.
- Gatev, E., Goetzmann, W., Rouwenhorst, K. G. (2006). Pairs trading: performance of a relative-value arbitrage rule. *Review of Financial Studies* 19(3).
- Vidyamurthy, G. (2004). *Pairs Trading: Quantitative Methods and Analysis*. Wiley.
