# Model specification: neckline breakout with a trend filter

Source: `strategies/MW-with-trend_filter/docs/idea-breakout-with-trend-filter.md` (as of 2026-10-15).
Platforms: Python research engine (first test), then a native JForex `IStrategy` (validation).
Status: **exploratory**. The trading window, 2014-2026, has already been seen through the unfiltered rule (study 1).

---

## 1. Summary

The model waits for a double top, double bottom, head-and-shoulders or inverse head-and-shoulders to break its neckline. It takes the breakout only if the SMA20 vs SMA50 trend points the same way, and optionally only if the gap between the two averages is wide enough. It bets that pattern breakouts that agree with the prevailing trend continue in the breakout direction more often than chance. From study 1's unfiltered trades, the expected holding period has a median of about 23 bars and is capped at 60 bars: about 6 hours on 15m, 1 trading day on 1h and 4 trading days on 4h.

## 2. Hypothesis and null

**Claim.** On a given pair and timeframe, the trades that pass the trend filter (and, in the gap-on version, the gap filter) have a positive mean net return per trade. That mean is also higher than two baselines:

- the same entries with a random direction;
- a random subset of the same size drawn from the trades the filter was choosing among.

**Null.** Let $d_i \in \{+1, -1\}$ be the direction of trade $i$, $E_i$ its entry fill and $X_i$ its exit fill. The gross return of a trade is $g_i = d_i \ln(X_i / E_i)$. The model has no edge when, conditional on the entry instant and the exit rules:

$$\Large E[g_i] = 0$$

When the null holds, the expected net return per trade is negative, and equals minus the costs:

$$\Large E[r_i] = -\left(c_{\text{spread},i} + 0.0036\% + s_i\right) < 0$$

where $c_{\text{spread},i}$ is the bid/ask spread paid on entry and exit (inside the fills), 0.0036% is the round-trip commission, and $s_i$ is the swap cost over the holding period.

**Filter null.** A filter adds nothing when the mean return of the trades it keeps equals that of a random subset of the same size drawn from its candidate pool:

$$\Large E[r \mid \text{filter accepts}] = E[r \mid \text{random subset of the same size}]$$

**What falsifies the claim**, fixed before any run: on a pair and timeframe, the claim fails for a version if any of these holds on OOS (out-of-sample) trades:

- the net mean per trade is ≤ 0;
- p = max(p_rd, p_rf) fails its Holm step within the pair;
- there are fewer than 30 OOS trades.

## 3. Signal definition

### 3.1 Bars


- Bars are JForex's own 15m candles, exported with bid and ask sides as separate files. 1h and 4h bars are built from the valid 15m candles on UTC boundaries (4h at 00, 04, 08, 12, 16, 20 UTC), which is how the JForex feed delivers them; this is checked against JForex's own candles for every pair. Times are the bar open time in UTC milliseconds.

- A bar is **valid** when its bid volume and its ask volume are both > 0. Invalid bars (weekends, holidays, flat filler bars) are dropped before anything else. Bar indices $t$ below count valid bars only.
- All indicators and pattern prices use **bid** bars. Fills use bid or ask as stated in Section 4.

### 3.2 Indicators

| Indicator | Formula | Price | Warm-up |
|---|---|---|---|
| Log return | $\rho_t = \ln C_t - \ln C_{t-1}$ | bid close | 1 bar |
| σ (volatility) | sample standard deviation, divisor $n-1$, of $\rho_{t-99}..\rho_t$ (100 returns). Computed as the mean first, then the sum of squared deviations, oldest to newest. | bid close | defined from bar index 100 (the 101st valid bar) |
| θ (swing size) | $\theta_t = 5\,\sigma_t$ | — | as σ |
| SMA20, SMA50 | arithmetic mean of the last 20 (50) bid closes, bar $t$ included | bid close | 20 (50) bars |
| ATR(14) | Wilder. $TR_t = \max(H_t - L_t,\ \lvert H_t - C_{t-1}\rvert,\ \lvert L_t - C_{t-1}\rvert)$; seed = plain mean of the first 14 TRs; then $ATR_t = (13\,ATR_{t-1} + TR_t)/14$ | bid H, L, C | 15 bars |
| MA gap | $\text{gap}_t = \lvert SMA20_t - SMA50_t\rvert \,/\, ATR_t$, double precision | — | 50 bars |

### 3.3 Turning points

Turning points (swing highs H and swing lows L) are confirmed on bid prices:

1. A running high and a running low are tracked on bid highs and lows. They move only when price strictly exceeds them. On equal prices the first bar keeps the extreme.
2. A swing high with extreme price $P$ set on bar $b$ is **confirmed** at the close of the first later-tested bar $t$ with $\ln P - \ln C_t \ge \theta_b$. A swing low mirrors this: $\ln C_t - \ln P \ge \theta_b$. θ is read at the extreme bar $b$, not at $t$.
3. The search starts two-sided at bar 100. If both sides confirm on the same bar, the earlier extreme bar wins, and the high wins a tie.
4. At most one turning point is confirmed per bar. After a confirmation at bar $t$ with extreme bar $b$, the opposite running extreme starts as the extreme over bars $b+1..t$ and is tested from bar $t+1$ onwards. Turning points therefore alternate H, L, H, L.

### 3.4 Setups

When a turning point is confirmed at bar $t$, the last four or five turning points $P_1$ (oldest) .. $P_n$ (just confirmed) are tested. θ is read at the extreme bar of $P_n$.

| Setup | Types $P_1..P_n$ | Direction | Condition | Neckline | Stop |
|---|---|---|---|---|---|
| DB (double bottom) | H L H L | long | $P_3 < P_1$ and $\lvert\ln P_4 - \ln P_2\rvert \le 0.5\,\theta$ | $P_3$ | $P_4$ |
| DT (double top) | L H L H | short | $P_3 > P_1$ and $\lvert\ln P_4 - \ln P_2\rvert \le 0.5\,\theta$ | $P_3$ | $P_4$ |
| HS (head-and-shoulders) | H L H L H | short | $P_3 > P_1$ and $P_3 > P_5$ (strict) | $P_4$ | $P_5$ |
| IHS (inverse H&S) | L H L H L | long | $P_3 < P_1$ and $P_3 < P_5$ (strict) | $P_4$ | $P_5$ |

A setup matched at bar $t$ is **activated** at $t$, unless a position is open and no exit was triggered on bar $t$. In that case it is **discarded**, and never deferred. Setups matched on the same bar are ordered doubles first, then head-and-shoulders.

An active setup is **cancelled** at the close of bar $i$ when any of these happens:

1. **Stop close.** A long setup closes strictly below its stop ($C_i < \text{stop}$), or a short setup closes strictly above its stop ($C_i > \text{stop}$).
2. **New turning point.** A new turning point is confirmed at $i$ (any type). The setups it completes are then activated fresh.
3. **Expiry.** It has not broken out by its 60th bar, counted from the activation bar as bar 1. Expiry is checked after the signal check, so a breakout on the 60th bar still counts.

### 3.5 Entry (event-driven)

The strategy is an **event-driven state machine with memory** (active setups, the open position, the bar count since entry). It is not a state function of the current indicators.

At the close of bar $t$, define for **long**:

- $B^L_t$: at least one active long setup (DB or IHS) has $C_t > \text{neckline}$ (strict). The **taken setup** is the first such setup in activation order.
- $T^L_t$: $SMA20_t > SMA50_t$ (strict).
- $G_t$: the gap filter is off, or $\text{gap}_t \ge \text{min\_gap}[\text{pair}, \text{tf}]$.
- $S_t$: the open time of bar $t+1$ is ≥ 2014-01-01T00:00Z, and bar $t+1$ exists.

**Long entry:** $B^L_t \wedge T^L_t \wedge G_t \wedge S_t$. Then buy at the ask open of bar $t+1$, with stop = the taken setup's stop.

**Short entry** mirrors this: an active DT or HS with $C_t < \text{neckline}$; $SMA20_t < SMA50_t$; $G_t$; $S_t$. Then sell at the bid open of bar $t+1$.

The same bar handles the other cases as follows:

- **Other breakouts.** All setups that broke out on bar $t$ are removed, whether taken or not. The others are logged `not_taken`. They always point the same way as the taken one, because every new turning point cancels all earlier setups, so all live setups come from the same turning point.
- **Filter rejection.** If $B_t$ holds but $T_t$, $G_t$ or $S_t$ fails, the setup is **consumed**: it is removed and logged `rejected_trend`, `rejected_gap` or `before_study`. A breakout is the *first* close beyond the neckline, so a later close beyond the same neckline is not a new breakout.
- **Equal averages.** $SMA20_t = SMA50_t$ passes neither $T^L_t$ nor $T^S_t$, so no trade is taken.

### 3.6 Exit (independent of the entry)

For an open **long** entered at the open of bar $e$, with stop $K$, the exit rules are checked on each bar $i \ge e$ in this order:

1. **Stop (intrabar).** If $L^{bid}_i < K$ (strict), exit on bar $i$ at $\min(K, O^{bid}_i)$. This takes precedence over rules 2 and 3 on the same bar.
2. **Opposite turning point.** If a swing **high** is confirmed at the close of bar $i$, exit at the bid open of bar $i+1$.
3. **Time stop.** If $i = e + 59$, exit at the bid open of bar $e + 60$. If rules 2 and 3 trigger on the same bar, the exit reason is `opposite_tp`.
4. **End of data.** If the position is open at the last bar $N$, or its exit would fill after $N$, exit at the bid close of bar $N$, flagged `end_of_data`.

For an open **short**:

1. **Stop:** $H^{ask}_i > K$ (strict); fill at $\max(K, O^{ask}_i)$.
2. **Opposite turning point:** a swing **low** confirmed at the close of $i$.
3. **Time stop and end of data:** as for longs. All exit fills are on the ask.

The trend state (SMA20 vs SMA50) and the MA gap have **no effect** on an open trade. The stop never moves. There is no take-profit.

### 3.7 Flat condition

The strategy is flat whenever no position is open and no entry is pending. Flat is reachable, and is the most common state. Positions are held one per pair at most.

### 3.8 State table

| State | Meaning |
|---|---|
| F0 | Flat, no active setup |
| F1 | Flat, at least one active setup |
| PE(d) | Entry signalled at close of $t$, fills at open of $t+1$ |
| P(d) | Position open, direction $d$ |
| PX(d) | Position open, exit signalled at close of $t$, fills at open of $t+1$ |

| From | Event | To |
|---|---|---|
| F0 | Turning point completes a setup | F1 |
| F1 | All setups cancelled, expired or consumed by a rejected breakout | F0 |
| F1 | Breakout passes all filters | PE(d) |
| PE(d) | Next bar opens: fill | P(d) |
| P(d) | Stop hit intrabar | F0 or F1 (a setup can activate at that bar's close) |
| P(d) | Opposite turning point or time stop at close | PX(d) |
| PX(d) | Next bar opens: exit fill | F0 / F1 |
| PX(d) | At the same close, a setup completed by that turning point breaks out and passes all filters | PX(d) + PE(d′): at the next open the exit fills first, then the entry |
| P(d), PX(d) | Last bar | F0 (`end_of_data`) |

Forbidden transitions: P(d) → P(d′) without an exit fill; any entry while P(d) is open and no exit was triggered; any entry before 2014-01-01T00:00Z.

**Direct reversal:** there is never a single reversing order. However, an exit and an opposite entry can fill at the **same open**, exit first, with no flat bar in between. This happens when the opposite turning point that closes a long completes a DT or HS that breaks its neckline on the same bar (and the mirror case for shorts).

## 4. Timing and execution semantics

| Field | Specification |
|---|---|
| Bar indexing | Every signal input (σ, θ, turning points, setups, SMA, ATR, gap) is read from **closed** bar $t$ and earlier. JForex: `onBar` for the just-closed bar, indicators at shift 0 of that closed bar (equivalently `OFFSET_1` from the forming bar). |
| Signal timestamp | Close of bar $t$, which is open time of $t$ + bar length. |
| Fill timestamp | Market entries and close-based exits fill at the **open of bar $t+1$**. Longs buy at the ask open and sell at the bid open; shorts sell at the bid open and buy back at the ask open. Stops fill on the bar they trigger: a long at $\min(K, O^{bid})$, a short at $\max(K, O^{ask})$. |
| Return accrual | From entry fill to exit fill: $g = d \ln(X/E)$. The net return is $r = g - 0.000036 - \sum \text{swaps}$, where each swap is in return units (Section 6). |
| Partial bars | Never used. The last exported bar is assumed complete. A position open at the last bar closes at its close. |
| Weekend/session gaps | Invalid bars are dropped (3.1). Bar counts (σ, SMA, ATR, expiry, time stop) skip them. A weekend gap is just one bar to the next. Stops that gap through fill at the open (the worse price). |
| Warm-up | The detector and indicators run from the first valid bar (2013-07-01). No entry fills before 2014-01-01T00:00Z. A signal whose fill would be earlier is logged `before_study` and consumes the setup. |
| Same-bar exit and entry | A setup activated on a bar where the exit was triggered is kept. If it breaks out that bar, the exit and the entry fill at the same next open, exit first. |

## 5. Position sizing and risk

- **Rule:** constant notional of USD 100,000 per trade.
- **Units:** units = ⌊100,000 / V_base / 1,000⌋ × 1,000, where V_base is the USD value of one unit of the base currency at the bid close of the signal bar $t$:
  - USD-base pairs (USDJPY, USDCAD, USDCHF): V_base = 1.
  - EUR, GBP, AUD and NZD base: the bid close of EURUSD, GBPUSD, AUDUSD or NZDUSD at the same bar time.
  - If the conversion pair has no valid bar at that time, use its last valid bid close before it.
- **Rounding:** always floor, so the realised notional is ≤ USD 100,000. The drag is below 1,000 / units, which is at most about 1.3% for GBP-base pairs and 0% for USD-base pairs.
- **JForex amount:** units / 1,000,000. For example, 0.076 = 76,000 units.
- **Risk per position:** not budgeted. It equals notional × $\lvert\ln(E/K)\rvert$ and varies with the pattern's size.
- **Exposure:** one position per pair. Pairs are simulated and reported **independently**, with no cross-pair account.
- **Account:** USD 50,000 deposit and leverage cap 30, used only for the JForex runs. One pair's 100,000 notional is 2× the deposit, well inside the cap.
- **Sizing type:** constant notional, not volatility-targeted. The decision uses the unit-free return $r$, so sizing affects only the illustrative USD P&L.

## 6. Cost model

| Component | Value |
|---|---|
| Spread | Inside the fills, from the per-bar bid/ask (no assumed value). The median opening spread for 2014-2026 is 0.0087% of price across the eleven pairs (0.0027% on EURUSD, up to 0.0168% on NZDUSD). |
| Commission | Dukascopy, 18 USD per 1,000,000 USD per side, which is 0.0018% per side or 0.0036% per round trip. |
| Slippage | 0 in the Python bar model, beyond the gap-through-stop rule. The JForex tick run measures the real slippage (validation only). |
| Swaps | The reconstructed table from study 1 (BIS policy-rate differential plus a per-pair markup measured in the tester), applied at each rollover the trade is held through. Rollovers stay on the 17:00 America/New_York clock for every pair, even though bars are stamped in UTC. A trade pays a rollover at time R when entry fill time < R ≤ exit fill time. The return cost per rollover is swap pips × pip size / price at that rollover. Wednesday triples follow the table. |

One-way cost $c_{\text{one-way}}$ = spread/2 + 0.0018%. The holding period is $T$ = 23 bars (study 1's median). $\sigma_{bar}$ is the median per-bar bid log-return standard deviation across the eleven pairs, 2014-2026.

| TF | $\sigma_{bar}$ | $c_{\text{one-way}}$ (median pair) | $C/\sigma(T)$ median pair | $C/\sigma(T)$ worst pair (NZDUSD) |
|---|---|---|---|---|
| 15m | 0.0589% | 0.0062% | 0.022 | 0.030 |
| 1h | 0.1164% | 0.0062% | 0.011 | 0.015 |
| 4h | 0.2288% | 0.0062% | 0.006 | 0.008 |

$$\Large \frac{C}{\sigma(T)} = \frac{c_{\text{one-way}}}{\sigma_{\text{bar}}\sqrt{T}}$$

All ratios are below 0.05, so costs are **second-order** against the trade's volatility. Swaps are not in this ratio. They grow with the holding time and matter more on 4h.

Costs are still not negligible against the *mean*. Study 1's unfiltered 15m trades lost −0.022% net per trade, while the round-trip cost on the median pair is about 0.012%. So a negative result on 15m can be partly a cost effect. On 4h it cannot.

## 7. Data requirements

- **Instruments (11):**
  - USD majors: EURUSD, USDJPY, GBPUSD, AUDUSD, NZDUSD, USDCAD, USDCHF.
  - Crosses: EURGBP, EURJPY, AUDJPY, NZDJPY.
  - USDJPY is the development pair (debugging, smoke runs, JForex validation sample). It is reported like the others.

- **Timeframes:** 15m, 1h, 4h. 15m is JForex's own export; 1h and 4h are aggregated from it on UTC boundaries and checked equal to JForex's own candles (decision of 2026-10-15). The JForex daily-candle offset setting is recorded and must be the one the JForex strategy runs with.

- **Price side:** bid for all signals and pattern prices; ask only for the fills that need it (Section 4). Every timeframe has both sides.
- **History:** bars from 2013-07-01T00:00Z (warm-up) to 2026-09-30T23:59Z. Entries from 2014-01-01T00:00Z.
- **Conversion pairs** for sizing: EURUSD, GBPUSD, AUDUSD and NZDUSD, which are already in the list.
- **Swaps:** study 1's reconstructed table (`strategies/MW-patterns-forex`), read-only.
- **Tick data:** not needed for the Python engine. Every signal is close-based. The only intrabar event is the stop, which bar high/low decides. There is no take-profit, so there is no "which came first" ambiguity inside a bar. Ticks are used only for the JForex validation run, to measure fill gaps.

## 8. Ambiguity Register

| # | Ambiguity in the idea | Interpretation chosen | Rationale | Impact if chosen otherwise |
|---|---|---|---|---|
| 1 | What happens to a breakout rejected by the trend or gap filter | The setup is consumed; a later close beyond the same neckline is not a new signal | A breakout is defined as the *first* close beyond the neckline; matches the idea's "the setup is used up" | Keeping it alive would let a setup enter later once the trend agrees: more trades, later entries, a different strategy |
| 2 | Equal SMA20 and SMA50 on the breakout bar | No trade either way | Strict inequalities in the idea | Negligible frequency; would add a handful of trades |
| 3 | SMA comparison precision | Doubles from each platform's SMA; near-ties can differ by rounding | Built-in indicators are preferred in JForex | A one-trade mismatch in validation on an exact near-tie; logged, not a failure if the gap is < 1e-9 of price |
| 4 | ATR seed in JForex | JForex built-in ATR over a 1,000-bar window; Python seeds at the first bar of data | The difference decays as (13/14)^986 ≈ 1e-32 | None in practice |
| 5 | Bar validity | Drop bars with zero bid or ask volume; JForex indicators with `Filter.ALL_FLATS` and `onBar` skipping such bars | Same bar sequence in both implementations | Bar counts (σ, expiry, time stop) shift if one side keeps flat bars |
| 6 | σ definition ("volatility over the last 100 bars") | Sample sd (n−1) of 100 bid close-to-close log returns | Study 1's frozen detector | Different θ, different patterns |
| 7 | Pattern tolerance for doubles | $\lvert\ln P_4 - \ln P_2\rvert \le 0.5\,\theta$; H&S strict inequalities | Study 1's frozen detector (not in the idea text) | Different pattern counts |
| 8 | Time stop count | Exit at the open of entry bar + 60 (signalled at the close of bar entry + 59) | Study 1 convention | ±1 bar holding |
| 9 | Setup expiry count | Activation bar is bar 1; expires after the signal check on bar 60 | Study 1 convention | ±1 bar |
| 10 | Study start and time zone | Entry fills from 2014-01-01T00:00Z (UTC, as the JForex bars) | Bars are UTC-stamped from JForex | Study 1 used New York time; a few hours' difference at the start |
| 11 | End of data | 2026-09-30T23:59Z, the end of the existing export; open trades closed at the last close | Matches available data | Shorter or longer OOS |
| 12 | IS/OOS split point | 60% of the calendar span 2014-01-01 → 2026-10-01 is 2021-08-25 14:24; rounded down to **2021-08-25T00:00Z**. A trade belongs to IS or OOS by its entry fill time | One date for all pairs and timeframes; entry time decides membership | Trades straddling the split are IS; using exit time would move a few |
| 13 | `min_gap` percentile method | Linear interpolation between order statistics (numpy default, "type 7") on the IS gap-off trades' breakout-bar gaps | Common default; deterministic | Other methods move `min_gap` by a fraction of one observation's spacing |
| 14 | `min_gap` in JForex | Passed as a per-pair, per-timeframe configurable parameter computed by Python; JForex does not calibrate | Single module; calibration is research, not trading | — |
| 15 | Minimum OOS trades for a member to pass | 30 | The skill's acceptance needs a floor; 30 is the usual minimum for a mean-based test | Higher floor would make 4h gap-on (≈23 expected trades) untestable on most pairs |
| 16 | Net mean > 0 as a pass condition | Required, in addition to the p-value | p_rd and p_rf test against baselines, not against zero; a negative-mean trade set can beat random | Without it, a losing filter could "pass" |
| 17 | Random-direction control and overlap | Replications walk the real entry bars in order; an entry is skipped if the replicated position from the previous entry is still open at that bar | Random direction changes the opposite-turning-point exit, so overlaps can occur | Allowing overlaps would break the one-position rule |
| 18 | Controls' scope | 4a and 4b on OOS trades only, per pair, per timeframe, per version | Both versions are judged on OOS | — |
| 19 | Validation return tolerance | Gross return $g$ within 1e-8 and bar-model fills within 0.1 pip; swaps excluded | The JForex tester applies *current* swap rates to all years; the Python engine uses the reconstructed table | The idea's "net return within 1e-8" is not achievable with tester swaps |
| 20 | JForex fills | Real market and stop orders (so it runs in the platform), plus a logged **bar-model** fill per trade computed from the bars it receives; validation uses the bar-model fills, real fills are reported | Real tick fills differ from bar opens and stop levels | Comparing real fills would fail the 0.1-pip tolerance on stops |
| 21 | Sizing conversion price | Bid close of the conversion pair at the signal bar; floor to 1,000 units | Skill rule: always floor | Affects USD P&L only, not $r$ |
| 22 | Benchmarks' role | Unfiltered breakout rule and always-in swing following are **reported**, not part of the pass rule | The idea lists them as benchmarks; the pass rule is in point 5 | Making them gates would add members or conditions |
| 23 | Holm across pairs | None; each pair is its own family of 6 | User decision (per-pair, descriptive) | Holm over 66 would set the first threshold to 0.00076 |

## 9. Pre-registration block

**Frozen parameters**

| Parameter | Value |
|---|---|
| σ window | 100 returns |
| θ multiple | 5 |
| Double tolerance | 0.5 θ |
| Setup expiry | 60 bars |
| Time stop | 60 bars |
| Trend filter | SMA20 vs SMA50, bid close, strict |
| ATR | 14, Wilder, bid |
| `gap_filter_enabled` | runs with both values: off and on |
| `gap_percentile` | 40 |
| `min_gap` | computed once per pair and timeframe on IS, then frozen |
| n_min (gap calibration warning) | 93 IS trades |
| Notional | USD 100,000 |
| Commission | 0.0018% per side |
| Replications (4a, 4b) | 10,000 each, fixed seeds: 4a seed = 20261015, 4b seed = 20261016 |

**Windows**

- Warm-up: 2013-07-01 → 2013-12-31.
- **IS:** entries from 2014-01-01T00:00Z to before 2021-08-25T00:00Z (about 7.6 years). Used only to compute `min_gap`.
- **OOS:** entries from 2021-08-25T00:00Z to 2026-09-30T23:59Z (about 5.1 years). Used for every pass/fail decision.
- Extra (not in the decision): the gap-off version on the full window, 2014-01-01 → 2026-09-30.

**Members.** Each pair has 6 members: {15m, 1h, 4h} × {gap off, gap on}. 

**Pass rule per member.** A member passes when all three hold:

1. It has at least 30 OOS trades.
2. Its OOS net mean per trade is > 0.
3. Its p = max(p_rd, p_rf) passes Holm within its pair. Sort the six p-values ascending; the k-th smallest must be below 0.05 / (6 − k + 1), which gives 0.00833, 0.01, 0.0125, 0.0167, 0.025 and 0.05. At the first failure, that member and all later ones fail.

A member below 30 trades is reported as `INSUFFICIENT` and still counts in the family. A pass is a **lead**, to be confirmed on fresh data. It is not a GO.

**Trial count**

- Parameter axis: 2 gap settings × 3 timeframes = 6 per pair.
- Instrument axis: 11 pairs, with no correction across them.
- If every null is true, the chance that at least one pair shows at least one pass is about 1 − 0.95¹¹ ≈ **43%**.

**Expected trade counts** per pair, OOS, approximate. These come from study 1's unfiltered trade counts × 0.4 (OOS share) × the trend filter's acceptance rate. The acceptance rate is about 0.70 on all three timeframes; it was measured on study 1's trades, without looking at returns. The gap filter keeps about 0.6 of the rest by construction.

| TF | Gap off | Gap on | Gross sd per trade (study 1) | SE of mean, gap off | Detectable mean at α = 0.00833, 80% power, gap off |
|---|---|---|---|---|---|
| 15m | ≈ 550 | ≈ 330 | 0.32% | 0.014% | ≈ 0.044% |
| 1h | ≈ 140 | ≈ 84 | 0.63% | 0.053% | ≈ 0.17% |
| 4h | ≈ 38 | ≈ 23 | 1.19% | 0.19% | ≈ 0.62% |

On 4h the gap-on version is expected to fall below the 30-trade floor on most pairs. On 4h the gap calibration is also expected to fall below n_min = 93 IS trades (about 57 expected), so it will raise the warning.

**Power statement**

$$\Large SE(SR) \approx \frac{1}{\sqrt{y}} = \frac{1}{\sqrt{5.1}} \approx 0.44$$

The OOS span is y ≈ 5.1 years, so an annualised Sharpe of 0.5 is about one standard error from zero. This OOS window **can falsify but not validate**. It cannot tell a true Sharpe of 0.5 from zero, and the per-trade detectable means above are large next to study 1's per-trade results.

## 10. Diagnostics the developer must emit

Per pair × timeframe × version, on OOS (and on the full window for gap off):

1. **Binding rates.**
   - Exits: the share of exits by `stop`, `opposite_tp`, `time` and `end_of_data`. In study 1, `opposite_tp` was about 80–85%, `time` 13–17% and `stop` 1.5–3%. The stop is therefore expected to bind on under 10% of exits, so variants of the stop are not worth testing.
   - Filters: the share of breakouts rejected by the trend filter (`rejected_trend`) and by the gap filter (`rejected_gap`).
2. **Lookahead assertion.** For every trade: signal bar < entry bar, and every input timestamp ≤ the signal bar's open time. Also, every turning point used was confirmed at or before the signal bar, and its extreme bar is earlier. The run fails if any assertion fails.
3. **Turnover and cost drag.** Round trips per year. Spread, commission and swap per year, as % of notional.
4. **Exposure.**
   - Time in market (share of valid bars with a position).
   - Trade count.
   - Holding period: median, p90 and max, in bars.
5. **Benchmarks.**
   - The random-direction control (4a): it keeps the real entry instants and stop distances, randomises only the direction, and lets the exit rules set the holding length.
   - The random-filter control (4b).
   - Also reported: the unfiltered breakout rule, and always-in swing following.
6. **Gap calibration.** Per pair and timeframe:
   - `min_gap`;
   - the IS trade count n;
   - a warning when n < 93.
7. **4b caveat count.** The number of trades the tested version took that are not in its control pool, because the pool rule was still in an earlier trade.
8. **Validation report.** For each JForex vs Python trade:
   - entry and exit bars, and exit reason;
   - bar-model fill differences;
   - $g$ difference;
   - real tick-fill gap;
   - swap difference (reported only).

## 11. Acceptance tests

1. **Warm-up:** no trade has an entry fill time before 2014-01-01T00:00Z. No signal is formed before bar 100 (σ undefined).
2. **Determinism:** two runs with the same inputs and seeds give byte-identical trade logs and p-values.
3. **State legality:** every logged transition is in the state table (3.8). There is never more than one open position per pair.
4. **Boundaries**, each covered by a test vector:
   - close exactly at the neckline (no breakout);
   - SMA20 = SMA50 (no trade);
   - gap exactly = `min_gap` (trade);
   - bid low exactly at the stop (no stop);
   - $\ln P - \ln C = \theta$ exactly (confirmation);
   - double tolerance exactly 0.5θ (match);
   - H&S head equal to a shoulder (no match);
   - breakout on the activation bar (trade);
   - breakout on the 60th bar after activation (trade);
   - no breakout by bar 60 (expiry);
   - exit and entry at the same open (exit first).
5. **Cost accounting:** for each trade, $g - r$ = 0.000036 + swaps, within 1e-12. Total commission = number of round trips × 0.000036.
6. **Replay:** a hand-built toy series of a few dozen bars with θ forced to a constant produces a known H-L-H-L sequence and one DB breakout. It must give the hand-computed signal bar, entry fill, stop and exit. (A five-bar series cannot hold a four-point pattern plus warm-up, so the replay uses the shortest series that can.)
7. **Subset sanity:** every gap-on trade that is not also a gap-off trade comes right after a skipped breakout during which gap off was still in a trade.
8. **Validation (USDJPY sample):** Python and JForex agree trade by trade on 15m, 1h and 4h for a USDJPY sample chosen at design time:
   - the same signal, entry and exit bars and exit reasons;
   - bar-model fills within 0.1 pip;
   - $g$ within 1e-8.

   The sample must contain at least one of each case: weekend gap, stop gapped through, entry on the activation bar, setup cancelled by a stop close, setup expiry, time stop, trend-rejected breakout and gap-rejected breakout. Python results are used only after this passes.

## 12. Reference pseudocode (JForex, single module)

```java
// onBar is called for the bar that has just CLOSED: index 0 = that closed bar (no forming bar is ever read).
public void onBar(Instrument inst, Period p, IBar ask, IBar bid) throws JFException {
    if (inst != instrument || p != period) return;
    if (bid.getVolume() == 0 || ask.getVolume() == 0) return;          // invalid bar (3.1)
    long t = bid.getTime();
    fillPendingAtThisOpen(bid.getOpen(), ask.getOpen());                 // exit first, then entry, bar-model fills logged
    if (pos != null) checkStopIntrabar(bid.getLow(), ask.getHigh(), bid.getOpen(), ask.getOpen());
    TurningPoint tp = detector.update(bid, theta());                     // coded: sigma via history.getBars(..., 101 bars)
    if (pos != null && !exitTriggered) {
        if (tp != null && tp.isOpposite(pos.dir)) scheduleExit("opposite_tp");
        else if (barsSinceEntry() == 59) scheduleExit("time");           // fills at open of entry+60
    }
    cancelSetups(bid.getClose(), tp);                                     // stop close, new turning point
    activateSetups(tp, positionOpenAfterExits());                         // or discard
    Setup s = firstBreakout(bid.getClose());                              // strict close beyond neckline
    if (s != null) {
        // LOOKAHEAD GUARD: shift 0 of a CLOSED bar; never read the bar that is still forming
        double f = indicators.sma(inst, p, OfferSide.BID, AppliedPrice.CLOSE, 20, Filter.ALL_FLATS, 1, t, 0)[0];
        double sl = indicators.sma(inst, p, OfferSide.BID, AppliedPrice.CLOSE, 50, Filter.ALL_FLATS, 1, t, 0)[0];
        boolean trend = s.dir > 0 ? f > sl : f < sl;
        double[] a = indicators.atr(inst, p, OfferSide.BID, 14, Filter.ALL_FLATS, 1000, t, 0);
        boolean gapOk = !gapFilterEnabled || Math.abs(f - sl) / a[a.length - 1] >= minGap;
        boolean started = t + p.getInterval() >= STUDY_START_MS;          // fill time of bar t+1
        if (trend && gapOk && started) scheduleEntry(s);                  // market order at next open
        else logRejected(s, !trend ? "rejected_trend" : !gapOk ? "rejected_gap" : "before_study");
        consumeAllBrokenOut();                                            // breakout = first close beyond neckline
    }
    expireSetups();                                                       // after the signal check (bar 60 still counts)
}
// Order amount is in MILLIONS of base currency: amount = units / 1e6 (0.001 = 1,000 units).
// Stop: fixed at P4/P5, set once on the order (setStopLossPrice); never trailed. setTrailingStep is not used.
```

Platform traps:

- **Bar indexing.** Read the closed bar's indicators at shift 0 inside `onBar` (or `OFFSET_1` from the forming bar). Never read shift 0 of the forming bar.
- **Order amount.** It is in millions of base currency: 0.001 = 1,000 units.
- **Tester swaps.** The tester applies current swap rates to every year, so JForex net P&L cannot match the reconstructed swaps.
- **Stop side.** A JForex sell (short) stop is checked against the ask, which matches the bar model's stop rule.
- **Single module.** The detector, setups and logging live in the strategy class. There are no imported helper modules.

## 13. Open questions for the originator

None. All register rows were confirmed on 2026-10-15, including:

- row 1: a rejected breakout consumes its setup;
- rows 15 and 16: the 30-trade floor and net mean > 0;
- row 19: validation on gross return;
- row 13: type 7 percentile.
