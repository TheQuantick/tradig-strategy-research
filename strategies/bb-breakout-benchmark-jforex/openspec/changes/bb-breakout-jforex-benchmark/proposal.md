## Why

The Bollinger squeeze-breakout idea has no platform-native baseline. Every result so far comes from research code, so there is no number that says what the strategy does when a real execution engine charges the spread and fills on a tick rather than on a bar close. This change delivers the smallest JForex strategy that can produce that baseline, so later work has something to be measured against.

The rules are fixed and fully disambiguated in `docs/directive.md`. That document is the authority for the economic content of the model; this change is only about implementing it.

## What Changes

- Add a single JForex `IStrategy` class, in Java, that implements the squeeze-breakout rules for one instrument and one timeframe per run, parameterised via `@Configurable` fields.
- Implement the signal chain: Bollinger Bands (SMA 20, 2 population sigma) and ATR 14 on `OfferSide.BID` with `Filter.WEEKENDS`, normalized bandwidth `(upper - lower) / middle`, the 20-bar squeeze minimum evaluated at `t-1`, and the open/close band-cross test against the bands at `t-1`.
- Implement execution: market entry filled at the open of bar `t+1`, an attached stop loss at `2 x ATR[t-1]` from the actual fill price, and a middle-band exit evaluated only at bar close.
- Implement sizing: 0.5% of live equity risked at the stop, with the quote-to-account currency conversion that USDJPY requires, floored to the 1,000-unit JForex lot step, and a skip-and-log path when the floored size is zero.
- Implement the state rules: one position at a time, entries ignored while a position is open, no same-bar reversal.
- Implement a 120-bar warm-up gate before any position may open.
- Emit one per-run diagnostic summary plus the run assertions from the directive, so a wrong currency conversion or a margin-truncated order fails loudly instead of silently changing the strategy.
- Deliver the benchmark as 15 manually driven Strategy Tester runs (3 instruments x 5 timeframes) collated into a single results table.

Non-goals, taken directly from the directive: no live trading, no scalability work, no multi-instrument or multi-timeframe coordination inside one run, no standalone module running against the JForex API, and no parameter optimisation or walk-forward analysis.

## Capabilities

### New Capabilities
- `squeeze-breakout-signal`: indicator computation, normalized bandwidth, the squeeze pre-condition, the long and short band-cross entry tests, the middle-band exit test, and the warm-up gate. Produces signals and nothing else.
- `position-execution`: order submission and fill semantics, position sizing including currency conversion and lot-step flooring, the ATR stop loss, and the single-position and no-same-bar-reversal state rules.
- `benchmark-run-report`: the per-run diagnostic summary and the run assertions that make silent failure modes visible.

### Modified Capabilities

None. There are no existing specs in this project.

## Impact

- **New code**: one Java source file containing the `IStrategy` implementation, placed so it can be compiled by the JForex platform. No build tooling, no dependency changes, no tests outside the strategy's own printed assertions.
- **Platform**: Dukascopy JForex Strategy Tester. The account currency must be USD with 100,000 starting equity, identical for all 15 runs. Tester leverage must be set high enough that the 5m runs, which carry the largest notional, are not truncated.
- **Operator-side, not code**: the tester date range is chosen in the tester interface and must be the same for every run. The 120-bar warm-up is consumed from the front of whatever range is chosen.
- **Existing work**: none. `strategies/bb-breakout-standard` is separate research and is not a dependency; its results and methodology are explicitly out of scope for this benchmark.
