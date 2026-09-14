## Provenance

| Field | Value |
|---|---|
| Specification path | `docs/bollinger-squeeze-breakout-fx-spec.md` |
| Title | Model Specification: Bollinger Band Squeeze-Breakout (Multi-Instrument, Multi-Timeframe) |
| Version | Undated / unversioned. Identified by content hash only. |
| SHA-256 | `b639a8203ee06e84ded0a4ce1aff0c92ed3789c7c339ec73536c62619567fdf0` |
| Size | 391 lines / 58,654 bytes |
| Declared status | "All open questions resolved." Section 13 lists none outstanding. |
| **PROJECT_ROOT confirmed** | **Yes** — `/home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-standard` |

`PROJECT_ROOT` is the OpenSpec root and the directory holding `docs/` and `openspec/`.
Everything the pipeline reads or writes lives inside it. It is a configuration input;
no absolute path appears anywhere else in the codebase.

**Recorded discrepancy (not a gap):** `openspec/config.yaml` and the implementation
brief's layout both name the frozen specification `docs/specification.md`. The on-disk
file is `docs/bollinger-squeeze-breakout-fx-spec.md`. The on-disk name is authoritative
and the file is not renamed; `paths.py` resolves it from configuration.

**Second recorded discrepancy:** the specification's header states "Python 3.11+"; the
project context pins Python 3.14. This is an engineering question, not a strategy
question, so the project context wins — 3.14 satisfies "3.11+" in any case.

---

## Frozen parameter set

Verbatim from Section 9 and the Section 3 indicator table. Every value below goes into
`config/frozen_params.yaml` and is hashed. Single values, applied identically to all 60
combinations; no per-instrument or per-timeframe tuning.

### Indicators

| Parameter | Value | Source |
|---|---|---|
| Middle band | Simple moving average, 20 bars, Close | Eq. (7) |
| Standard deviation | **Population** (÷N, not ÷(N−1)), 20 bars, Close | Eq. (8), AR #2 |
| Band multiplier | 2.0 | Eqs. (9), (10) |
| BandWidth | (Upper − Lower) / Middle | Eq. (11) |
| BandWidth window | 100 BandWidth values, **inclusive of the current bar** | Eq. (12), AR #3 |
| Squeeze percentile | 10th | Eq. (12) |
| Percentile interpolation | **linear** | Eq. (12), AR #15 |
| Squeeze predicate | `BW_t <= Q_t` (non-strict) | Eq. (13) |
| ATR | **Wilder's**, 14 bars, α = 1/14, `adjust=False` — *not* a 14-bar simple mean of TR | Eqs. (14), (15) |

Algebraic identity the specification requires be asserted: `BW_t == 4*s_t / BB0_t` to
floating-point tolerance (Eq. 11 right-hand identity).

### Entry / exit

| Parameter | Value | Source |
|---|---|---|
| Entry (long) | `Sq_{t-1} ∧ C_t > BB+_t ∧ C_{t-1} <= BB+_{t-1} ∧ state_t = FLAT` | Eq. (16) |
| Entry (short) | `Sq_{t-1} ∧ C_t < BB−_t ∧ C_{t-1} >= BB−_{t-1} ∧ state_t = FLAT` | Eq. (17) |
| Squeeze term | `Sq_{t-1}` — the bar **preceding** the breakout bar, never `Sq_t` | Section 3 |
| Signal exit (long) | `C_t < BB0_t ∧ C_{t-1} >= BB0_{t-1}` | Eq. (18) |
| Signal exit (short) | `C_t > BB0_t ∧ C_{t-1} <= BB0_{t-1}` | Eq. (19) |
| Protective stop | `P_entry ∓ 2.0 × ATR14`, **fixed at entry, never recalculated** | Eq. (20), AR #4 |
| Stop-fill price | `min(Stop, O_u)` long / `max(Stop, O_u)` short — the **worse** of level and open | Eq. (21) |
| Time stop | `t − t_e >= 100` bars, force-exit at next bar open | Eq. (22), AR #5 |
| Exit precedence | Signal exit is checked first each bar and takes precedence over a coincident time stop | Section 3 |
| Reversal | **Forbidden.** ≥1 flat bar mandatory between exit and re-entry | Section 3, AR #6 |

### Sizing, risk, costs

| Parameter | Value | Source |
|---|---|---|
| `r_target` | 0.5% of equity risked at the stop per trade (0.25% per 1×ATR14 × 2.0) | Section 5, AR #8 |
| `k_stop` | 2.0 | Eq. (23) |
| Rounding | **floor**, to 1 whole base-currency unit (no lot step) | Section 5, AR #14 |
| Account currency | **USD** | Section 5, AR #16 |
| Portfolio cap | Aggregate risk-at-stop ≤ **5% of equity** across all open positions; breaching entries are **skipped and logged, never queued** | Section 5, AR #9 |
| Per-currency sub-cap | **None** — explicitly declined for this phase | Section 5, AR #9 |
| Leverage cap | **20:1** notional-to-equity, hard-enforced pre-trade | Section 5, AR #10 |
| Commission | **$35 per $1,000,000 per side** = 0.0035% of notional (Dukascopy entry tier, frozen) | Section 6, AR #11 |
| Spread | Empirical, per instrument per timeframe: bar-level `(ask_close − bid_close)`, realized mean or median half-spread over the window | Section 6, AR #12 |
| Slippage | **Assumed**, not measured. Small fixed per-instrument value, order-of-magnitude bounded by the bar's own `high − low` around the fill. Must be stated explicitly in results as assumed. | Section 6 |
| Warm-up | **119 bars** (20 for the first band + 99 more to fill the 100-value BandWidth window) | Section 4 |

`FX_quote→USD(t)`, Eq. (24), read from the **same bar timestamp** on the conversion
instrument's own series (nearest **prior** bar as fallback, every fallback logged):

| Quote currency | Instruments | Factor |
|---|---|---|
| USD | EURUSD, GBPUSD, AUDUSD, NZDUSD | `1` |
| JPY | USDJPY, EURJPY, GBPJPY, AUDJPY, NZDJPY | `1 / USDJPY(t)` |
| GBP | EURGBP | `GBPUSD(t)` |
| CAD | USDCAD | `1 / USDCAD(t)` |
| CHF | USDCHF | `1 / USDCHF(t)` |

Every conversion rate is already among the 12 instruments; no external data source.

---

## Pre-registration

**In-sample:** 2015-01-01 → 2022-12-31. The parameter freeze is not re-fit after this date.
**Out-of-sample:** 2023-01-01 → 2026-08-31 (~3.67 calendar years).

Dates are **confirmed and frozen** — the originator has confirmed Dukascopy's archive
covers this span for all 12 instruments. They must not be moved after any result is seen.

**Accept / reject criteria, fixed in advance:**

- Minimum trade count per combination in OOS: **≥30 trades**. Fewer is reported as
  **INSUFFICIENT DATA** — never scored as a pass or a fail.
- A combination **passes** only if all three hold:
  1. OOS net-of-cost Sharpe is positive;
  2. it clears the multiple-comparison-adjusted significance threshold;
  3. it beats the conditioned-random-entry benchmark at the same threshold.

**Trial count and multiple-comparison rule.** The parameter axis contributes **zero**
trials (one frozen set). The instrument × timeframe axis contributes **60**.

The specification offers two acceptable designs and requires one be chosen before OOS
results are seen. **Chosen and now pre-registered: Bonferroni-style correction,**
Eq. (28):

> `α_per-combination = α_family / m = 0.05 / 60 ≈ 0.00083`

Every combination is scored against this threshold; there is no pre-designated
confirmatory combination. Recorded in the escalation register as **ESC-06 (RESOLVED)**
with the resolution attributed and dated, because it is a pre-registration decision the
specification left to be taken, not something the developer may choose.

**Power statement.** `SE(SR) ≈ 1/√y` where `y` is calendar span in **years**, not bar
count — so sampling at 5m does not tighten the estimate relative to 1D. For the 3.67-year
OOS window, `SE(SR) ≈ 0.52`. The window can reliably falsify an implausibly large claimed
Sharpe but cannot confirm a modest positive one with tight confidence. This must be
reported beside every Sharpe. Note the interaction with the Bonferroni choice above: at
α ≈ 0.00083 against `SE(SR) ≈ 0.52`, a pass is a high bar. That is a property of the
pre-registration, reported as such — not a reason to revisit it after seeing results.

---

## Timing and execution semantics

| Field | Specification says |
|---|---|
| Bar indexing | One pandas `DataFrame` per (instrument, timeframe), sorted ascending by timestamp, reset to a plain 0-indexed `RangeIndex`. Row `i` is "bar t", row `i−1` is "bar t−1", row `i+1` is "bar t+1". Every row in a historical backtest is by definition a closed bar. |
| Signal timestamp | The timestamp of row `i` (bar `t`) — that bar's own close time. |
| **Entry fill archetype** | **Case A — market order at the next bar's open.** Settled explicitly by Section 4: "Simulated market order at signal formation, filled at the `open` of row `i+1`." Not inferred. Not Case B: the entry predicate is a **close** beyond the band (Eqs. 16–17), not a resting order at the band edge, so no trigger level exists and the Case-B level-provenance question does not arise for entries. |
| Fill timestamp and price | Entry: `open` of row `i+1`. Signal exit and time stop: `open` of row `i+1` relative to the exit signal bar (same close-based cadence). Protective stop: intrabar touch price on the 5m proxy, filled per Eq. (21). |
| Price side | Bid close for **all** signal computation — indicators, entry and exit predicates — on all 60 combinations, consistently. Execution fills use **ask for buys, bid for sells**; the spread is paid at the fill, not embedded in the signal series. Fallback if only one series is downloaded: use it for signals and model the full spread at the cost layer only. |
| Return accrual | Entry fill price/time to exit fill price/time, inclusive. Mark-to-market for open-position diagnostics uses the `close` of the most recently closed row. |
| Partial bars | Excluded at the data-loading step, before reaching indicator or signal code — never as a special case inside strategy logic. A non-issue for a purely historical pull; the forming-bar check for a live source is explicitly **out of scope**, flagged only so it is not silently forgotten. |
| Session gaps | Loaded data contains no rows for closed-market periods. If bars are built from ticks via `resample`, empty weekend bins are **dropped, not forward-filled** — a forward-filled zero-range bar corrupts both BandWidth and ATR. The first real bar after a gap is simply the next sequential row; its price gap is real and is not filtered, smoothed or special-cased. **No forced Friday flattening** (AR #7). |
| Warm-up | `N_warmup = 119` bars. No position may be opened before row index 119 (0-indexed) in any combination. Approximate span: 5m ≈ 9.9h, 15m ≈ 29.75h, 1H ≈ 1 trading week, 4H ≈ 4 trading weeks, 1D = 119 trading days ≈ 5.5 calendar months. |

**Consequence of Case A worth carrying forward:** because the fill is the *next* bar's
open, every quantity that parameterises the trade (stop distance, position size) is
computed from a bar that has already closed. Which bar exactly is the ESC-01 question,
resolved below.

---

## State model

Three reachable states: `FLAT`, `LONG`, `SHORT`. An **event-driven state machine with
memory** — not a pure function of current-bar conditions. It must remember: (a) current
position side, (b) the entry fill price and entry bar index, and (c) the trailing 100-bar
BandWidth history. None of this is recomputable from the current bar alone.

State table, verbatim from Section 3:

| From ↓ / Event → | `Entry^L` Eq. (16) | `Entry^S` Eq. (17) | `Exit^L` Eqs. (18),(20),(22) | `Exit^S` Eqs. (19),(20),(22) | Neither |
|---|---|---|---|---|---|
| **FLAT** | → LONG | → SHORT | — | — | → FLAT |
| **LONG** | *illegal* | *illegal* | → FLAT | — | → LONG |
| **SHORT** | *illegal* | *illegal* | — | → FLAT | → SHORT |

Any transition not listed — notably `LONG → SHORT` directly — is illegal by construction
and must never be observed. It raises `StateMachineError`; it is not logged and skipped.

**Reversal: FORBIDDEN.** If on the same signal bar an open position's exit predicate and
the opposite-direction entry predicate are both true, only the exit executes that bar; the
new entry is re-evaluated fresh no earlier than the following bar (AR #6). The system
therefore spends a strictly positive fraction of time flat by construction — there is
always ≥1 bar of flat time between an exit fill and the earliest possible next entry.
`FLAT` is the initial state and is reached after every exit.

---

## Barriers and exits

Three exits, **two different evaluation cadences**. This is the crux of Stage 6: the
protective stop is not resolvable in the same pass as the close-based exits, because it
can fire *between* signal-bar closes.

| Exit | Evaluated on | Fills at | Cadence |
|---|---|---|---|
| Signal exit (middle-band cross), Eqs. (18)/(19) | Close of each signal-timeframe bar | `open` of the next signal-timeframe bar | Signal timeframe |
| Protective stop, Eq. (20) | **Intrabar, on the 5m series of the same instrument** | Eq. (21): `min(Stop, O_u)` long, `max(Stop, O_u)` short — the worse of level and open | 5-minute |
| Time stop, Eq. (22) | Bar count since entry ≥ 100 | `open` of the next signal-timeframe bar | Signal timeframe |

**Precedence.** Whichever fires first triggers the exit. If the signal exit and the time
stop could coincide, **signal exit takes precedence** (checked first each bar). The
protective stop is checked at 5-minute resolution and can trigger ahead of either
close-based condition — it is not limited to their cadence.

**Why Eq. (21) exists, stated in the specification and worth carrying into the code
comment:** "the stop filled at the stop price" is the single most common way a bar-data
backtest flatters itself. If bar `u` opens already beyond the stop — a gap, which in FX
means most Sunday opens and every fast news move — the achievable fill is the open, not
the level. Eq. (21) takes the worse of the two by construction.

**The 5m proxy.** The 5m series of the same instrument is downloaded anyway for the 5m
sleeves, so it costs nothing extra and serves as the universal intrabar proxy for the 15m,
1H, 4H and 1D combinations. It resolves stop timing well inside the signal bar for all
four.

**Irreducible residue — the 5m combinations themselves.** No finer series exists. The
stop is reconstructed from the signal bar's own `high`/`low` and cannot say *when within
that bar* the level was touched. When a 5m bar's range contains both the stop level and a
satisfied close-based exit condition, the order is unknowable from the data. **Convention,
stated by the specification: the stop is assumed to have triggered first** — the
conservative reading, since it books the loss rather than the friendlier close-based exit.
Every trade exited under this ambiguity carries a flag in the trade log, and the affected
fraction is reported separately in the binding-rate diagnostic.

---

## Sizing and risk

$$\text{Units} = \left\lfloor \frac{\text{Equity} \times r_{\text{target}}}{k_{\text{stop}} \times \mathrm{ATR}_{t_e} \times \mathrm{FX}_{\text{quote→USD}}(t_e)} \right\rfloor_{\text{step}}$$

with `r_target = 0.5%`, `k_stop = 2.0`, step = 1 whole base-currency unit, rounding
**floor** always (realized risk sits at or below budget, never above).

- **Currency conversion** per Eq. (24) above, joined **by `bar_start_ts`**, never by row
  position — two series with gaps in different places misalign silently. Nearest-prior-bar
  fallback is permitted and every use is logged and counted.
- **Per-position risk** capped at 0.5% of equity by construction, subject to
  floor-rounding drag (recorded per trade, distribution reported).
- **Portfolio cap**: aggregate risk-at-stop across simultaneously open positions ≤ **5% of
  equity**. A breaching entry is **skipped and logged, not queued**. Permits at most 10
  simultaneous 0.5%-risk positions. The cap is **flat across the whole portfolio, not per
  currency factor** — it does not prevent 8 of 10 slots being short-JPY at once. Declined
  sub-cap is an accepted, logged limitation; realized cross-instrument correlation of
  simultaneous positions is a mandatory diagnostic.
- **Leverage cap**: 20:1 notional-to-equity, hard-enforced pre-trade.
- **Pip size**: JPY-quoted pairs use 0.01, not 0.0001. This does not touch the signal math
  (BandWidth, ATR and the state machine are all in raw price/return terms) but it
  mis-scales the cost model by 100× for those five instruments if a spread read "in pips"
  is converted with the wrong size.

**Verification the brief requires:** after sizing, assert the round trip — risk distance
× size, converted to account currency, equals the risk budget to within one quantum. One
assertion validates the whole chain including the conversion.

**Two decisions the specification did not settle**, resolved by the originator during this
intake and recorded in the escalation register:

- **ESC-01 (RESOLVED — signal bar `t`).** Eq. (20) and Eq. (23) both read `ATR_{t_e}` at
  "the entry bar", while the Section 12 pseudocode sets `entry_i = i + 1`, i.e. the fill
  bar. The fill bar's high/low/close have not happened when the order fills at that bar's
  open, so reading ATR there is look-ahead. **Resolution: the ATR of the signal bar `t`**
  — the last fully closed bar before the fill. Same for `FX_quote→USD`, read at bar `t`.
- **ESC-02 (RESOLVED — shared portfolio equity, fixed-fractional).** The specification
  says "account equity" and "5% of equity" without defining either. **Resolution: one
  shared portfolio equity across all 60 sleeves, marked to running mark-to-market and
  compounding.** This is what makes the 5% aggregate cap coherent, and it forces the
  two-pass Stage 8 architecture — a skipped trade changes later equity, which changes
  later sizes, which changes which later trades breach the cap, so Pass 2 must re-size as
  it walks rather than reusing Pass 1's sizes.

---

## Cost model

$$c_{\text{one-way}} = \tfrac{1}{2}\,\text{spread}_{\text{empirical}} + c_{\text{commission}} + \text{slippage}_{\text{assumed}}$$

Computed **per instrument, per timeframe, over the actual backtest window** — never a
single constant reused across the 60 combinations. All terms in return units (price terms
÷ price level).

| Component | Measured or assumed | Source |
|---|---|---|
| Spread | **Measured** | Bar-level `(ask_close − bid_close)` from Dukascopy's separately-downloaded Bid and Ask candle series; realized mean or median half-spread over the window. A coarser proxy than tick-level realized spread — it captures the spread at each bar's close, not intrabar variation — registered as an accepted simplification (AR #12, revised). |
| Commission | **Fixed and frozen** | $35 per $1,000,000 per side = 0.0035% of notional. Dukascopy JForex "Self Trader" entry tier, confirmed. This is the *most expensive* tier, so the bias runs conservative — a result surviving it would only improve at a larger account. Matters most on the highest-turnover, shortest-timeframe combinations. |
| Slippage | **ASSUMED — not measured** | No tick data by decision. A small fixed per-instrument value, order-of-magnitude bounded by the bar's own `high − low` around the fill. **The value must be stated explicitly in the results rather than buried.** When `C/σ(T)` lands near the first-order threshold on 5m/15m, this assumed figure — not the measured spread or the fixed commission — is the term carrying the uncertainty. |

**Cost-to-volatility ratio**, mandatory per combination:

$$\frac{C}{\sigma(T)} = \frac{c_{\text{one-way}}}{\sigma_{\text{bar}}\sqrt{T}}$$

State plainly per combination whether it sits in the **first-order** regime (> ~0.2 — a
negative result is plausibly attributable to costs, not a false hypothesis) or the
**second-order** regime (< ~0.05 — costs cannot explain a negative result). The
specification expects 5m to trend toward first-order and expects this to be computed, not
generalised from the 1H worked example.

**The Section 6 worked example (EURUSD/1H, `C/σ(T) ≈ 0.020`) is explicitly labelled
illustrative placeholder numbers and is NOT a frozen value.** It must not appear as a
result.

---

## Data requirements

| Field | Specification |
|---|---|
| Source | Dukascopy historical data export tool, **downloaded manually by hand**. Not via a Python library or API (`dukascopy-python`/`duka` explicitly no longer assumed). No download script. |
| Instruments (12) | EURUSD, USDJPY, GBPUSD, USDCAD, NZDUSD, USDCHF, AUDUSD, EURGBP, EURJPY, GBPJPY, AUDJPY, NZDJPY. The last five are crosses with no USD leg. |
| Timeframes (5) | 5m, 15m, 1H, 4H, 1D → **60 combinations.** Dukascopy exports each timeframe directly; no manual resampling required (resampling from finer data is permitted as developer's choice and is not signal-relevant). |
| Price sides | **Both bid and ask** downloaded. Bid close for signals throughout; ask for buys / bid for sells at fills. |
| Minimum history | 119 warm-up bars **plus** the full IS + OOS window per combination. Warm-up must be drawn from *before* 2015-01-01, not taken out of the in-sample window — otherwise each timeframe loses a different amount of IS history and the combinations stop being comparable (at 1D, 119 bars is ~5.5 months silently deleted). |
| Tick data | **Not used — confirmed.** Bar-resolution precision accepted. All signal logic is close-of-bar and so is unaffected. Consequences confined to two places, both specified: stop reconstruction via the 5m proxy (Eq. 21), and slippage as a modeled assumption. |
| Intrabar proxy | The 5m series of the same instrument, for every timeframe above 5m. Must cover every trade's holding window with no defect-class gaps. |
| Conversion instruments | USDJPY, GBPUSD, USDCAD, USDCHF — all already in the set. Coverage at the traded instrument's signal-bar timestamp is a Stage 1 gate. |

**Load-order consequence:** the 5m series carry double duty (tradeable sleeve *and*
universal stop proxy), so they are loaded once and shared across all five timeframes of
that instrument rather than re-read per sleeve.

---

## Acceptance tests named by the specification

Copied from Section 11. These become scenarios in `specs/` and checklist items in
`tasks.md`, each attached to the stage that created the behaviour.

1. **Warm-up.** Assert no position (state ≠ FLAT) exists before bar index 119 on any of
   the 60 combinations.
2. **Determinism.** Identical input bar series → identical signals, fills and state
   transitions across repeated runs.
3. **State legality.** Assert every observed transition appears in the Section 3 state
   table; any `LONG→SHORT` or `SHORT→LONG` without an intervening `FLAT` bar is a failure.
4. **Boundary.** `C_t = BB+_t` is **not** a breakout (Eq. 16 requires strict `>`);
   `BW_t = Q_t` **is** a squeeze (Eq. 13 uses `<=`). Both need an explicit unit test with
   an exact-equality fixture. Also assert the Eq. (11) identity `BW_t = 4·s_t / BB0_t` to
   floating-point tolerance.
5. **Cost accounting.** Total realized cost equals turnover × unit cost per Eq. (27), to
   floating-point tolerance (e.g. 1e-8 in return units).
6. **Replay (toy series), two parts.**
   - *Crossing logic in isolation:* a 5-bar toy series with Close at
     `[Upper−0.0002, Upper−0.0001, Upper+0.0001, Upper+0.0003, Middle−0.0001]` against a
     constant Upper/Middle. Long entry must fire **exactly at bar 3** and long exit
     **exactly at bar 5**, bar-for-bar.
   - *Full warm-up chain:* a separate ≥120-bar synthetic series (flat → contracting →
     breaking out) verifying the first legal signal lands no earlier than bar 119 and that
     the squeeze/percentile logic activates correctly.

The ten engineering tests from the brief's Stage 13 (look-ahead injection, sizing round
trip, gap-fill correctness, level provenance, immutability, absent-mechanism assertions,
portfolio constraint, feature-tier cross-check, schema, degenerate inputs) are additional
and are the developer's obligation, not the specification's.

## Diagnostics named by the specification

Contractual, from Section 10 — deliverables, not optional extras.

- **Binding rate per exit condition**, per combination: % of exits by (a) middle-band
  signal exit, (b) protective stop, (c) time stop. A condition binding on <10% of exits is
  reported as such. The 5m intrabar-ambiguity fraction is reported separately here.
- **Look-ahead assertion**, automated and run pre-delivery: no predicate at signal bar `t`
  (row `i`) references row `i+1` or later, and no fill occurs at or before the signal bar's
  own close.
- **Signals fired vs. signals traded**, per combination, with the ratio. Makes visible the
  gap between the population the null is stated over (all `S(t)=1`, ungated) and the
  population the backtest earns on (those that also had `state_t = FLAT`).
- **Fixed-horizon signal test**: mean and standard error of `R(t,h)` per Eq. (5) with `T`
  replaced by fixed `h ∈ {5, 20, 100}` bars, over all ungated `S(t)=1` events. Isolates the
  entry signal's edge from the exit machinery. Reported **alongside** the realized-trade
  result, never instead of it. A system passing the primary test but failing this one is
  carried by its exits.
- **Turnover and cost drag per year**, per combination.
- **Time in market, trade count, holding-period distribution** (median, p90, max bars).
- **Benchmark**: conditioned random-entry control — hold each combination's realized entry
  instants and holding lengths fixed, randomize **only** the long/short direction, 1,000
  Monte Carlo draws from a seeded `numpy.random.default_rng(seed)`. Compare realized
  directional Sharpe to the resulting null distribution. Per combination. Buy-and-hold is
  **not** an acceptable substitute for a directional, event-triggered system.

Note the determinism coupling: the Monte Carlo must draw from a seeded generator instance,
not bare `numpy.random` global state, or Acceptance Test #2 cannot pass across separate
kernel runs.

---

## Gaps found

Each becomes an item in `escalation-register.md`. **Not resolved here.** Items marked
*resolved by originator* were put to the originator during this intake and answered; the
answer and its date are recorded in the register, and the reasoning is not re-opened.

| # | Gap | Where the specification is silent | Register ID |
|---|---|---|---|
| 1 | Which bar's ATR14 sets the stop distance and position size — signal bar `t` or fill bar `t+1`. Eq. (20)/(23) say "the entry bar"; the Section 12 pseudocode sets `entry_i = i+1`. Reading ATR at the fill bar is look-ahead. | Section 3 Eq. (20), Section 5 Eq. (23), Section 12 | ESC-01 — *resolved by originator: signal bar `t`* |
| 2 | The definition of "Equity" in the sizing rule and the portfolio cap: constant-notional or fixed-fractional, per-sleeve or shared. | Section 5 | ESC-02 — *resolved by originator: shared, fixed-fractional* |
| 3 | Remedy when the **20:1 leverage cap** binds: reduce the position to the cap, or skip and log. The 5% portfolio cap's remedy *is* stated (skip and log); the leverage cap's is not. | Section 5 | ESC-03 — OPEN, non-blocking |
| 4 | Cross-timeframe concurrency on the same instrument. Section 5 says "at most one open position per instrument" but the study runs 5 timeframes over the same 12 instruments, and the state machine's mutual exclusion is per combination. | Section 5 | ESC-04 — *resolved by originator: suppressed across timeframes* |
| 5 | Tie-break when two sleeves on the same instrument produce entry fills at the same timestamp — arises **only because** ESC-04 was resolved as "suppressed". The specification could not have anticipated it. Determinism (Acceptance Test #2) requires a total order. | Consequence of ESC-04 | ESC-05 — OPEN, non-blocking, provisional choice made |
| 6 | Multiple-comparison design: the specification offers two and requires one be chosen before OOS results are seen, without choosing. | Section 9 | ESC-06 — *resolved by originator: Bonferroni, α ≈ 0.00083* |
| 7 | Whether the empirical half-spread uses the **mean** or the **median** of `(ask_close − bid_close)`. Section 6 says "the realized mean or median", offering both without selecting. Materially different on a right-skewed spread distribution. | Section 6 | ESC-07 — OPEN, non-blocking, provisional choice made |
| 8 | The **numeric** slippage assumption. Section 6 fixes its form ("a fraction of a pip, order-of-magnitude bounded by the bar's `high − low`") but names no value, and the specification itself flags this as the term carrying the uncertainty on fine timeframes. | Section 6 | ESC-08 — OPEN, non-blocking, provisional choice made |
| 9 | Equity-curve **sampling grid** for drawdown-based metrics across five timeframes. Not a specification question in form, but MDD, MAR and every drawdown-normalised ratio are incomparable across combinations without one, and comparing combinations is the point. | Not addressed | ESC-09 — OPEN, non-blocking, provisional choice made |

**Deliberately NOT recorded as gaps** — the specification settles these, and reopening
them would be re-deciding what is already decided:

- The entry fill archetype. Section 4 states Case A explicitly.
- The stop's gap-fill convention. Eq. (21).
- The 5m intrabar precedence convention. Section 3, stated.
- The portfolio-cap remedy. "Skipped and logged, not queued."
- Exit precedence between signal exit and time stop. Signal exit first.
- Reversal. Forbidden, ≥1 flat bar.
- Percentile interpolation, stdev convention, ATR smoothing. AR #15, #2, Eq. (15).
- The absence of a per-currency-factor sub-cap. Explicitly declined, not overlooked.
- The absence of a take-profit. There is none; the middle-band exit is a **conditional
  exit at bar close**, not a profit barrier, and must not be modelled as one.
