## Context

See `proposal.md` — Why for motivation, and `specs/` for the behaviour contract. `docs/directive.md` is the authority for the economic content of the model and is already fully disambiguated; nothing here re-decides a rule.

The constraints that shape the approach are platform constraints, not modelling ones:

- The strategy runs inside the JForex platform as a compiled `IStrategy`. It is not a standalone module driving the API from outside, so there is no place for a runner, a configuration file, or a persistence layer.
- The benchmark is 15 manually driven Strategy Tester runs (3 instruments x 5 timeframes). One process handles one instrument and one timeframe; nothing is shared between runs.
- Costs are charged by the tester. The strategy never models spread, commission or slippage.
- The directive caps the work at three stages and asks for the minimum implementation sufficient for backtesting.

## Goals / Non-Goals

**Goals:**

- One Java source file, compiled by the platform, parameterised so that the 15 runs differ only by tester settings and `@Configurable` values.
- Signal logic separable from execution logic at build time, so that a signal bug and an execution bug can be diagnosed independently.
- Every silent failure mode named in the specs surfaced by a printed assertion, not by inspection of the equity curve.

**Non-Goals:**

- No abstraction for adding instruments, timeframes, indicators or exit rules later. The directive rules out scalability work, and a benchmark that is generalised is a benchmark that is harder to audit.
- No unit test harness. The platform does not host one conveniently, and the specs' scenarios are checked instead by the run assertions plus one hand-verified signal trace during Stage 1.
- No persistence of results to disk from inside the strategy. Run output is printed and transcribed.

## Decisions

### A single class with a bar-close entry point

The whole strategy lives in one `IStrategy` implementation, with the decision logic driven from the bar-close callback for the configured instrument and period. Callbacks for other instruments or periods return immediately.

*Why:* the directive mandates a single module and minimum implementation. Splitting into collaborating classes buys nothing here — there is one instrument, one timeframe, one position, and no reuse target.

*Alternative considered:* separating signal, sizing and execution into distinct classes. Rejected as premature for a benchmark, but the code is still organised so that the signal computation is a pure function of bar history and touches no order state — that is where the seam belongs, and Stage 1 exercises it alone.

### Bands and ATR pulled per bar with an explicit shift, rather than maintained incrementally

Indicator values are requested from the platform's indicator layer for the bar being evaluated and for the bars before it, with the bandwidth history read back over the window the squeeze needs. No rolling state is maintained by hand.

*Why:* the platform's indicator layer already implements the exact conventions the specs require — 20-period SMA with population sigma, and Wilder-smoothed ATR — and re-implementing them by hand introduces a class of divergence that would be invisible until the numbers were compared against a chart. Requesting values is also what makes the `t-1` shift explicit at every call site, which is the single most error-prone part of these rules.

*Trade-off:* re-requesting indicator values every bar is wasteful. Irrelevant at 15 runs.

*Alternative considered:* maintaining bandwidth history in a ring buffer updated once per bar. Marginally cheaper, and rejected because it puts the squeeze window's alignment in hand-written index arithmetic rather than in one explicit request.

### The `t-1` convention enforced at the boundary, not at each comparison

Every indicator read used by the rules resolves to bar `t-1`, established once where the values are fetched, so the comparison sites read `upper`, `middle`, `lower` and `atr` without further shifting. Only the open and close of bar `t` are taken from the current bar.

*Why:* the recurring failure mode in these rules is mixing epochs — comparing `close[t]` against `upper[t]`, or sizing from `ATR[t]`. Resolving the epoch in one place makes that mistake structurally hard rather than a matter of care at each of six comparison sites.

### Indicators computed on the bid side with closed-market bars filtered

All indicator requests use the bid side and exclude non-trading periods.

*Why:* required by the specs. The weekend filter matters more than it looks: a zero-range synthetic bar would deflate bandwidth and manufacture exactly the squeeze this strategy is looking for, so the failure would present as extra trades rather than as an error.

### Closed-market bars are excluded from bar counting by a volume check, not by relying on the indicator filter alone

`Filter.WEEKENDS` keeps closed-market bars out of every indicator window, but it has no effect on the `onBar` callback itself: the platform still calls `onBar` once per period across a closed market, delivering a synthetic zero-range bar (open = high = low = close, no ticks) for every boundary the closure spans. A Stage 1 run over a weekend confirmed this directly — of 48 bars that passed the 120-bar warm-up count, 43 were these synthetic bars, and the gate opened on a Saturday rather than on real market activity, with indicator values frozen at their last real reading throughout.

The fix is a guard at the top of `onBar`: a bar with zero traded volume is skipped before it is counted or evaluated, so `barsSeen`, the warm-up gate, and every signal test see only bars that carry real activity — the same population the indicator filter already restricts itself to.

*Why volume rather than, say, comparing the bar's time against the filtered indicator series:* it is a single field already on `IBar`, checked once per bar with no extra platform call. The trade-off is that it is a proxy rather than a documented guarantee — the API does not state that a closed-market bar always carries zero volume, only that it carries no ticks. A subsequent run confirmed the proxy: the skip range read `2026-09-18 21:00` through `2026-09-20 20:00`, matching the standard FX weekly close exactly, with zero volume on every skipped bar and plausible nonzero volume (319 to 31,135) on every real one either side of it. If a future run ever shows a nonzero-volume bar during a known closure, this reverts to comparing bar time against `IHistory`'s filtered series directly.

### Currency conversion derived from the instrument's quote currency

The risk calculation reads the instrument's quote currency and converts to the account currency, with the identity case short-circuited. USDJPY is not special-cased by name.

*Why:* two of the three instruments quote in the account currency, so a per-instrument table would be right twice by accident and wrong once, and the wrong case would produce a size that looks plausible. Deriving the rate means the same code path is exercised on all three, and the realized-risk assertion then validates it on every stopped trade.

*Alternative considered:* hard-coding rate = 1 for EURUSD and GBPUSD and the reciprocal price for USDJPY. Shorter, and rejected because the 150x error it risks is the most expensive bug available in this change.

### Sizing computed at signal time, stop price set after the fill

Size is derived from `D` and equity at the close of the signal bar, because both are known then. The stop price is set once the fill price is known.

*Why:* this is what makes the realized-risk assertion exactly true rather than approximately true — the distance risked is `D` from the price actually paid, so slippage on entry does not leak into risk. It also means the order is submitted with its size already fixed, and only one value is deferred.

### The protective stop attached to the position; the signal exit polled at bar close

The stop is attached so the platform triggers it intrabar. The middle-band exit is evaluated only in the bar-close callback.

*Why:* required by the specs, and the asymmetry is deliberate rather than an oversight: the stop is a disaster brake that must work between bars, while the exit rule is defined on closes. Attaching the stop also means the tester, not the strategy, resolves the case where the stop and an exit signal both occur within one bar.

### Three build stages that cut along the diagnosis seam

1. **Signal only.** Indicator wiring, bandwidth, the squeeze window, the four cross tests, the warm-up gate. Output is a printed signal log and no orders. Verified by tracing a handful of logged signals against a platform chart by hand.
2. **Execution.** Order submission and fill semantics, sizing with conversion and lot-step flooring, the attached stop, the middle-band exit, and the single-position and no-reversal state rules. Verified by one run whose stopped trades are checked against the 0.500% figure.
3. **Benchmark harness.** The per-run summary and the four assertions, then the 15 runs and the collated table.

*Why this cut:* signal bugs and execution bugs have unrelated symptoms, and debugging both at once inside a tester GUI is the slowest way to do this. Stage 1 also produces the signal counts that Stage 3 needs in order to report signals-produced against positions-opened.

## Risks / Trade-offs

- **The realized-risk assertion's tolerance boundary is inclusive by intent but not exactly so in floating point.** `Math.abs(lossPct - 0.5) > 0.05` can flag a loss landing at precisely 0.550000...% as a failure, because `0.55 - 0.5` does not evaluate to exactly `0.05` in IEEE double arithmetic. Not fixed: the tolerance is a sanity check, not a precision instrument, and no real stop-out will land on that exact boundary - the two live runs behind this tolerance's calibration (19 stop-outs) sat at 0.476%-0.523%, well clear of either edge.

- **The same bar's bandwidth reads back with floating-point jitter across evaluations.** A Stage 1 run showed one bar's bandwidth differ at the ~1e-9 relative level (e.g. `0.0013889388577684669` vs `...596890653`) depending on where the requested window sat, consistent with a running-sum rolling standard deviation inside the platform's indicator implementation. This does not affect the squeeze decision — each evaluation reads all 20 window values from one `bbands` call, so the comparison is internally consistent — but it means a genuine tie could in principle flip on rounding if the values were ever sourced from different calls. → Accepted; the one-call-per-evaluation design in the "Bands and ATR pulled per bar" decision above is what keeps this from mattering, and it is recorded here so a future change touching indicator fetching re-reads this note first.

- **Tester leverage truncates the fastest timeframe.** Risk per trade is constant by construction but notional is not: the 5m positions are roughly 25x larger than the 1d ones, because size scales inversely with the stop distance. If the tester account's leverage does not accommodate that, orders are reduced or rejected on exactly the timeframe with the most trades, and the run silently becomes a different strategy. → Set tester leverage high enough before the runs, and rely on the order fill integrity assertion to fail the run if it still binds.

- **Costs are first-order at 5m and negligible at 1d.** Round-trip cost is a large fraction of one ATR on the fastest timeframe and a rounding error on the slowest. A results table compared across timeframes without this in view will read as a timeframe effect when it is a cost effect. → Report a cost-to-ATR figure alongside each cell rather than comparing returns directly.

- **The daily cells may be statistically empty.** A 20-bar bandwidth *minimum* is a strict condition, and the 120-bar warm-up consumes roughly six months from the front of the range. Single-digit trade counts on 1d are plausible. → Report trade counts prominently and treat a low-count cell as unmeasured rather than as a result.

- **Compounding is not comparable across cells.** Risk is taken against live equity, so a 5m run with hundreds of trades compounds very differently from a 1d run with a dozen. → Accepted per the directive; report per-trade statistics as well as cumulative return so the cells can be compared on something that compounding does not distort.

- **Reversals will be nearly absent.** A close beyond the lower band is necessarily also a close beyond the middle band, so every short entry arriving while long is also a long exit — and the no-same-bar-reversal rule then requires the short to find a fresh squeeze later, which it usually cannot. → Correct per the specs, and recorded here so a near-zero reversal count is read as the rule working rather than as a bug.

- **Fifteen manual runs mean fifteen chances to transcribe a number wrong.** → The per-run summary is emitted as a single machine-readable line including instrument and timeframe, so collation is copy-paste and a report cannot be attributed to the wrong cell.

- **Warm-up convergence is a judgement, not a boundary.** 120 bars puts the ATR seed's residual weight below 0.1%, but Wilder smoothing never forgets its seed entirely, so the first trades of a run are computed from an ATR that is converged rather than exact. → Accepted; the effect is far below the 0.5% risk granularity, and the alternative is discarding more of every range.

## Open Questions

- The tester date range and the tester leverage setting are chosen in the platform interface rather than by the strategy. Both must be fixed before the 15 runs begin and held constant across them, but neither changes the specs, the approach, or the task breakdown, so both can be settled at run time. The run summary records what it observed so a mismatch is detectable afterwards.
