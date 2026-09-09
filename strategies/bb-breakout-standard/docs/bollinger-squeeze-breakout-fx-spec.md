# Model Specification: Bollinger Band Squeeze-Breakout (Multi-Instrument, Multi-Timeframe)

**Platform:** Python 3.11+, Jupyter Notebook, pandas + numpy. Core signal/backtest logic lives in an importable `.py` module, not inline notebook cells — the notebook orchestrates (load data, call the module, render diagnostics) — confirmed correct per Ambiguity Register #13. **Not** JForex/Java, and not tied to any particular internal real-time pipeline. **Data source confirmed: Dukascopy** — OHLC price data is **downloaded manually** from Dukascopy's historical data export tool (not via a Python API/library, and not the live JForex-API) and loaded into the notebook from local files. See Section 7 for what manual-OHLC-only gives the backtest: bar-level bid/ask, and **no tick data at all** — confirmed, with the two places that touch (stop reconstruction, slippage) specified explicitly rather than left open.

**Status: all open questions resolved.** Every interpretive decision in this spec is now either stated in the idea or confirmed by the originator — see the Ambiguity Register (Section 8) and the decision record in Section 13. The parameter set, the in-sample/out-of-sample dates, and the cost inputs are frozen; nothing below is awaiting an answer.
**Instruments (12):** EURUSD, USDJPY, GBPUSD, USDCAD, NZDUSD, USDCHF, AUDUSD, EURGBP, EURJPY, GBPJPY, AUDJPY, NZDJPY
**Timeframes (5):** 5m, 15m, 1H, 4H, 1D
**Combinations under test:** 12 × 5 = **60**

*Added by the originator: EURGBP, EURJPY, GBPJPY, AUDJPY, NZDJPY — five cross pairs (no USD leg). All five follow standard interbank quoting order (EUR>GBP>AUD>NZD>...>JPY), so none carries the USDNZD-style naming ambiguity from Ambiguity Register #1. Their addition does, however, materially change the position-sizing currency-conversion picture (Section 5, Ambiguity Register #16) and the correlation structure behind the portfolio cap (Section 5) — both addressed below, not just the instrument list.*

*Confirmed by the originator — Ambiguity Register #1: the pair originally written "USDNZD" is **NZDUSD** in this spec throughout, matching interbank/market quoting convention.*

---

## 1. Summary

The model holds no position until Bollinger BandWidth contracts into the bottom decile of its own trailing 100-bar distribution (a "squeeze"), then enters in the direction of the first subsequent close outside the ±2σ band, betting that a volatility contraction is followed by a directionally persistent expansion rather than an immediate reversion. It exits independently of the entry rule — on a close back through the middle band, a fixed initial stop, or a bar-count time stop, whichever comes first. Expected holding horizon is short relative to the 119-bar warm-up (a working prior of single-digit-to-low-double-digit bars is plausible on the signal's mechanics, but this is an empirical output to be measured per instrument/timeframe, not an assumed input).

## 2. Hypothesis and null

**Claim:** Conditional on Bollinger BandWidth having contracted to a decile-level historical low, a subsequent close outside the ±2σ band marks the start of a directionally persistent move — i.e., forward returns following a squeeze-then-breakout event have non-zero conditional mean in the breakout direction, before cost.

**Null:** Treating the entry rule as a (non-linear, indicator-gated) filter on the return series, expected P&L is:

$$\Large E[\text{P\&L}] \propto \sum_{j} w_j\, \gamma(j) \tag{1}$$

where $\propto$ means "is proportional to" (position size/leverage/normalisation constants are deliberately omitted — only the functional form matters here), $w_j$ are the filter weights implied by the squeeze-and-breakout gating, and $\gamma(j)$ are return autocovariances at lag $j$. The null is:

$$\Large \gamma(j) = 0 \quad \forall j \tag{2}$$

Equivalently, and more directly testable given the gating structure of this model. This restatement needs three terms defined precisely — $S(t)$, $D(t)$, and $R(t,T)$ — because loose versions of them are the usual way a "null" ends up untestable. The indicator and band symbols below are defined in Section 3; the definitions here reference them rather than restating them.

**$S(t)$ — the signal event.** A binary indicator that a squeeze-then-breakout event fires at bar $t$, in either direction. It is exactly Eqs. (16)–(17) **with the $\mathrm{state}_t = \mathrm{FLAT}$ conjunct removed**:

$$S(t) = \mathbb{1}\left[\;\begin{aligned} &\big(\mathrm{Sq}_{t-1} \wedge C_{t} > BB^{+}_{t} \wedge C_{t-1} \le BB^{+}_{t-1}\big) && \text{long leg} \\ \vee\;\; &\big(\mathrm{Sq}_{t-1} \wedge C_{t} < BB^{-}_{t} \wedge C_{t-1} \ge BB^{-}_{t-1}\big) && \text{short leg} \end{aligned}\;\right] \tag{3}$$

Dropping the state gate is deliberate and is the single most important thing to get right about $S(t)$: the *claim* in this section is about market behaviour following a squeeze-breakout event, and the market does not care whether the strategy happened to be flat at that moment. **Consequence to report, not paper over:** the events actually traded are the subset of $\{t : S(t)=1\}$ that also satisfied $\mathrm{state}_t = \mathrm{FLAT}$, and that subset is *not* a random sample of the whole — it systematically excludes signals that fired while a position from a recent prior signal was still open. So the null below is stated over the full event population, while realized backtest P&L is earned over the gated subset. Section 10's diagnostics must report both counts (signals fired vs. signals traded) so the gap is visible rather than assumed away.

**$D(t)$ — the signal direction.** Defined only where $S(t)=1$:

$$D(t) = \begin{cases} +1 & \text{if the long leg of Eq. (3) fired} \\[3pt] -1 & \text{if the short leg of Eq. (3) fired} \end{cases} \tag{4}$$

The two legs are mutually exclusive by construction, so Eq. (4) is always well-defined when $S(t)=1$: firing both would require $C_t > BB^{+}_{t}$ and $C_t < BB^{-}_{t}$ simultaneously, which is impossible since $BB^{+}_{t} \ge BB^{-}_{t}$ for all $t$ by Eqs. (9)–(10).

**$R(t,T)$ — the direction-adjusted gross return.** Measured **fill-to-fill**, matching the execution semantics in Section 4 (signal at the close of bar $t$, fill at the open of bar $t+1$), not close-to-close — a close-to-close return would credit the model with a price move it could never have transacted at:

$$R(t,T) = D(t)\left(\frac{O_{t+1+T}}{O_{t+1}} - 1\right) \tag{5}$$

where $O_{t+1}$ is the entry fill price, $O_{t+1+T}$ the exit fill price, and $T$ the number of bars between the two fills. It is a simple (not log) return, is signed by $D(t)$ so that positive always means the position made money in the direction it was taken, and is **gross** — costs enter only in the net leg of Eq. (6) below.

**$T$ is a random variable, not a constant.** It is set endogenously by whichever exit fires first — Eqs. (18), (19), (20) or (22) — so it is correlated with the price path itself (the stop truncates adverse paths; the time stop truncates long ones). That has a direct testing consequence: $E[R(t,T)]$ measures the *system* (signal plus exit rules) rather than the signal alone. Both readings are legitimate and the developer should produce both:

- **Primary (system test):** $T$ endogenous, exactly as implemented. This is what Section 9's accept/reject criteria and the Section 10 benchmark score.
- **Supporting diagnostic (signal test):** replace $T$ with a fixed horizon $h$ (report $h \in \{5, 20, 100\}$ bars), which removes exit-rule path-dependence and isolates whether any edge lives in the entry signal or in the exit machinery. A system that passes the primary test but fails this one is being carried by its exit rules rather than by the squeeze-breakout signal — worth knowing before attributing any result to the claim in this section.

With those three terms fixed, the null is:

$$E\big[R(t,T) \mid S(t)=1\big] = 0 \;\;\text{(gross)}, \qquad E\big[R(t,T) - 2\,c_{\text{one-way}} \mid S(t)=1\big] < 0 \;\;\text{(net)} \tag{6}$$

where $c_{\text{one-way}}$ is the per-side cost from Eq. (25) and the factor of 2 is the round trip (one entry fill, one exit fill).

**What would falsify it (stated in advance):** on the frozen out-of-sample window (Section 9), if the realized directional Sharpe ratio is not distinguishable from the conditioned-random-entry benchmark (Section 10) at the pre-registered threshold, or if net-of-cost expected return is non-positive once the measured cost-to-volatility ratio (Section 6) is applied, the idea is falsified for that instrument/timeframe combination.

## 3. Signal definition

**Indicators**

| Indicator | Formula | Period | Applied price | Warm-up |
|---|---|---|---|---|
| Middle Band | Simple moving average | 20 bars | Close | 20 bars |
| Std. Dev. | **Population** standard deviation ($\div N$, not $N-1$) of Close over the same window as the SMA | 20 bars | Close | 20 bars |
| Upper Band | Middle + 2.0 × StdDev | — | — | 20 bars |
| Lower Band | Middle − 2.0 × StdDev | — | — | 20 bars |
| BandWidth | $(Upper - Lower)/Middle$ | — | — | 20 bars |
| Squeeze threshold | 10th percentile of BandWidth over the trailing 100 BandWidth values (inclusive of the current bar) | 100 BandWidth values → 119 bars of price | Close | 119 bars |
| ATR (for stop) | Wilder's ATR | 14 bars | High/Low/Close | 14 bars |

Population (not sample) standard deviation is used because it matches the original Bollinger formulation and the majority of retail/institutional charting platforms; at N=20 this makes bands ≈2.6% narrower than the sample-stdev convention ($\sqrt{20/19}\approx1.026$), which shifts the breakout binding rate slightly upward. See Ambiguity Register #2.

**Notation** (used in every numbered equation below): $O_t, H_t, L_t, C_t$ are the open/high/low/close of bar $t$ on the price side fixed in Section 7; $BB^{0}_{t}, BB^{+}_{t}, BB^{-}_{t}$ are the middle, upper, and lower Bollinger bands; $\mathrm{BW}_t$ is BandWidth; $Q_t$ the squeeze threshold; $\mathrm{Sq}_t$ the squeeze indicator; and $\mathbb{1}[\cdot]$ the indicator function (1 if the condition holds, else 0). The table above fixes the parameters; the equations below are the normative definitions the implementation must match.

$$BB^{0}_{t} = \frac{1}{20}\sum_{i=0}^{19} C_{t-i} \tag{7}$$

$$s_{t} = \sqrt{\frac{1}{20}\sum_{i=0}^{19}\left(C_{t-i} - BB^{0}_{t}\right)^{2}} \qquad \text{(population: } \div N \text{, not } \div (N{-}1)\text{)} \tag{8}$$

$$BB^{+}_{t} = BB^{0}_{t} + 2.0\,s_{t} \tag{9}$$

$$BB^{-}_{t} = BB^{0}_{t} - 2.0\,s_{t} \tag{10}$$

$$\mathrm{BW}_{t} = \frac{BB^{+}_{t} - BB^{-}_{t}}{BB^{0}_{t}} \;=\; \frac{4\,s_{t}}{BB^{0}_{t}} \tag{11}$$

The right-hand identity in Eq. (11) follows from Eqs. (9)–(10) and is worth implementing as a cheap assertion: if $\mathrm{BW}_t$ computed from the bands does not equal $4s_t/BB^{0}_{t}$ to floating-point tolerance, the band construction is wrong.

$$Q_{t} = P_{10}\!\left(\left\{\mathrm{BW}_{t-99},\, \mathrm{BW}_{t-98},\, \ldots,\, \mathrm{BW}_{t}\right\}\right) \tag{12}$$

where $P_{10}$ is the 10th percentile computed with **linear interpolation** (Ambiguity Register #15), over a window that *includes* the current bar $t$.

$$\mathrm{Sq}_{t} = \mathbb{1}\!\left[\mathrm{BW}_{t} \le Q_{t}\right] \tag{13}$$

$$\mathrm{TR}_{t} = \max\!\left(H_{t} - L_{t},\; \left|H_{t} - C_{t-1}\right|,\; \left|L_{t} - C_{t-1}\right|\right) \tag{14}$$

$$\mathrm{ATR}_{t} = \mathrm{ATR}_{t-1} + \frac{1}{14}\left(\mathrm{TR}_{t} - \mathrm{ATR}_{t-1}\right) \tag{15}$$

Eq. (15) is Wilder's smoothing, equivalent to an exponentially weighted mean with $\alpha = 1/14$ and no bias correction (`adjust=False` in pandas) — **not** a 14-bar simple mean of $\mathrm{TR}$, which is a common and silent substitution error.

**State model:** this is an **event-driven state machine with memory**, not a pure state function of current-bar conditions. It must remember: (a) current position side, (b) the entry fill price and entry bar index (for the stop and time-stop), and (c) the trailing 100-bar BandWidth history (for the percentile threshold). None of this can be recomputed from the current bar alone.

**Entry conditions** (evaluated only when flat; signal formed on the close of bar $t$; see Section 4 for bar-indexing convention). $\mathrm{state}_t$ is the position state entering bar $t$:

$$\mathrm{Entry}^{\mathrm{L}}_{t} = \mathrm{Sq}_{t-1} \;\wedge\; \left(C_{t} > BB^{+}_{t}\right) \;\wedge\; \left(C_{t-1} \le BB^{+}_{t-1}\right) \;\wedge\; \left(\mathrm{state}_{t} = \mathrm{FLAT}\right) \tag{16}$$

$$\mathrm{Entry}^{\mathrm{S}}_{t} = \mathrm{Sq}_{t-1} \;\wedge\; \left(C_{t} < BB^{-}_{t}\right) \;\wedge\; \left(C_{t-1} \ge BB^{-}_{t-1}\right) \;\wedge\; \left(\mathrm{state}_{t} = \mathrm{FLAT}\right) \tag{17}$$

The squeeze term in Eqs. (16)–(17) is $\mathrm{Sq}_{t-1}$, on the bar *preceding* the breakout bar, not $\mathrm{Sq}_{t}$ — requiring it on the same bar as the breakout is self-contaminating, because the breakout move itself widens that bar's own BandWidth via Eq. (11). The $C_{t-1}$ clause makes each a *crossing* event (first close outside the band), not "close is outside the band," so the rule does not re-fire every bar price remains extended. Note the comparison operators are strict on the breakout bar ($>$, $<$) and non-strict on the prior bar ($\le$, $\ge$); this asymmetry is deliberate and is what Acceptance Test #4 pins down.

**Exit conditions**, stated independently of entry, evaluated only when in a position:

- **Signal exit — Long**, Eq. (18): first close back through the middle band.

$$\mathrm{Exit}^{\mathrm{L}}_{t} = \left(C_{t} < BB^{0}_{t}\right) \;\wedge\; \left(C_{t-1} \ge BB^{0}_{t-1}\right) \tag{18}$$

- **Signal exit — Short**, Eq. (19):

$$\mathrm{Exit}^{\mathrm{S}}_{t} = \left(C_{t} > BB^{0}_{t}\right) \;\wedge\; \left(C_{t-1} \le BB^{0}_{t-1}\right) \tag{19}$$

- **Protective stop**, Eq. (20), where $t_{e}$ is the entry bar and $P_{\mathrm{entry}}$ the entry fill price:

$$\mathrm{Stop} = \begin{cases} P_{\mathrm{entry}} - 2.0\,\mathrm{ATR}_{t_{e}} & \text{if LONG} \\[4pt] P_{\mathrm{entry}} + 2.0\,\mathrm{ATR}_{t_{e}} & \text{if SHORT} \end{cases} \tag{20}$$

  A fixed (non-trailing) stop set at entry fill time per Eq. (20), frozen at entry and never recalculated (Ambiguity Register #4). It is monitored **intrabar** against the **5-minute series of the same instrument** — see Section 7: the originator has confirmed bar-resolution precision (no tick data), and since the 5m series is downloaded anyway for the 5m combinations, it serves as the universal intrabar proxy for every timeframe of that instrument. The stop triggers on the first 5m bar $u$ after the entry fill whose range breaches the level, and **fills per Eq. (21)** — not at the stop level itself:

$$P_{\text{stop-fill}} = \begin{cases} \min\!\left(\mathrm{Stop},\, O_{u}\right) & \text{if LONG, triggered when } L_{u} \le \mathrm{Stop} \\[4pt] \max\!\left(\mathrm{Stop},\, O_{u}\right) & \text{if SHORT, triggered when } H_{u} \ge \mathrm{Stop} \end{cases} \tag{21}$$

  Eq. (21) exists because "the stop filled at the stop price" is the single most common way a bar-data backtest flatters itself. If bar $u$ **opens** already beyond the stop — a gap, which in FX means most Sunday opens and every fast news move — the achievable fill is the open, not the level, and Eq. (21) takes the worse of the two by construction. Without this rule the developer would silently assume every gap through a stop was filled at the stop.

- **Time stop**, Eq. (22): if neither of the above has fired within 100 bars of entry, force-exit at the next bar open. Confirmed by the originator (Ambiguity Register #5) — a bound on tail holding time.

$$\mathrm{Exit}^{\mathrm{time}}_{t} = \mathbb{1}\!\left[\,t - t_{e} \ge 100\,\right] \tag{22}$$

Whichever of the three conditions is satisfied first triggers the exit; if the signal exit and the time stop could theoretically coincide, signal exit takes precedence (it is checked first each bar). The protective stop is checked at 5-minute resolution and can trigger between signal-bar closes, ahead of either close-based condition — it is not limited to the close-based cadence of the other two.

**Residual approximation, accepted by the originator (Open Question resolution — bar-resolution precision):** for the 15m, 1H, 4H, and 1D combinations, the 5m proxy resolves stop timing well inside the signal bar. For the **5m combinations themselves there is no finer series**, so the stop is reconstructed from the signal bar's own `high`/`low` and cannot say *when within that bar* the level was touched — in particular, when a 5m bar's range contains both the stop level and a close-based exit condition, the order of the two events inside the bar is unknowable from the data. The convention is: **the stop is assumed to have triggered first** in that case (the conservative reading, since it books the loss rather than the friendlier close-based exit). Every trade exited under this ambiguity must be flagged in the trade log so the affected fraction is visible, and the binding-rate diagnostic (Section 10) should report it separately.

**Flat condition:** no open position. Flat is the initial state and is reachable and reached after every exit; the system spends a strictly positive fraction of time flat by construction (there is always ≥1 bar of flat time between an exit fill and the earliest possible next entry — see reversal rule below).

**State table**

| From ↓ / Event → | $\mathrm{Entry}^{\mathrm{L}}$ — Eq. (16) | $\mathrm{Entry}^{\mathrm{S}}$ — Eq. (17) | $\mathrm{Exit}^{\mathrm{L}}$ — Eq. (18), (20), (22) | $\mathrm{Exit}^{\mathrm{S}}$ — Eq. (19), (20), (22) | Neither |
|---|---|---|---|---|---|
| **FLAT** | → LONG | → SHORT | — | — | → FLAT |
| **LONG** | *illegal* | *illegal* | → FLAT | — | → LONG |
| **SHORT** | *illegal* | *illegal* | — | → FLAT | → SHORT |

Only three reachable states exist: `FLAT`, `LONG`, `SHORT`. Any transition not listed (e.g., `LONG → SHORT` directly) is illegal by construction and must never be observed in the implementation.

**Direct reversal is NOT permitted.** If, on the same signal bar, an active position's exit predicate and the opposite-direction entry predicate are both true, only the exit executes that bar; the new entry is re-evaluated fresh no earlier than the following bar. Rationale and impact are registered in Ambiguity Register #6.

## 4. Timing and execution semantics

| Field | Specification |
|---|---|
| Bar indexing | The notebook/module loads historical OHLC(+bid/ask) data into a pandas `DataFrame`, one per `(instrument, timeframe)`, sorted ascending by timestamp and reset to a plain 0-indexed `RangeIndex`. Every row in a historical backtest DataFrame is by definition a closed bar (there is no "currently forming" row in a static historical pull); row $i$ is "bar $t$", row $i-1$ is "bar $t-1$", row $i+1$ is "bar $t+1$". **If the same loading code is ever reused against a near-real-time or streaming source, the last row must first be checked for completeness and dropped if it is still forming** — this spec assumes a purely historical, already-closed dataset and that check is out of scope here, but is flagged so it isn't silently forgotten if the code is repurposed. |
| Signal timestamp | The timestamp of row $i$ (bar $t$) in the loaded DataFrame — i.e., that bar's own close time. |
| Fill timestamp | Simulated market order at signal formation, filled at the **`open` of row $i+1$** (bar $t+1$). Stop and time-stop exits fill at the simulated intrabar touch price (stop, reconstructed from whatever tick/finer-resolution data is available for the instrument — see Section 7) or at the `open` of row $i+1$ relative to the exit signal bar (time stop, same close-based cadence as the signal exit). |
| Return accrual | P&L measured from entry fill price/time to exit fill price/time, inclusive; mark-to-market for open-position diagnostics uses the `close` of the most recently closed row. |
| Partial bars | Any incomplete/still-forming bar must be excluded at the data-loading step, before it reaches the indicator or signal code — never handled as a special case inside the strategy logic itself. For a purely historical pull this is normally a non-issue; it matters only if the loader is later pointed at a live or near-real-time source. |
| Weekend/session gaps | The loaded data should contain no rows for closed-market periods. If bars are built in the notebook from raw ticks via `pandas.resample` rather than loaded pre-aggregated, empty resampling bins over a weekend **must be dropped, not forward-filled** — a forward-filled zero-range synthetic bar would corrupt BandWidth and ATR. Either way, the first real bar after a gap is simply the next sequential row; its price gap is real and is not filtered, smoothed, or treated specially by the signal logic. No forced Friday flattening is applied (registered — Ambiguity Register #7). |
| Warm-up | $N_{\text{warmup}} = 119$ bars (20 for the first valid band, +99 more closed bars to accumulate 100 BandWidth observations for the percentile window). No position may be opened before row index 119 (0-indexed) in any instrument/timeframe DataFrame. |

Approximate warm-up in calendar/market time (illustrative, since FX trades continuously within weekday sessions):

| Timeframe | Warm-up bars | Approx. market time | Approx. calendar span |
|---|---|---|---|
| 5m | 119 | ~9.9 hours | <2 trading days |
| 15m | 119 | ~29.75 hours | ~1.2–1.5 trading days |
| 1H | 119 | ~119 hours | ~1 trading week |
| 4H | 119 | ~476 hours | ~4 trading weeks |
| 1D | 119 | 119 trading days | ~5.5 calendar months |

## 5. Position sizing and risk

**Sizing rule (confirmed by the originator):** volatility-targeted, expressed as risk per unit of ATR rather than directly as risk-at-stop: **0.25% of account equity is risked per 1.0 × ATR14 of adverse price movement.** Since the protective stop sits at 2.0 × ATR14 (Section 3, Ambiguity Register #4), total risk-at-stop per trade is $0.25\% \times 2.0 = 0.5\%$ of equity.

**Account-currency conversion (new with the 5-pair addition — Ambiguity Register #16):** the placeholder "PipValuePerUnit" term used earlier in this document was never fully specified, and adding EURGBP (quote currency GBP) and four JPY crosses (EURJPY, GBPJPY, AUDJPY, NZDJPY — quote currency JPY) makes that gap load-bearing rather than cosmetic: 6 of the 12 instruments (USDJPY, USDCAD, USDCHF, EURGBP, and now the 4 new JPY crosses) are **not** quoted in USD, so a stop distance measured in quote-currency terms (which is what ATR14 naturally gives you, since it's computed on that instrument's own close series) must be converted to account currency before it means anything as "0.5% of equity." **Account currency is USD — confirmed by the originator** (Ambiguity Register #16), so the conversion below is the correct one for all 12 instruments. The formalized rule, replacing the earlier placeholder:

$$\text{Units} = \left\lfloor \frac{\text{Equity} \times r_{\text{target}}}{k_{\text{stop}} \times \mathrm{ATR}_{t_{e}} \times \text{FX}_{\text{quote→USD}}(t_{e})} \right\rfloor_{\text{step}} \tag{23}$$

with $r_{\text{target}} = 0.5\%$, $k_{\text{stop}} = 2.0$, $\mathrm{ATR}_{t_{e}}$ from Eq. (15) at the entry bar, and the conversion factor defined as:

$$\text{FX}_{\text{quote→USD}}(t) = \begin{cases} 1 & \text{EURUSD, GBPUSD, AUDUSD, NZDUSD} \\[3pt] 1/\text{USDJPY}(t) & \text{USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY} \\[3pt] \text{GBPUSD}(t) & \text{EURGBP} \\[3pt] 1/\text{USDCAD}(t) & \text{USDCAD} \\[3pt] 1/\text{USDCHF}(t) & \text{USDCHF} \end{cases} \tag{24}$$

Each rate in Eq. (24) is read from **the same bar timestamp** on that conversion instrument's own downloaded series (join/align by `bar_start_ts`, falling back to the nearest prior bar if an exact timestamp is missing, and logging any such fallback). Conveniently, every conversion rate needed is already among the 12 instruments in this spec's own set (USDJPY and GBPUSD do double duty as both tradeable signals and conversion rates for the crosses) — no additional data source is required, just correct per-bar alignment.

- $r_{\text{target}} = 0.5\%$ of account equity risked per trade at the stop (Ambiguity Register #8, confirmed by the originator).
- Rounding is always **floor**, to the nearest **1 whole base-currency unit** (registered — Ambiguity Register #14). This is a pure historical backtest with no specific broker or execution venue in view, so there is no venue-defined lot step to inherit as there would be on a live platform. Flooring to 1 unit means realized risk is always ≤ the 0.5% budget, never above it, and quantization drag is negligible at this granularity (unlike, say, a 1,000-unit minimum lot step, which would matter more for small accounts). **If this backtest is later wired to a real execution venue or broker API, that venue's actual minimum lot/step size must replace this assumption** and the resulting drag re-quantified per Section 10.

**Per-position risk:** capped at $r_{\text{target}}=0.5\%$ of equity by construction (subject to floor-rounding drag above).

**Maximum concurrent exposure:** the state machine permits at most one open position per instrument (mutually exclusive LONG/SHORT/FLAT), so single-instrument exposure is bounded automatically. However, running all 60 combinations concurrently is **not** 60 independent bets, and the 5-pair addition widens the correlation structure beyond the original USD factor: EURUSD, GBPUSD, AUDUSD, NZDUSD, and the inverse USDCAD/USDCHF form a **USD bloc**; USDJPY, EURJPY, GBPJPY, AUDJPY, and NZDJPY now form a **JPY bloc** sharing common JPY exposure; and EURGBP links the EUR and GBP legs directly. A **portfolio-level cap is confirmed**: aggregate risk-at-stop across all simultaneously open positions (summed 0.5% budgets) must not exceed **5% of equity**; if a new entry would breach this cap, it is skipped and logged, not queued (Ambiguity Register #9). This allows at most 10 simultaneous 0.5%-risk positions before the cap binds — but note the cap is **flat across the whole portfolio, not per currency factor**: it does not by itself prevent, say, 8 of those 10 slots all being short-JPY simultaneously, which is a materially different risk profile than 10 diversified positions at the same aggregate risk figure. The originator has explicitly considered and **confirmed the flat aggregate cap** for this phase, declining a per-currency-factor sub-cap — so this is an accepted, deliberate limitation rather than an oversight. It is recorded here (rather than quietly dropped) because it is the most likely source of a drawdown that looks larger than the per-trade risk budget would suggest; if that shows up in the OOS results, this is the first thing to revisit. Treat the binding rate of the existing cap, and the realized cross-instrument correlation of simultaneous positions, as diagnostics worth watching (Section 10).

**Leverage cap:** 20:1 notional-to-equity, hard-enforced pre-trade (confirmed by the originator — Ambiguity Register #10).

## 6. Cost model

One-way cost per side, all terms expressed in return units (price terms ÷ price level):

$$c_{\text{one-way}} = \tfrac{1}{2}\,\text{spread} + \text{commission} + \text{expected slippage} \tag{25}$$

$$\Large \frac{C}{\sigma(T)} = \frac{c_{\text{one-way}}}{\sigma_{\text{bar}}\sqrt{T}} \tag{26}$$

**Confirmed by the originator: the cost model mimics Dukascopy's actual spread and commission structure** (Ambiguity Register #11), computed from real data rather than assumed constants:

- **Spread:** since OHLC is downloaded manually rather than raw ticks (correction to the prior draft), computed as the **bar-level `(ask_close − bid_close)`** using Dukascopy's separately-downloadable Bid and Ask candle series (its historical export tool supports exporting either or both) — the realized mean or median half-spread over the relevant window, per instrument, per timeframe. This is a coarser proxy than a true tick-level realized spread (it captures the spread at each bar's close, not its intrabar variation) — registered as a simplification consistent with the manual-download-only data source (Ambiguity Register #12, revised) — but still preferred over a single quoted "typical spread" figure, since it reflects Dukascopy's real, time-varying spread behavior rather than an assumed constant.
- **Commission:** Dukascopy's JForex "Self Trader" commission is a **volume commission charged per opening or closing trade, in USD per $1,000,000 traded**, tiered by account equity (per Dukascopy's published fee schedule): $35/million under $5,000 equity, $33/million at $5,000–$10,000, down to $16/million at $250,000–$500,000 and $5/million at $3,000,000+. **CONFIRMED AND FROZEN: the $35/million (entry-tier) rate** — converts to $c_{\text{commission}} = 35/1{,}000{,}000 = 0.0035\%$ of notional, per side. The originator has confirmed this tier rather than an account-size-specific one, so it is now a frozen input, not a placeholder. Note the direction of the resulting bias: this is the *most expensive* tier, so any result that survives it would only improve at a larger account size (at the top tier commission is 7× smaller) — the conservative direction to be wrong in, and it matters most on the highest-turnover, shortest-timeframe combinations.
- **Slippage:** without raw tick data, cannot be empirically measured tick-by-tick — modeled instead as a small fixed assumption per instrument (e.g., a fraction of a pip, order-of-magnitude bounded by the bar's own `high−low` range around the fill), explicitly flagged as an assumption rather than a measurement. **Confirmed and closed:** the originator has accepted bar-resolution precision, so no tick-level slippage measurement will be performed. The practical consequence is that slippage is the one cost component in Eq. (27) that is assumed rather than measured — so when the cost-to-volatility ratio lands near the first-order threshold on the 5m/15m combinations, the assumed slippage figure, not the measured spread or the fixed commission, is the term carrying the uncertainty. State the assumed value explicitly in the results rather than burying it.

Instantiating Eq. (25) with the three measured/assumed components above gives Eq. (27), which must be computed **per instrument, per timeframe, over the actual backtest window** — not a single constant reused across all 60 combinations:

$$c_{\text{one-way}} = \tfrac{1}{2}\,\text{spread}_{\text{empirical}} + c_{\text{commission}} + \text{slippage}_{\text{assumed}} \tag{27}$$

**Illustrative worked example only (placeholder numbers, EURUSD/1H, NOT the frozen value):** if empirically measured half-spread $\approx 0.000025$ (≈0.25 pip at 1.10, in line with Dukascopy's ECN-style raw spreads), commission $=0.000035$ (35/million, per side), slippage $\approx 0.00001$, giving $c_{\text{one-way}}\approx 0.00007$; with $\sigma_{\text{bar}}\approx0.0009$ (≈9 pips/hour) and measured $T\approx15$ bars, then $C/\sigma(T) = 0.00007/(0.0009\times\sqrt{15}) \approx 0.020$ — second-order (below ~0.05). At 5m, the same per-side costs against a much smaller $\sigma_{\text{bar}}$ and likely smaller $T$ (in bars, though not necessarily in wall-clock minutes) tend to push this ratio toward first-order (above ~0.2) for the tighter-spread majors and could dominate entirely for the wider-spread instruments — this must be computed and reported per combination, not assumed to generalize across timeframes. Background intuition only (not a substitute for measurement): among the majors, NZDUSD and USDCHF tend to run wider than EURUSD/USDJPY/GBPUSD/AUDUSD/USDCAD; among the five added crosses, EURGBP is typically the tightest (heavily traded), EURJPY moderate, and GBPJPY/AUDJPY/NZDJPY tend to run both wider and more volatile than any of the majors — GBPJPY in particular is well known among FX traders for above-average realized volatility, which cuts both ways for a breakout strategy (larger moves to capture, but also a larger ATR-based stop distance and larger absolute cost per pip).

**State plainly, per combination, once measured:** whether the ratio places the model in the first-order-cost regime (>~0.2, meaning a negative backtest result is likely attributable to costs, not a false hypothesis) or second-order (<~0.05, meaning costs are unlikely to explain a negative result).

## 7. Data requirements

| Field | Specification |
|---|---|
| Data source | **Confirmed: Dukascopy, downloaded manually** (Ambiguity Register #12, revised) — OHLC candles exported by hand from Dukascopy's historical data export tool, saved as local files (CSV), and loaded into the notebook with pandas. **Not** accessed via a Python library or API (`dukascopy-python`/`duka` were considered in an earlier draft and are no longer assumed), and unrelated to the live JForex-API constraint noted elsewhere (Java-only) — that constraint is about live trading access, not historical downloads. |
| Instruments | EURUSD, USDJPY, GBPUSD, USDCAD, NZDUSD, USDCHF, AUDUSD, EURGBP, EURJPY, GBPJPY, AUDJPY, NZDJPY (12). The last 5 are crosses (no USD leg); their inclusion is why Section 5 now needs the explicit account-currency conversion (Ambiguity Register #16). |
| Timeframes | 5m, 15m, 1H, 4H, 1D (5) — 60 instrument×timeframe combinations. Dukascopy's historical export tool can generate candles directly at each of these timeframes, so no manual resampling from finer data is required (though it may still be preferable for consistency — developer's choice, not signal-relevant). |
| Price side | Dukascopy's historical export tool can generate **Bid, Ask, or both** candle series on request. This spec assumes **both are manually downloaded**: bid close for signal computation, used consistently for indicators, entry, and exit predicates on all 60 combinations; execution fills use ask for buys / bid for sells (spread paid at fill, not embedded in the signal series). If only one series is actually downloaded, fall back to that single series for signals and model the full spread only at the cost layer (Section 6). |
| Minimum history | 119 bars (warm-up) **plus** the full in-sample + out-of-sample window from Section 9, per combination — at 1D this alone requires several years of clean daily history. **Confirmed by the originator:** Dukascopy's archive covers the frozen 2015-01-01 → 2026-08-31 span for all 12 instruments, so the Section 9 split is final. |
| Download method | **Fully manual, confirmed** — each of the 60 combinations × Bid+Ask series is exported by hand; no download script. Recorded as a decision, with one practical consequence worth planning around: any later change to the frozen window (an extended OOS, a re-pull after a data correction) means repeating that manual effort in full, so keep the downloaded files organised and immutable rather than re-fetching ad hoc. Everything downstream of acquisition — loading, resampling, backtesting — remains code. |
| Tick data | **Not used — confirmed** (bar-resolution precision accepted). All logic is close-of-bar, so signal generation is unaffected. The consequences are confined to two places, both now specified rather than left open: the protective stop is reconstructed from the **5m series** of the same instrument (Section 3, Eq. 21), which is downloaded anyway for the 5m combinations and so costs no extra effort; and slippage is a modeled assumption rather than a measurement (Section 6). The irreducible residue is the 5m combinations themselves, where no finer series exists — handled by the explicit precedence convention in Section 3. |

## 8. Ambiguity Register

| # | Ambiguity in the idea | Interpretation chosen | Rationale | Impact if chosen otherwise |
|---|---|---|---|---|
| 1 | "USDNZD" is not the standard market-quoted pair | **NZDUSD — confirmed by originator** | Interbank/market convention quotes NZD as the base currency against USD; originator confirmed this explicitly | Resolved — no longer open |
| 2 | Bollinger's original formula doesn't fix population vs. sample stdev | Population ($\div N$) | Matches original Bollinger convention and most charting platforms | Sample stdev ($\div N{-}1$) makes bands ≈2.6% wider at N=20, shifting the breakout binding rate down slightly |
| 3 | "Contracts to a relative low" has no stated lookback or threshold | 100-bar trailing window, 10th percentile | Matches the order of magnitude of Bollinger's own "6-month" visual convention scaled to a fixed bar count usable identically across all 5 timeframes; a percentile (not a raw min) avoids single-bar-outlier fragility | A shorter window (e.g., 50 bars) reacts faster but flags more/weaker squeezes; a stricter percentile (e.g., 5th) fires less often but on more extreme contractions — both change trade frequency and edge materially |
| 4 | Idea specifies no stop-loss | **Fixed stop at entry ± 2.0×ATR14, non-trailing — confirmed by originator** | Bounds per-trade risk so the null/falsification framework in Section 2 stays meaningful (a single tail event could otherwise dominate all P&L) | Resolved — no longer open |
| 5 | Idea specifies no maximum holding time | **100-bar time stop — confirmed by originator** | Bounds tail duration; a tighter cap than the default 500 originally proposed, meaning it will bind more often — its binding rate (Section 10) is now more informative to watch, not less | Resolved — no longer open; watch the binding-rate diagnostic since 100 bars is closer to the expected holding horizon than a looser cap would be |
| 6 | Idea doesn't address simultaneous exit+reversal signals | Reversal forbidden; mandatory ≥1 bar flat between exit and re-entry | Avoids same-bar double-order execution risk and keeps the state machine's transition table simple and testable — confirmed correct by originator | Permitting direct reversal would reduce one round-trip's cost but doubles single-bar execution/fill risk and requires a 4th state or compound transition |
| 7 | Idea doesn't address weekend gap risk | No forced Friday flattening; gaps carried as real P&L — confirmed by originator | Matches "hold until independent exit fires" as stated | Resolved — no longer open |
| 8 | Idea has no sizing rule | **Volatility-targeted: 0.25% of equity per 1×ATR14, i.e. 0.5% total risk-at-stop per trade (given the 2.0×ATR14 stop) — confirmed by originator** | Constant-notional sizing would let position risk vary arbitrarily with each pair's volatility (very different across 5m…1D and across all 12 pairs); vol-targeting equalizes risk contribution | Resolved — no longer open |
| 9 | Idea is silent on running many correlated combinations at once (60, after the 5-pair addition) | **Portfolio-level cap: aggregate risk-at-stop ≤5% equity across all open positions — confirmed by originator** | USD-bloc and (after the addition) JPY-bloc correlation mean the 60 "independent" sleeves are not independent risk; an uncapped portfolio could concentrate risk on one currency factor. 5% at 0.5%/trade permits up to 10 simultaneous positions | Resolved — 5% flat aggregate cap confirmed, and a per-currency-factor sub-cap explicitly declined for this phase; the resulting factor-concentration exposure is a logged, accepted limitation (Section 5) |
| 10 | Idea is silent on leverage | 20:1 cap, hard-enforced — confirmed by originator | Accepted as-is | Resolved — no longer open |
| 11 | Idea is silent on cost inputs | **Confirmed by originator: mimic Dukascopy's actual spread and commission structure** — spread measured empirically from Dukascopy historical tick data, commission from Dukascopy's published tiered volume-commission schedule (default: $35/million, entry tier) | Fabricating generic cost numbers would violate the "never silently invent a parameter" principle; using the actual venue's real fee structure and real historical spreads is strictly better than either | Resolved — no longer open; the commission tier is now confirmed frozen at $35/million (entry tier), the most expensive tier, so the bias runs conservative |
| 12 | Idea doesn't state price side; no specific data vendor or acquisition method was initially named | **Confirmed: Dukascopy, OHLC downloaded manually** (not via API/library) — bid and ask candle series both downloaded, bid close for signal, ask/bid at fill | Matches common FX historical-data convention and keeps the signal series and cost accounting cleanly separated; manual acquisition means no raw tick stream is assumed, unlike an earlier draft of this spec | Resolved — source, price side and manual acquisition all confirmed. The accepted consequence is that stop/slippage reconstruction is bar-resolution (5m proxy, Eq. 21) rather than tick-level — a real precision trade-off the originator has explicitly accepted |
| 13 | Notebook environments allow out-of-order cell execution, which can silently break the Section 11 determinism test (stale kernel state, cells re-run in a different order than written) | Core signal/backtest logic factored into an importable `.py` module, unit-tested independently of the notebook; the notebook itself only loads data, calls the module, and renders diagnostics/plots. Any accepted result must come from a fresh kernel via "Restart Kernel & Run All," never an incrementally-edited running session — confirmed correct by originator | A notebook is not itself a reliable unit of reproducibility — the module is; this keeps the actual strategy logic testable and re-runnable independent of notebook cell order | Leaving the strategy logic inline in notebook cells makes Acceptance Test #2 (determinism) unverifiable in any rigorous sense, since two "runs" could differ only because of accumulated cell-execution history |
| 14 | No broker/execution venue is targeted by this backtest | Position size floored to 1 whole base-currency unit (no lot-step minimum) | This is a pure historical backtest with no order-execution system in view, so there is no venue-defined lot step to inherit yet | Wiring this to a real execution venue later reintroduces that venue's minimum lot/step, changing realized quantization drag (Section 5) |
| 15 | "Contracts to a relative low" percentile has no stated interpolation method | Linear interpolation (pandas/numpy default, e.g. `Series.quantile(0.10, interpolation="linear")` / `.rolling(100).quantile(0.10)`) | Avoids two implementations silently picking different interpolation methods (linear vs. nearest vs. lower) and landing on different boundary values for the same data | A different interpolation method shifts the exact squeeze threshold value at the margin, which can flip the boundary Squeeze(t-1) predicate on borderline bars |
| 16 | Sizing formula never specified account currency or how to convert risk for non-USD-quoted instruments — latent since the original 7-pair set (USDJPY, USDCAD, USDCHF) but load-bearing once EURGBP and 4 JPY crosses were added | Account currency assumed **USD**; risk converted via $\text{FX}_{\text{quote→USD}}(t)$ read from the same-timestamp bar of the corresponding already-downloaded conversion instrument (USDJPY for JPY-quoted pairs, GBPUSD for EURGBP, USDCAD/USDCHF for those quote currencies) — see Section 5 | Every needed conversion rate is already among the 12 downloaded instruments; no external data or invented constant is required | Resolved — USD confirmed by the originator, so Eq. (23) is the correct conversion for all 12 instruments. Had it been otherwise, every non-USD-quoted instrument's size would have been wrong by the omitted factor — a correctness bug, not a cosmetic one |

## 9. Pre-registration block

**Frozen parameter set (single values, all 60 combinations, no per-instrument/timeframe tuning):**

BB(20, 2.0, population stdev, Close) · BandWidth window 100 bars, linear-interpolation percentile · squeeze threshold = 10th percentile · entry = band-cross with squeeze required on $t-1$ · exit = middle-band cross OR stop at entry±2.0×ATR14 OR 100-bar time stop · fill = next bar open (market) · sizing = 0.25% equity per 1×ATR14, USD account currency, FX-converted per Ambiguity Register #16 ($r_{\text{target}}$=0.5% risk-at-stop) · portfolio cap 5% equity · leverage cap 20:1 · costs = Dukascopy empirical spread + $35/million commission (entry tier).

**In-sample / out-of-sample split — CONFIRMED AND FROZEN** (the originator has confirmed Dukascopy's archive covers this span for all 12 instruments). These dates are now part of the pre-registration and must not be moved after any result is seen:

- In-sample: **2015-01-01 to 2022-12-31** (parameter freeze above is not re-fit after this date).
- Out-of-sample: **2023-01-01 to 2026-08-31** (~3.67 calendar years).

**Accept/reject criteria, fixed in advance:**

- Minimum trade count per combination in OOS: **≥30 trades**. A combination with fewer is reported as "insufficient data," never scored as a pass or fail.
- A combination "passes" only if: (a) OOS net-of-cost Sharpe is positive, (b) it clears the multiple-comparison-adjusted significance threshold below, and (c) the conditioned-random-entry benchmark (Section 10) is beaten at the same threshold.

**Trial count and multiple-comparison burden:** the parameter axis contributes **zero** additional trials (one frozen set, applied identically everywhere). The instrument×timeframe axis now contributes **60** simultaneous trials (up from 35 before the 5-pair addition). Running 60 tests at a nominal $\alpha=0.05$ without correction gives an expected ~3 false positives even if the null is true everywhere — the multiple-comparison burden has gotten materially worse with the wider instrument set, not just numerically larger. Two acceptable designs, pick one before looking at OOS results:

1. **Bonferroni-style correction**, Eq. (28): require the per-combination OOS p-value to clear the family-wise-adjusted threshold before any single combination is treated as a confirmed result.

$$\alpha_{\text{per-combination}} = \frac{\alpha_{\text{family}}}{m} = \frac{0.05}{60} \approx 0.00083 \tag{28}$$
2. **Pre-designated primary + exploratory (recommended):** nominate one combination in advance (e.g., EURUSD/1H, the most liquid, least cost-exposed pairing in the set) as the sole confirmatory test at $\alpha=0.05$; treat the other 59 as exploratory generalization checks that can motivate future pre-registered replication but cannot themselves confirm the hypothesis.

**Power statement**, Eq. (29):

$$\Large SE(SR) \approx \frac{1}{\sqrt{y}} \tag{29}$$

This is independent of sampling frequency — testing on 5m bars does **not** tighten the estimate relative to 1D, because $y$ in Eq. (29) is calendar span in years, not bar count. For the proposed ~3.67-year OOS window, $SE(SR)\approx 1/\sqrt{3.67}\approx 0.52$. This is large relative to Sharpe ratios typically claimed for systematic FX strategies (often 0.3–1.0): the window as proposed can reliably **falsify** an implausibly large claimed Sharpe, but cannot **confirm** a modest positive Sharpe with tight confidence. This applies per combination and is not improved by running more of the 60 combinations at once.

## 10. Diagnostics the developer must emit

- **Binding-rate diagnostic**, per combination: % of exits triggered by (a) middle-band signal exit, (b) protective stop, (c) time stop. A stop or time-stop binding on <10% of exits should be reported as such — it means removing it would barely change the system, and tuning it further is not worth testing.
- **Lookahead assertion:** automated check, run pre-delivery, that no predicate at signal bar $t$ (row $i$) references row $i+1$ or later, and that fills never occur at or before the signal bar's own close.
- **Signals fired vs. signals traded**, per combination: the count of bars with $S(t)=1$ (Eq. 3, ungated) against the count actually traded (those that also had $\mathrm{state}_t = \mathrm{FLAT}$), plus the ratio. This makes the gap between the population the null in Eq. (6) is stated over and the population the backtest actually earns on visible rather than assumed away. A low traded-to-fired ratio means most signals are being swallowed while already in a position, which changes what the backtest is evidence *about*.
- **Fixed-horizon signal test**, per combination: mean and standard error of $R(t,h)$ per Eq. (5) with $T$ replaced by fixed $h \in \{5, 20, 100\}$ bars, computed over all $S(t)=1$ events (ungated). This isolates the entry signal's edge from the exit machinery — see Section 2. Report alongside the realized-trade result, not instead of it.
- **Turnover and cost drag per year**, per combination.
- **Time in market, trade count, holding-period distribution** (median, p90, max bars), per combination.
- **Benchmark:** a conditioned random-entry control — hold each combination's realized entry instants and holding lengths fixed, randomize only the long/short direction (e.g., 1,000 Monte Carlo draws), and compare the realized directional Sharpe to the resulting null distribution. This must be run per combination; buy-and-hold alone is not an acceptable substitute given the model is directional and event-triggered, not always-in-market.

## 11. Acceptance tests

1. **Warm-up:** assert no position (state ≠ FLAT) exists before bar index 119 on any of the 60 combinations.
2. **Determinism:** identical input bar series → identical signals, fills, and state transitions across repeated runs.
3. **State legality:** assert every observed transition appears in the Section 3 state table; any `LONG→SHORT` or `SHORT→LONG` transition without an intervening `FLAT` bar is a test failure.
4. **Boundary:** $C_t = BB^{+}_{t}$ is **not** a breakout — Eq. (16) requires strict $>$; $\mathrm{BW}_t = Q_t$ **is** a squeeze — Eq. (13) uses $\le$. Both boundary cases must have an explicit unit test with an exact-equality fixture. Also assert the Eq. (11) identity $\mathrm{BW}_t = 4s_t/BB^{0}_{t}$ holds to floating-point tolerance.
5. **Cost accounting:** total realized cost equals turnover × unit cost per Eq. (27), to floating-point tolerance (e.g., 1e-8 in return units).
6. **Replay (toy series):**
   - *Crossing logic in isolation:* given a 5-bar toy series of precomputed Close/Middle/Upper values — e.g., bars where Close sits at [Upper−0.0002, Upper−0.0001, Upper+0.0001, Upper+0.0003, Middle−0.0001] relative to a constant Upper/Middle for simplicity — hand-verify that the long-entry crossing fires exactly at bar 3 (first close above Upper) and the long-exit crossing fires exactly at bar 5 (first close below Middle), and confirm the implementation matches bar-for-bar.
   - *Full warm-up chain:* a separate ≥120-bar synthetic series (flat-then-contracting-then-breaking-out price path) is required to hand-verify the first legal signal lands no earlier than bar 119 and that the squeeze/percentile logic activates correctly.

## 12. Reference pseudocode

```python
# strategy.py — imported by the notebook, never redefined inline (Ambiguity Register #13).
# Bar indexing: row i of a pre-sorted, closed-bar-only DataFrame is "bar t" (Section 4).
# LOOKAHEAD GUARD: the signal loop below only ever reads index i and earlier; the next
# row (i+1) is touched exclusively to record a fill price, never to help form the signal.

import numpy as np
import pandas as pd

def compute_signals(df: pd.DataFrame, atr_period: int = 14) -> pd.DataFrame:
    close = df["close"]
    middle = close.rolling(20).mean()                          # Eq. (7)
    stddev = close.rolling(20).std(ddof=0)                     # Eq. (8) POPULATION stdev: pandas
    upper, lower = middle + 2.0 * stddev, middle - 2.0 * stddev  # Eq. (9),(10); defaults ddof=1 — override (AR #2)
    bandwidth = (upper - lower) / middle                       # Eq. (11)
    thr = bandwidth.rolling(100).quantile(0.10, interpolation="linear")  # Eq. (12), interpolation pinned (AR #15)
    squeeze = (bandwidth <= thr).shift(1)                      # Eq. (13), shifted for the Sq(t-1) term of Eq. (16)/(17)
    tr = pd.concat([df.high - df.low, (df.high - close.shift(1)).abs(),
                    (df.low - close.shift(1)).abs()], axis=1).max(axis=1)   # Eq. (14)
    atr = tr.ewm(alpha=1 / atr_period, adjust=False).mean()    # Eq. (15) Wilder's ATR, NOT a simple mean
    return df.assign(middle=middle, upper=upper, lower=lower, atr=atr, squeeze=squeeze)

def run_backtest(df: pd.DataFrame, warmup=119, k_stop=2.0, time_stop=100) -> list[dict]:
    d = compute_signals(df)
    close, upper, lower, middle = (d[c].to_numpy() for c in ["close", "upper", "lower", "middle"])
    sq, opn = d["squeeze"].to_numpy(), d["open"].to_numpy()    # numpy, not .iterrows() — 60 combos add up
    pos, entry_i, trades = 0, None, []                          # pos: 0=FLAT, 1=LONG, -1=SHORT (memory)

    for i in range(warmup, len(d) - 1):                         # -1: fills read row i+1
        if pos == 0:
            cross_up   = close[i] > upper[i] and close[i - 1] <= upper[i - 1]   # Eq. (16) band terms
            cross_down = close[i] < lower[i] and close[i - 1] >= lower[i - 1]   # Eq. (17) band terms
            if sq[i - 1] and cross_up:                           # Eq. (16) complete
                pos, entry_i = 1, i + 1                          # fill at t+1 open
            elif sq[i - 1] and cross_down:                       # Eq. (17) complete
                pos, entry_i = -1, i + 1
        else:
            exit_long  = pos == 1  and close[i] < middle[i] and close[i - 1] >= middle[i - 1]   # Eq. (18)
            exit_short = pos == -1 and close[i] > middle[i] and close[i - 1] <= middle[i - 1]   # Eq. (19)
            timed_out  = (i - entry_i) >= time_stop              # Eq. (22)
            # protective stop, Eq. (20), is checked against finer-resolution
            # data OUTSIDE this close-only loop — see Section 4 — not shown here.
            if exit_long or exit_short or timed_out:
                trades.append({"side": pos, "entry_i": entry_i, "exit_i": i + 1, "exit_px": opn[i + 1]})
                pos = 0                                          # -> FLAT; direct reversal forbidden (Section 3)
    return trades

# --- separate notebook cell: orchestration only, no strategy logic (Ambiguity Register #13) ---
# from strategy import run_backtest
# df = pd.read_csv("data/EURUSD_1H_bid.csv", parse_dates=["timestamp"])  # manually downloaded from Dukascopy
# trades = run_backtest(df)
# (accept results only from a fresh kernel: Kernel > Restart & Run All)
```

**Jupyter/Python traps handled by design, not left implicit:**

- `Series.rolling().std()` defaults to **sample** stdev (`ddof=1`); this spec requires population stdev (Ambiguity Register #2), so `ddof=0` must be passed explicitly or every combination silently runs the wrong variant.
- `.rolling().quantile()`'s interpolation method must be pinned (`interpolation="linear"` above) — left at a library default that could change between pandas versions, it would silently move the squeeze threshold (Ambiguity Register #15).
- The stateful loop is written over `numpy` arrays, not `DataFrame.iterrows()`/`itertuples()` — the latter is materially slower once looped across all 60 instrument/timeframe combinations.
- **JPY-quoted pairs (USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY) use a pip size of 0.01, not 0.0001** — this doesn't affect the core signal math (BandWidth, ATR, and the state machine are all computed in raw price/return terms, pip-size-agnostic), but it matters anywhere a spread or cost figure is read off Dukascopy's UI "in pips" and converted to return units (Section 6) — using the wrong pip size there silently mis-scales the cost model by 100× for exactly those 5 instruments.
- The account-currency conversion in Section 5 ($\text{FX}_{\text{quote→USD}}$) must be joined by the same `bar_start_ts` across two different instruments' DataFrames (e.g., EURJPY's entry bar against USDJPY's series) — a naive positional join (matching by row number rather than timestamp) will silently misalign if the two series have any gap in different places.
- The Section 10 Monte Carlo conditioned-random-entry benchmark must draw from a seeded `numpy.random.default_rng(seed=...)` instance, not bare `numpy.random` global state, or Acceptance Test #2 (determinism) cannot pass across separate kernel runs.
- Notebooks permit out-of-order cell execution; only a result reproduced from **Restart Kernel & Run All** should ever be treated as valid (Ambiguity Register #13).

## 13. Open questions for the originator

**None.**

The seven questions carried by the previous draft have all been answered by the originator. Recorded here for traceability — this is the decision log, not a list of outstanding items:

| Question | Resolution | Now lives in |
|---|---|---|
| Dukascopy archive depth vs. proposed IS/OOS window | Confirmed — window is achievable | Section 9 (dates frozen), Section 7 |
| Single frozen parameter set across 5m–1D, or per-timeframe recalibration | Single frozen set, applied identically to all 60 combinations | Section 9 (frozen parameter set; parameter axis contributes zero trials) |
| Commission tier | $35/million entry tier, frozen | Section 6, Ambiguity Register #11 |
| Manual download by hand vs. one-off pull plus reload script | Fully manual acquisition, no download script | Section 7 (Download method) |
| Tick-level validation vs. bar-resolution approximation | Bar-resolution accepted; no tick data | Section 3 (Eq. 21 + precedence convention), Sections 6, 7 |
| Account currency | USD, confirmed | Section 5, Eq. (23), Ambiguity Register #16 |
| Per-currency-factor sub-cap vs. flat aggregate cap | Flat 5% aggregate cap; sub-cap explicitly declined for this phase | Section 5, Ambiguity Register #9 |

Two of these resolutions required the spec to specify something new rather than simply record a choice, since accepting them would otherwise have left a decision to the developer: **Eq. (21)** (stop fill price on a gap, now that stops are reconstructed from bars) and the **5m-bar precedence convention** in Section 3 (which of stop or close-based exit is assumed first when a 5m bar contains both). Both are consequences of the bar-resolution decision, not new questions.
