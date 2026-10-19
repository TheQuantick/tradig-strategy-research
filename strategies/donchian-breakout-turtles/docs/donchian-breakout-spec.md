---
title: "Model Specification: Filtered Donchian Breakout with Turtle Management (FX, 12 pairs)"
subtitle: "20-bar close breakout with an ADX gate and a 55-bar trend bias, Turtle skip-after-winner, Unit sizing, pyramiding and 2N stops, 10-bar channel exit, on 4-hour Dukascopy bars"
date: "2026-10-19 (rev. 5)"
---

*Source idea: `docs/Donchian Channel Breakout.md`. Every value below is either stated there or confirmed by the originator in the Ambiguity Register (Section 8).*

*Revision 5: three decisions by the originator (Ambiguity Register items 32–34), and the GBPJPY swap table.*

- *A shadow whose channel exit fires at a close stays open through that close, and its result is booked at the next open. This removes a lookahead in the skip rule (Section 3.4).*
- *A random-entry control is added as a robustness check. It runs the same Turtle management on random entry bars, to test whether the breakout timing beats random timing (Sections 9 and 10).*
- *GBPJPY now has a swap table, so open question 1 is closed (Sections 6 and 13).*
- *JForex files in `java/src/` and `java/tester/`, with feed-based indicator calls (Section 11.2, 12.2).*
- *IS/OOS split set to 66% / 34%, with OOS from 2022-08-01 (Section 9, register item 34). The JForex validation stays on 3 pairs, and the study is judged on its own data use only (open questions 2 and 3 closed).*

*Revision 4: Ambiguity Register items 23–31 (skip-rule details, intrabar resolution, daily bars for N, drawdown anchor, ADX definition) confirmed by the originator.*

*Revision 3 applies the originator's decisions on the register:*

- *Stops follow the Turtle rules: 2N from the last fill, moved with every add. N is the 20-day ATR on daily bars.*
- *There is no take-profit. The only signal exit is a close beyond the opposite 10-bar channel.*
- *The Turtle System 1 skip-after-winner rule is used, with its 55-bar failsafe entry.*
- *Pyramiding is part of the system under test. Positions are managed by the repository's Turtle module rules (`strategies/bb-breakout-turtles-jforex/docs/turtle-position-sizing-spec.md`, mode `FULL`).*
- *Two implementations: a Python research pipeline, and one JForex strategy file that is validated against the Python run in the headless tester and can be run by hand in JForex.*

*Revision 2 set the 12 FX pairs and the `data/raw` bar archive.*

# 1. Summary

The model enters long when a 4-hour bar closes above the highest high of the previous 20 bars, and short when it closes below the lowest low of the previous 20 bars. It only does so when ADX(14) is above 20, the close is on the matching side of the 55-bar channel midpoint, and the previous breakout was not a winner (otherwise a 55-bar breakout is needed). Positions are managed the Turtle way:

- Each position starts with one Unit, sized so that a 1N move is 1% of equity. N is the 20-day ATR on daily bars.
- One more Unit is added for every ½N of favourable movement, up to 4 Units.
- All Units share a stop 2N from the last fill.
- The whole position exits when a bar closes beyond the opposite 10-bar channel.

The bet is that a close beyond a recent extreme, in a market that is already trending, starts a move that runs further than a random walk would, and that adding to winners makes those runs pay. The expected holding period is about 10 to 30 bars of 4 hours, roughly 2 to 5 trading days. This is an estimate from the exit rule; Section 10 measures it.

**Terminology.**

- *Donchian channel(n)*: the highest high and lowest low of the last n bars. The *midpoint* is their average.
- *ADX(14)*: Average Directional Index (Wilder, 1978), a 0 to 100 measure of trend strength that ignores direction.
- *N*: the Turtles' volatility measure, here the 20-day Wilder Average True Range on daily bars, in price units. It is how much price normally moves in a day.
- *Unit*: one block of position, sized so a 1N move changes equity by 1%.
- *Pyramiding*: adding Units to a position that is already in profit.
- *Skip-after-winner*: the Turtle System 1 rule that ignores the next breakout after a winning one.
- *Failsafe breakout*: the 55-bar breakout that is taken even when a breakout was skipped, so that a big trend is not missed.
- *Shadow trade*: a skipped breakout tracked on paper, only to learn whether it would have won.
- *R*: a position's result divided by its initial risk (the first Unit's 2N stop distance). A one-Unit position that stops out exactly at its stop is −1R before costs.
- *Swap*: the overnight financing an FX position pays or earns at each daily rollover.
- *IS/OOS*: in-sample / out-of-sample. *bp*: basis point, 0.01%. *pip*: 0.0001 (0.01 for JPY-quoted pairs).

## 1.1 Structural non-novelty

With this revision the model is **Turtle System 1 almost exactly, plus two entry filters**:

| Element | Turtle System 1 (Faith) | This model |
| --- | --- | --- |
| Entry | Price exceeds 20-day high/low (touch) | **Close** beyond the high/low of the previous 20 bars of 4h |
| Skip rule | Skip after a winning breakout; 55-day failsafe | Same, on 4h bars (55-bar failsafe, close-based) |
| Sizing, adds, stops | 1% per N, +1 Unit per ½N up to 4, 2N stop from last fill | Same, with N on daily bars |
| Exit | Opposite 10-day breakout | Close beyond the opposite 10-bar channel |
| Filters | None | ADX(14) > 20 and close vs 55-bar midpoint |

The only new elements are the two filters, the close confirmation and the 4-hour timeframe. The filters only *remove* entries. The spec therefore runs the same system without the filters as a mandatory control (Section 9) and measures how often each filter actually binds (Section 10).

# 2. Hypothesis and null

**Claim.** Two separate claims, and each can be false on its own.

- **H1 (system edge).** The complete system (filters, skip rule and Turtle management) has a positive mean net result per position: $E[R_{\text{net}}] > 0$.
- **H2 (filter value).** Breakouts that pass both filters do better than breakouts that fail them: $E[R \mid \text{pass}] > E[R \mid \text{fail}]$.

Two parts of the system are also measured descriptively, without a pass/fail test: the P&L of the added Units (pyramiding), and the result of the breakouts the skip rule removed.

**Null.** A position $i$ has direction $s_i \in \{+1, -1\}$ and Units $u = 1 \dots k_i$. Each Unit has size $U_i$ and entry fill $P^{\text{in}}_{i,u}$. All Units exit at $P^{\text{out}}_i$. Its gross P&L in the quote currency is:

$$\Large \text{P\&L}_i = s_i\, U_i \sum_{u=1}^{k_i} \left(P^{\text{out}}_i - P^{\text{in}}_{i,u}\right)$$

Every entry, add and exit time is decided only from prices that have already happened (a *stopping time*), and every hold ends at the latest at the end of the data. If the price is a martingale (the expected next price equals the current price), the optional stopping theorem applies to each Unit separately:

$$\Large E\left[P^{\text{out}}_i - P^{\text{in}}_{i,u} \,\middle|\, \mathcal{F}_{i,u}\right] = 0 \;\Rightarrow\; E[\text{P\&L}_i] = 0 \text{ gross}, \quad E[\text{P\&L}_i] = -\text{costs}_i < 0 \text{ net}$$

where $\mathcal{F}_{i,u}$ is everything known at Unit $u$'s fill. So under the null, neither the breakout entry nor the adds have any value: pyramiding only changes the shape of the outcomes. The null for H1 is $E[\text{P\&L}_i] = 0$ gross. In FX, swaps can make one direction slightly positive under the null (carry); the random-direction control in Section 10 keeps each position's holding window, so it accounts for that. The null for H2 is $E[R \mid \text{pass}] = E[R \mid \text{fail}]$.

**What would falsify it (stated before any run).**

- H1 is falsified on a pair if the OOS net mean R is not above zero, or if it does not beat the random-direction control (Section 10) at Holm-adjusted $p < 0.05$ over the 12 pairs.
- H2 is not supported if, in the unfiltered control, the positions the filters would have removed have a mean R at or above that of the positions they keep.
- The idea's own performance table (filtered win rate 50 to 63%, R:R 2:1) is **not** an acceptance criterion. It is stated without evidence and is reported for comparison only.

# 3. Signal and position definition

## 3.1 Notation

- `t` is the **signal bar**: the 4h bar whose close is evaluated. `t+1` is the next 4h bar; its open is the fill for entries and channel exits.
- Signals and indicators use **bid** prices. `O[k]`, `H[k]`, `L[k]`, `C[k]` are the bid open, high, low and close of 4h bar `k`. Ask prices are written `O_ask[k]`, `H_ask[k]`, and so on.
- Every channel is computed over the **n bars before the signal bar**, ending at `t-1`. The signal bar is never part of its own channel. Otherwise `C[t] > HH20` could never be true, because a close cannot exceed its own bar's high.
- ADX is read at `t-1` by the same rule. Only `C[t]` is a current value.
- N for a new position comes from **daily** bars that closed at or before the open of bar `t` (Section 3.2).
- Inside a 4h bar, stops and adds are resolved on the **5-minute** bars that make up that 4h bar (Section 3.6).

## 3.2 Indicators

| Name | Formula | Period | Price | Read at |
| --- | --- | --- | --- | --- |
| `HH20[t]`, `LL20[t]` | $\max(H[t-20..t-1])$, $\min(L[t-20..t-1])$ | 20 | bid H / L, 4h | bars `t-20 … t-1` |
| `HH10[t]`, `LL10[t]` | same, over `t-10 … t-1` | 10 | bid H / L, 4h | bars `t-10 … t-1` |
| `HH55[t]`, `LL55[t]` | same, over `t-55 … t-1` | 55 | bid H / L, 4h | bars `t-55 … t-1` |
| `MID55[t]` | $\tfrac{1}{2}(\text{HH55}[t] + \text{LL55}[t])$ | 55 | bid H / L, 4h | bars `t-55 … t-1` |
| `ADX[t-1]` | Wilder ADX(14), as in TA-Lib (which JForex's `IIndicators.adx` follows): +DM, −DM and TR smoothed with Wilder's recursion ($\alpha = 1/14$), DX = 100·\|+DI − −DI\| / (+DI + −DI), ADX = Wilder-smoothed DX | 14 | bid H/L/C, 4h | through bar `t-1` |
| `N` | Turtle module definition: $TR_d = \max(H_d - L_d, \lvert H_d - C_{d-1}\rvert, \lvert L_d - C_{d-1}\rvert)$, $N_d = (19\,N_{d-1} + TR_d)/20$, seeded with the mean of the first 20 TR values, computed over a fixed window of the last **150** completed daily bars | 20 | bid H/L/C, daily | the 150 daily bars that closed at or before the open of bar `t` |

**N is frozen at the initial entry** and used for that position's add spacing, stops and Unit size until it closes.

**Warm-up.** No signal is evaluated before 4h bar index **300** (0-based), and 150 completed daily bars must exist. ADX smooths twice and has infinite memory. After 300 bars the weight of its seed is about $2 \times 10^{-10}$, so implementations that seed differently agree. In the `data/raw` files bar 300 starts at **2014-11-10 02:00 UTC** for every pair; by then about 220 daily bars exist.

## 3.3 Breakout and entry conditions

A **breakout** at bar `t` is the filtered breakout condition:

$$\Large \text{BO\_LONG}[t] \iff \text{ADX}[t-1] > 20 \;\wedge\; C[t] > \text{MID55}[t] \;\wedge\; C[t] > \text{HH20}[t]$$

$$\Large \text{BO\_SHORT}[t] \iff \text{ADX}[t-1] > 20 \;\wedge\; C[t] < \text{MID55}[t] \;\wedge\; C[t] < \text{LL20}[t]$$

A **failsafe breakout** is the 55-bar version:

$$\Large \text{FS\_LONG}[t] \iff \text{ADX}[t-1] > 20 \;\wedge\; C[t] > \text{HH55}[t], \qquad \text{FS\_SHORT}[t] \iff \text{ADX}[t-1] > 20 \;\wedge\; C[t] < \text{LL55}[t]$$

The midpoint test is not needed in the failsafe, because `C > HH55` already implies `C > MID55`.

- All comparisons are **strict**. On exact equality there is no breakout.
- A long and a short breakout cannot happen on the same bar.
- The conditions are **levels, not crossings**.
- In the unfiltered control (run U) the ADX and `MID55` conditions are always true. The skip rule and the Turtle management stay on.

## 3.4 Skip-after-winner and failsafe (Turtle System 1)

**Why.** The Turtles found that a breakout right after a winning breakout is more likely to fail. They skipped it, but took the trade anyway if price went on to break the 55-day channel, so a large trend was never missed.

**State.** Besides the real position, the model keeps:

- `lastWinner`: whether the most recent finished breakout was a winner. It starts as **false**, so the first breakout is taken.
- `shadow`: at most one open shadow trade (a skipped breakout tracked on paper), or none.

**Rules, evaluated at the close of bar `t` when the real position is FLAT and no exit order was issued at this close:**

1. **No shadow open.** If a breakout fires:
   - if `lastWinner` is false, **enter** in the breakout direction;
   - if `lastWinner` is true and the same bar is also a failsafe breakout in that direction, **enter** (failsafe);
   - otherwise **skip**: open a shadow trade in the breakout direction.
2. **Shadow open.** Ordinary 20-bar breakouts are ignored. A failsafe breakout in **either** direction is **entered**, and the shadow is dropped without updating `lastWinner`.
3. While a real position is open, breakouts and failsafe breakouts are ignored. A shadow is never open at the same time as a real position.

**The shadow trade.** It has one notional Unit, enters at the same fill a real entry would have had (`O_ask[t+1]` for a long, `O[t+1]` for a short), and has a **fixed** stop 2N from that fill, with N computed as for a real entry. It has no adds. It ends at the first of:

- **stop:** a 4h bar `k` from the fill bar on with `L[k] ≤ stop` (long) or `H_ask[k] ≥ stop` (short). The shadow is a **loser**.
- **channel exit:** at the close of bar `k`, `C[k] < LL10[k]` (long) or `C[k] > HH10[k]` (short). It is filled at the open of `k+1` on the closing side. It is a **winner** if that fill gives a gross profit, otherwise a **loser**.
- **failsafe entry** (rule 2): dropped, with no result.
- **end of data:** dropped, with no result.

Shadow stops use 4h bars, not 5-minute bars. Only the shadow's outcome matters, and a stop hit is always a loss, so the order of events inside a bar does not change it.

**Shadow exit at a close.** A shadow's channel-exit result depends on `O[k+1]`, which is not known at the close of bar k. Using it at that close would be lookahead. So, when the shadow's channel exit fires at the close of bar k:

- The shadow stays **open** through that close, and rule 2 still applies. An ordinary 20-bar breakout is ignored. A failsafe breakout in either direction is entered, and the shadow is dropped with no result.
- Otherwise the shadow closes at the open of k+1 (`O[k+1]` for a long, `O_ask[k+1]` for a short). Its result updates `lastWinner` from the close of k+1 on.
- If bar k is the last bar used, the shadow is dropped with no result.

This mirrors the real-position rule: a position whose E2 exit fires at a close is still open at that close, and its result is known only at the fill.

**Updating `lastWinner`:**

- when a shadow is stopped on bar k, `lastWinner` = false, before the close of k is evaluated (the stop is seen on bar k's own high or low, so it is known at that close);
- when a shadow's channel exit fills at the open of k+1, `lastWinner` = shadow was a winner, from the close of k+1 on;
- when a real position closes for any reason, `lastWinner` = the position's **gross** P&L over all Units is above zero (before commission and swaps).

The update takes effect for the next close evaluated. A real position closed by a stop inside bar `t` updates `lastWinner` before the close of `t` is evaluated.

## 3.5 Exits

Each real position has two independent exits. Whichever happens first closes **all** Units.

**(E1) Turtle stop.** All Units share one stop:

$$\Large \text{Stop} = \begin{cases} P_{\text{last}} - 2N & \text{long} \\ P_{\text{last}} + 2N & \text{short} \end{cases}$$

$P_{\text{last}}$ is the most recent actual fill (the entry, then each add). The stop is set at the entry fill and moved at every add fill, **never** at any other time and never away from the position. A long stop triggers on the bid, a short stop on the ask (Section 3.6).

**(E2) Channel exit**, evaluated at the close of each 4h bar `t` while a position is open:

$$\Large \text{LONG\_EXIT}[t] \iff C[t] < \text{LL10}[t], \qquad \text{SHORT\_EXIT}[t] \iff C[t] > \text{HH10}[t]$$

- Comparisons are strict.
- All Units close at the open of `t+1`: a long sells at `O[t+1]` (bid), a short buys back at `O_ask[t+1]` (ask).
- E2 ignores ADX and `MID55`. A filter turning off while a position is open does **not** close it.
- E2 is first evaluated at the close of the entry bar `t+1`.
- There is **no take-profit**. E2 may close a position at a loss.

**(E3) End of data.** A position still open at the close of the last bar used is closed at that close (bid for a long, ask for a short) and tagged `END_OF_DATA`. It is included in all statistics and reported separately.

**No direct reversal.** A bar whose close signals E2 closes the position only. No entry is evaluated at that close. After a stop-out inside bar `t`, the position is FLAT at the close of `t`, and an entry at that close is legal.

## 3.6 Turtle position management and intrabar resolution

These rules follow the Turtle module (mode `FULL`), restated here so the two implementations cannot drift.

**Unit size at entry.** At the close of signal bar `t`:

$$\Large \text{DV} = N \cdot V_t, \qquad U = 1000 \left\lfloor \frac{\rho\, E^{s}_t}{1000 \cdot \text{DV}} \right\rfloor, \qquad \rho = 0.01$$

$V_t$ converts the quote currency to USD (Section 5), and $E^{s}_t$ is the sizing equity after drawdown scaling (Section 5). If $U = 0$, or the first Unit would break the leverage cap, the entry is skipped and logged. A skipped entry for these reasons does **not** open a shadow and does not change `lastWinner`. Added Units use the same $U$.

**Adds (pyramiding).** For a long with last fill $P_{\text{last}}$, the next Unit triggers when the **ask** reaches $P_{\text{last}} + \tfrac{1}{2}N$. For a short, when the **bid** reaches $P_{\text{last}} - \tfrac{1}{2}N$.

- At most 4 Units per position.
- Each add must pass the leverage cap at the moment it triggers. A rejected add is skipped and logged. The same level is not tried again until price has moved back below it (long) or above it (short) and returned.
- The add's **actual fill** becomes the new $P_{\text{last}}$. The stop moves to that fill ∓ 2N, and the next add level to that fill ± ½N.

**Intrabar resolution on 5-minute bars.** Adds and stops happen inside 4h bars, and their order matters. In the Python research run they are resolved on the 5-minute bid and ask bars of `data/raw` that fall inside the 4h bar, in time order. For each 5-minute bar `j` of a long (shorts mirror, with bid and ask swapped):

1. **Stop first.** If `O_bid[j] ≤ stop`, all Units close at `O_bid[j]`. Else if `L_bid[j] ≤ stop`, they close at `stop`. Nothing else happens on this bar.
2. **Then adds.** While Units < 4: if `O_ask[j] ≥ level`, fill at `O_ask[j]`; else if `H_ask[j] ≥ level`, fill at `level`; otherwise stop checking adds. After each add, move the stop and the level, then check the stop again on the same bar (`L_bid[j] ≤ new stop` closes at the new stop). This assumes the worst case inside one 5-minute bar. It needs a 5-minute range above 2N, so it should almost never apply.

On the entry fill bar `t+1`, the first 5-minute bar starts after the fill at the 4h open; the stop and adds are live from there. An E2 exit always fills at the 4h open before any 5-minute bar of that 4h bar is processed.

**5-minute data gaps.** If a 4h bar has no 5-minute bars, it is resolved on the 4h bar itself with the same two steps (stop first, then adds), and logged. If the 5-minute bars disagree with the 4h bar (their highs or lows do not equal the 4h high or low), the 5-minute path still decides intrabar events and the 4h bar still decides signals. These bars are counted (Section 10). In the raw data about 0.2% of 4h bars have such a mismatch.

## 3.7 State table

The model is an **event-driven state machine** with memory (`lastWinner`, shadow), not a function of current conditions.

| From | Event | To | Action |
| --- | --- | --- | --- |
| FLAT, no shadow | breakout, `lastWinner` = false | OPEN(1) | Entry at the open of `t+1`, stop at fill ∓ 2N |
| FLAT, no shadow | breakout, `lastWinner` = true, same-direction failsafe on the same bar | OPEN(1) | Entry (failsafe) |
| FLAT, no shadow | breakout, `lastWinner` = true, no failsafe | FLAT, shadow | Open a shadow at the open of `t+1` |
| FLAT, no shadow | breakout, but $U = 0$ or leverage cap fails | FLAT, no shadow | Log the skip; no shadow |
| FLAT, shadow | failsafe breakout (either direction) | OPEN(1) | Entry; shadow dropped, `lastWinner` unchanged |
| FLAT, shadow | shadow stop on bar k | FLAT, no shadow | `lastWinner` = false, before the close of k is evaluated |
| FLAT, shadow | shadow channel exit at the close of k | FLAT, shadow (exit pending) | Shadow stays open through the close of k |
| FLAT, shadow (exit pending) | failsafe breakout at the close of k | OPEN(1) | Entry; shadow dropped, `lastWinner` unchanged |
| FLAT, shadow (exit pending) | open of k+1 | FLAT, no shadow | Shadow filled; `lastWinner` = shadow result from the close of k+1 |
| FLAT, shadow | 20-bar breakout without failsafe | FLAT, shadow | Ignored (also while the exit is pending) |
| OPEN(k), k < 4 | add level reached, cap passes | OPEN(k+1) | Add one Unit; move stop and next level |
| OPEN(k), k < 4 | add level reached, cap fails | OPEN(k) | Log the skip; same level, re-armed after retracing |
| OPEN(k) | stop (E1) | FLAT, no shadow | Close all Units; `lastWinner` = gross > 0 |
| OPEN(k) | `LONG_EXIT` / `SHORT_EXIT` at the close of `t` (E2) | FLAT, no shadow | Close all Units at the open of `t+1`; `lastWinner` = gross > 0 |
| OPEN(k) | last bar used (E3) | FLAT | Close all Units at that close |
| OPEN(k) | any breakout | OPEN(k) | Ignored |
| LONG ↔ SHORT | any | — | **illegal** |

**Precedence:** inside a 5-minute bar, stop before add. At a 4h close, E2 is evaluated only for an open position, and entries only when FLAT.

# 4. Timing and execution semantics

| Field | Specification |
| --- | --- |
| Bar indexing | Rows of the 4h file in timestamp order. `timestamp` is the bar's **open** time in UTC. A decision at bar `t` reads `C[t]`, channels over `t-n … t-1`, ADX through `t-1`, and daily bars that closed at or before the open of `t`. No value from bar `t+1` or later is read. |
| Signal timestamp | Close of bar `t`, which is the open time of bar `t+1`. |
| Fill timestamp | Entries, shadow entries and E2 exits: open of `t+1` (long buys at ask, short sells at bid; closing fills on the other side). Stops and adds: the 5-minute bar where they trigger, at the prices in Section 3.6. |
| Return accrual | Per Unit, from its fill to the position's exit fill. Net P&L = gross − commission − swaps, in USD (Section 6). Mark-to-market equity is sampled at each 4h close for the equity curve. |
| Partial bars | The last row of each 4h file (2026-09-02 01:00 UTC) may be incomplete and is **dropped**. The last bar used opens at 2026-09-01 21:00 UTC. |
| Weekend/holiday gaps | Not in the files. Positions and shadows are carried across them. A stop or add level that is gapped through fills at the first 5-minute open after the gap. A signal on Friday's last bar fills at the open of Sunday's first bar. |
| Bar grid | The research run uses the `data/raw` 4h and daily bars as they are. Daily bars start at 21:00 or 22:00 UTC (the New York 17:00 close), and the 4h bars follow the same daylight-saving grid. The JForex validation needs JForex's own grid (Section 11.2). |
| Warm-up | No signal before 4h bar index 300 (2014-11-10 02:00 UTC); 150 completed daily bars required. |

# 5. Position sizing and risk

**Accounts.** Each pair is backtested as its own USD account starting at **50,000 USD**.

**Conversion.** $V_t$ is the USD value of a 1.0 move in the pair's price, per unit of base currency. It uses the **mid** close, $(C + C_{\text{ask}})/2$, of a conversion pair at the signal bar. All conversion pairs are in the set and all files share the same timestamps.

| Pairs | Quote currency | $V_t$ |
| --- | --- | --- |
| EURUSD, GBPUSD, AUDUSD, NZDUSD | USD | 1 |
| USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY | JPY | 1 / USDJPY mid |
| USDCAD | CAD | 1 / USDCAD mid |
| USDCHF | CHF | 1 / USDCHF mid |
| EURGBP | GBP | GBPUSD mid |

Gross P&L in the quote currency is converted to USD with $V$ at the 4h bar where the exit fills: that bar's open mid for E2 fills, and its close mid for stop fills and end-of-data exits.

**Unit size.** $U = 1000 \lfloor \rho E^{s}_t / (1000 \cdot N \cdot V_t) \rfloor$ with $\rho = 0.01$ (Section 3.6). Always floor, so realised risk stays at or below target. The minimum is 1,000 units; below that the entry is skipped.

**What "1%" means here.** Under Turtle sizing, 1% is the risk **per 1N** move per Unit, not the risk to the stop. With the stop at 2N, a one-Unit position risks **2%** of sizing equity. The idea's "risk 1% per trade" therefore becomes 2% at the initial stop (Ambiguity #13).

**Risk per position**, from the Turtle module, with $k$ Units at the stop:

$$\Large L(k) = \left(2k - \frac{k(k-1)}{4}\right) \rho, \qquad L(1) = 2\%,\; L(2) = 3.5\%,\; L(3) = 4.5\%,\; L(4) = 5\%$$

Only one position is open per account, so the largest open risk is 5% of sizing equity.

**Drawdown scaling.** $E^{\text{anc}}$ is the mark-to-market equity at the first 4h bar of each calendar year (UTC). With current equity $E_t$:

$$\Large k_t = \left\lfloor \frac{\max(0,\ (E^{\text{anc}} - E_t)/E^{\text{anc}})}{0.10} \right\rfloor, \qquad E^{s}_t = \min\!\left(E_t,\; E^{\text{anc}}\,(0.8)^{k_t}\right)$$

Each 10% of drawdown from the anchor cuts sizing equity by a further 20%. The cut is lifted as equity recovers.

**Leverage cap.** Any entry or add that would take the position's open USD notional above $20 \times$ mark-to-market equity is skipped and logged. Notional uses the conversion rate at the last closed 4h bar.

**Typical sizes, measured on `data/raw` daily bars.** Median N is 0.64% (EURGBP) to 0.99% (AUDJPY) of price. One Unit is therefore about 1.0× to 1.6× equity in notional, and four Units 4× to 6.4×. In the calmest month since 2014 (EURGBP, N = 0.27% of price) four Units would be about 15×. So the 20× cap should almost never bind.

**Worked example.** EURUSD long, equity 50,000 USD, no drawdown, N = 0.0078 (78 pips, the median), entry fill 1.10000.

- $U = 1000 \lfloor 500 / (1000 \times 0.0078) \rfloor = 64{,}000$ EUR. Quantisation drag: 0.16%.
- Stops: 1.08440 at entry. Add 1 at 1.10390 moves it to 1.08830. Add 2 at 1.10780 moves it to 1.09220. Add 3 at 1.11170 moves it to 1.09610.
- Loss if stopped with 1, 2, 3 or 4 Units: 998, 1,747, 2,246 and 2,496 USD, which is 2.0%, 3.5%, 4.5% and 5.0%.

**Quantisation drag.** The realised fraction is $q/q^{*}$ with $q^{*}$ the unrounded size. The drag is below $1{,}000/q^{*}$, so under 2% whenever $q^{*}$ is above 50,000 units. The developer reports the mean and maximum per pair.

# 6. Cost model

| Component | Rule |
| --- | --- |
| Spread | Paid through fills, which use the `data/raw` ask and bid series. Each Unit pays it at its own entry and at the exit. |
| Commission | 35 USD per 1,000,000 USD of notional, per side: 0.0035% of notional on every fill (each Unit's entry and its exit). This is Dukascopy's entry-tier rate, frozen in this repository's FX specs. |
| Slippage | None beyond the fill rules. Market orders fill at the 4h open on the correct side. Stops and adds fill at their level, or at the 5-minute open when gapped. |
| Swaps | The reconstructed per-pair swap tables used by this repository's FX studies, applied to each Unit at every rollover it is held through. A rollover at 17:00 America/New_York at time R is charged when Unit fill time < R ≤ exit fill time. Wednesday triples follow the table. Swap pips × pip size × $U$ is converted to USD with $V$ at that rollover. Sources: <br>- 11 pairs: `strategies/MW-with-trend_filter/data/swaps/<PAIR>_swaps.parquet` (read-only). <br>- GBPJPY: `strategies/donchian-breakout-turtles/data/swaps/GBPJPY_swaps.parquet`, built by `tools/build_swaps.py` with the same method (`strategies/MW-patterns-forex/engine/swaps.py`) from a JForex swap probe run on 2026-10-19 (markup 0.519%/yr, triple on Wednesday, 3,124 rollovers from 2014-09-01 to 2026-09-02). The build was checked by rebuilding EURJPY from its own probe: all 3,124 shared rollovers have equal day counts, and the largest difference from the existing table is 0.02 pips. |

**Cost-to-volatility ratio per Unit.** The one-way cost in return units is $c_{\text{one-way}} = \tfrac{1}{2}\,\text{spread} + 0.0035\%$, using the median half-spread at the 4h open. $\sigma_{\text{bar}}$ is the standard deviation of 4h bid close-to-close log returns. Both were measured on the full `data/raw` 4h files; the developer re-measures them on the IS window and reports them.

$$\Large \frac{C}{\sigma(T)} = \frac{c_{\text{one-way}}}{\sigma_{\text{bar}}\sqrt{T}}, \qquad T = 20 \text{ bars}$$

| Pair | Half spread (bp) | $c_{\text{one-way}}$ (bp) | $\sigma_{\text{bar}}$ | $C/\sigma(T)$ |
| --- | --- | --- | --- | --- |
| EURUSD | 0.14 | 0.49 | 0.203% | 0.005 |
| USDJPY | 0.17 | 0.52 | 0.228% | 0.005 |
| GBPUSD | 0.35 | 0.70 | 0.237% | 0.007 |
| EURGBP | 0.55 | 0.90 | 0.193% | 0.011 |
| EURJPY | 0.29 | 0.64 | 0.235% | 0.006 |
| GBPJPY | 0.55 | 0.90 | 0.285% | 0.007 |
| AUDUSD | 0.71 | 1.06 | 0.266% | 0.009 |
| AUDJPY | 0.46 | 0.81 | 0.301% | 0.006 |
| NZDUSD | 0.87 | 1.22 | 0.273% | 0.010 |
| NZDJPY | 0.75 | 1.10 | 0.292% | 0.008 |
| USDCAD | 0.44 | 0.79 | 0.186% | 0.010 |
| USDCHF | 0.57 | 0.92 | 0.239% | 0.009 |

All 12 ratios are between 0.005 and 0.011, far below 0.05. **Spread and commission are second-order**, so a negative result cannot be blamed on them. Units added late in a move are held for less time than $T$, so their ratio is somewhat higher; the developer reports cost per Unit index. **Swaps are not in this ratio.** A 2 to 5 day hold pays or earns 2 to 7 rollovers per Unit, so swaps are reported separately per pair and per direction (Section 10).

# 7. Data requirements

| Item | Requirement |
| --- | --- |
| Instruments | EURUSD, USDJPY, GBPUSD, EURGBP, EURJPY, GBPJPY, AUDUSD, AUDJPY, NZDUSD, NZDJPY, USDCAD, USDCHF. |
| 4h bars | `data/raw/<PAIR>_4 Hours_{Bid,Ask}_2014.08.31_2026.09.01.parquet`. Columns `timestamp` (UTC, bar open), `open`, `high`, `low`, `close`, `volume`. 18,712 rows per file, identical timestamps across all 24 files, 2014-09-01 01:00 → 2026-09-02 01:00 UTC. |
| Daily bars (for N) | `data/raw/<PAIR>_Daily_Bid_2013.12.31_2026.09.01.parquet`. Bars start at 21:00 or 22:00 UTC, Sunday to Thursday (one per trading day; no weekend bars). 3,296 rows from 2014-01-01. A daily bar's close time is the next bar's open time, or open + 24 h for the last one. |
| 5-minute bars (intrabar) | `data/raw/<PAIR>_5 Mins_{Bid,Ask}_2014.09.01_2026.09.01.parquet`, from 2014-09-01 03:00 UTC (inside the warm-up). Each 5-minute bar belongs to the 4h bar whose interval contains its open time. |
| Price side | Signals, ADX and N on **bid** bars. Ask bars are used for long entries and adds, short exits and stops, and mid prices for conversion. Bid and ask are joined on exact timestamps. |
| History | Signals from 2014-11-10 02:00 UTC; last 4h bar used opens 2026-09-01 21:00 UTC. |
| Tick data | **Not available.** Adds and stops are intrabar events, and 5-minute bars stand in for ticks. Inside a 5-minute bar the fill rules are conservative (stop first). Bar data cannot show slippage within a 5-minute bar, so stop fills in fast markets are a little optimistic. The JForex validation (Section 11.2) runs on real ticks and measures the difference. |
| Data-quality gate | Before any metric, check per file: no duplicate timestamps; bid and ask timestamps identical; `low ≤ min(open, close)` and `max(open, close) ≤ high` on every bar; `ask close ≥ bid close`. Known, accepted defects are excluded by exact-value match, using `strategies/bb-breakout-standard/docs/raw-data-ohlc-defects.csv` and `raw-data-negative-spread-exceptions.csv` (mostly October 2024). The bars stay in the backtest. A new defect stops the run. Five 4h bars with `high = low` or zero volume (NZDJPY 2, NZDUSD 1, USDCHF 2) are kept and listed. |

# 8. Ambiguity Register

All items are resolved by the originator (2026-10-19).

| # | Ambiguity in the idea | Interpretation chosen | Rationale | Impact if chosen otherwise |
| --- | --- | --- | --- | --- |
| 1 | Instruments | **Confirmed:** the 12 FX pairs; "NZAUSD" read as NZDUSD | Set by the originator | — |
| 2 | Timeframe | **Confirmed:** 4h | Set by the originator | — |
| 3 | Is the signal bar part of its own channel? | **Confirmed:** no, channels cover `t-n … t-1` | Otherwise `C[t] > HH20` is impossible | — |
| 4 | "Price" in the 55-midline filter | **Confirmed:** `C[t]` | Same as the trigger | — |
| 5 | Bar for ADX | **Confirmed:** `t-1` | The breakout bar does not change its own filter | — |
| 6 | ADX smoothing | **Confirmed:** Wilder's, period 14, 300-bar warm-up | Standard definition | — |
| 7 | Equality cases | **Confirmed:** all strict | The idea writes `>` | — |
| 8 | Stop rule | **Originator: Turtle stops.** 2N from the last fill, moved at every add, N on daily bars. The idea's 2 × ATR(14) stop is dropped | Set by the originator | The idea's 2 ATR(14) on 4h bars would be about 50 pips on EURUSD instead of about 156 |
| 9 | "Take profit" on the 10-bar band | **Originator: no take-profit.** The only signal exit is a close beyond the opposite 10-bar channel | Set by the originator | — |
| 10 | Re-entry after an exit | **Originator: Turtle skip-after-winner,** with the failsafe and shadow rules in Section 3.4 | Set by the originator | — |
| 11 | Exit bar that also qualifies as an opposite entry | **Confirmed:** close only | No direct reversal | — |
| 12 | Sizing and pyramiding | **Originator: pyramiding is what is being tested.** Turtle module, mode `FULL` | Set by the originator | — |
| 13 | Risk percentage "e.g. 1%" | **Confirmed:** 1%, applied as the Turtle `riskPerN` (1% per 1N per Unit, so 2% at the initial stop) | Turtle sizing defines risk per N | 1% to the stop would halve every size |
| 14 | Starting equity | **Confirmed:** 50,000 USD per pair | — | — |
| 15 | Leverage cap | **Confirmed:** 20× | — | — |
| 16 | Filters while a position is open | **Confirmed:** entries only | — | — |
| 17 | Position open at the end of data | **Confirmed:** closed at the last close, tagged, included | — | — |
| 18 | The performance table | **Confirmed:** reported, not a criterion | — | — |
| 19 | Platform | **Originator:** Python research pipeline, plus one JForex strategy file, validated against Python in the headless tester and ready for manual runs | Set by the originator | — |
| 20 | 4h bar grid | **Confirmed:** `data/raw` bars as they are for the research run | — | — |
| 21 | Currency conversion | **Confirmed:** mid close of the conversion pair | — | — |
| 22 | Swap source | **Confirmed:** the reconstructed swap tables | — | — |
| 23 | What counts as a "breakout" for the skip rule | **Confirmed:** The **filtered** breakout (Section 3.3), evaluated only while FLAT with no shadow open | The filters decide which breakouts the system trades at all | Counting unfiltered breakouts would let rejected signals switch the skip rule on and off |
| 24 | Winner or loser | **Confirmed:** Shadow: winner if its channel exit gives a gross profit; a stop hit is a loss. Real position: winner if gross P&L over all Units is above zero | Faith: a breakout is a loser if price moved 2N against it before a profitable 10-day exit. Gross keeps Python and JForex comparable | Net of swaps would make the flag depend on the swap table |
| 25 | Failsafe definition | **Confirmed:** Close beyond the 55-bar channel of `t-55 … t-1`, ADX gate applied, either direction while a shadow is open; also taken on the skipped bar itself | Faith's 55-day failsafe, in the same close-based, filtered form as the main entry | Without the gate, the failsafe would bypass the idea's regime filter |
| 26 | What happens to the shadow after a failsafe entry | **Confirmed:** Dropped without a result; the failsafe position's own result sets `lastWinner` | One "last breakout" at a time keeps the state machine simple | Tracking both would need a rule for which one counts |
| 27 | Entries skipped for size or leverage | **Confirmed:** No shadow, no change to `lastWinner` | These are sizing skips, not skip-rule decisions | — |
| 28 | Intrabar resolution | **Confirmed:** 5-minute bars, stop before add, worst case inside a 5-minute bar | Closest the data gets to ticks; matches the module's precedence | 4h-only resolution cannot order stops and adds |
| 29 | Daily bars for N | **Confirmed:** `data/raw` daily bars (New York close); the 150 that closed at or before the open of bar `t` | Matches the module's "ending strictly before the signal bar" | — |
| 30 | Drawdown anchor | **Confirmed:** Equity at the first 4h bar of each UTC calendar year | Turtle module rule | — |
| 31 | ADX definition across platforms | **Confirmed:** TA-Lib's Wilder ADX, which JForex's `adx` follows | The two implementations must agree to 1e-6 | A different seeding would show up as validation mismatches near ADX = 20 |
| 32 | Breakout at the close where a shadow's channel exit fires | **Originator:** The shadow stays open through that close (20-bar breakouts ignored, failsafe entered); its result is booked at the open of k+1 and applies from the close of k+1 (Section 3.4) | The shadow's result needs `O[k+1]`, which is not known at the close of k. Same rule as for a real position | Using the new `lastWinner` at the close of k would be lookahead; Python and JForex could also resolve it differently |
| 33 | Is the random-direction control enough? | **Originator:** A random-entry control is added as a robustness check (Sections 9 and 10). It does not change LEAD/FAIL; it labels a LEAD as robust or not | Pyramiding makes per-position P&L skewed even with no edge, which the sign-flip test does not reproduce. The random-entry control does | Without it, a LEAD could come from the skew of pyramiding rather than from the breakout timing |
| 34 | IS/OOS split | **Originator:** 66% IS / 34% OOS of the 2014-08-31 → 2026-09-01 data, by calendar time; OOS from 2022-08-01 00:00 UTC | Set by the originator | The earlier split (OOS from 2022-01-01) gave 4.7 OOS years instead of 4.1 |

# 9. Pre-registration block

**Frozen parameters (single values, no search):**

| Parameter | Value |
| --- | --- |
| Entry channel / exit channel | 20 / 10 bars (4h) |
| Bias midpoint / failsafe channel | 55 / 55 bars (4h) |
| ADX period / threshold | 14 / 20 (strict) |
| N | 20-day Wilder ATR, daily bid bars, 150-bar window, frozen at entry |
| Stop | 2N from the last fill |
| Add step / maximum Units | ½N / 4 |
| `riskPerN` ($\rho$) | 0.01 |
| Drawdown step / cut | 10% / 20%, annual anchor |
| Leverage cap | 20× mark-to-market equity |
| Lot step / minimum | 1,000 / 1,000 units |
| Starting equity | 50,000 USD per pair |
| Commission | 0.0035% of notional per fill |
| Warm-up | 300 bars of 4h, 150 daily bars |
| Intrabar resolution | 5-minute bars |

**Research runs (Python, all 12 pairs, full data):**

- **F (filtered):** the model as specified.
- **U (unfiltered control):** identical, except the ADX and `MID55` conditions are always true, in breakouts and in the failsafe. U is a control, not a trial. It is used for H2 and is not eligible as a result.
- **R (random-entry control):** the same Turtle management on random entry bars (Section 10), 10,000 replays per pair. R is a control, not a trial. It only labels a LEAD (criterion 5 below).

**Windows (by the entry signal bar's open time):**

The data runs from 2014-08-31 to 2026-09-01. It is split **66% IS / 34% OOS** by calendar time over that whole span. The exact 66% point (2022-08-03) is rounded to the nearest month start.

- **IS:** 2014-11-10 02:00 UTC → 2022-07-31 23:59 UTC (7.7 years; signals start after the warm-up). Used only to check the implementation, re-measure costs, run the JForex validation (Section 11.2) and report descriptive statistics. Nothing is tuned on it.
- **OOS:** 2022-08-01 00:00 UTC → 2026-09-01 21:00 UTC (4.1 years). The accept/reject decision uses OOS positions only.
- One continuous run per pair covers both windows, so equity, `lastWinner` and any open shadow carry over. A position belongs to the window that contains its entry signal bar.

**Accept/reject criteria (OOS, per pair):**

1. At least **30 closed positions** in the OOS window. If there are fewer, the pair is **INSUFFICIENT**, with no verdict.
2. **LEAD** if the net mean R is above 0 **and** the one-sided random-direction p-value (Section 10, 10,000 draws) is below 0.05 after Holm adjustment over the 12 pairs.
3. Otherwise **FAIL**.
4. **H2** (descriptive, IS and OOS separately): in run U, compare the mean R of positions whose entry passed both filters with those that failed at least one. Report the difference with a bootstrap 95% interval. H2 is supported only if the interval is above zero in OOS.
5. **Robustness label for a LEAD.** A LEAD is labelled **LEAD (robust)** if its random-entry p-value (control R, Section 10) is also below 0.05 after Holm adjustment over the 12 pairs. Otherwise it is labelled **LEAD (timing not confirmed)**. The label never turns a FAIL into a LEAD, or a LEAD into a FAIL.

**Trial count.** Parameter axis: 1. Timeframe axis: 1. Instrument axis: 12. Total: **12 trials**, Holm over 12. The JForex validation runs and the controls U and R are not trials.

**Prior use of the data.** This model has not been run on any data. Nothing in it was tuned on the IS or OOS window.

**Power statement.** The Sharpe ratio's standard error is about $1/\sqrt{y}$, where $y$ is the calendar span in years:

$$\Large SE(SR) \approx \frac{1}{\sqrt{4.1}} \approx 0.49$$

for one pair over the OOS window. After Holm over 12 pairs, the smallest p-value must be below 0.05/12 ≈ 0.0042, which needs about 2.6 standard errors: an annual Sharpe of about 1.3. So this OOS window **can falsify the idea but cannot validate a modest edge**. The skip rule also removes trades, which lowers the count. Pooling the 12 pairs does not give 12 independent samples, because they share currencies and breakouts cluster in time. A LEAD is a reason for a new pre-registered test on fresh data, not a finding.

# 10. Diagnostics the developer must emit

Every diagnostic is reported per pair, per run (F and U), and per window (IS and OOS).

- **Exit binding rates:** the share of positions closed by E1 (stop), E2 (channel) and E3 (end of data). With a 2N daily stop and a 10-bar exit on 4h bars, E2 is expected to close most positions. An exit that binds on less than about 10% of positions cannot materially change the system.
- **Filter binding rates:** of the bars where the unfiltered 20-bar trigger fires while FLAT with no shadow, the share rejected by ADX only, by `MID55` only, by both, and passed. If `MID55` rejects under about 10%, it is close to redundant.
- **Skip-rule binding:** count of breakouts taken, skipped (shadows), and failsafe entries; shadow outcomes (winner, loser, dropped). Mean R of shadow trades against mean R of taken first-Unit trades, as a check on the skip rule's value.
- **Pyramiding:** the share of positions reaching 1, 2, 3 and 4 Units; P&L and mean R by Units at exit; the summed P&L of added Units (2–4) with the mean per add; skipped adds by reason.
- **Lookahead assertion:** for every signal, log the timestamp of the last 4h bar and last daily bar each input used. Assert that channels and ADX end at `t-1`, the close is from `t`, every daily bar closed at or before the open of `t`, and every fill comes after the signal bar's close.
- **Turnover and cost drag per year:** traded USD notional / mean equity; spread, commission and swap as a percentage of equity per year, separately; swaps split by long and short; cost per Unit index.
- **Time in market, positions and holding period:** the fraction of bars with an open position; count, median, 90th percentile and maximum holding, in bars and calendar hours.
- **R distribution:** mean, median, win rate, average win and loss in R, and the share of total R from the top 5 positions.
- **Sizing:** counts of size-zero skips and leverage-cap skips; drawdown step $k$ over time; mean and maximum quantisation drag.
- **Intrabar data:** the number of 4h bars resolved without 5-minute bars, and of 4h bars where the 5-minute extremes do not equal the 4h extremes, with how many of those had an open position.
- **Cross-pair overlap:** the share of OOS entries within 24 hours of a same-direction entry on another pair sharing a currency.
- **Benchmark (random-direction control):** keep every position's Unit fill times, Unit sizes and exit time from run F. Flip the whole position's direction with a fair coin, and redo every fill at the same instant on the opposite side of the bid/ask, with the matching swaps. Repeat 10,000 times with a fixed seed. The p-value is the share of draws whose net mean R is at or above the observed one. This keeps *when* and *how much* the model is in the market and tests only *which way* it bets. Buy-and-hold is reported too, but it is not enough on its own.
- **Random-entry control (run R).** *Why:* pyramiding gives a skewed result shape even with no edge (many losses near −2R, a few large wins). The sign-flip test above does not reproduce that shape, so in the far tail it can be too generous. Running the full management on random entries does reproduce it, and so tests whether the breakout *timing* is worth something. *How,* per pair:
  1. At each 4h close from bar 300 on where the control is FLAT, enter with probability $p_w$, where $p_w$ = (run F's entries) ÷ (run F's FLAT closes) in window $w$ (IS or OOS). The expected number of entries then matches run F in each window.
  2. The direction is a fair coin.
  3. Everything after the entry is identical to run F: N from daily bars, Unit size, drawdown scaling, leverage cap, adds every ½N up to 4 Units, the 2N stop, the E2 channel exit, E3, 5-minute intrabar resolution, commission and swaps. There are no filters and no skip rule.
  4. Each replay is one continuous run with its own 50,000 USD equity. Only positions whose entry signal bar is in the OOS window are scored.
  5. Repeat 10,000 times with a fixed seed. The p-value is the share of replays whose OOS net mean R is at or above run F's.

  Report the p-value raw and Holm-adjusted over the 12 pairs, and the distribution of the replays' mean R and entry counts. *Caveat:* 10,000 replays × 12 pairs at 5-minute resolution is about $4 \times 10^{10}$ bar steps. It needs a compiled loop (for example numba); pure pandas is too slow.

# 11. Acceptance tests

## 11.1 Python pipeline

1. **Warm-up.** No order before 4h bar index 300 (2014-11-10 02:00 UTC); no entry without 150 daily bars.
2. **Determinism.** Two runs on identical inputs produce identical logs, byte for byte, and the random-direction p-value repeats with the same seed.
3. **State legality.** Every transition appears in the table in Section 3.7. In particular: no reversal, no entry while open, no shadow while a real position is open, never more than 4 Units.
4. **Channels.** For 100 random signal bars, `HH20`, `LL20`, `HH10`, `LL10`, `HH55`, `LL55` and `MID55` recomputed by hand from bid bars `t-n … t-1` equal the logged values.
5. **ADX.** ADX(14) matches TA-Lib to within 1e-9 from bar 300 on.
6. **N.** On a 25-day toy series, hand-computed $N_{21..25}$ match to 1e-12. On real data, the daily bars used for a signal at bar `t` are the 150 that closed at or before the open of `t`.
7. **Boundary.** Synthetic bars with `C[t] = HH20[t]`, `C[t] = MID55[t]`, `C[t] = HH55[t]` exactly, or `ADX[t-1] = 20` exactly, give no breakout. `C[t] = LL10[t]` exactly does not exit a long. A bid low exactly at the stop stops a long; an ask high exactly at the add level adds.
8. **Turtle ladder.** From a 1.10000 EURUSD long with N = 0.0078 and equity 50,000 USD: $U$ = 64,000; add levels 1.10390, 1.10780, 1.11170; stops 1.08440, 1.08830, 1.09220, 1.09610. An add filled at 1.10410 instead of 1.10390 moves the stop to 1.08850 and the next level to 1.10800.
9. **Precedence.** A synthetic 5-minute bar that crosses both the stop and the add level closes the position and does not add.
10. **Skip rule.** On a scripted sequence: (a) the first breakout is taken; (b) after a winning position, the next breakout opens a shadow; (c) a 20-bar breakout during the shadow is ignored; (d) a failsafe during the shadow is entered and the shadow dropped; (e) a shadow that stops out sets `lastWinner` to false, so the next breakout is taken; (f) a skipped breakout that is also a same-direction 55-bar breakout is entered at once; (g) a 20-bar breakout at the same close where a shadow's channel exit fires is ignored, the shadow fills at the next open, and the next close uses the updated `lastWinner`; a failsafe at that same close is entered and the shadow dropped with no result.
11. **Drawdown.** A 10.00% drawdown from the anchor gives $k = 1$; 9.99% gives $k = 0$.
12. **Conversion.** For one position on each quote currency (USD, JPY, CAD, CHF, GBP), USD P&L and initial risk equal a hand calculation.
13. **Cost accounting.** Per position, gross − net = commission + swaps, within 1e-9 USD. Total commission = Σ fill notionals × 0.000035. A Unit held across one Wednesday rollover is charged the table's triple.
14. **Random-entry control.**
    - (a) Two runs with the same seed give identical replays and the same p-value.
    - (b) Over the 10,000 replays, the mean number of OOS entries is within 5% of run F's.
    - (c) Forcing the control's entry bars and directions to run F's reproduces run F's positions, fills and P&L exactly. This shows the management really is identical.
15. **Replay (toy series).** With test periods entry = 2, exit = 2, midpoint = 3, the ADX gate forced true, N fixed at 0.25 (stop 2N = 0.5, add step 0.125), no spread, `lastWinner` = false, and each 4h bar treated as a single intrabar step, the seven bars below must give exactly this result:

| Bar | O | H | L | C | Expected |
| --- | --- | --- | --- | --- | --- |
| 0 | 10.0 | 10.5 | 9.5 | 10.0 | warm-up |
| 1 | 10.0 | 10.6 | 9.8 | 10.2 | warm-up |
| 2 | 10.2 | 10.4 | 9.9 | 10.1 | warm-up (the midpoint needs 3 prior bars) |
| 3 | 10.2 | 11.0 | 10.1 | 10.9 | `HH2` = 10.6, `MID3` = 10.05; 10.9 is above both → long breakout, taken |
| 4 | 10.95 | 11.2 | 10.8 | 11.1 | fill Unit 1 at 10.95, stop 10.45. Low 10.8 > stop. Add at 11.075 (stop 10.575), add at 11.2 (stop 10.7); next level 11.325 > high. 3 Units. `LL2` = 9.9, no exit |
| 5 | 11.0 | 11.05 | 10.0 | 10.05 | low 10.0 ≤ stop 10.7 → all 3 Units stopped at 10.7. P&L = (10.7 − 10.95) + (10.7 − 11.075) + (10.7 − 11.2) = −1.125 per Unit size = −2.25R. `lastWinner` = false. FLAT at the close: short breakout (`C` 10.05 < `LL2` 10.1 and < `MID3` 10.55) → taken |
| 6 | 10.0 | 10.1 | 9.9 | 10.0 | fill short Unit 1 at 10.0, stop 10.5 |

The toy has seven bars, not five, because the channels need prior bars.

## 11.2 JForex module and validation

**The module.** One Java source file, `DonchianTurtle.java`, in `strategies/donchian-breakout-turtles/java/src/`, implementing this spec without other strategy files. Requirements:

- **Native:** driven by `onBar` (4h signals and E2, shadow tracking) and `onTick` (adds; stops are server-side SL orders). Channels and ADX come from feed-based `IIndicators` calls anchored at the bar time, in the style of `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.java`. The strategy keeps no candle arrays of its own. N follows the Turtle module: `history.getBars(instr, Period.DAILY, OfferSide.BID, Filter.WEEKENDS, 150, previousDailyBarStart, 0)` and the recursion in Section 3.2.
- **`@Configurable` parameters:** `filtersOn` (true = run F, false = run U), `riskPerN` (0.01), and the frozen values of Section 9 as defaults. A run header is logged first: strategy, parameters, instrument, period, dates, starting equity.
- **Logs** for validation: every 4h bar used (time, bid OHLC), every daily window's first and last bar time and N, every signal with its inputs, every fill, shadow event, `lastWinner` change, skip and exit reason, and a final `RUN_SUMMARY`. Logs go through `context.getConsole()`.
- **Runs headless** through the copy of the tester tooling in `strategies/donchian-breakout-turtles/java/tester/` (`run.sh` compiles `java/src/*.java`; the original tooling is copied, not modified), and **manually** in the JForex Historical Tester with the same file.

**Bar grid for validation.** JForex builds 4h bars on 00:00 UTC boundaries. The `data/raw` 4h and daily bars use the New York close grid (Section 4). Validation therefore runs the Python pipeline in a **JForex-grid mode**: 4h bars rebuilt from the `data/raw` 5-minute bars on 00:00 UTC boundaries, and daily bars rebuilt to match the daily bars JForex serves with `Filter.WEEKENDS`. The research results always use the `data/raw` grid. If the rebuilt bars do not match the bars the JForex module logs, the Python rebuild is changed to match JForex, never the other way round.

**Validation runs.** Headless, every-tick mode, run F, 50,000 USD deposit: **EURUSD, USDJPY and EURGBP** (one each for USD, JPY and GBP quotes), from 2019-01-01 to 2021-12-31 (inside IS).

**Pass criteria, checked in order:**

1. **Bar parity:** at least 99% of logged 4h bars equal the Python JForex-grid bars on all four prices to 1e-9, and every mismatch is listed.
2. **Indicator parity:** on matching bars, channels equal exactly, ADX within 1e-6, N within 1e-9 relative.
3. **Signal parity:** the same signal bars, directions and skip/shadow/failsafe decisions, up to the first divergence. Any divergence must be traced to a fill difference from point 4.
4. **Trade parity:** at least 95% of JForex positions match a Python position with the same entry signal bar, direction, Units at exit and exit reason. On matched positions, market fills (entries, E2 exits) are within 0.1 pip, and stop and add fills within 1.0 pip. Gross P&L per pair is within 2%.
5. **Excluded from parity:** swaps (the tester uses current rates for all years) and commission amounts. Both are reported side by side.

A failed criterion blocks the research results until it is explained in a deviations note.

# 12. Reference pseudocode

## 12.1 Python, one 4h bar

```python
# t: 4h row being processed. Bid o,h,l,c / ask oa,ha; channels and adx are .shift(1) so row t uses t-1.
def step(t):
    global pos, shadow, last_winner, exit_next
    if shadow and shadow.exit_next:                          # shadow E2 signalled at close of t-1: book it now
        last_winner = shadow.won(o[t] if shadow.long else oa[t]); shadow = None
    if pos and exit_next:                                    # E2 signalled at close of t-1
        close_all(pos, fill=o[t] if pos.long else oa[t], reason="E2"); finish(pos)
    if pos:                                                  # intrabar: stop first, then adds
        for j in five_min_bars(t):                           # falls back to the 4h bar if none
            if hit_stop(pos, j): close_all(pos, stop_fill(pos, j), "E1"); finish(pos); break
            while pos.units < 4 and hit_add(pos, j):
                if lev_ok(pos): pos.add(add_fill(pos, j))    # moves stop to fill -/+ 2N, level to fill +/- N/2
                else: pos.skip_level(); break
                if hit_stop(pos, j): close_all(pos, pos.stop, "E1"); finish(pos); break
    if shadow: shadow.update(t)                              # 4h stop: last_winner = False, shadow = None; E2: shadow.exit_next = True (stays open)
    if pos:                                                  # E2 decision at the close of t
        exit_next = c[t] < ll10[t] if pos.long else c[t] > hh10[t]; return
    gate = (adx1[t] > 20) or not FILTERED
    bo = +1 if gate and c[t] > hh20[t] and (c[t] > mid55[t] or not FILTERED) else \
         -1 if gate and c[t] < ll20[t] and (c[t] < mid55[t] or not FILTERED) else 0
    fs = +1 if gate and c[t] > hh55[t] else -1 if gate and c[t] < ll55[t] else 0
    if shadow:
        if fs: shadow = None; enter(fs, t)                   # failsafe; shadow dropped, flag unchanged
    elif bo:
        if not last_winner or fs == bo: enter(bo, t)          # N from daily bars closed <= open of t
        else: shadow = Shadow(bo, t)                         # skip-after-winner
# finish(pos): last_winner = pos.gross > 0; pos = None. enter(): U = floor(rho*Es/(1000*N*V))*1000.
```

## 12.2 JForex skeleton

```java
public void onBar(Instrument i, Period p, IBar ask, IBar bid) throws JFException {
    if (i != INSTR || p != Period.FOUR_HOURS) return;
    // Feed-based calls anchored at t = the just-closed bar, as in MwStudy3Native.
    // Each call returns [.., t-1, t]; LOOKAHEAD GUARD: inputs use the element for t-1.
    long t = bid.getTime();
    double c    = bid.getClose();
    double hh20 = indicators.max(i, p, OfferSide.BID, AppliedPrice.HIGH, 20, Filter.WEEKENDS, 2, t, 0)[0];
    double ll20 = indicators.min(i, p, OfferSide.BID, AppliedPrice.LOW,  20, Filter.WEEKENDS, 2, t, 0)[0];
    double[] adxs = indicators.adx(i, p, OfferSide.BID, 14, Filter.WEEKENDS, 1000, t, 0);
    double adx  = adxs[adxs.length - 2];                     // ADX at t-1, after a 1,000-bar warm-up
    // ... hh10/ll10/hh55/ll55 the same way
    shadow.onBar(bid, ask);                                  // shadow stop on 4h H/L; E2 at close -> exit pending
    if (pos != null) { if (exitSignal(c)) pos.closeAll(); return; }   // E2 fills at next tick
    int bo = breakout(c, adx), fs = failsafe(c, adx);
    if (shadow.isOpen()) { if (fs != 0) { shadow.drop(); enter(fs, bid); } }   // also while its exit is pending
    else if (bo != 0) { if (!lastWinner || fs == bo) enter(bo, bid); else shadow.open(bo, bid); }
}
public void onTick(Instrument i, ITick tick) throws JFException {
    shadow.onTick(tick);                                     // a pending shadow exit is booked at the first tick of t+1
    if (pos == null || pos.units() >= 4) return;             // stops are server-side SL orders
    double px = pos.isLong() ? tick.getAsk() : tick.getBid();
    if (pos.dir() * (px - pos.nextAddLevel()) >= 0) {
        if (leverageOk()) pos.addUnit();                     // on fill: every Unit's SL -> fill -/+ 2N
        else pos.markAddSkipped();
    }
}
// enter(): N from getBars(DAILY, BID, WEEKENDS, 150, getPreviousBarStart(DAILY, bid.getTime()), 0);
// U = 1000 * floor(riskPerN * Es / (1000 * N * rate)); submitOrder(amount = U / 1e6) with SL fill -/+ 2N.
// onMessage(ORDER_CLOSE_OK): when the last Unit closes, lastWinner = position gross > 0.
```

**Platform traps.**

- **Python `rolling()` includes the current row.** Without `.shift(1)`, every channel includes the signal bar and entries become impossible. Test 4 catches it.
- **Wilder smoothing is not `ewm(span=14)`.** Wilder's α is 1/14 (`ewm(alpha=1/14, adjust=False)` with a simple-mean seed); `span=14` means α = 2/15. Test 5 catches it.
- **JForex anchoring.** Feed-based calls anchored at `t = bid.getTime()` return the just-closed bar `t` as the **last** element. Inputs for `t-1` use the element before it. Using the last element puts the signal bar inside its own channel.
- **JForex ADX warm-up.** Asking for a single ADX value seeds the smoothing only a few bars back. Request about 1,000 values and take the last.
- **JForex amounts are in millions** of base currency: 64,000 units is `0.064`.
- **Update every Unit's SL after an add**, not only the new order's. Round SL prices to the instrument's precision, or `setStopLossPrice` is rejected.
- **Subscribe the conversion pairs** (USDJPY, GBPUSD, USDCAD, USDCHF) in `onStart` so `getRate` works.
- **Headless tester.** Never pipe a run into `head`; redirect to a file. Copy cached ticks from the GUI cache when the data server throttles.

# 13. Open questions for the originator

1. ~~**GBPJPY swaps.**~~ **Resolved (2026-10-19):** a table was built with the existing method. GBPJPY runs net of swaps like the other 11 pairs (Section 6).
2. ~~**Validation scope.**~~ **Resolved (2026-10-19):** EURUSD, USDJPY and EURGBP over 2019–2021, as in Section 11.2.
3. ~~**Data reuse.**~~ **Resolved (2026-10-19):** the study is judged on its own. Other strategies' use of the same bars is out of scope.

# References

- Faith, C. M. (2003). *The Original Turtle Trading Rules* (Entries, Position Sizing, Adding Units, Stops, Exits).
- Faith, C. M. (2007). *Way of the Turtle*. McGraw-Hill.
- Wilder, J. W. (1978). *New Concepts in Technical Trading Systems*. Trend Research.
- Holm, S. (1979). "A simple sequentially rejective multiple test procedure." *Scandinavian Journal of Statistics* 6(2).
- Source idea: `docs/Donchian Channel Breakout.md`.
- Repository specs reused: `strategies/bb-breakout-turtles-jforex/docs/turtle-position-sizing-spec.md` (Turtle management), `strategies/bb-breakout-standard/docs/bollinger-squeeze-breakout-fx-spec.md` (commission, data-quality exceptions), `strategies/MW-with-trend_filter/docs/breakout-trend-filter-spec.md` (swaps).
