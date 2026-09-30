---
title: "Model Specification: Turtle Position Management Module (JForex, strategy-agnostic)"
subtitle: "Unit sizing, pyramiding, 2N ratcheting stops and drawdown scaling for any trend-following signal (backtest version)"
date: "2026-09-25 (rev. 6)"
---

*Revision 6: `mode` and `fixedUnits` are user-modifiable alongside `riskPerN`, because evaluation runs are launched manually; manual run order and a mandatory run header added.*

*Revision 4: Ambiguity Register resolved by the originator. This version is for single-instrument backtesting in the JForex Historical Tester: correlation-group, book and direction limits and the shared portfolio view are removed; every host timeframe is in scope. Cross-instrument risk will be specified only if an edge is found.*

# 1. Summary

The module applies the original Turtle Trading position-management rules to any trend-following signal source. It sizes every position in volatility-normalised Units (1 Unit moves equity by 1% per 1 N, where N is the 20-day Wilder Average True Range on daily bars). It adds one Unit for every ½N of favourable movement up to 4 Units, protects all Units with a common stop at 2N from the most recent fill, and cuts sizing equity by 20% for every 10% of drawdown. Each backtest run trades one instrument on one host timeframe with its own equity; every timeframe the host supports is tested. The holding horizon is set by the host's exit signal or by the stop, whichever comes first; the module adds no time stop of its own.

## 1.1 Intuition

Trend-following systems lose on most trades and make their money on a few large trends. The Turtle rules are built around that shape:

- **Start small, the same size everywhere.** Every trade opens with one Unit, sized so a typical day's move is worth 1% of equity whatever the market. A failed breakout costs about the same in GBPJPY as in EURGBP.
- **Add only when the market proves you right.** Each further ½N of favourable movement adds another Unit, up to four. A trade that fails early stays small; a real trend ends up carrying four times the size.
- **Move the stop with every add.** All Units share one stop, 2N from the latest fill. Each add ratchets the stop forward by ½N, so the stop follows the trend in steps.
- **Shrink after losses.** A losing streak automatically reduces size through the drawdown rule. (The Turtles also capped exposure across correlated markets; that is deferred here because each backtest trades one instrument.)

The trade-off is explicit: a trend that reverses right after the fourth add is the worst case, costing 5% of equity instead of the 2% a single Unit risks.

**Terminology.** *Turtle*: the trainee traders of Richard Dennis and William Eckhardt (1983-1984), whose rules were published by Curtis Faith. *ATR*: Average True Range (Wilder, 1978), a volatility measure in price units. *N*: the Turtles' name for their 20-day ATR. *Unit*: one volatility-normalised position block. *Pyramiding*: adding to a winning position. *JForex*: Dukascopy's Java trading platform and API (Application Programming Interface). *FX*: foreign exchange. *USD*: United States dollar. *P&L*: profit and loss. *MTM*: mark-to-market. *SL*: stop-loss. *PF*: profit factor (gross profit / gross loss).

# 2. Hypothesis and null

**Claim (originator).** Turtle position management improves the P&L of a trend-following strategy by maximising profits and minimising losses.

The module has two separable mechanisms, and each makes a different claim.

**(A) Unit sizing: minimising losses.** Write each trade's move as $r_i = N_i z_i$, where $z_i$ is the move in N units. Turtle sizing is $q_i = c/N_i$ with $c$ = 1% of equity; a matched-risk constant size is $q_F = c/\bar N$. Then:

$$E[\text{P\&L}_{\text{Turtle}}] - E[\text{P\&L}_{\text{Fixed}}] = -\,\frac{c\;\mathrm{Cov}(N, z)}{E[N]}$$

Sizing lowers the dispersion of losses almost mechanically, but raises mean P&L only if $\mathrm{Cov}(N, z) < 0$ (the host earns more per unit of volatility in calm markets).

**(B) Pyramiding with ratcheting stops: maximising profits.** An added Unit's expected P&L is $U \cdot E[P_{\text{exit}} - P_{\text{add}} \mid \text{price reached } +\tfrac{j}{2}N]$. The add rule depends only on the past price path, so under a martingale (random walk) every add has zero expected value. Pyramiding then leaves expectancy unchanged and only reshapes outcomes: a fatter right tail, and larger losses on trends that reverse after the adds. With $k$ Units open, the loss if the common stop is hit is:

$$L(k) = \left(2k - \frac{k(k-1)}{4}\right) \rho\ \text{of equity}, \qquad \text{at } \rho = 1\%:\ L(1)=2\%,\ L(2)=3.5\%,\ L(3)=4.5\%,\ L(4)=5\%$$

**Null.** (A) $\mathrm{Cov}(N, z) = 0$ and loss dispersion equal under both sizings. (B) The mean P&L of added Units is zero: $E[P_{\text{exit}} - P_{\text{add}}] = 0$.

**What would falsify it (stated before running).** Three JForex Historical Tester runs on the same host signals (Section 9):

- (A) is falsified if R1 does not show lower loss dispersion than R0 at matched risk.
- (B) is falsified if the summed P&L of all added Units (Units 2-4) in R2 is not positive.
- The overall claim is falsified if R2's net P&L is not higher than R0's.

These are descriptive results on one sample, not confirmatory tests. Sizing and pyramiding cannot rescue a host with negative expectancy.

# 3. Position-management definition

## 3.1 Host interface

The host is any trend-following signal generator. It implements one method, evaluated at the close of each of its own bars:

- `signal(instrument, period, bar)` returns `ENTER_LONG`, `ENTER_SHORT`, `EXIT` or `NONE`.

The host must not size, add to, stop out or modify positions. The module ignores `ENTER_*` while a position is open in that instrument (no reversal on the same signal), and ignores `EXIT` while flat.

## 3.2 N (Turtle volatility)

Per instrument, on the **daily** Bid series with weekends filtered, whatever the host's timeframe:

$$TR_d = \max\left(H_d - L_d,\; |H_d - C_{d-1}|,\; |L_d - C_{d-1}|\right), \qquad N_{d} = \frac{19\,N_{d-1} + TR_d}{20}$$

Seeded with the mean of the first 20 TR values and computed manually over a fixed window of the last 150 completed daily bars (149 TR values; residual seed weight about 0.13%), so backtest and live values are identical. **N is frozen at the initial entry** and used for that position's add spacing, stops and add sizes until it is closed.

## 3.3 Unit size

$$\text{DV} = N \times \text{rate}(\text{quote currency} \to \text{account currency}), \qquad U = 1000 \left\lfloor \frac{\rho\,E^{s}}{1000\;\text{DV}} \right\rfloor$$

where $\rho$ is the user-set parameter `riskPerN` (default 0.01, the original Turtle value; see Section 9).

$E^s$ is the sizing equity from 3.6. Floor to 1,000 units (the Dukascopy minimum); if $U = 0$ the entry is skipped and logged. Added Units use the same $U$ as the initial Unit.

## 3.4 Pyramiding (adding Units)

For a long position with last fill price $P_{\text{last}}$ and frozen $N$, the next Unit is triggered when the **Ask** reaches $P_{\text{last}} + \tfrac12 N$ (shorts: the **Bid** reaches $P_{\text{last}} - \tfrac12 N$). The add is a market order; its **actual fill price** becomes the new $P_{\text{last}}$, so gap slippage shifts all later add levels. At most 4 Units per position, and each add must pass the leverage cap in 3.6 at the moment of the trigger; a rejected add is skipped and logged, and the next add level is still measured from the last actual fill.

## 3.5 Stops

All Units in a position share one stop:

$$\text{Stop} = \begin{cases} P_{\text{last}} - 2N & \text{long} \\ P_{\text{last}} + 2N & \text{short} \end{cases}$$

The stop is set on the initial fill and moved on every add fill, **never** at any other time and never away from the position. It is placed server-side as each order's SL, so it executes intrabar at the market's price when touched, including gaps. There is no other trailing stop: between adds the stop is fixed, and profit protection beyond it comes from the host's `EXIT` signal.

## 3.6 Limits and drawdown scaling

**Unit limit:** at most 4 Units per position. Each backtest run trades a single instrument, so the Turtle correlation-group, book and direction limits do not apply in this version (Ambiguity Register #9).

**Leverage cap:** skip any Unit that would take open notional above 20 times MTM equity. With 1 Unit typically 1-3 times equity in notional on FX majors, this binds only in very low-volatility regimes.

**Drawdown scaling.** $E^{\text{anc}}$ = MTM equity at the first bar of each calendar year (or the `anchorEquity` parameter if non-zero). With current equity $E_t$:

$$k_t = \left\lfloor \frac{\max(0,\ (E^{\text{anc}} - E_t)/E^{\text{anc}})}{0.10} \right\rfloor, \qquad E^{s}_t = \min\!\left(E_t,\; E^{\text{anc}}\,(0.8)^{k_t}\right)$$

## 3.7 State table (the single instrument of the run)

| From | Event | To | Action |
|---|---|---|---|
| FLAT | `ENTER_LONG` / `ENTER_SHORT`, leverage cap passes | OPEN(1) | Market order $U$, stop at fill ∓ 2N |
| FLAT | `ENTER_*`, leverage cap fails, $U = 0$ or warm-up incomplete | FLAT | Log skip |
| OPEN(k), k < 4 | Add trigger, leverage cap passes | OPEN(k+1) | Market order $U$; move all stops to new fill ∓ 2N |
| OPEN(k), k < 4 | Add trigger, leverage cap fails | OPEN(k) | Log skip; next trigger from same $P_{\text{last}}$ + ½N |
| OPEN(k) | Stop touched | FLAT | All Units closed by their SLs |
| OPEN(k) | Host `EXIT` | FLAT | Close all Units at market |
| OPEN(k) | `ENTER_*` (either side) | OPEN(k) | Ignored; no reversal |

Precedence within one tick: stop, then host `EXIT`, then add. Direct reversal is not permitted: the opposite entry needs a fresh signal after the position is flat.

# 4. Timing and execution semantics (JForex)

| Field | Specification |
|---|---|
| Host signals | Evaluated in `onBar` at the close of the host's own period; other periods and instruments filtered out |
| Initial entry | Market order submitted in that `onBar` call; fills at the next available price |
| Add triggers | Checked in `onTick` for instruments with an open position; market order on the first tick that crosses the level |
| Stops | Server-side SL on every order, updated with `IOrder.setStopLossPrice` after each add fill |
| Host exit | `EXIT` in `onBar` closes all Units at market |
| N | From daily bars ending strictly before the host signal bar: `getBars(instr, Period.DAILY, OfferSide.BID, Filter.WEEKENDS, 150, getPreviousBarStart(Period.DAILY, barTime), 0)` |
| Equity | `account.getEquity()` at the signal or trigger |
| Warm-up | 150 completed daily bars must exist, otherwise the entry is skipped and logged |
| Weekend gaps | Positions carried; a Monday gap through the stop fills at the market price |
| Historical Tester | Must run on tick data ("Every tick") so add triggers and stops are resolved intrabar |
| Scope of a run | One instrument, one host timeframe, one equity account; the strategy subscribes that instrument plus any conversion instrument `getRate` needs |

**All host timeframes are in scope.** N stays daily for every one of them, so the module's distances do not shrink with the host's bars: on EURUSD the first add is about 32 pips away and the stop about 130 pips, whether the host trades 5-minute or daily bars. On short timeframes this means the host's `EXIT` will close most positions before an add or the stop is reached. That is expected behaviour, not a defect; the binding-rate diagnostics (Section 10) show per timeframe how much of the Turtle machinery is actually used.

# 5. Position sizing and risk

- Risk at the initial stop: $2\rho$ of $E^s$ per trade before floor rounding (2% at the default $\rho = 1\%$), identical for every host, instrument and timeframe.
- Risk per fully pyramided position: $5\rho$ ($3.5\rho$ with 2 Units, $4.5\rho$ with 3), from $L(k)$ in Section 2.
- Largest open risk: one fully pyramided position, $5\rho$ of $E^s$, since each run trades one instrument.
- Floor rounding keeps realised risk at or below target; drag is at most $1000/U$.

## 5.1 Worked example (illustrative numbers)

Any host goes long EURUSD. Equity 100,000 USD, daily $N = 0.0065$ (65 pips), frozen at entry. $\text{DV} = 0.0065$, so $U = \lfloor 1{,}000/0.0065 \rfloor$ floored to 153,000 EUR (0.153 lots, about 15.3 USD per pip).

| Step | Fill | Units | Common stop | Loss if stopped now |
|---|---|---|---|---|
| Entry | 1.09000 | 1 | 1.07700 | 130 pips = 1,989 USD (2.0%) |
| Add 1 (+½N) | 1.09325 | 2 | 1.08025 | 227.5 pips = 3,481 USD (3.5%) |
| Add 2 (+N) | 1.09650 | 3 | 1.08350 | 292.5 pips = 4,475 USD (4.5%) |
| Add 3 (+1.5N) | 1.09975 | 4 | 1.08675 | 325 pips = 4,973 USD (5.0%) |

**Trend continues to 1.1200 and the host signals `EXIT`.** The four Units earn 300 + 267.5 + 235 + 202.5 = 1,005 pips, or **+15,377 USD**. A single Unit without pyramiding earns 300 pips, or +4,590 USD.

**Early failure (before any add).** The stop at 1.07700 costs **−1,989 USD**, the same as a single-Unit trade.

**Gap on an add.** If Add 1 fills at 1.09345 instead of 1.09325, the stop moves to 1.08045, and Add 2 triggers at 1.09670, not 1.09650.

**Drawdown.** If equity has fallen to 88,000 USD: $k = 1$, $E^s = 80{,}000$, and the next position's Unit is 123,000 EUR.

# 6. Cost model

Costs are those of the JForex account (spread plus Dukascopy commission, charged by the tester per fill). Each add is an extra fill, so a 4-Unit position pays four entry costs and four exit costs. The cost-to-volatility ratio per Unit is $c_{\text{one-way}} / (\sigma_{\text{bar}}\sqrt{T})$. For hosts on short timeframes the ½N spacing (about 30 pips on majors) and the 2N stop are large relative to the host's own bar volatility, so costs per Unit are second-order; report cost per Unit and total cost per run.

# 7. Data requirements

Tick data for the Historical Tester (add triggers and stops are intrabar events that bar data cannot validate). Daily Bid bars, at least 150 completed days before the first trade. Conversion rates for non-account-currency quotes: all instruments used by `getRate` must be subscribed in `onStart`.

# 8. Ambiguity Register

All items resolved by the originator (rev. 4).

| # | Ambiguity | Resolution | Rationale | Impact if chosen otherwise |
|---|---|---|---|---|
| 1 | Timeframe scope and timeframe of N | **All host timeframes tested; N daily for every one** | Timeframes unrestricted per originator; daily N keeps 1 Unit = 1% per typical day | Host-timeframe N on short bars gives tiny N, huge Units and constant leverage-cap breaches |
| 2 | N during an open position | **Confirmed:** frozen at initial entry | Stable add spacing and stops | Updating N moves stops and add levels mid-trade |
| 3 | Size of added Units | **Confirmed:** same $U$ as the initial Unit | Each Unit carries the same risk | Re-sizing adds makes Units unequal |
| 4 | Add execution | **Confirmed:** tick-triggered market order | Check at trigger time; realistic slippage | Pending stop orders fill without a pre-fill check |
| 5 | Stop variant | **Confirmed:** standard 2N | "Pure" Turtle | "Whipsaw" ½N stop: smaller losses, far more stop-outs |
| 6 | Exit signal | **Confirmed:** supplied by the host | Channel exits belong to the signal | Hard-coded exit makes the module strategy-specific |
| 7 | System 1 filter | **Confirmed:** excluded | Entry logic | Belongs in the host if wanted |
| 8 | Same-tick precedence | **Confirmed:** stop, then `EXIT`, then add | Protective action first | An add could be closed a moment later |
| 9 | Correlation groups | **Removed for this version:** backtest only, one instrument per run | Cross-instrument risk is specified only once an edge is found | Would add limits that cannot bind in a single-instrument run |
| 10 | Drawdown anchor | **Confirmed:** annual, cut lifts on recovery | Faith's notional-account practice | Running-peak anchor cuts more often |
| 11 | Rounding | **Confirmed:** floor to 1,000 units | Dukascopy minimum | — |
| 12 | Portfolio view | **Removed for this version:** one instrument per run | Same as #9 | A shared multi-instrument instance becomes necessary once group limits return |

# 9. Frozen parameters and evaluation runs

**Frozen JForex `@Configurable` defaults:** `nPeriod = 20` · `nWindowDays = 150` · `addStepN = 0.5` · `stopN = 2.0` · `maxUnits = 4` · `ddStep = 0.10` · `ddCut = 0.20` · `maxLeverage = 20` · `lotStepUnits = 1000` · `anchorEquity = 0`. The instrument and host period are set per run.

**User-modifiable parameters** (set in the Historical Tester's parameter dialog for each manual run):

| Parameter | Type / values | Default | Meaning |
|---|---|---|---|
| `mode` | `FIXED`, `UNITS_ONLY`, `FULL` | `FULL` | Which evaluation run this is (table below) |
| `riskPerN` ($\rho$) | decimal, greater than 0 | 0.01 | Equity fraction risked per 1 N per Unit |
| `fixedUnits` | integer, multiple of 1,000 | 0 | Constant position size; used only in `FIXED`, ignored otherwise |

**What each `mode` does:**

| `mode` | Size per entry | Adds | Stop | Drawdown scaling |
|---|---|---|---|---|
| `FIXED` | `fixedUnits`, constant | No | 2N from entry | Not applied (size ignores equity) |
| `UNITS_ONLY` | Turtle Unit $U$ | No | 2N from entry | Applied |
| `FULL` | Turtle Unit $U$ | Up to 4 | 2N ratchet | Applied |

`onStart` rejects an invalid combination and stops the run with a clear message: `riskPerN` of 0 or less; `mode = FIXED` with `fixedUnits` of 0, negative, or not a multiple of 1,000.

**User-modifiable: `riskPerN` ($\rho$), default 0.01.** Fraction of sizing equity risked per 1 N of daily movement per Unit. Must be greater than 0 (checked in `onStart`); no upper bound is imposed, but above about 3% a fully pyramided EURUSD position exceeds the 20:1 cap and the fourth add is skipped. What changing it does and does not do:

| $\rho$ | Initial-stop risk ($2\rho$) | Full-pyramid risk ($5\rho$) | EURUSD notional at 4 Units (N = 65 pips) |
|---|---|---|---|
| 0.5% | 1.0% | 2.5% | about 3.4 times equity |
| 1.0% | 2.0% | 5.0% | about 6.7 times |
| 2.0% | 4.0% | 10.0% | about 13.4 times |

- **Scales, roughly linearly:** P&L in currency, CAGR (compound annual growth rate), max drawdown, costs. Ratio metrics (Sharpe ratio, profit factor, P&L in N units) are nearly unchanged, because every fill scales by the same factor.
- **Not purely linear, for two reasons.** Larger $\rho$ reaches the 10% drawdown steps sooner, so the drawdown rule cuts size more often. It also meets the 20:1 leverage cap earlier in low-volatility markets, which skips adds. Both show up in the skip log and the $k$-step diagnostic.
- **Keep $\rho$ identical across R0, R1 and R2 of a combination,** otherwise the run differences mix a risk-level change into the sizing and pyramiding effects. R0 stays matched to R1 through `fixedUnits`.
- **Record $\rho$ with every result.** Choosing $\rho$ after comparing runs at several values adds to the multiple-comparison count, so count each value tried as a separate trial.

**Evaluation (no IS/OOS):** for every instrument × host timeframe combination, three manual Historical Tester runs on identical host signals and dates, tick data, the same $\rho$, at least 30 trades each (fewer is reported as "insufficient data"):

| Run | `mode` | Sizing | Adds | Stop | Isolates |
|---|---|---|---|---|---|
| R0 | `FIXED` | Constant units matched to R1's mean dollar-N risk | No | 2N from entry | baseline |
| R1 | `UNITS_ONLY` | Turtle Unit | No | 2N from entry | R1 − R0 = sizing effect (A) |
| R2 | `FULL` | Turtle Unit | Up to 4 | 2N ratchet | R2 − R1 = pyramiding effect (B) |

**Manual run order per combination.** R0 depends on R1, so run in this order:

1. **R1**: `mode = UNITS_ONLY`, chosen $\rho$. In `onStop` the module prints the matched size for R0: $\text{fixedUnits} = 1000\lfloor \overline{U\,\text{DV}}\,/\,(1000\,\overline{\text{DV}}) \rfloor$, the mean dollar value of 1 N per trade divided by the mean DV, over R1's trades.
2. **R0**: `mode = FIXED`, `fixedUnits` = the value printed by R1. The trade list is identical to R1's, so R0 then carries the same average dollar-N risk.
3. **R2**: `mode = FULL`, same $\rho$.

**Run header.** Every run writes, as the first log lines: `mode`, `riskPerN`, `fixedUnits`, instrument, host period, test start and end dates, starting equity and the host strategy name. With manual execution this header is the only link between a result and its settings, so results without it are not comparable.

**Searching many combinations for "an edge on any instrument".** With $m$ instrument × timeframe combinations, some will look good by chance: at a 5% false-positive rate, 12 instruments × 5 timeframes = 60 combinations produce about 3 spurious "edges" even if the module does nothing. Before moving a finding to cross-instrument risk, require it to survive one of: a Bonferroni-style threshold ($0.05/m$ per combination), or consistency, i.e. the same sign of R2 − R1 on adjacent timeframes of the same instrument and on the same timeframe of related instruments. Record $m$ with the results.

# 10. Diagnostics the module must log

- **Per fill:** instrument, time, Unit index (1-4), fill price, trigger price, slippage, $N$, $U$, stop after the fill, $E^s$, $k$.
- **Per position:** Units at exit, exit reason (stop / host `EXIT`), P&L per Unit, P&L in N units ($z$).
- **P&L by Units at exit** (1, 2, 3, 4): mean, count, total. This is the direct test of (B): positive totals for 3- and 4-Unit positions must outweigh the losses of 2- and 3-Unit reversals.
- **Sum of P&L of added Units** (Units 2-4 only), with mean per add.
- **Binding rates:** % of positions reaching each Unit count; % of exits by stop vs. host `EXIT`.
- **Skip log:** every rejected entry or add and the reason ($U = 0$, leverage cap, warm-up).
- $\mathrm{Cov}(N, z)$ across positions, for (A).
- **Per run:** net P&L, PF, max drawdown, largest single-position loss, standard deviation of losing positions, number of fills, total costs.
- **Lookahead assertion:** every daily bar used for N ends strictly before the signal bar's close.

# 11. Acceptance tests

JUnit on the pure-Java `TurtleMath` class, plus Historical Tester replays:

1. **N recursion:** on a 25-day toy series, hand-computed $N_{21..25}$ match to 1e-12.
2. **Unit size:** the Section 5.1 example gives $U$ = 153,000; the 88,000 USD drawdown case gives 123,000.
3. **Add and stop ladder:** from a 1.09000 long with N = 0.0065, add levels are 1.09325, 1.09650, 1.09975 and stops 1.07700, 1.08025, 1.08350, 1.08675; $L(k)$ = 2.0, 3.5, 4.5, 5.0%.
4. **Gap re-basing:** an add filled at 1.09345 moves the stop to 1.08045 and the next trigger to 1.09670.
5. **Stop monotonicity:** a long position's stop never decreases; a short's never increases.
6. **Unit and leverage limits:** a 5th Unit is never triggered; an add that would take notional above 20 times equity is rejected and logged with that reason.
7. **Drawdown boundary:** a 10.00% drawdown gives $k = 1$; 9.99% gives $k = 0$.
8. **No reversal:** an `ENTER_SHORT` while long changes nothing.
9. **Determinism:** two identical tester runs produce identical fill logs.
10. **Modes:** `FIXED` opens exactly `fixedUnits` on every entry and never adds; `UNITS_ONLY` never adds; `FULL` adds as in test 3. On the same data, all three produce the same entry and exit timestamps whenever no add has changed the stop.
11. **Parameter validation:** `onStart` stops the run for `riskPerN` of 0 or less, and for `FIXED` with `fixedUnits` of 0 or not a multiple of 1,000.
12. **Matched size:** on a hand-built 3-trade R1 log, the `fixedUnits` printed in `onStop` equals the formula in Section 9.

# 12. Reference pseudocode (JForex, Java)

```java
public abstract class TurtleManagedStrategy implements IStrategy {
    public enum Signal { ENTER_LONG, ENTER_SHORT, EXIT, NONE }
    public enum Mode { FIXED, UNITS_ONLY, FULL }
    @Configurable("mode")        public Mode   mode       = Mode.FULL;
    @Configurable("riskPerN")    public double riskPerN   = 0.01;
    @Configurable("fixedUnits")  public long   fixedUnits = 0;     // used only when mode == FIXED
    /** The ONLY thing a host implements: evaluated on closed bars of its own period. */
    protected abstract Signal signal(Instrument instr, Period period, IBar bidBar);

    public void onBar(Instrument instr, Period period, IBar askBar, IBar bidBar) throws JFException {
        if (!isHostPeriod(instr, period)) return;
        Signal s = signal(instr, period, bidBar);
        Position p = positions.get(instr);
        if (p != null && s == Signal.EXIT) { p.closeAll(); positions.remove(instr); return; }
        if (p == null && (s == Signal.ENTER_LONG || s == Signal.ENTER_SHORT)) {
            long prevDay = history.getPreviousBarStart(Period.DAILY, bidBar.getTime()); // LOOKAHEAD GUARD
            List<IBar> d = history.getBars(instr, Period.DAILY, OfferSide.BID, Filter.WEEKENDS, 150, prevDay, 0);
            if (d.size() < 150) { log("SKIP warmup"); return; }
            double n  = TurtleMath.wilderN(d, 20);                              // frozen for this position
            double fx = context.getUtils().getRate(instr.getSecondaryJFCurrency(), account.getAccountCurrency());
            long u = (mode == Mode.FIXED) ? fixedUnits
                   : TurtleMath.units(TurtleMath.sizingEquity(account.getEquity(), anchor), n, fx, riskPerN);
            int dir = (s == Signal.ENTER_LONG) ? 1 : -1;
            if (u == 0 || !leverageOk(u)) { log("SKIP entry"); return; }
            positions.put(instr, Position.open(engine, instr, dir, u, n));      // market order + SL at fill -/+ 2N
        }
    }

    public void onTick(Instrument instr, ITick tick) throws JFException {
        Position p = positions.get(instr);
        if (mode != Mode.FULL || p == null || p.units() >= 4 || p.isFlat()) return; // adds only in FULL
        double px = p.dir() > 0 ? tick.getAsk() : tick.getBid();
        if (p.dir() * (px - p.nextAddLevel()) >= 0) {                           // lastFill +/- 0.5N reached
            if (leverageOk(p.unitSize())) p.addUnit();                         // on fill: all SLs -> fill -/+ 2N
            else { log("SKIP add"); p.markAddSkipped(); }                       // next level from same lastFill
        }
    }
}
```

`Position.addUnit()` submits a market order of `u / 1e6` lots; in `onMessage(ORDER_FILL_OK)` it records the actual fill price as `lastFill`, sets `nextAddLevel = lastFill + dir * 0.5 * n`, and calls `setStopLossPrice(lastFill - dir * 2 * n)` on every open order of the position. `markAddSkipped()` must stop the same level from re-triggering on every tick until price retraces and returns (log once per level).

**JForex traps:**

- **`amount` is in millions** of base currency: 0.153 means 153,000 units.
- **Round SL prices** to the instrument's tick precision (`instrument.getPipScale() + 1` decimals) or `setStopLossPrice` is rejected.
- **The Historical Tester must use tick data**; bar-based modes cannot resolve intrabar adds and stops.
- **`onTick` fires for every subscribed instrument**; keep its work minimal and exit early when flat.
- **Update every Unit's SL after an add**, not only the new order's; a missed update leaves earlier Units on the old, wider stop.
- **Subscribe the conversion instruments** in `onStart` so `getRate` works.
- **Persist `anchorEquity`** across live restarts.

# 13. Open questions for the originator

None.

# References

- Faith, C. M. (2003). *The Original Turtle Trading Rules* (sections: Position Sizing, Adding Units, Stops). https://oxfordstrat.com/coasdfASD32/uploads/2016/01/turtle-rules.pdf
- Faith, C. M. (2007). *Way of the Turtle*. McGraw-Hill.
- Wilder, J. W. (1978). *New Concepts in Technical Trading Systems*. Trend Research.
- Moskowitz, T., Ooi, Y. H. & Pedersen, L. H. (2012). "Time Series Momentum." *Journal of Financial Economics* 104(2):228-250.
- Dukascopy JForex API: Conversion Utils, https://www.dukascopy.com/wiki/en/development/strategy-api/instruments/conversion-utils/ ; `Period`, https://www.dukascopy.com/client/javadoc3/com/dukascopy/api/Period.html
