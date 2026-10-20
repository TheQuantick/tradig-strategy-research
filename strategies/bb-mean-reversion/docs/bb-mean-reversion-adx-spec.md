---
title: "Model Specification: Bollinger Band Mean Reversion with an ADX Range Filter (FX, 12 pairs, 4 timeframes)"
subtitle: "Re-entry inside the 20-bar, 2-sigma Bollinger Bands while ADX(14) < 25, half out at the middle band and half at the opposite band, 1.5 ATR stop, ADX > 30 exit, on 5-minute, 15-minute, 1-hour and 4-hour Dukascopy bars"
date: "2026-10-20 (rev. 3)"
---

*Source idea: `docs/BB Mean reversion with ADX.md`. Every value below is either stated there or confirmed by the originator in the Ambiguity Register (Section 8).*

*Revision 3: the originator confirmed register items 21 (IS/OOS split) and 24–26 (minimum trade count, 5-minute intrabar resolution, JForex validation scope) on 2026-10-20. Every register item is now settled and there are no open questions.*

*Revision 2 applies the originator's decisions on the register (2026-10-20):*

- *The model is tested on four timeframes: 5 minutes, 15 minutes, 1 hour and 4 hours. Each timeframe is a separate, complete run, with every indicator (ATR included) computed on that timeframe's bars. This raises the trial count from 12 to 48 (Section 9).*
- *RSI is dropped from this strategy. It is redundant with the band re-entry and will be studied as a separate strategy.*
- *All other register items are confirmed as proposed, except item 21 (IS/OOS split), which was not answered and stays as proposed (Section 13).*
- *New register items 24–26 cover what the extra timeframes need: the minimum trade count, intrabar resolution on 5-minute bars, and the JForex validation scope.*

# 1. Summary

The model buys when a bar closes back inside the lower Bollinger Band after touching or closing below it, and sells short on the mirror image at the upper band. It only does so while ADX(14) is below 25, that is, while the market is not trending. Half the position is closed at the middle band, the other half at the opposite band, and the whole position is closed by a stop 1.5 ATR(14) from entry or when ADX rises above 30.

The bet is that, in a market without a trend, a move to a 2-sigma extreme of the last 20 bars is followed by a move back toward the 20-bar average that is larger than a random walk would give.

The same rules run separately on four timeframes. The expected holding period is about 5 to 15 bars for the first half and longer for the second half. That is an estimate from the exit rules; Section 10 measures it.

| Timeframe | 5 to 15 bars is about |
| --- | --- |
| 5 minutes | 25 to 75 minutes |
| 15 minutes | 1¼ to 3¾ hours |
| 1 hour | 5 to 15 hours |
| 4 hours | 1 to 2½ trading days |

**Terminology.**

- *Timeframe (TF)*: the bar length a run trades on. Each run uses one timeframe for its signals, bands, ADX and ATR.
- *Bollinger Bands BB(20, 2)*: a 20-bar simple moving average of the close (the *middle band*), with an *upper band* and a *lower band* 2 standard deviations of the same 20 closes above and below it.
- *ADX(14)*: Average Directional Index (Wilder, 1978), a 0 to 100 measure of trend strength that ignores direction. Low values mean a range-bound market.
- *ATR(14)*: Average True Range (Wilder), how much price normally moves per bar of the traded timeframe.
- *Half A / half B*: the two equal parts of each position. Half A targets the middle band, half B the opposite band.
- *R*: a position's result divided by its initial risk (entry fill to stop, times the full size). A position that stops out with both halves exactly at the stop is −1R before costs.
- *Swap*: the overnight financing an FX position pays or earns at each daily rollover.
- *IS/OOS*: in-sample / out-of-sample. *bp*: basis point, 0.01%. *pip*: 0.0001 (0.01 for JPY-quoted pairs).

## 1.1 Structural non-novelty

This is the textbook Bollinger Band "re-entry" fade with a trend filter. It is close to the setups in Bollinger (2001) and in many retail systems, for example the "Bollinger Band bounce with ADX filter". The only parts that are not textbook are the exact constants (ADX 25 to enter, 30 to exit, 1.5 ATR stop) and the split exit. Nothing here is new signal logic.

The ADX filter only *removes* entries and adds one exit. The spec therefore runs the same system without either ADX rule as a mandatory control (run U, Section 9) and measures how often each ADX rule binds (Section 10).

# 2. Hypothesis and null

**Claim.** Two separate claims, and each can be false on its own. Both are tested per pair and per timeframe.

- **H1 (system edge).** The complete system has a positive mean net result per position: $E[R_{\text{net}}] > 0$.
- **H2 (filter value).** Band re-entries taken while ADX(14) < 25 do better than band re-entries taken while ADX(14) ≥ 25: $E[R \mid \text{ADX} < 25] > E[R \mid \text{ADX} \ge 25]$, both measured without the ADX rules (run U).

**Null.** A position $i$ has direction $s_i \in \{+1, -1\}$ and two halves $h \in \{A, B\}$ of equal size $U_i/2$. Both halves enter at fill $P^{\text{in}}_i$; half $h$ exits at $P^{\text{out}}_{i,h}$. Its gross P&L in the quote currency is:

$$\Large \text{P\&L}_i = s_i\,\frac{U_i}{2} \sum_{h \in \{A,B\}} \left(P^{\text{out}}_{i,h} - P^{\text{in}}_i\right)$$

Every entry and exit time is decided only from prices that have already happened (a *stopping time*), and every hold ends at the latest at the end of the data. If the price is a martingale (the expected next price equals the current price), the optional stopping theorem applies to each half separately:

$$\Large E\left[P^{\text{out}}_{i,h} - P^{\text{in}}_i \,\middle|\, \mathcal{F}_i\right] = 0 \;\Rightarrow\; E[\text{P\&L}_i] = 0 \text{ gross}, \quad E[\text{P\&L}_i] = -\text{costs}_i < 0 \text{ net}$$

where $\mathcal{F}_i$ is everything known at the entry fill. So under the null, the band extreme and the ADX filter have no value. The near targets and the far stop only change the shape of the outcomes: a high win rate with small wins and rarer, larger losses, with the same zero mean. The null for H1 is $E[\text{P\&L}_i] = 0$ gross. The null for H2 is $E[R \mid \text{ADX} < 25] = E[R \mid \text{ADX} \ge 25]$.

**Why the win rate is not evidence.** With a target about 2 standard deviations of the last 20 closes away and a stop 1.5 ATR away, a high win rate is expected even under the null. Only the mean R, net of costs, tests the claim.

**What would falsify it (stated before any run).**

- H1 is falsified on a pair and timeframe if the OOS net mean R is not above zero at Holm-adjusted one-sided $p < 0.05$ over the 48 pair–timeframe trials (Section 9).
- H2 is not supported on a pair and timeframe if, in run U, the positions entered with ADX ≥ 25 have a mean R at or above that of the positions entered with ADX < 25.

# 3. Signal and position definition

## 3.1 Notation

- All rules are written for one run on one timeframe. "Bar" means a bar of that timeframe.
- `t` is the **signal bar**: the bar whose close is evaluated. `t+1` is the next bar; its open is the fill for entries and for the ADX exit.
- Signals and indicators use **bid** prices. `O[k]`, `H[k]`, `L[k]`, `C[k]` are the bid open, high, low and close of bar `k`. Ask prices are written `O_ask[k]`, `H_ask[k]`, and so on.
- All indicators at bar `t` are computed from bars up to and including `t`. They are known at the close of `t`, which is when the decision is made, so this is not lookahead. Unlike a channel breakout, a band re-entry *should* include the signal bar's own close in its band.
- Exit levels used **inside** bar `k` (the targets) come from the bands of bar `k-1`, the last closed bar.
- Inside a bar, the stop and the two targets are resolved on **5-minute** bars (Section 3.6).

## 3.2 Indicators

All indicators use bars of the traded timeframe. Periods are in bars of that timeframe.

| Name | Formula | Period | Price | Read at |
| --- | --- | --- | --- | --- |
| `MID[t]` | $\frac{1}{20}\sum_{j=0}^{19} C[t-j]$ | 20 | bid close | bars `t-19 … t` |
| `SD[t]` | population standard deviation of `C[t-19 … t]`: $\sqrt{\frac{1}{20}\sum_{j=0}^{19}(C[t-j]-\text{MID}[t])^2}$ | 20 | bid close | bars `t-19 … t` |
| `UB[t]`, `LB[t]` | $\text{MID}[t] \pm 2\,\text{SD}[t]$ | 20 | bid close | bars `t-19 … t` |
| `ADX[t]` | Wilder ADX(14), as in TA-Lib (which JForex's `IIndicators.adx` follows): +DM, −DM and TR smoothed with Wilder's recursion ($\alpha = 1/14$), DX = 100·\|+DI − −DI\| / (+DI + −DI), ADX = Wilder-smoothed DX | 14 | bid H/L/C | through bar `t` |
| `ATR[t]` | Wilder ATR(14), as in TA-Lib: $TR_k = \max(H_k - L_k, \lvert H_k - C_{k-1}\rvert, \lvert L_k - C_{k-1}\rvert)$, $\text{ATR}_k = (13\,\text{ATR}_{k-1} + TR_k)/14$, seeded with the mean of the first 14 TR values | 14 | bid H/L/C | through bar `t` |

The standard deviation is the **population** one (divide by 20), as in TA-Lib, JForex `bbands` and Bollinger's own definition. Pandas' `rolling().std()` divides by 19 by default (Section 12, platform traps).

**ATR is frozen at the entry signal bar** and used for that position's stop and size until it closes. Because ATR is measured on the traded timeframe, the stop is wider on slower timeframes: the median stop on EURUSD is 4.6 bp on 5-minute bars, 8.6 bp on 15-minute, 18.1 bp on 1-hour and 38.1 bp on 4-hour bars (Section 6).

**Warm-up.** No signal is evaluated before bar index **300** (0-based) of the traded timeframe. ADX smooths twice and has infinite memory; after 300 bars the weight of its seed is negligible (about $2 \times 10^{-10}$), so implementations that seed differently agree. In the `data/raw` files bar 300 starts at the same time for every pair:

| Timeframe | Bar 300 starts (UTC) |
| --- | --- |
| 5 minutes | 2014-09-02 04:00 |
| 15 minutes | 2014-09-04 06:00 |
| 1 hour | 2014-09-17 15:00 |
| 4 hours | 2014-11-10 02:00 |

## 3.3 Entry conditions

Entries are evaluated at the close of bar `t` only when the position is FLAT.

$$\Large \text{LONG}[t] \iff \text{ADX}[t] < 25 \;\wedge\; C[t] > \text{LB}[t] \;\wedge\; C[t] < \text{MID}[t] \;\wedge\; \big(L[t] \le \text{LB}[t] \;\vee\; C[t-1] \le \text{LB}[t-1]\big)$$

$$\Large \text{SHORT}[t] \iff \text{ADX}[t] < 25 \;\wedge\; C[t] < \text{UB}[t] \;\wedge\; C[t] > \text{MID}[t] \;\wedge\; \big(H[t] \ge \text{UB}[t] \;\vee\; C[t-1] \ge \text{UB}[t-1]\big)$$

In words, for a long:

1. **Filter:** the market is range-bound at the close of `t` (ADX below 25).
2. **Trigger:** price reached the lower band, either on this bar (the low touched or crossed it) or on the previous bar (it closed at or below it).
3. **Confirmation:** this bar closed back inside the band. A single bar that touches the band and closes inside counts as both trigger and confirmation.
4. **Room to the target:** the close is still below the middle band, so the first target has not already been reached.

Equality rules:

- "Touch" and "close below/above" include equality (`≤`, `≥`). A low exactly at the lower band is a touch.
- "Back inside" is strict (`>`, `<`). A close exactly on the band is not inside.
- The ADX filter is strict: ADX exactly 25 blocks the entry.
- The middle-band condition is strict: a close exactly on the middle band gives no entry.

A long and a short cannot fire on the same bar (one needs `C < MID`, the other `C > MID`). In run U (Section 9) the ADX condition is always true.

## 3.4 Exits

Each position has the exits below. They are independent of the entry rules. Half A and half B share the stop, the ADX exit and the end-of-data exit; each half has its own target.

**(E1) Stop.** Both halves share one fixed stop, set at the entry fill and never moved:

$$\Large \text{Stop} = \begin{cases} P^{\text{in}} - 1.5\,\text{ATR}[t] & \text{long} \\ P^{\text{in}} + 1.5\,\text{ATR}[t] & \text{short} \end{cases}$$

$P^{\text{in}}$ is the actual entry fill and `t` the entry signal bar. A long stop triggers on the bid, a short stop on the ask. The stop stays where it is after half A closes.

**(E2) Target 1, half A only: the middle band.** During bar `k`, the level is `MID[k-1]`, the middle band of the last closed bar. It is updated at every close.

- A long's half A closes when the **bid** reaches `MID[k-1]`; a short's when the **ask** reaches it.
- On the entry fill bar `t+1` the level is `MID[t]`.

**(E3) Target 2, half B only: the opposite band.** The same way, with `UB[k-1]` for a long and `LB[k-1]` for a short.

- If half A is still open when price reaches the opposite band (only possible inside one 5-minute bar, or after a gap), both halves close: each at its own level, or at the 5-minute open if that open is already beyond it.

**(E4) ADX exit.** At the close of each bar `t` while any half is open:

$$\Large \text{ADX\_EXIT}[t] \iff \text{ADX}[t] > 30$$

- Strict: ADX exactly 30 does not exit.
- Everything still open closes at the open of `t+1`: a long sells at `O[t+1]` (bid), a short buys back at `O_ask[t+1]` (ask).
- E4 is first evaluated at the close of the entry fill bar `t+1`.
- ADX between 25 and 30 does **not** close a position; it only blocks new entries.

**(E5) End of data.** Anything still open at the close of the last bar used is closed at that close (bid for a long, ask for a short) and tagged `END_OF_DATA`. It is included in all statistics and reported separately.

There is no time stop.

**After an exit.**

- A position closed inside bar `t` (by E1, E2 or E3) is FLAT at the close of `t`, and an entry at that close is legal, in either direction.
- A bar whose close signals E4 closes the position only. No entry is evaluated at that close. (ADX above 30 would block it anyway.)
- There is no cool-down after a stop. A new signal can re-enter right away.
- There is no direct reversal: a position never goes from long to short without being FLAT at a close in between.

## 3.5 Position size

At the close of signal bar `t`, with $E_t$ the mark-to-market equity at that close:

$$\Large D = 1.5\,\text{ATR}[t], \qquad U = 2000 \left\lfloor \frac{\min\!\left(\dfrac{\rho\, E_t}{D \cdot V_t},\; \dfrac{20\, E_t}{C_{\text{mid}}[t] \cdot V_t}\right)}{2000} \right\rfloor, \qquad \rho = 0.01$$

- $D$ is the stop distance in price. The stop is placed $D$ from the actual fill (E1), so the loss at the stop does not depend on the gap between the signal close and the fill (Section 5).
- $V_t$ converts the quote currency to USD, and $C_{\text{mid}}[t]$ is the mid close (Section 5).
- The first term risks 1% of equity at the stop. The second is the 20× leverage cap on USD notional. The size is the smaller of the two.
- $U$ is rounded **down** to a multiple of 2,000 units, so the two halves are equal multiples of 1,000 units.
- If $U = 0$, the entry is skipped and logged.

## 3.6 Intrabar resolution on 5-minute bars

The stop and the two targets are hit inside bars, and their order matters. They are resolved on the 5-minute bid and ask bars of `data/raw`, in time order:

- **15-minute, 1-hour and 4-hour runs:** on the 5-minute bars that fall inside the bar (3, 12 and 48 of them).
- **5-minute run:** there is no finer data, so each 5-minute bar is its own single step. The order inside it is unknown and the worst case is assumed (stop first). This is a real limitation of the 5-minute run: Section 7 and the JForex tick validation (Section 11.2) cover it.

For each 5-minute bar `j` of a long (shorts mirror, with bid and ask swapped):

1. **Stop first.** If `O_bid[j] ≤ stop`, everything open closes at `O_bid[j]`. Else if `L_bid[j] ≤ stop`, it closes at `stop`. Nothing else happens on this bar.
2. **Then target 1** (half A, if open). If `O_bid[j] ≥ MID[k-1]`, half A closes at `O_bid[j]`; else if `H_bid[j] ≥ MID[k-1]`, at `MID[k-1]`.
3. **Then target 2** (half B). If `O_bid[j] ≥ UB[k-1]`, half B (and half A, if still open) closes at `O_bid[j]`; else if `H_bid[j] ≥ UB[k-1]`, at `UB[k-1]`.

Putting the stop first assumes the worst case inside a 5-minute bar. On the 15-minute and slower runs, a 5-minute bar that spans both the stop and a target needs a range above 1.5 ATR(14) of the traded bar, so this should be rare. On the 5-minute run it is common, because the stop is only 1.5 ATR of a 5-minute bar. Section 10 counts it for every run.

On the entry fill bar `t+1`, the first 5-minute bar is the one that opens with it; the fill is at its open, and the stop and targets are live from that 5-minute bar on, including its open. On the 5-minute run this means a 5-minute bar whose open is the entry fill is also checked for the stop and the targets. An E4 exit always fills at the bar's open, before any 5-minute bar of that bar is processed.

**5-minute data gaps.** If a bar has no 5-minute bars, it is resolved on the bar itself with the same three steps, and logged. If the 5-minute extremes disagree with the bar, the 5-minute path decides intrabar events and the bar decides signals; such bars are counted (Section 10).

## 3.7 State table

The model is an **event-driven state machine**. Its memory is the open position, its two halves, its fixed stop and its frozen ATR. The signal itself looks back one bar (the trigger can be on `t-1`) but needs no other state.

| From | Event | To | Action |
| --- | --- | --- | --- |
| FLAT | `LONG[t]` or `SHORT[t]`, $U > 0$ | OPEN(A+B) | Enter both halves at the open of `t+1`; stop at fill ∓ 1.5 ATR |
| FLAT | signal, $U = 0$ | FLAT | Log the skip |
| OPEN(A+B) | target 1 | OPEN(B) | Close half A |
| OPEN(A+B) | target 2 reached in the same 5-minute bar or on a gap | FLAT | Close both halves |
| OPEN(A+B) or OPEN(B) | stop (E1) | FLAT | Close everything open |
| OPEN(B) | target 2 (E3) | FLAT | Close half B |
| OPEN(A+B) or OPEN(B) | `ADX[t] > 30` at the close of `t` (E4) | FLAT | Close everything open at the open of `t+1` |
| OPEN(A+B) or OPEN(B) | last bar used (E5) | FLAT | Close at that close |
| OPEN(A+B) or OPEN(B) | any entry signal | unchanged | Ignored |
| LONG ↔ SHORT | any | — | **illegal** |

**Precedence:** inside a 5-minute bar, stop, then target 1, then target 2. At a bar close, E4 is evaluated only for an open position, and entries only when FLAT.

# 4. Timing and execution semantics

| Field | Specification |
| --- | --- |
| Bar indexing | Rows of the traded timeframe's file in timestamp order. `timestamp` is the bar's **open** time in UTC. A decision at bar `t` reads bands, ADX and ATR through `t`, and `C[t-1]`, `LB[t-1]`, `UB[t-1]`. Targets inside bar `k` use the bands of `k-1`. No value from a bar that has not closed is read. |
| Signal timestamp | Close of bar `t`, which is the open time of bar `t+1`. |
| Fill timestamp | Entries and E4 exits: open of `t+1` (a long buys at ask and sells at bid; a short the reverse). Stops and targets: the 5-minute bar where they trigger, at the prices in Section 3.6. E5: the last close. |
| Return accrual | Per half, from the entry fill to that half's exit fill. Net P&L = gross − commission − swaps, in USD (Section 6). Mark-to-market equity is sampled at each bar close for the equity curve. |
| Partial bars | The last row of each file is used only if all of its 5-minute bars exist. The 5-minute data ends at 2026-09-02 02:55 UTC, so the last bar used opens at 02:55 (5m), 02:45 (15m) and 02:00 (1h) on 2026-09-02. The last 4h row (2026-09-02 01:00) is incomplete and dropped; the last 4h bar used opens at 2026-09-01 21:00 UTC. |
| Weekend/holiday gaps | Not in the files. Positions are carried across them. A stop or target that is gapped through fills at the first 5-minute open after the gap. A signal on Friday's last bar fills at the open of Sunday's first bar. Bands, ADX and ATR are computed on consecutive rows, ignoring the gap. |
| Bar grid | The `data/raw` 5-minute, 15-minute and 1-hour bars start on whole UTC periods, the same grid JForex uses. The `data/raw` 4-hour bars follow the New York close grid (they start at 21:00 or 22:00 UTC depending on daylight saving), while JForex builds 4-hour bars on 00:00 UTC boundaries. The research run uses the `data/raw` bars as they are; the 4-hour JForex validation needs a rebuilt grid (Section 11.2). |
| Warm-up | No signal before bar index 300 of the traded timeframe (Section 3.2). |

# 5. Position sizing and risk

**Accounts.** Each pair and timeframe is backtested as its own USD account starting at **50,000 USD**. One position at a time per account; no pyramiding.

**Conversion.** $V_t$ is the USD value of a 1.0 move in the pair's price, per unit of base currency. It uses the **mid** close, $(C + C_{\text{ask}})/2$, of a conversion pair at the signal bar, on the same timeframe. All conversion pairs are in the set and all files of one timeframe share the same timestamps.

| Pairs | Quote currency | $V_t$ |
| --- | --- | --- |
| EURUSD, GBPUSD, AUDUSD, NZDUSD | USD | 1 |
| USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY | JPY | 1 / USDJPY mid |
| USDCAD | CAD | 1 / USDCAD mid |
| USDCHF | CHF | 1 / USDCHF mid |
| EURGBP | GBP | GBPUSD mid |

USD notional is $U \cdot C_{\text{mid}}[t] \cdot V_t$. Gross P&L in the quote currency is converted to USD with $V$ at the bar where each half exits: that bar's open mid for E4 fills, and its close mid for stop, target and end-of-data fills.

**Risk per position.** 1% of mark-to-market equity at the stop. The size uses the stop distance $D$, and the stop is placed exactly $D$ from the actual fill, so the loss at the stop is $U \cdot D \cdot V$, at most 1% of equity, whatever the gap between the signal close and the fill. The realised loss can still differ, for three reasons, all reported (Section 10):

- Flooring and the leverage cap make it smaller.
- A gapped stop fills at the 5-minute open beyond the stop and loses more than 1R.
- $V$ moves between the signal bar and the exit, which changes the USD value slightly on non-USD-quoted pairs.

**Quantisation.** Floor to 2,000 units, so realised risk stays at or below budget. The drag is below $2{,}000/U^{*}$, where $U^{*}$ is the unrounded size, so under 1% whenever $U^{*}$ is above 200,000 units. The developer reports the mean and maximum per pair and timeframe.

**Leverage cap.** 20× mark-to-market equity in USD notional, applied by reducing the size (Section 3.5), not by skipping the trade. A capped position risks less than 1%. The cap binds when ATR(14) is below $0.01/(1.5 \times 20) \approx 3.3$ bp of price. Measured on `data/raw` bars from bar 300 on:

| Timeframe | Median ATR(14) (bp of price) | Median notional at 1% risk | Share of bars where the cap binds |
| --- | --- | --- | --- |
| 5 minutes | 2.9 (USDCAD) to 5.1 (AUDJPY, NZDJPY) | 13× to 23× | 12% (NZDJPY) to 61% (USDCAD) |
| 15 minutes | 5.4 (USDCAD) to 9.1 (NZDJPY) | 7× to 12× | 0.1% (AUDJPY, NZDJPY) to 15% (EURGBP) |
| 1 hour | 11.5 (EURGBP) to 18.7 (NZDJPY) | 3.6× to 5.8× | 0% |
| 4 hours | 23.6 (EURGBP) to 38.6 (AUDJPY) | 1.7× to 2.8× | 0% |

So on the **5-minute** run, a large share of positions are capped and risk less than 1%. This does not change the test statistic, because R is measured against each position's own initial risk. It does change the equity curve, and the developer reports the share of capped positions and their mean realised risk.

**Worked example.** EURUSD long on 1-hour bars, equity 50,000 USD, signal close 1.10000, ATR = 0.00130 (13 pips).

- $D = 1.5 \times 0.00130 = 0.00195$. Risk size $= 500 / 0.00195 = 256{,}410$ EUR. Leverage size $= 1{,}000{,}000 / 1.1 = 909{,}090$ EUR. The smaller is 256,410.
- $U = 2000 \lfloor 256{,}410 / 2000 \rfloor = 256{,}000$ EUR, so half A = half B = 128,000 EUR. Quantisation drag: 0.16%.
- Fill at an ask of 1.10010: stop at $1.10010 - 0.00195 = 1.09815$. Loss if both halves stop exactly there: $256{,}000 \times 0.00195 = 499.20$ USD before costs, which is 1R.
- Notional at fill ≈ 281,600 USD, 5.6× equity.

The same trade on 5-minute bars with ATR = 0.00030 (3 pips): $D = 0.00045$, risk size $= 1{,}111{,}111$ EUR, above the 909,090 cap, so $U = 908{,}000$ EUR and the risk at the stop is $908{,}000 \times 0.00045 = 408.60$ USD, 0.82% of equity.

# 6. Cost model

| Component | Rule |
| --- | --- |
| Spread | Paid through fills, which use the `data/raw` ask and bid series. Each half pays it once at entry and once at its exit. |
| Commission | 35 USD per 1,000,000 USD of notional, per side: 0.0035% of notional on every fill (the entry of both halves and each half's exit). This is Dukascopy's entry-tier rate, frozen in this repository's FX specs. |
| Slippage | None beyond the fill rules. Market orders fill at the bar open on the correct side. Stops and targets fill at their level, or at the 5-minute open when gapped. Bar data cannot show slippage inside a 5-minute bar, so stop fills in fast markets are slightly optimistic (Section 7). |
| Swaps | The reconstructed per-pair swap tables used by this repository's FX studies, applied to each half at every rollover it is held through. A rollover at 17:00 America/New_York at time R is charged when entry fill time < R ≤ the half's exit fill time. Wednesday triples follow the table. Swap pips × pip size × size of the half is converted to USD with $V$ at that rollover. Sources: <br>- 11 pairs: `strategies/MW-with-trend_filter/data/swaps/<PAIR>_swaps.parquet` (read-only). <br>- GBPJPY: `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet` (read-only). |

**Two cost ratios.** The one-way cost in return units is $c_{\text{one-way}} = \tfrac{1}{2}\,\text{spread} + 0.0035\%$, using the median half-spread at the bar open. The median half-spread is almost the same on every timeframe (within 0.04 bp), so one value per pair is shown. $\sigma_{\text{bar}}$ is the standard deviation of bid close-to-close log returns on the traded timeframe. Everything was measured on the full `data/raw` files (spread, volatility and ATR only, no signal or P&L); the developer re-measures them on the IS window and reports them.

1. **Against volatility over the holding period**, the standard check, with $T = 10$ bars:

$$\Large \frac{C}{\sigma(T)} = \frac{c_{\text{one-way}}}{\sigma_{\text{bar}}\sqrt{T}}$$

2. **Against the trade's own risk**, which matters more here because the wins are small: the round-trip cost as a share of 1R, $2\,c_{\text{one-way}} / (1.5\,\text{ATR}/P)$, at the median ATR(14) of the traded timeframe.

| Pair | $c_{\text{one-way}}$ (bp) | $C/\sigma(T)$ 5m | 15m | 1h | 4h | Round trip / 1R 5m | 15m | 1h | 4h |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EURUSD | 0.48 | 0.050 | 0.029 | 0.015 | 0.008 | 0.21 | 0.11 | 0.05 | 0.03 |
| USDJPY | 0.51 | 0.048 | 0.028 | 0.014 | 0.007 | 0.20 | 0.11 | 0.05 | 0.03 |
| GBPUSD | 0.69 | 0.062 | 0.037 | 0.019 | 0.009 | 0.26 | 0.14 | 0.07 | 0.03 |
| EURGBP | 0.88 | 0.091 | 0.055 | 0.029 | 0.015 | 0.39 | 0.21 | 0.10 | 0.05 |
| EURJPY | 0.63 | 0.056 | 0.033 | 0.017 | 0.009 | 0.22 | 0.12 | 0.06 | 0.03 |
| GBPJPY | 0.88 | 0.067 | 0.039 | 0.020 | 0.010 | 0.26 | 0.15 | 0.07 | 0.04 |
| AUDUSD | 1.05 | 0.081 | 0.048 | 0.024 | 0.013 | 0.31 | 0.17 | 0.08 | 0.04 |
| AUDJPY | 0.78 | 0.053 | 0.032 | 0.016 | 0.008 | 0.20 | 0.12 | 0.06 | 0.03 |
| NZDUSD | 1.20 | 0.089 | 0.053 | 0.027 | 0.014 | 0.34 | 0.19 | 0.09 | 0.04 |
| NZDJPY | 1.03 | 0.070 | 0.042 | 0.022 | 0.012 | 0.27 | 0.15 | 0.08 | 0.04 |
| USDCAD | 0.79 | 0.089 | 0.052 | 0.026 | 0.014 | 0.36 | 0.20 | 0.09 | 0.04 |
| USDCHF | 0.91 | 0.072 | 0.043 | 0.023 | 0.012 | 0.36 | 0.20 | 0.09 | 0.05 |

**Reading the two ratios, timeframe by timeframe.**

- **5 minutes: costs are first-order.** Against volatility the ratio is 0.05 to 0.09, at or above the second-order line. Against risk, a round trip costs **20% to 39% of 1R** at the median. A typical win at the middle band is a fraction of 1R, so costs can take most of each win. A negative net result on 5-minute bars can largely be a cost effect, and the zero-cost counterfactual (Section 10) is needed to tell the two apart.
- **15 minutes: costs are material.** Second-order against volatility on most pairs (0.03 to 0.06), but a round trip costs 11% to 21% of 1R.
- **1 hour: costs matter but do not dominate.** 0.014 to 0.029 against volatility; 5% to 10% of 1R.
- **4 hours: costs are second-order** on both ratios: below 0.015, and 3% to 5% of 1R. Here swaps matter more, because a hold of one to two and a half days crosses several rollovers.

Two more points apply to all timeframes:

- Spreads are wider around the daily rollover (21:00 to 23:00 UTC), when ranging conditions are common. The medians above are over all hours, so entries in those hours cost more than the table says. This hits the 5-minute and 15-minute runs hardest. Section 10 reports the spread actually paid.
- **Swaps are not in these ratios.** They are reported separately per pair, timeframe and direction.

# 7. Data requirements

| Item | Requirement |
| --- | --- |
| Instruments | EURUSD, USDJPY, GBPUSD, EURGBP, EURJPY, GBPJPY, AUDUSD, AUDJPY, NZDUSD, NZDJPY, USDCAD, USDCHF. |
| Timeframes | 5 minutes, 15 minutes, 1 hour, 4 hours. |
| Signal bars | `data/raw/<PAIR>_<TF>_{Bid,Ask}_<start>_2026.09.01.parquet` with `<TF>` = `5 Mins`, `15 Mins`, `Hourly`, `4 Hours`. Columns `timestamp` (UTC, bar open), `open`, `high`, `low`, `close`, `volume`. Within one timeframe all 24 files have identical timestamps. Rows per file: 897,900 (5m), 299,300 (15m), 74,825 (1h), 18,712 (4h). The 5m, 15m and 1h files start at 2014-09-01 03:00 UTC; the 4h files at 2014-09-01 01:00 UTC. |
| 5-minute bars (intrabar) | `data/raw/<PAIR>_5 Mins_{Bid,Ask}_2014.09.01_2026.09.01.parquet`, 2014-09-01 03:00 → 2026-09-02 02:55 UTC. Each 5-minute bar belongs to the bar of the traded timeframe that contains its open time. |
| Price side | Signals, bands, ADX and ATR on **bid** bars. Ask bars are used for long entries, short exits and short stops and targets; mid prices for conversion. Bid and ask are joined on exact timestamps. |
| History | Signals from bar 300 of each timeframe (Section 3.2) to the last bar used (Section 4). |
| Tick data | **Not available.** The stop and targets are intrabar events, and 5-minute bars stand in for ticks. For the 15-minute, 1-hour and 4-hour runs this is a good approximation. **For the 5-minute run it is not:** the signal bar and the intrabar bar are the same, so the order of stop and target inside a bar cannot be seen, and bar data cannot validate it. The stop-first rule makes the 5-minute result pessimistic where both are reachable. The JForex validation (Section 11.2) runs on real ticks and measures the difference. |
| Data-quality gate | Before any metric, check per file: no duplicate timestamps; bid and ask timestamps identical; `low ≤ min(open, close)` and `max(open, close) ≤ high` on every bar; `ask close ≥ bid close`. Known, accepted defects are excluded by exact-value match, using `strategies/bb-breakout-standard/docs/raw-data-ohlc-defects.csv` and `raw-data-negative-spread-exceptions.csv`. The bars stay in the backtest. A new defect stops the run and is listed for the originator. The 5-minute and 15-minute files have not been through this gate in earlier studies, so new defects there are likely; they are listed and need the originator's decision before any metric is reported. |

# 8. Ambiguity Register

All items are resolved by the originator (2026-10-20). Items 2, 6 and 12 were changed by the originator; all others were confirmed as proposed.

| # | Ambiguity in the idea | Interpretation chosen | Rationale | Impact if chosen otherwise |
| --- | --- | --- | --- | --- |
| 1 | Instruments | **Confirmed:** the 12 FX pairs of the previous studies | Same data, swap tables and validation tooling | — |
| 2 | Timeframe | **Originator:** 5 minutes, 15 minutes, 1 hour and 4 hours, each a separate complete run | Set by the originator | Four timeframes give 48 trials instead of 12, and a stricter Holm threshold (Section 9) |
| 3 | "Touches or closes below" and "closes back inside": one bar or two? | **Confirmed:** contact on bar `t` (low ≤ lower band) or bar `t-1` (close ≤ lower band), then a close inside on bar `t` (Section 3.3) | Covers both common readings | — |
| 4 | Equality at the bands | **Confirmed:** touch and close-outside include equality; "inside" is strict | — | — |
| 5 | Entry when the close is already past the middle band | **Confirmed:** no entry | Target 1 would fill at once | — |
| 6 | "Confirmation: close back inside **or** RSI < 30" | **Originator:** RSI is dropped from this strategy. Confirmation is the close back inside | Redundant with the band re-entry; RSI will be studied as a separate strategy | — |
| 7 | Bar for ADX | **Confirmed:** `ADX[t]`, at the signal bar's close | Known at the decision time | — |
| 8 | Primary and secondary target together | **Confirmed:** half A at the middle band, half B at the opposite band | The summary table's "Middle Band → Upper Band" | — |
| 9 | Stop on half B after half A closes | **Confirmed:** unchanged at 1.5 ATR from entry | Not in the idea | — |
| 10 | Time stop | **Confirmed:** none | Not in the idea | — |
| 11 | Targets are moving levels | **Confirmed:** level for bar `k` = band of bar `k-1`, updated at each close, filled intrabar | Only closed-bar values inside a bar | — |
| 12 | ATR: period, timeframe, bar | **Originator:** Wilder ATR(14) on the bid bars **of the traded timeframe**, at the signal bar, frozen for the position | The stop scales with the timeframe being traded | — |
| 13 | "1.5 × ATR from entry": entry price or signal close? | **Confirmed:** from the actual fill | — | — |
| 14 | ADX exit level and timing | **Confirmed:** `ADX[t] > 30` (strict) at a close, everything closes at the next open | Stated in the idea | — |
| 15 | Bollinger standard deviation | **Confirmed:** population (divide by 20) | Bollinger, TA-Lib, JForex | — |
| 16 | Sizing | **Confirmed:** 1% of equity at the stop; 20× leverage cap by reducing size; one position per pair and timeframe; no pyramiding | — | On 5-minute bars the cap binds often (Section 5); this changes equity, not R |
| 17 | Starting equity | **Confirmed:** 50,000 USD per pair and timeframe | — | — |
| 18 | Re-entry after a stop or target | **Confirmed:** allowed at the next qualifying close, no cool-down | — | — |
| 19 | Position open at the end of data | **Confirmed:** closed at the last close, tagged, included | — | — |
| 20 | Platform | **Confirmed:** Python research pipeline, plus one native JForex strategy file validated against Python in the headless tester and usable by hand | — | — |
| 21 | IS/OOS split | **Confirmed:** 66% IS / 34% OOS by calendar time; OOS from 2022-08-01 00:00 UTC, the same date for all timeframes | Same split as the Donchian study, so the two are comparable | — |
| 22 | Currency conversion and swaps | **Confirmed:** mid close of the conversion pair; the reconstructed swap tables | — | — |
| 23 | Significance test | **Confirmed:** one-sided bootstrap of OOS net mean R, Holm over all trials; random-entry control as a robustness label | A sign-flip test would be miscalibrated on this skewed payoff | — |
| 24 | Minimum OOS trade count per timeframe | **Confirmed:** 100 closed OOS positions for every timeframe | The same rule everywhere keeps the verdicts comparable. Even on 4h bars, about 6,400 OOS bars should give well over 100 positions | A lower floor on 4h would accept noisier means |
| 25 | Intrabar resolution on the 5-minute run | **Confirmed:** each 5-minute bar is one step, stop first (Section 3.6) | There is no finer data in `data/raw` | Using the 1-minute or tick data from Dukascopy would need a new download; the JForex tick runs measure the gap instead |
| 26 | JForex validation scope | **Confirmed:** EURUSD, USDJPY and EURGBP on every timeframe. 1h and 4h over 2019-01-01 → 2021-12-31; 15m over 2020-01-01 → 2021-12-31; 5m over 2021-01-01 → 2021-12-31 (Section 11.2) | Every-tick runs on 5-minute bars over three years would be slow; one year of 5-minute bars still gives about 75,000 bars | A longer 5m window catches rarer edge cases but costs tester time and throttled data downloads |

# 9. Pre-registration block

**Frozen parameters (single values, no search):**

| Parameter | Value |
| --- | --- |
| Timeframes | 5 minutes, 15 minutes, 1 hour, 4 hours (four separate runs, not a search) |
| Bollinger Bands | SMA(20) of bid close ± 2 population SD, on the traded timeframe |
| ADX period / entry threshold / exit threshold | 14 / < 25 / > 30 (both strict), on the traded timeframe |
| ATR | Wilder ATR(14), bid, on the traded timeframe, frozen at entry |
| Stop | 1.5 ATR from the entry fill, fixed |
| Targets | Half A: middle band. Half B: opposite band. Levels from the last closed bar |
| Risk per position | 1% of mark-to-market equity at the stop |
| Leverage cap | 20× mark-to-market equity, by reducing size |
| Lot step / minimum | 2,000 units (1,000 per half) |
| Starting equity | 50,000 USD per pair and timeframe |
| Commission | 0.0035% of notional per fill |
| Warm-up | 300 bars of the traded timeframe |
| Intrabar resolution | 5-minute bars, stop → target 1 → target 2 |

**Research runs (Python, all 12 pairs × 4 timeframes, full data):**

- **F (filtered):** the model as specified.
- **U (unfiltered control):** identical, except the ADX entry condition is always true and E4 never fires. U is a control, not a trial. It is used for H2 and is not eligible as a result.
- **R (random-entry control):** the same exits on random entry bars (Section 10), 10,000 replays per pair and timeframe. R is a control, not a trial. It only labels a LEAD (criterion 4 below).

**Windows (by the entry signal bar's open time):**

- **IS:** from bar 300 of the timeframe (Section 3.2) → 2022-07-31 23:59 UTC (7.9 years on 5m, 15m and 1h; 7.7 years on 4h). Used only to check the implementation, re-measure costs, run the JForex validation (Section 11.2) and report descriptive statistics. Nothing is tuned on it.
- **OOS:** 2022-08-01 00:00 UTC → the last bar used (4.1 years). The accept/reject decision uses OOS positions only.
- One continuous run per pair and timeframe covers both windows, so equity carries over. A position belongs to the window that contains its entry signal bar.

**Accept/reject criteria (OOS, per pair and timeframe):**

1. At least **100 closed positions** in the OOS window. If there are fewer, the pair–timeframe is **INSUFFICIENT**, with no verdict.
2. **LEAD** if the net mean R is above 0 **and** its one-sided bootstrap p-value (10,000 resamples of OOS positions, fixed seed; the share of resampled means at or below 0) is below 0.05 after Holm adjustment over the **48** pair–timeframe trials.
3. Otherwise **FAIL**.
4. **Robustness label for a LEAD.** A LEAD is labelled **LEAD (robust)** if its random-entry p-value (run R, Section 10) is also below 0.05 after Holm adjustment over the 48 trials. Otherwise it is labelled **LEAD (timing not confirmed)**. The label never turns a FAIL into a LEAD, or a LEAD into a FAIL.
5. **H2** (descriptive, IS and OOS separately, per pair and timeframe): in run U, compare the mean R of positions entered with `ADX[t] < 25` with those entered with `ADX[t] ≥ 25`. Report the difference with a bootstrap 95% interval. H2 is supported only if the interval is above zero in OOS.

The idea makes no performance claim, so there is no claimed figure to compare against.

**Trial count.** Parameter axis: 1. Timeframe axis: 4. Instrument axis: 12. Total: **48 trials**, Holm over 48. The four timeframes are not independent: they trade the same prices, and a 4-hour range contains many 5-minute ranges. Holm stays valid under this dependence; it is just conservative. The JForex validation runs and the controls U and R are not trials. RSI, a break-even rule or another timeframe later would each be a new pre-registered test with its own trial count.

**Prior use of the data.** This model has not been run on any data. To fill Sections 5 and 6, the spread, return volatility and ATR of the bars were measured on the full files; no signal, position or P&L was computed. The same 12 pairs and years were used by the earlier FX studies in this repository (other mechanisms, mostly on 4h).

**Power statement.** The Sharpe ratio's standard error is about $1/\sqrt{y}$, where $y$ is the calendar span in years, whatever the timeframe or trade frequency:

$$\Large SE(SR) \approx \frac{1}{\sqrt{4.1}} \approx 0.49$$

for one pair and timeframe over the OOS window. After Holm over 48 trials, the smallest p-value must be below 0.05/48 ≈ 0.00104, which needs about 3.1 standard errors: an annual Sharpe of about **1.5**. So this OOS window **can falsify the idea but cannot validate a modest edge**. The 5-minute run's many trades do not change this, because trades in the same week share the same market regime. Pooling pairs or timeframes does not give independent samples either. A LEAD is a reason for a new pre-registered test on fresh data, not a finding.

# 10. Diagnostics the developer must emit

Every diagnostic is reported per pair, per timeframe, per run (F and U), and per window (IS and OOS). A summary table across timeframes is added for the binding rates, costs and mean R.

- **Exit binding rates:** the share of halves closed by E1 (stop), E2 (target 1), E3 (target 2), E4 (ADX) and E5 (end of data), for half A and half B separately; and the share of positions where half A hit target 1 before the stop. An exit that binds on less than about 10% of exits cannot materially change the system. In particular, if E4 binds on under 10% of positions, the ADX exit is close to redundant on that timeframe.
- **Filter binding rate:** of the closes where the band re-entry fires while FLAT (run U), the share with `ADX[t] ≥ 25`, which run F rejects.
- **Same-bar events:** the number of 5-minute bars where the stop and a target were both reachable (resolved stop-first), and of bars resolved without 5-minute bars. On the 5-minute run this count shows how much of the result rests on the stop-first assumption.
- **Lookahead assertion:** for every signal, log the timestamp of the last bar each input used. Assert that bands, ADX and ATR end at `t`, the trigger uses only `t` and `t-1`, every target level used inside bar `k` comes from bar `k-1`, and every fill comes after the signal bar's close.
- **Turnover and cost drag per year:** traded USD notional / mean equity; spread, commission and swap as a percentage of equity per year, separately; swaps split by long and short.
- **Spread actually paid:** median and 90th percentile entry half-spread, and the entry count by UTC hour, to show how many entries fall in the wide-spread rollover hours.
- **Zero-cost counterfactual:** the OOS mean R with spread, commission and swaps all set to zero, so the cost share of any loss is visible. This is essential on the 5-minute and 15-minute runs.
- **Time in market, positions and holding period:** the fraction of bars with an open position; count, median, 90th percentile and maximum holding, in bars and calendar hours, for half A and half B separately.
- **R distribution:** mean, median, win rate, average win and loss in R, the share of positions losing more than 1R (gapped stops), and the share of total R from the top 5 positions.
- **Sizing:** counts of size-zero skips and of positions reduced by the leverage cap, with their mean realised risk; mean and maximum quantisation drag.
- **Cross-pair overlap:** the share of OOS entries within 2 bars of the traded timeframe of a same-direction entry on another pair sharing a currency.
- **Cross-timeframe overlap:** for each pair, the share of OOS 1-hour and 4-hour positions whose holding window overlaps a same-direction position on a faster timeframe. This shows how far the four timeframes are really separate tests.
- **Benchmark (random-entry control, run R).** *Why:* the model's targets and stop give it a skewed outcome shape even with no edge. Running the same exits on random entries reproduces that shape, so it tests whether the band re-entry *timing* is worth anything beyond the exit structure. *How,* per pair and timeframe:
  1. At each close from bar 300 on where the control is FLAT and `ADX[t] < 25`, enter with probability $p_w$, where $p_w$ = (run F's entries) ÷ (run F's FLAT closes with `ADX[t] < 25`) in window $w$ (IS or OOS). The expected number of entries then matches run F in each window.
  2. The direction is **toward the middle band**: long if `C[t] < MID[t]`, short if `C[t] > MID[t]`, no entry if equal. A random coin would not work, because a long above the middle band would hit target 1 at once.
  3. Everything after the entry is identical to run F: ATR stop, both targets, E4, E5, sizing, the leverage cap, 5-minute resolution, commission and swaps.
  4. Each replay is one continuous run with its own 50,000 USD equity. Only positions whose entry signal bar is in the OOS window are scored.
  5. Repeat 10,000 times with a fixed seed. The p-value is the share of replays whose OOS net mean R is at or above run F's.

  Report the p-value raw and Holm-adjusted over the 48 trials, and the distribution of the replays' mean R and entry counts. *Caveat:* this control asks whether touching the band matters, compared with fading toward the average from any point in a range. It does not test against zero; criterion 2 in Section 9 does that. *Cost:* the 5-minute data has about $9 \times 10^5$ bars per pair, so 10,000 replays over 12 pairs is about $10^{11}$ bar steps for that timeframe alone. It needs a compiled loop (for example numba), and the 5-minute path is only needed for bars with an open position.
- **Buy-and-hold** is reported too, but it is not enough on its own.

# 11. Acceptance tests

## 11.1 Python pipeline

Tests 1–11 run on every timeframe unless stated.

1. **Warm-up.** No order before bar index 300 of the traded timeframe (the timestamps in Section 3.2).
2. **Determinism.** Two runs on identical inputs produce identical logs, byte for byte, and the bootstrap and random-entry p-values repeat with the same seed.
3. **State legality.** Every transition appears in the table in Section 3.7. In particular: no reversal, no entry while open, half B never closes by target 1, the stop never moves.
4. **Indicators.** Bands match TA-Lib `BBANDS(20, 2, 2, SMA)` to 1e-9; ADX(14) and ATR(14) match TA-Lib to 1e-9 from bar 300 on, each on the traded timeframe's bars.
5. **Boundary.** Synthetic bars with:
   - `L[t] = LB[t]` exactly and `C[t] > LB[t]`: a touch, so a long fires (other conditions true);
   - `C[t] = LB[t]` exactly: not inside, no long;
   - `C[t] = MID[t]` exactly: no entry either way;
   - `ADX[t] = 25` exactly: no entry; `ADX[t] = 30` exactly: no exit;
   - a bid high exactly at target 1: half A closes; a bid low exactly at the stop: the long stops.
6. **Precedence.** A synthetic 5-minute bar that crosses both the stop and target 1 closes everything at the stop and books no target.
7. **Target levels.** For 100 random open-position bars, the target level used equals the logged band of the previous closed bar.
8. **Intrabar mapping.** For one 15-minute, one 1-hour and one 4-hour bar, the 5-minute bars used are exactly the 3, 12 and 48 bars whose open time falls inside it. On the 5-minute run, each bar is resolved on itself.
9. **Sizing.** The worked examples in Section 5 give: on 1h, $U$ = 256,000, halves of 128,000, and a stop at 1.09815 for a fill at 1.10010; on 5m, $U$ = 908,000 (capped) and a risk of 408.60 USD.
10. **Conversion.** For one position on each quote currency (USD, JPY, CAD, CHF, GBP), USD P&L and initial risk equal a hand calculation.
11. **Cost accounting.** Per position, gross − net = commission + swaps, within 1e-9 USD. Total commission = Σ fill notionals × 0.000035. A half held across one Wednesday rollover is charged the table's triple.
12. **Random-entry control.**
    - (a) Two runs with the same seed give identical replays and the same p-value.
    - (b) Over the 10,000 replays, the mean number of OOS entries is within 5% of run F's.
    - (c) Forcing the control's entry bars to run F's reproduces run F's positions, fills and P&L exactly, which shows the exits really are identical.
13. **Replay (toy series).** Timeframe-independent. With test settings BB(3, 1) (3-bar SMA ± 1 population SD), the ADX condition forced true, ATR fixed at 0.5 (stop 0.75), size 2 (1 per half), no spread, no costs, and each bar treated as a single intrabar step, the six bars below must give exactly this result:

| Bar | O | H | L | C | Expected |
| --- | --- | --- | --- | --- | --- |
| 0 | 10.50 | 10.50 | 10.35 | 10.40 | warm-up |
| 1 | 10.40 | 10.45 | 10.15 | 10.20 | warm-up |
| 2 | 10.20 | 10.22 | 9.95 | 10.00 | MID 10.2000, LB 10.0367. Close ≤ LB: contact, but not inside → no entry |
| 3 | 10.00 | 10.10 | 9.98 | 10.08 | MID 10.0933, LB 10.0111, UB 10.1755. Close inside and below MID; `C[2]` ≤ `LB[2]` → **long signal** |
| 4 | 10.08 | 10.12 | 10.05 | 10.11 | Fill both halves at 10.08, stop 9.33. Target 1 = MID[3] 10.0933 ≤ high → half A closes at 10.0933. Target 2 = UB[3] 10.1755 > high → half B stays. New bands: MID 10.0633, UB 10.1098 |
| 5 | 10.12 | 10.26 | 10.10 | 10.25 | Target 2 = UB[4] 10.1098; the open 10.12 is already above it → half B closes at the open, 10.12. FLAT. Close 10.25 > UB[5] 10.2208: not inside, no short |

Result: P&L = (10.0933 − 10.08) + (10.12 − 10.08) = 0.0533 per unit of half size; risk = 0.75 × 2 = 1.5; **R = +0.0356**. Band values are rounded to 4 decimals here; the test compares at full precision.

## 11.2 JForex module and validation

**The module.** One Java source file, `BbMeanReversionAdx.java`, in `strategies/bb-mean-reversion/java/src/`, implementing this spec without other strategy files. Requirements:

- **Native:** driven by `onBar` on the configured period. Bands, ADX and ATR come from feed-based `IIndicators` calls (`bbands`, `adx`, `atr`) anchored at the bar time, in the style of `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.java`. The strategy keeps no candle arrays of its own; `C[t-1]`, `LB[t-1]` and `UB[t-1]` come from the same feed calls.
- **Orders:** each position is two orders (half A and half B) with a server-side stop-loss. Each order's take-profit is set at entry and moved at every close with `setTakeProfitPrice` to the new band. If the new level is already beyond the current price, the order is closed at market instead.
- **`@Configurable` parameters:** `period` (one of `FIVE_MINS`, `FIFTEEN_MINS`, `ONE_HOUR`, `FOUR_HOURS`), `adxFilterOn` (true = run F, false = run U), and the frozen values of Section 9 as defaults. A run header is logged first: strategy, parameters, instrument, period, dates, starting equity.
- **Logs** for validation: every bar used (time, bid OHLC), every signal with its inputs, every fill, every target-level update, every skip and exit reason, and a final `RUN_SUMMARY`. Logs go through `context.getConsole()`.
- **Runs headless** through a copy of the tester tooling in `strategies/bb-mean-reversion/java/tester/` (copied from `strategies/donchian-breakout-turtles/java/tester/`, not modified there), and **manually** in the JForex Historical Tester with the same file.

**Bar grid for validation.** On 5m, 15m and 1h, JForex and `data/raw` share the grid, so the Python run is compared directly. On 4h, the Python pipeline runs in a **JForex-grid mode** for validation only: 4-hour bars rebuilt from the `data/raw` 5-minute bars on 00:00 UTC boundaries, as in the Donchian study. The research results always use the `data/raw` grid. If the rebuilt bars do not match the bars the JForex module logs, the Python rebuild is changed to match JForex, never the other way round.

**Validation runs.** Headless, every-tick mode, run F, 50,000 USD deposit, on **EURUSD, USDJPY and EURGBP** (one each for USD, JPY and GBP quotes), all inside IS:

| Timeframe | Window |
| --- | --- |
| 1 hour, 4 hours | 2019-01-01 → 2021-12-31 |
| 15 minutes | 2020-01-01 → 2021-12-31 |
| 5 minutes | 2021-01-01 → 2021-12-31 |

That is 12 validation runs.

**Pass criteria, checked in order, per run:**

1. **Bar parity:** at least 99% of logged bars equal the Python bars on all four prices to 1e-9, and every mismatch is listed.
2. **Indicator parity:** on matching bars, bands and ATR within 1e-9 relative, ADX within 1e-6.
3. **Signal parity:** the same signal bars and directions up to the first divergence. Any divergence must be traced to a fill difference from point 4.
4. **Trade parity:** at least 95% of JForex positions match a Python position with the same entry signal bar, direction and exit reason per half. On matched positions, market fills (entries, E4 exits) are within 0.1 pip, and stop and target fills within 1.0 pip. Gross P&L per pair is within 2%.
5. **Excluded from parity:** swaps (the tester uses current rates for all years) and commission amounts. Both are reported side by side.
6. **5-minute run, reported but not a pass criterion:** the share of positions where JForex (ticks) and Python (stop-first on the 5-minute bar) disagree on whether the stop or a target came first, and the resulting difference in mean R. This measures the bias of the stop-first rule (register item 25).

A failed criterion blocks the research results for that timeframe until it is explained in a deviations note.

# 12. Reference pseudocode

## 12.1 Python, one bar of the traded timeframe

```python
# t: row being processed. Bid o,h,l,c / ask oa; mid, lb, ub, adx, atr are unshifted (row t uses t).
# Target levels for bar t are mid[t-1], ub[t-1], lb[t-1]: the last CLOSED bar. That is the lookahead guard.
def step(t):
    global pos, exit_next
    if pos and exit_next:                                    # E4 signalled at close of t-1
        close_open_halves(pos, fill=o[t] if pos.long else oa[t], reason="E4"); pos = None
    if pos:
        lv1 = mid[t-1]
        lv2 = ub[t-1] if pos.long else lb[t-1]
        for j in five_min_bars(t):                           # the bar itself on the 5m run, or if none
            if hit_stop(pos, j):                             # stop first: worst case
                close_open_halves(pos, stop_fill(pos, j), "E1"); pos = None; break
            if pos.a_open and hit(pos, j, lv1):  close_half(pos, "A", fill(pos, j, lv1), "E2")
            if hit(pos, j, lv2):                             # also closes A if still open
                close_open_halves(pos, fill(pos, j, lv2), "E3"); pos = None; break
        if pos and not pos.a_open and not pos.b_open: pos = None
    if pos:                                                  # E4 decision at the close of t
        exit_next = adx[t] > 30; return
    if FILTERED and not adx[t] < 25: return
    if c[t] > lb[t] and c[t] < mid[t] and (l[t] <= lb[t] or c[t-1] <= lb[t-1]):
        enter(+1, t)
    elif c[t] < ub[t] and c[t] > mid[t] and (h[t] >= ub[t] or c[t-1] >= ub[t-1]):
        enter(-1, t)
# enter(): D = 1.5*atr[t]; U = 2000*floor(min(rho*E/(D*V), 20*E/(cmid*V))/2000); fill at open of t+1;
#          stop = fill -/+ D (fixed). Halves A and B of U/2 each.
```

## 12.2 JForex skeleton

```java
public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
    if (i != INSTR || p != period) return;                   // period is @Configurable
    // Feed-based calls anchored at t = the just-closed bar, as in MwStudy3Native.
    // Each call returns [.., t-1, t]: the LAST element is bar t (known now, at its close).
    long t = bid.getTime();
    double[][] bb = indicators.bbands(i, p, OfferSide.BID, AppliedPrice.CLOSE, 20, 2.0, 2.0,
                                      MaType.SMA, Filter.WEEKENDS, 2, t, 0);   // [upper, middle, lower][t-1, t]
    double[] adxs = indicators.adx(i, p, OfferSide.BID, 14, Filter.WEEKENDS, 1000, t, 0);
    double adx = adxs[adxs.length - 1];                      // ADX at t, after a 1,000-bar warm-up
    double[] atrs = indicators.atr(i, p, OfferSide.BID, 14, Filter.WEEKENDS, 1000, t, 0);
    double atr = atrs[atrs.length - 1];                      // ATR of the traded timeframe
    double ub = bb[0][1], mid = bb[1][1], lb = bb[2][1], lbPrev = bb[2][0], ubPrev = bb[0][0];
    double c = bid.getClose(), cPrev = history.getBar(i, p, OfferSide.BID, 2).getClose();
    if (pos != null) {
        if (adx > 30) { pos.closeAll("E4"); return; }        // fills at the next tick, the open of t+1
        pos.moveTargets(mid, pos.isLong() ? ub : lb);        // levels for bar t+1 come from bar t
        return;
    }
    if (adxFilterOn && !(adx < 25)) return;
    if (c > lb && c < mid && (bid.getLow() <= lb || cPrev <= lbPrev)) enter(+1, atr);
    else if (c < ub && c > mid && (bid.getHigh() >= ub || cPrev >= ubPrev)) enter(-1, atr);
}
// enter(): D = 1.5*atr; U = 2000*floor(min(0.01*E/(D*rate), 20*E/(mid*rate))/2000);
//   submit two MARKET orders of amount (U/2)/1e6, SL at fill -/+ D, TP A = mid, TP B = opposite band.
// moveTargets(): order.setTakeProfitPrice(round(level)); if already crossed -> order.close().
```

**Platform traps.**

- **Pandas `rolling().std()` uses `ddof=1`.** Bollinger, TA-Lib and JForex use the population SD. Use `rolling(20).std(ddof=0)`. Test 4 catches it.
- **Wilder smoothing is not `ewm(span=14)`.** Wilder's α is 1/14 (`ewm(alpha=1/14, adjust=False)` with a simple-mean seed); `span=14` means α = 2/15. Test 4 catches it.
- **Target levels inside a bar must come from the previous close.** Using `mid[t]` while processing bar `t` reads that bar's own close. Test 7 catches it.
- **ATR must come from the traded timeframe.** A shared ATR column computed on another timeframe silently changes every stop and size. Test 4 runs per timeframe for this reason.
- **JForex anchoring.** Feed-based calls anchored at `t = bid.getTime()` return bar `t` as the **last** element. Here bar `t` is wanted for the bands, ADX and ATR; the element before it is `t-1`.
- **JForex ADX and ATR warm-up.** Asking for a single value seeds the smoothing only a few bars back. Request about 1,000 values and take the last.
- **JForex `bbands` output order** is upper, middle, lower. Check it once against the log, since a swap of upper and lower silently mirrors the strategy.
- **JForex amounts are in millions** of base currency: a half of 128,000 units is `0.128`.
- **Round SL and TP prices** to the instrument's precision, or `setStopLossPrice` and `setTakeProfitPrice` are rejected. On 5-minute bars the stop can be under 5 pips, so check the broker's minimum stop distance and log any rejection.
- **Subscribe the conversion pairs** (USDJPY, GBPUSD, USDCAD, USDCHF) in `onStart`, only the one each instrument needs, so `getRate` works.
- **Headless tester.** Never pipe a run into `head`; redirect to a file. Copy cached ticks from the GUI cache when the data server throttles.

# 13. Open questions for the originator

1. ~~**IS/OOS split (register item 21).**~~ **Resolved (2026-10-20):** 66% / 34%, OOS from 2022-08-01, the same date for all four timeframes.
2. ~~**New items 24–26.**~~ **Resolved (2026-10-20):** at least 100 OOS positions on every timeframe; stop-first resolution on the 5-minute run; the 12-run JForex validation scope in Section 11.2.

No open questions remain.

# References

- Bollinger, J. (2001). *Bollinger on Bollinger Bands*. McGraw-Hill.
- Wilder, J. W. (1978). *New Concepts in Technical Trading Systems*. Trend Research (ADX, ATR).
- Holm, S. (1979). "A simple sequentially rejective multiple test procedure." *Scandinavian Journal of Statistics* 6(2).
- Efron, B., and Tibshirani, R. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Source idea: `docs/BB Mean reversion with ADX.md`.
- Repository specs reused: `strategies/donchian-breakout-turtles/docs/donchian-breakout-spec.md` (structure, IS/OOS split, random-entry control, 4h JForex-grid validation), `strategies/bb-breakout-standard/docs/bollinger-squeeze-breakout-fx-spec.md` (commission, data-quality exceptions), `strategies/MW-with-trend_filter/docs/breakout-trend-filter-spec.md` (swaps).
