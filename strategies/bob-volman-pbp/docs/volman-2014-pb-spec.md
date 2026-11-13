---
title: "Model specification — Volman PB: Pattern Break (EUR/USD 5-minute)"
subtitle: "Source: B. Volman, Understanding Price Action (2014), Chapter 5, pp. 76–96"
date: "2026-11-10"
tags: [volman, specification, eurusd, m5, pb]
related: ["[[volman-2014-pb-spec]]", "[[volman-2014-pbp-spec]]", "[[volman-2014-pbc-spec]]", "[[volman-2014-pr-spec]]", "[[volman-2014-tff-spec]]"]
---

## 1. Summary

The model buys (sells) the first 1-pip break of a small, tight cluster of bars pressed against a horizontal resistance (support) level that has held at least three times in the last two hours, when the 25 EMA and swing structure show the same-side dominance. It bets that a breakout from buildup forces trapped counter-traders out ("double pressure") and so carries at least one round-turn of drift beyond the break. Holding is bounded by a 20-pip target and 10-pip stop: about 24 five-minute bars (two hours) under the null, and never past 21:00 Berlin time.

## 2. Hypothesis and null

- **Signal family:** **Breakout**, volatility-contraction variant. Closest relatives: range/Donchian breakout with a narrow-range filter (Crabel 1990) and classical horizontal-resistance breakouts (Edwards & Magee). Expected overlap is high: the novelty is only the tick-level 1-pip trigger plus the dominance and room filters. It is not structurally new.
- **Claim:** After a qualifying buildup against a horizontal barrier in the direction of dominance, the probability that price travels +20 pips before −10 pips from the fill exceeds the break-even 37.6%, i.e. the post-break drift over about 24 bars exceeds about 1.2 pips.
- **Null:** conditional on the signal, the price has no drift over the life of the trade. For a bracket with target $T$, stop $S$ and round-turn cost $c$ (all in pips), the win probability under a driftless path is fixed by the distances alone:

$$p_0 = \frac{S}{T+S} = \frac{10}{30} = \tfrac{1}{3}$$

and the expected net result per trade is exactly minus the cost, whatever the setup:

$$E_0[\text{P\&L}] = p_0\,(T-c) - (1-p_0)\,(S+c) = -c$$

With drift $\mu$ and volatility $\sigma$ per bar ($k = 2\mu/\sigma^2$), the win probability is

$$P(+T \text{ first}) = \frac{1-e^{kS}}{e^{-kT}-e^{kS}}$$

and break-even requires a drift accumulated over the expected trade life $\mathbb{E}[\tau] = TS/\sigma^2 \approx 24.5$ bars of $D = kTS/2 \approx c$, i.e. about **1.0–1.2 pips** at the cost model in Section 6. The null in testable form is:

$$H_0:\ \mathbb{E}\big[X_{t+\tau} - X_t \mid \text{signal at } t\big] = 0 \quad\Longleftrightarrow\quad p = \tfrac{1}{3},\ \ \mathbb{E}[R_{\text{net}}] = -c/S$$

where $X_t$ is the bid price in pips, $\tau$ the bracket's first-passage time, $p$ the target-first probability and $R_{\text{net}}$ the net result in units of $R = S = 10$ pips.

- **Falsification (stated before any test):** the claim is rejected if, in the out-of-sample window, the mean net $R$ per trade is not greater than zero at one-sided $p < 0.01$ against the conditioned direction-randomised control (Section 10), or if real minus GBM-twin mean $R$ is $\le 0$, or if the hold-out window mean net $R$ is negative. With $c \approx 1.15$ pips and stop slippage, break-even win rate is $p^* = (10 + 1.15 + 0.2)/(30 + 0.2) = 37.6\%$.

## 3. Signal definition

### 3.1 Common primitives (identical in all five specifications)

All prices are EUR/USD **bid**; 1 pip $= 0.0001$. "Bar $t$" is the 5-minute bar that **closed** most recently; all predicates are evaluated once, at the close of bar $t$, using bars $\le t$ only.

| Symbol | Definition | Warm-up |
| --- | --- | --- |
| $O_t,H_t,L_t,C_t$ | Bid OHLC of the 5-minute bar, aligned to UTC 5-minute boundaries, built from Dukascopy bid ticks. For **pattern logic** each value is rounded to the nearest full pip (half-pip rounds up), as Volman recommends (book p. 74). Fills never use rounded prices. | — |
| $\text{EMA}_t$ | 25-period EMA of the **unrounded** bid close, $\alpha = 2/26$, seeded with the SMA of the first 25 closes. | 250 bars discarded |
| $\text{rng}_t$ | $H_t - L_t$ (rounded prices), in pips. | — |
| $\overline{\text{rng}}_t$ | Mean of $\text{rng}$ over bars $t-12 \dots t-1$ (12 bars, excludes $t$). | 12 bars |
| Bull bar / doji | Bull: $C_t > O_t$. Doji: $|C_t - O_t| \le 1$ pip. "Bull-or-doji" = either. Bear and bear-or-doji mirror. | — |
| Powerbar (bull) | $\text{rng}_t \ge 1.5\,\overline{\text{rng}}_t$ and $(C_t - L_t)/\text{rng}_t \ge 2/3$. Bear mirrors (close in bottom third). | 12 bars |
| Inside bar | $H_t \le H_{t-1}$ and $L_t \ge L_{t-1}$. | — |
| Swing high / low | Bar $j$ is a swing high if $H_j > \max(H_{j-2},H_{j-1})$ and $H_j \ge \max(H_{j+1},H_{j+2})$. It is **known only from the close of bar $j+2$**. Swing low mirrors with lows. | 5 bars |
| Long dominance $\text{DOM}^+_t$ | $\text{EMA}_t - \text{EMA}_{t-12} \ge +3$ pips **and** the last two swing lows known at $t$ are ascending (latest $>$ previous). Short dominance $\text{DOM}^-_t$ mirrors. | 262 bars |
| Round levels | All prices that are integer multiples of 0.0050 (the 00 and 50 levels). | — |
| Room $\text{ROOM}^+(E,t)$ | $\min$ over (a) the nearest round level strictly above $E$ and (b) all swing highs known at $t$ within bars $t-96\dots t$ with $H > E$, of (level $- E$), in pips. Short mirrors. | 96 bars |
| Frantic $\text{FR}_t$ | True if at least 7 of bars $t-11\dots t$ have $\text{rng}$ greater than the mean $\text{rng}$ of bars $t-107 \dots t-12$. | 108 bars |
| Session $\text{SES}_t$ | True if the close time of bar $t$, converted to **Europe/Berlin** local time (CET/CEST, DST-aware), lies in $[08{:}00, 18{:}00]$ and **not** in $(12{:}00, 14{:}00]$, Monday–Friday. | — |
| News $\text{NEWS}_t$ | True if bar $t$'s close is within 15 minutes before or after any **high-impact USD or EUR** event in the frozen calendar file (Section 7). | — |
| Horizontal resistance $B^+_t(n)$ | $\max(H_{t-n} \dots H_{t-1})$ over the prior $n=24$ bars. **Touches**: bars in $t-24\dots t$ with $H \ge B^+ - 1$ pip. Qualifies if touches $\ge 3$ and the first and last touch are $\ge 5$ bars apart. | 24 bars |
| Horizontal support $B^-_t(n)$ | Mirror with lows: $\min(L_{t-24}\dots L_{t-1})$, touches $L \le B^- + 1$ pip. | 24 bars |

**Global warm-up** $N_{\text{warmup}} = 262$ bars (EMA warm-up plus 12-bar slope lag); no signal may be formed on an earlier bar of the data set or after any data gap longer than 30 minutes until 262 further bars have accrued.

**Common gate** for any long signal bar $s$ (shorts mirror): $\text{DOM}^+_s \wedge \text{SES}_s \wedge \neg\text{NEWS}_s \wedge \neg\text{FR}_s \wedge \text{rng}_s \le 8$ pips $\wedge$ signal bar is bull-or-doji $\wedge$ $\text{ROOM}^+(E,s) \ge 14$ pips, where $E = H_s + 1$ pip is the trigger level.

### 3.2 Setup predicate — Pattern Break (long; short mirrors with $B^-$ and lows)

Evaluated at the close of candidate signal bar $s$, with $B = B^+_s(24)$:

| # | Condition | Formula |
| --- | --- | --- |
| PB1 | Qualifying barrier | Touches $\ge 3$ in bars $s-24\dots s$, first-to-last $\ge 5$ bars (Section 3.1) |
| PB2 | Buildup at the barrier | For every $k \in \{s-3,\dots,s\}$: $B - 2 \le H_k \le B$ |
| PB3 | Higher low inside the buildup | $\min(L_{s-1}, L_s) > \min(L_{s-3}, L_{s-2})$ |
| PB4 | Tight buildup | $\max(H_{s-3..s}) - \min(L_{s-3..s}) \le 8$ pips |
| PB5 | Signal bar closes against the barrier | $C_s \ge B - 2$ pips and $H_s \ge B - 1$ pip |
| PB6 | Squeeze against the average | $L_s - 5 \text{ pips} \le \text{EMA}_s \le H_s$ |
| PB7 | No prior break | No bar in $s-3\dots s$ has $C > B$ |

Signal $\Leftarrow$ PB1 $\wedge \dots \wedge$ PB7 $\wedge$ common gate. Trigger $E = H_s + 1$ pip $\ge B$, so the entry is at or beyond the barrier.

### 3.3 Order, exit and flat rules (identical in all five specifications)

**Arming.** When the setup predicate and the common gate are true at the close of signal bar $s$, arm a **long trigger** at $E = H_s + 1$ pip (short: $E = L_s - 1$ pip).

**Trigger and fill.** The trigger fires at the first tick after the close of bar $s$ whose **bid** reaches $E$ (long: bid $\ge E$; short: bid $\le E$). Volman fires a market order the moment the chart (bid) price exceeds the signal bar by a pip (book pp. 67, 74). Long fills at that tick's **ask** $+\,0.1$ pip entry slippage; short fills at that tick's **bid** $-\,0.1$ pip.

**Cancellation (before fill).** The armed trigger is cancelled, with no trade, at the first of: (a) the close of bar $s+2$ without a trigger; (b) any bar $s+1$ or $s+2$ that **closes** beyond the opposite extreme of the signal bar (long: $C < L_s$); (c) the session or news gate becoming false at a bar close; (d) 18:00 Europe/Berlin.

**Exits after fill** (each defined on its own, not as an inverse of the entry):

| Exit | Long rule | Short rule | Fill |
| --- | --- | --- | --- |
| X1 Target | First tick with bid $\ge F + 20$ pips, where $F$ is the fill price | First tick with ask $\le F - 20$ pips | Limit: exactly $F \pm 20$ pips, no slippage |
| X2 Stop | First tick with bid $\le F - 10$ pips | First tick with ask $\ge F + 10$ pips | Market: that tick's bid (long) or ask (short) minus/plus 0.2 pip slippage |
| X3 Session end | Position still open at 21:00 Europe/Berlin | Same | Market at the first tick at or after 21:00: bid (long) / ask (short) |
| X4 Data gap | Gap in ticks $> 30$ minutes while open | Same | Market at the first tick after the gap; flagged in the log |

If X1 and X2 conditions appear on the **same tick** (only possible through a data error), X2 is applied. Exits X1–X4 are **not** reversible into new entries on the same tick.

**Flat state.** The model is flat whenever no trigger is armed and no position is open; flat is the default state and is reachable after every exit or cancellation.

**Concurrency.** At most one armed trigger or one open position per setup. A new valid signal while a trigger is armed or a position is open is **ignored** (logged as `blocked`). Direct reversal long $\to$ short without passing through flat is **not permitted**.

### 3.4 State table

| State | Event | Next state | Action |
| --- | --- | --- | --- |
| FLAT | Setup predicate $\wedge$ common gate true at close of $s$ | ARMED\_L / ARMED\_S | Record signal; set $E$ |
| ARMED\_L/S | Trigger tick | LONG / SHORT | Fill at ask/bid $\pm$ slippage; attach X1, X2 |
| ARMED\_L/S | Cancellation (a)–(d) | FLAT | Log `cancelled` with reason |
| LONG / SHORT | X1, X2, X3 or X4 | FLAT | Close; log exit code |
| any | New signal | unchanged | Log `blocked` |

No other transition is legal.

## 4. Timing and execution semantics

| Field | Specification |
| --- | --- |
| Bar indexing | All indicators and predicates read closed bars only: bar $t$ = most recent closed 5-minute bar. In JForex use `OFFSET_1` semantics (`getBar(..., 1)`); never read the forming bar. |
| Signal timestamp | Close time of signal bar $s$ (e.g. bar 09:30–09:35 closes at 09:35:00.000 UTC-aligned). |
| Fill timestamp | Timestamp of the first tick **strictly after** the close of bar $s$ that meets the trigger; price = that tick's ask (long) or bid (short) $\pm$ 0.1 pip. A tick at exactly the bar-close timestamp belongs to the next bar. |
| Return accrual | From fill tick to exit tick; P&L = exit price $-$ fill price (long) or fill $-$ exit (short), in pips, minus commission. No mark-to-market P&L is used in any statistic. |
| Partial bars | The final incomplete bar of the data set is dropped; an open position at data end is closed at the last tick and flagged `data_end`. |
| Weekend/session gaps | No arming after Friday 18:00 Europe/Berlin; all positions are flat by 21:00 daily, so no position spans a weekend. Bars across a gap are concatenated for indicator purposes; a gap $> 30$ min resets the warm-up counter (Section 3.1). |
| Warm-up | 262 bars from the data start or from any reset before the first legal signal. |
| Bracket resolution | **Tick by tick only.** Resolving X1/X2 on 5-minute bars is forbidden: with ranges of 2–8 pips, entry, stop and target can all fall inside one bar. |

## 5. Position sizing and risk

- **Research metric:** every trade is recorded in pips and in $R$ (1R = 10 pips). All acceptance statistics use $R$, so sizing does not affect them.
- **Equity simulation (secondary):** fixed-fractional, 1% of current equity at risk per trade (Volman recommends 1–2%, never above 2%, book Chapter 10):

$$Q = \Big\lfloor \frac{0.01 \cdot \text{Equity}}{S \cdot v_{\text{pip}}} \Big\rfloor_{1{,}000}$$

where $Q$ is units of EUR, $S = 10$ pips, $v_{\text{pip}} = 0.0001$ USD per unit (account in USD), and $\lfloor\cdot\rfloor_{1{,}000}$ floors to the 1,000-unit minimum lot. Flooring keeps realised risk at or below budget; with a $10{,}000$ account the target 10,000 units is exact (drag 0%), with $12{,}345$ the target is 12,345 units, floored to 12,000 (drag 2.8%).
- **Exposure cap:** one open position per setup; when the five setups are run as a portfolio, at most 2 concurrent positions and at most 2% of equity at risk in total; a third signal is `blocked`.
- **Leverage cap:** notional $\le 10\times$ equity.
- **JForex:** `amount` is in **millions** of EUR, so 12,000 units $=$ `0.012`; minimum `0.001`.

## 6. Cost model

| Component | Value (frozen) | Source |
| --- | --- | --- |
| Spread | Real tick bid/ask from Dukascopy (paid implicitly at entry and exit). Reference for planning: 0.35 pip average in session hours | Dukascopy tick data; third-party 2026 reviews |
| Commission | 35 USD per 1M USD traded per side $\approx$ 0.35 pip per side on EUR/USD | Dukascopy base tier (verify against the account) |
| Entry slippage | 0.1 pip | Assumption (Register) |
| Stop slippage | 0.2 pip on X2 exits only | Book: "one or two pipettes" (p. 69) |
| Target slippage | 0 (limit order) | Book p. 69 |
| Swap / financing | None; positions are always flat by 21:00 Europe/Berlin, before the 23:00 rollover | — |

**One-way cost** $c_{\text{1w}} = 0.175 + 0.35 + 0.1 = 0.625$ pip; round-turn $\approx 1.15$ pips ($+0.2$ on stop-outs). In return units at 1.10: $c_{\text{1w}} \approx 5.7\times10^{-5}$.

**Cost-to-volatility ratio.** With per-bar volatility $\sigma_{\text{bar}} = 2.86$ pips (7% annualised, $N = 72{,}576$ five-minute bars per year) and expected holding $T = 24.5$ bars:

$$\frac{C}{\sigma(T)} = \frac{c_{\text{1w}}}{\sigma_{\text{bar}}\sqrt{T}} = \frac{0.625}{2.86 \times 4.95} = 0.044$$

By the ratio alone costs look **second-order** ($<0.05$). For this model that reading is misleading: a fixed bracket earns exactly $-c$ under the null, so the edge needed is a drift of about one round-turn (1.15 pips) per trade. **Costs are first-order for the accept/reject decision**, and a negative result cannot be blamed on costs unless the gross (pre-cost) mean $R$ is clearly positive.

## 7. Data requirements

- **Instrument:** EUR/USD (primary). Replication set (secondary, Section 9): GBP/USD, USD/JPY, AUD/USD, USD/CHF, USD/CAD, NZD/USD, EUR/JPY with pip-scaled brackets.
- **Raw data:** Dukascopy **tick** data (bid and ask, with timestamps in ms UTC), 2016-01-01 to 2026-10-31. Bar data alone **cannot** validate this model: the trigger and both bracket legs are sub-bar events.
- **Bars:** 5-minute bid bars built from ticks, UTC-aligned; pattern logic on full-pip-rounded copies (Section 3.1).
- **Price side:** pattern logic and triggers on bid; fills on the executable side (ask for buys, bid for sells). Never mix sides within one predicate.
- **Calendar file:** a frozen CSV of high-impact USD and EUR events (timestamp UTC, currency, event) for the full period, saved with a SHA-256 hash before any test. Source: an archived economic calendar export (Register A6).
- **Minimum history:** 262 bars of warm-up before the first in-sample day (covered by starting data on 2016-01-01).
- **Quality gates:** drop ticks with ask $\le$ bid or spread $> 5$ pips; report the share of dropped ticks per month.

## 8. Ambiguity Register

Common decisions (identical across the five specifications), then decisions specific to PB.

| # | Ambiguity in the idea | Interpretation chosen | Rationale | Impact if chosen otherwise |
| --- | --- | --- | --- | --- |
| A1 | Volman draws angular (sloped) pattern lines as well as horizontal ones | Horizontal barriers only in v1 | Horizontal lines are deterministic; slope fitting adds free parameters | Understates trade frequency; sloped-line breaks are a separate v2 hypothesis |
| A2 | "Dominance" is judged visually from the 25 EMA and swings | EMA slope $\ge 3$ pips over 12 bars plus ascending last two swing lows | Captures both cues the book names (p. 180) with one threshold each | Looser slope raises frequency and admits ranging markets (book error 3) |
| A3 | "Buildup" and "thick" vs "thin" are descriptive | Setup-specific bar counts and pip tolerances (Section 3.2) | Smallest counts that match the book's figures | Changes trade count strongly; reported in the robustness table only |
| A4 | Entry is a hand-fired market order on a 1-pip break of the chart (bid) price | Trigger on bid $\ge E$; fill at ask of that tick + 0.1 pip | Matches the book; a buy-stop on ask would trigger later by one spread | Ask-triggered stops lower fill rate and raise entry price by the spread |
| A5 | Book says the 10/20 includes spread and commission | Distances measured from the fill (spread paid at entry), commission charged on top | Conservative; matches how a broker bracket works | Treating 10/20 as net raises win P&L by about 1 pip and lowers $p^*$ to 1/3 |
| A6 | News avoidance is discretionary ("an hour, half hour or a few bars", p. 144) | 15 minutes either side of high-impact USD/EUR events in a frozen calendar | Middle of the book's range; removes release spikes | No filter adds spike trades; 60 minutes removes many US-open trades |
| A7 | Room to target judged visually | No round level or known swing high within 14 pips of $E$ | Book's resistance-exit threshold (p. 148) | 10 pips (book minimum) roughly doubles admitted trades near levels |
| A8 | Manual exits (news, resistance, reversal; Chapter 6) | Not used in the primary test; fixed 20/10 bracket only | Isolates the entry's edge; book says a pure bracket "should already be very promising" (p. 144) | Manual exits truncate both tails; tested later as a separate pre-registered variant |
| A9 | Frantic markets to be skipped (error 5) | Skip if $\ge 7$ of last 12 bars exceed the prior 8-hour mean range | Simple majority rule over one hour | Admits news-driven sessions if loosened |
| A10 | Signal-bar "strong opposite colour" exclusion | Require bull-or-doji for longs (doji $= |C-O| \le 1$ pip) | Book p. 76 note; removes ambiguity | Allowing small opposite bars adds inside-bar cases |
| A11 | Range cap on the signal bar not stated | $\text{rng}_s \le 8$ pips | A 10-pip stop must sit beyond the bar plus 1-pip trigger | Larger bars put the stop inside the signal bar's range |
| A12 | Trigger validity window not stated | Two bars after the signal bar | Volman acts "the very moment"; stale triggers are new setups | Longer windows add late fills far from the buildup |
| A13 | Overlapping signals | Ignore new signals while armed or in a position | Deterministic; avoids re-arming bias | Re-arming to the newest signal raises fill rate and correlation between trades |
| A14 | Time zone of the book (CET) and DST | Europe/Berlin with DST | Book uses CET wall-clock session times | Fixed UTC+1 shifts summer sessions by one hour |
| A15 | Chart rounding | Full-pip rounding for pattern logic, raw ticks for fills | Book p. 74 | Pipette logic creates premature triggers |
| P1 | Barrier lookback and touch count | 24 bars, $\ge 3$ touches within 1 pip, span $\ge 5$ bars | Book: about an hour or more of price action; more touches make a harder barrier (p. 76) | Shorter windows multiply weak barriers |
| P2 | Buildup length | Last 4 bars within 2 pips below the barrier | Smallest cluster shown in the book's PB figures | 3 bars admits tease breaks; 5 cuts frequency |
| P3 | "Squeeze" between line and average | EMA between $L_s - 5$ pips and $H_s$ | Encodes "trade from the base of the average" | Dropping it admits entries far from the EMA (error 4) |

## 9. Pre-registration block

**Frozen parameters (single values).** EMA 25; slope 3 pips / 12 bars; swing fractal 2/2; barrier window 24 bars, $\ge 3$ touches within 1 pip, first-to-last $\ge 5$ bars; signal-bar range $\le 8$ pips; trigger $= 1$ pip beyond signal bar; trigger life 2 bars; room $\ge 14$ pips; stop 10 pips; target 20 pips; session 08:00–18:00 Europe/Berlin excluding 12:00–14:00; news buffer 15 min; flat at 21:00; plus the setup-specific values in Section 3.2.

**Windows.**

| Window | Dates | Use |
| --- | --- | --- |
| Book era (calibration check) | 2011-09-01 to 2014-10-16 | Code-faithfulness only: compare detected setups with the book's Part 2 annotations (March–August 2012). **No parameter may change** after viewing results; any change is logged in the amendment log and invalidates the run as pre-registered. |
| Out-of-sample (primary) | 2014-10-17 to 2023-12-31 (9.2 years) | All acceptance tests |
| Hold-out (final) | 2024-01-01 to 2026-10-31 (2.8 years) | Opened once, after the OOS verdict is written down |

The book was published on 2014-10-17, so all data after that date is genuinely out of sample for Volman's rules.

**Accept/reject criteria (per setup, EUR/USD).** Accept only if **all** hold:

1. OOS trades $\ge 500$; with fewer the result is reported as *inconclusive — can falsify only*.
2. OOS mean net $R > 0$ with one-sided $p < 0.01$ versus the conditioned direction-randomised control ($B = 2000$). The 0.01 level is Bonferroni over the 5 setups.
3. OOS mean net $R$ (real) $>$ mean net $R$ (GBM twin), and the twin's mean is within 2 SE of $-c/S$.
4. Deflated Sharpe ratio $\ge 0.95$ with trial count $N = 5$.
5. OOS mean net $R$ stays $> 0$ with an extra 0.3 pip round-turn cost.
6. Hold-out mean net $R > 0$.

**Trial count.** Parameter axis: 1 (frozen). Setup axis: 5. Instrument axis: 1 primary; the 8-pair replication is secondary and uses $M_{\text{eff}} \approx 5.16$ for multiplicity. A robustness table (EMA 20/30, buildup $\pm 1$ bar, room 10) is reported but **never used for selection**; if any of it is used to choose a variant, every cell counts as a trial.

**Power statement.** The standard error of an annualised Sharpe estimate is

$$SE(SR) \approx \frac{1}{\sqrt{y}}$$

where $y$ is the span in years. For the OOS window, $y = 9.2$, so $SE \approx 0.33$; for the hold-out, $y = 2.8$, $SE \approx 0.59$. An observed OOS Sharpe below about 0.65 is therefore indistinguishable from zero at 95% confidence. At the trade level, distinguishing a net win rate of 40% from the 37.6% break-even needs about 1,600 trades (one-sided $\alpha = 0.05$, power 0.8). **The OOS window can falsify the setup, and can validate it only if the effect is large or trade counts exceed roughly 1,500.**

## 10. Diagnostics the developer must emit

- **Binding rates.** For each exit X1–X4: share of all exits. For each gate and setup condition: share of otherwise-valid signals it rejected (run each condition with all others fixed). Any rule binding on under 10% of exits or candidates is flagged as immaterial.
- **Funnel:** candidates $\to$ armed $\to$ filled $\to$ X1/X2/X3/X4, per year.
- **Lookahead assertion:** for every trade, assert that every bar used by the predicate has close time $\le$ signal time $<$ fill time, and that every swing used was known at $s$ (pivot index $\le s-2$).
- **Turnover and cost drag** per year: trades, round-turn cost in pips and in R, cost as a share of gross P&L.
- **Time in market**, trade count, holding period distribution in bars and minutes (median, p90, max).
- **Win rate**, mean gross and net $R$, with Wilson 95% interval; equity curve in R; max drawdown in R.
- **Benchmarks:**
    - *Conditioned direction-randomised control:* keep every realised fill instant and the same bracket, randomise direction (Rademacher), $B = 2000$; report the percentile of the real mean net $R$.
    - *GBM twin:* a driftless GBM in tick time, using the real tick timestamps and each hour's realised volatility, run through the identical pipeline; its mean net $R$ must equal $-c/S$ within 2 SE (fill-engine check).
    - *Round-number shift:* repeat with all round levels moved by a random offset of 10–40 pips (B = 200), to measure how much of any edge comes from the 00/50 room rule.
- **Regime table:** mean net $R$ by year and by daily-range tercile.

## 11. Acceptance tests

1. **Warm-up:** no armed trigger before bar 262 of the data set or after a gap reset.
2. **Determinism:** two runs on identical inputs produce byte-identical trade logs.
3. **State legality:** every logged transition appears in the state table (Section 3.4); the test fails on any other.
4. **Boundary equality:** with $H_s + 1$ pip exactly equal to a tick's bid, the trigger fires; with ROOM exactly 14.0 pips, the trade is admitted; with EMA slope exactly 3.0 pips, dominance is true; a swing high requires strict $>$ on the left and $\ge$ on the right.
5. **Cost accounting:** total commission = number of fills $\times$ 2 sides $\times$ 0.35 pip, to floating-point tolerance; total slippage = fills $\times$ 0.1 + stop-outs $\times$ 0.2 pip.
6. **No bar-level resolution:** a synthetic bar whose range covers both stop and target must resolve by tick order.
7. **Null check:** on the GBM twin, the win rate is within 2 SE of 1/3 and mean net $R$ within 2 SE of $-c/S$.
8. **Replay:** the hand-computed toy series below (setup detector unit test, with $\text{DOM}$, $\text{SES}$, $\text{NEWS}$, $\text{FR}$, ROOM and warm-up stubbed to pass, $\overline{\text{rng}}$ computed over the available prior bars) must arm exactly one trigger at the stated bar and level.

**PB toy series (long).** Prices in pips above 1.1000; columns O, H, L, C:

| Bar | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| O | 0 | 18 | 15 | 12 | 14 | 16 | 17 | 18 | 19 | 18 |
| H | 20 | 19 | 16 | 15 | 17 | 20 | 19 | 20 | 19 | 20 |
| L | 0 | 14 | 10 | 11 | 13 | 15 | 16 | 17 | 17 | 18 |
| C | 18 | 15 | 12 | 14 | 16 | 17 | 18 | 17 | 17 | 20 |

EMA stubbed at 17. Expected: barrier $B = 20$ (touches at bars 1, 2, 6–10); no signal at bars 1–9 (bar 8 fails PB2 because $H_5 = 17$; bar 9 is a bear bar); signal at bar 10; trigger $E = 1.1021$.

## 12. Reference pseudocode (JForex `IStrategy`)

```java
// Bar convention: getBar(..., 1) = last CLOSED 5-min bar (OFFSET_1). Never index 0.
public void onBar(Instrument inst, Period p, IBar askBar, IBar bidBar) throws JFException {
    if (inst != EURUSD || p != Period.FIVE_MINS) return;
    List<IBar> b = history.getBars(EURUSD, Period.FIVE_MINS, OfferSide.BID,
                   Filter.WEEKENDS, 300, history.getBar(EURUSD, Period.FIVE_MINS, OfferSide.BID, 1).getTime(), 0);
    Bars x = Bars.roundToPip(b);            // pattern logic on full-pip copies
    if (!x.warm(262) || state != FLAT) { logBlockedIfSignal(x); return; }
    Signal sig = detect(x);                 // setup-specific predicate, uses bars <= s only
    if (sig != null && commonGate(x, sig)) { // DOM, SES, NEWS, FR, range, colour, ROOM
        trigger = sig.dir > 0 ? sig.high + PIP : sig.low - PIP;
        armedUntil = x.closeTime(0) + 2 * FIVE_MIN; state = sig.dir > 0 ? ARMED_L : ARMED_S;
    } else if (isArmed()) checkCancel(x);  // close beyond signal bar, expiry, gates
}
public void onTick(Instrument inst, ITick t) throws JFException {
    if (isArmed() && t.getTime() > signalClose) {          // strictly after bar close: lookahead guard
        boolean hit = state == ARMED_L ? t.getBid() >= trigger : t.getBid() <= trigger;
        if (hit) {
            double fill = state == ARMED_L ? t.getAsk() + 0.1 * PIP : t.getBid() - 0.1 * PIP;
            double sl = state == ARMED_L ? fill - 10 * PIP : fill + 10 * PIP;
            double tp = state == ARMED_L ? fill + 20 * PIP : fill - 20 * PIP;
            engine.submitOrder(label(), EURUSD, state == ARMED_L ? OrderCommand.BUY : OrderCommand.SELL,
                               units / 1e6, 0, 0, sl, tp);   // amount in MILLIONS: 12,000 units = 0.012
            state = state == ARMED_L ? LONG : SHORT;
        }
    }
    if (isOpen() && berlinTime(t) >= 21_00) closeAtMarket("X3");
}
```

Platform traps: (1) `OFFSET_0`/index 0 is the forming bar and leaks the future; (2) `amount` is in millions; (3) JForex stop-loss on a long triggers on **bid**, matching X2, but the visual tester's "bar" mode resolves brackets on bars — run in **tick** mode only; (4) `setTrailingStep` is not used. The research pipeline in Python must implement the same functions (`detect`, `commonGate`, `checkCancel`) and is the source of all reported statistics.

## 13. Open questions for the originator

1. The frozen news calendar source (Register A6): which archived export will be used, so its hash can be recorded before testing?
2. Actual commission tier and measured session spread on the account; the cost model uses the Dukascopy base tier.
3. Should sloped (angular) pattern lines be added as a v2 detector? Volman uses both; v1 tests horizontal only.

## References

- Volman, B. (2014). *Understanding Price Action: Practical Analysis of the 5-Minute Time Frame*. Light Tower Publishing. ISBN 978-90-822786-0-6.
- Osler, C. L. (2003). Currency orders and exchange rate dynamics. *Journal of Finance*, 58(5), 1791–1819.
- Osler, C. L. (2005). Stop-loss orders and price cascades in currency markets. *Journal of International Money and Finance*, 24(2), 219–241.
- Neely, C. J. & Weller, P. A. (2003). Intraday technical trading in the foreign exchange market. *Journal of International Money and Finance*, 22(2), 223–237.
- Crabel, T. (1990). *Day Trading with Short Term Price Patterns and Opening Range Breakout*. Traders Press.
- Connors, L. & Raschke, L. B. (1995). *Street Smarts: High Probability Short-Term Trading Strategies*. M. Gordon Publishing.
- Edwards, R. D. & Magee, J. (1948/2018). *Technical Analysis of Stock Trends*, 11th ed. CRC Press.
- Lo, A. W. (2002). The statistics of Sharpe ratios. *Financial Analysts Journal*, 58(4), 36–52.
- Bailey, D. H. & López de Prado, M. (2014). The deflated Sharpe ratio. *Journal of Portfolio Management*, 40(5), 94–107.
- Shreve, S. E. (2004). *Stochastic Calculus for Finance II: Continuous-Time Models*. Springer (first-passage and optional stopping).
