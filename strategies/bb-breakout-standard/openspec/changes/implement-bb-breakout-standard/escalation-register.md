<!-- Items are raised, not resolved by the developer. A blocking item stops task generation. -->

Raised against `docs/bollinger-squeeze-breakout-fx-spec.md`
(SHA-256 `b639a820…67fdf0`). Four items were put to the originator on **2026-09-09**
during intake and answered; they appear under **Resolved** with the answer recorded. The
remainder stand OPEN with a provisional choice made so the pipeline can be built —
provisional choices are not decisions, and each one's sensitivity says what moves if the
Technical Analyst answers differently.

**No item is OPEN and blocking.** `tasks.md` may be generated.

## Open

| ID | Question | Provisional choice | Sensitivity | Blocking | Status |
|---|---|---|---|---|---|
| ESC-03 | Remedy when the **20:1 leverage cap** binds pre-trade: reduce the position to the cap, or skip the entry and log it? The 5% portfolio cap's remedy *is* stated ("skipped and logged, not queued"); the leverage cap's is not. | **Skip and log**, by analogy with the portfolio cap, flagged in the trade log with a distinct reason so leverage-skips and portfolio-skips are separable. | Different trade populations. Expected to be near-zero here: at `r_target` = 0.5% and a 2×ATR stop, notional is roughly `0.25 × Equity / (ATR/price)`, so 20:1 binds only where ATR is under ~1.25% of price for a single position — plausible on 1D but rare. Report the binding count; if it is zero, the choice is moot and should be reported as moot rather than as agreement. | no | OPEN |
| ESC-05 | Tie-break when two sleeves on the **same instrument** produce entry fills at the same timestamp, now that cross-timeframe concurrency is suppressed (ESC-04). Which sleeve gets the position? | Order candidate entries by fill timestamp ascending; on exact ties, **coarser timeframe first** (1D → 4H → 1H → 15m → 5m), then instrument alphabetically. Gives a total order, so the merge is deterministic. | Determinism (Acceptance Test #2) requires *some* total order, so the existence of a rule is not optional — only its direction is. Coarser-first systematically hands contested entries to the lower-turnover, lower-cost sleeve. The opposite rule would bias toward 5m, where costs are largest. Ties are exact-timestamp collisions and should be rare above 5m; report the count. | no | OPEN |
| ESC-07 | Empirical half-spread: the **mean** or the **median** of bar-level `(ask_close − bid_close)`? Section 6 says "the realized mean or median half-spread", offering both without choosing. | **Median.** | FX spread distributions are right-skewed — rollover, news and Sunday-open bars carry spreads many multiples of the mode. The mean is pulled up by exactly the bars the strategy rarely trades on; the median describes the typical fill better. Direction of the error: median gives the *lower* cost, so it is the less conservative choice, which is why it should be confirmed rather than assumed. Report both and the ratio per combination, so the sensitivity is visible without a re-run. | no | OPEN |
| ESC-08 | The **numeric** slippage assumption. Section 6 fixes its form ("a fraction of a pip, order-of-magnitude bounded by the bar's own `high − low` around the fill") and confirms it is assumed rather than measured, but names no value. | **0.2 pip per side**, uniform across all 12 instruments, using the correct pip size per instrument (0.0001 majors and crosses, **0.01** for the five JPY-quoted pairs). Stated explicitly in the results as assumed, never buried. | The specification itself flags this as the term carrying the uncertainty when `C/σ(T)` lands near the first-order threshold on 5m/15m. At 5m the assumed slippage is plausibly comparable to the measured half-spread, so it can move a combination between the first-order and second-order cost regimes on its own. Deliver a sensitivity sweep over {0.0, 0.1, 0.2, 0.5} pip alongside the headline result so the Analyst can see the threshold crossing without a re-run. | no | OPEN |
| ESC-09 | The common **equity sampling grid** for drawdown-based metrics across five timeframes. Not a specification question in form, but MDD, MAR and every drawdown-normalised ratio are incomparable across combinations without one. | **Daily** marking, on the `CME_FX` session grid, for every combination regardless of its signal timeframe. | Maximum drawdown can only see troughs present in the sampled series, so a coarser grid systematically understates it and inflates any drawdown-normalised ratio. Marking daily understates the true intraday drawdown of the 5m and 15m sleeves — but it understates it *identically* across all 60, which is what makes them comparable. A finer common grid (5m) would be more faithful and roughly 288× more equity points; it is affordable and is the alternative worth confirming. | no | OPEN |
| ESC-10 | **Starting portfolio equity.** Section 5 states sizing and the aggregate cap as percentages of equity but names no absolute starting figure — needed to produce a concrete `$`-denominated trade log and equity curve, not just relative returns. | **100,000 USD.** | Every fixed-fractional relative metric (return %, Sharpe, MDD as a fraction of equity) is invariant to this choice by construction — doubling it doubles every `$` figure and changes nothing else. Chosen only so `equity_at_entry`/`notional_account_ccy`/P&L columns are non-degenerate `$` numbers; report it plainly wherever absolute P&L is shown, and re-running at a different starting equity should reproduce every relative metric identically as a sanity check. | no | OPEN |
| ESC-11 | **Basis for Stage 8's running-equity feedback loop: gross or net-of-cost P&L?** ESC-02 says Pass 2's shared equity is "marked to running mark-to-market," but Stage 9's empirical cost model (spread/commission/slippage) is not computed until after Stage 8 completes — Stage 8 cannot use a net figure that does not exist yet when it needs to decide the *next* entry's size. | **Gross** (price-return only, pre-cost) P&L updates the Stage 8 equity path used for resizing and for the aggregate-risk-cap test. Stage 9 computes its own net-of-cost equity curve from the same accepted-trade set afterward, for performance reporting — `PortfolioResult.equity_curve` is a sizing-feedback curve, not a performance curve, and must never be presented as one. | Cost drag per trade (order of a pip round trip) is small relative to the 0.5% per-trade risk unit almost everywhere, so the gross and net equity paths should track closely — except on the highest-turnover 5m/15m sleeves, where Section 6's own `C/σ(T)` framing already flags cost as potentially first-order. Report the two paths' divergence there as a diagnostic rather than assuming it away. | no | OPEN |
| ESC-12 | **Same-timestamp tie between a cross-timeframe EXIT and a competing ENTRY on the instrument it just freed.** ESC-04/05 fix the tie-break *among entries*, and the spec's own scenario says the instrument "becomes available" on exit, but is silent on whether a same-instant competing entry sees the slot as free yet. | An EXIT is ordered strictly before any ENTRY at an identical fill timestamp in the Stage 8 merge, so a same-instant competing entry sees the instrument as free — the position genuinely is flat as of that fill instant. | The alternative (entries win ties against a same-instant exit) would hold a slot hostage for one extra instant with nothing economically open, which the "flat means available" reading does not support. Stage 7's own one-flat-bar rule is unaffected — that is a *different* rule, scoped to one sleeve reopening the same instrument, not restated here across sleeves. Report the count of same-instant exit/entry collisions this resolves, alongside the ESC-05 tie count. | no | OPEN |
| ESC-13 | **Per-combination equity-curve basis for Stage 9's IS/OOS performance metrics.** Section 9.2 asks for CAGR/vol/Sharpe/Sortino/MDD/MAR/log-R2/K-ratio "per combination", but Stage 8's sizing is one shared, fixed-fractional portfolio equity (ESC-02) -- a single combination's own trades are not a self-contained compounding system, since their size already depends on every other combination's realised P&L. Not a strategy question the specification could have answered; a reporting-convention question this implementation must still pin. | Each combination's own equity curve compounds *only* that combination's own realised net P&L independently, starting from the same `initial_equity_account_ccy` Stage 8 used -- the standard convention for comparing sleeves "on equal footing" (analogous to a per-strategy Sharpe reported inside a shared-capital fund). Trade counts/win rates still reflect the real, portfolio-gated population: a combination whose entries were frequently skipped by the aggregate-risk cap shows fewer trades here, correctly. | This curve is a comparison tool, not a claim about what a combination would have earned trading alone; Stage 8's own shared `PortfolioResult.equity_curve` (gross, ESC-11) remains the only true portfolio-level performance record, and the notebook must not present the two as interchangeable. Implemented in `metrics.py`'s module docstring and `equity_curve`/`annualised_return_stats`. | no | OPEN |
| ESC-14 | **Do zero-unit trades count in Stage 9's `trade_count`/win-rate/profit-factor statistics?** Discovered running the full 60-combination universe, not anticipated when Eq. (23)'s floor-rounding was specified: once shared portfolio equity (ESC-02) has drawn down far enough -- observed on this real data, where the strategy nets a broad loss across the shared 60-sleeve pool and equity compounds down to a few cents by the end of the window -- a signal's risk budget can floor to *zero* whole base-currency units. That candidate still passes through the real state machine (a real FLAT -> LONG/SHORT -> FLAT cycle, occupying a real holding period and swallowing other events exactly as any other trade would) but carries zero notional and exactly zero P&L. | **Counted.** Section 3's state table has no "too small to matter" exception, so a zero-unit trade is a trade in the state machine's own terms and stays in `trade_count`/`win_rate`'s denominator; `diagnostics.combination_diagnostics` reports `zero_notional_trade_fraction` per combination/period so a reader is never misled into thinking every counted trade carried real exposure. | On the real universe this fraction is large late in the window on several combinations (system-wide, roughly 91% of all trades across all 60 sleeves have zero size) -- a direct, correctly-implemented consequence of running a broadly negative-edge strategy on one shared, compounding equity pool across 60 simultaneous sleeves, not a defect in any single stage. Excluding zero-unit trades from `trade_count` would shrink reported counts (and could flip some combinations across the 30-trade INSUFFICIENT_DATA threshold) and slightly change win rate; this is exactly the kind of definitional choice the Analyst should confirm rather than have silently decided. Also worth relaying: this result plausibly means the pre-registration's per-combination accept/reject scoring is not very informative for whichever combinations' trades postdate the equity collapse, since risk sizing has become economically meaningless there regardless of how the zero-unit question is answered. | no | OPEN |

## Additional items

No further gaps were found in `model-spec-intake.md` beyond those tabled above and under
Resolved.

Explicitly checked and **not** raised, because the specification settles them — recording
this so a later reader can see they were examined rather than missed:

- **Entry fill archetype (brief Stage 4.1).** Settled: **Case A**, market order at the
  next bar's open, stated in Section 4's execution-semantics table. The entry predicate is
  a *close* beyond the band (Eqs. 16–17), not a resting order at the band edge, so no
  trigger level exists, the Case-B level-provenance question does not arise for entries,
  and the entry can never occur intrabar on the signal bar. Nothing to escalate.
- **Stop gap-fill convention.** Eq. (21), stated: the worse of level and open.
- **5m intrabar precedence.** Section 3, stated: the stop is assumed to have triggered
  first, and the trade is flagged.
- **Portfolio-cap remedy.** Section 5, stated: skipped and logged, never queued.
- **Exit precedence.** Section 3, stated: signal exit is checked first and takes
  precedence over a coincident time stop.
- **Absence of a take-profit.** There is none. The middle-band exit is a conditional exit
  evaluated at bar close and filled at the next open — not a profit barrier, and it must
  not be implemented as one.

## Resolved

Never deleted. Each item records the answer, who gave it, and when.

| ID | Question | Resolution | Resolved by | Date |
|---|---|---|---|---|
| ESC-01 | Which bar's indicator value sets the distance and the position size? Eq. (20) and Eq. (23) both read `ATR_{t_e}` at "the entry bar", while the Section 12 pseudocode sets `entry_i = i + 1` — the fill bar. The fill bar's high/low/close have not happened when the order fills at that bar's open. | **The signal bar `t`** — the last fully closed bar before the fill. `ATR_t` sets the stop distance, and `FX_quote→USD` is read at bar `t` on the same basis. The pseudocode's `entry_i` remains the *fill* row index for P&L accounting; it is not the ATR read index. | Originator | 2026-09-09 |
| ESC-02 | "Equity" in the sizing rule and in the 5% portfolio cap: constant-notional or fixed-fractional? Per combination or shared? | **One shared portfolio equity across all 60 sleeves, fixed-fractional** — marked to running mark-to-market and compounding. | Originator | 2026-09-09 |
| ESC-04 | Cross-timeframe concurrency on the same instrument. Section 5 says "at most one open position per instrument", but the study runs 5 timeframes over the same 12 instruments and the state machine's mutual exclusion is per combination. | **Suppressed.** At most one open position per **instrument** across all five timeframes. A second sleeve's entry is skipped and logged while another timeframe holds that instrument. | Originator | 2026-09-09 |
| ESC-06 | Multiple-comparison design. Section 9 offers two and requires one be chosen before OOS results are seen, without choosing. | **Bonferroni-style correction**, Eq. (28): every combination is scored against `α = 0.05 / 60 ≈ 0.00083`. No pre-designated confirmatory combination. | Originator | 2026-09-09 |

### Consequences of the resolved items, recorded because they are architectural

These are not new questions. They are what the four answers above commit the
implementation to, written down here so the design is traceable to a decision rather than
to a preference.

**ESC-01 → no look-ahead in the sizing chain.** Every input to the stop level and the
position size comes from a bar that has closed before the order is sent. Acceptance test
7 (look-ahead injection) and the Section 10 look-ahead assertion both bite here.

**ESC-02 + ESC-04 → the 60 combinations are coupled twice over, and Stage 8 is
mandatory.** Neither coupling was present in the specification as written; both follow
from the answers.

- *Shared fixed-fractional equity* creates a feedback loop: a skipped trade changes
  subsequent equity → changes subsequent position sizes → changes which later entries
  breach the 5% cap. Pass 2 must therefore **recompute sizes as it walks** the merged
  chronological stream, not reuse Pass 1's candidate sizes.
- *Cross-timeframe suppression* means a sleeve's own gated state machine (Stage 7) no
  longer determines what it trades — Pass 2 can veto an entry the sleeve considered legal.
  Per-combination results are therefore **not** standalone and must never be presented as
  if the sleeves had been run independently.
- Together they force the tie-break rule that ESC-05 raises.

**ESC-04 additionally weakens the Bonferroni family-size argument, and this must be
stated in the notebook rather than left implicit.** Bonferroni at `m = 60` treats the
combinations as 60 tests; suppression makes them share a single per-instrument position
slot, so they are neither independent nor exchangeable. The correction remains valid as a
conservative bound — Bonferroni does not require independence — but the effective number
of independent tests is below 60, so the procedure is more conservative than the nominal
family-wise rate suggests. Report it as pre-registered; do not adjust `m` after the fact.

**ESC-06 → an accept/reject bar that interacts with the power statement.** At
`α ≈ 0.00083` against `SE(SR) ≈ 0.52` on a 3.67-year OOS window, a pass is a high bar.
That is a property of the pre-registration, to be reported plainly alongside the results —
not a reason to revisit the choice after seeing them. The specification's own power
statement already says the window can falsify an implausibly large claimed Sharpe but
cannot confirm a modest one; Bonferroni sharpens that asymmetry.

**ESC-02 → on the real universe, shared fixed-fractional equity across 60 correlated
sleeves produces portfolio ruin within about ten weeks of the IS start, not a decade-long
erosion.** Running Stage 9 end to end (`metrics.run`, `2026-09-18`) shows Stage 8's shared
equity curve fall below $100 (from a $100,000 start) by **2015-03-17** and below $0.04 by
late March 2015 — roughly ten weeks into the eight-year IS window — where it then sits,
essentially dead, for the entire remaining ~11.4 years including the whole 2023-2026 OOS
window. This is not a single mispriced trade; it is many ordinary-sized losses across
simultaneously-open sleeves compounding on one shared, fixed-fractional pool faster than any
per-instrument view would suggest. Consequence for the accept/reject table (ESC-14's own
`zero_notional_trade_fraction` diagnostic is what surfaces it): on the real run, only **2 of
60** combinations have a non-degenerate (non-flat) OOS equity curve at all, because
almost every OOS-period signal's Eq. (23) risk budget has floored to zero units by then, so
the other 58 report no computable OOS Sharpe. **The accept/reject verdict table is not
sixty independent reads of the hypothesis on this real data — it is at most two**, and
whoever reviews the results needs to see that before trusting any single row of it. This is
not a defect in the implementation of ESC-02 as specified; it is what the specified design
does when handed a strategy whose realised edge across the shared pool is this negative.
Worth relaying to the originator as a finding, not merely logging it here.
