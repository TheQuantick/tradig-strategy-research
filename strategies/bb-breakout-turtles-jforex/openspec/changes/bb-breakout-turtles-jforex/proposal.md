## Why

The TSR-3 benchmark showed that the Bollinger squeeze-breakout loses on most trades and cuts its winners short at the middle band. The Turtle position-management rules are designed for exactly that shape: start small, add only when the market moves in the trade's favour, and cut size after losses. This change applies those rules to the same signal, so their two claims can be measured in a real execution engine: that volatility-normalised sizing reduces losses (A), and that pyramiding with a ratcheting stop increases profits (B).

`docs/directive.md` is the authority for the signal. `docs/turtle-position-sizing-spec.md` (rev. 6) is the authority for position management. This change implements them; it does not re-decide either.

## What Changes

- Add a single JForex `IStrategy` Java source file. It trades one instrument and one host timeframe per run, and the instrument and period are `@Configurable` parameters.
- Port the squeeze-breakout signal from TSR-3 unchanged: Bollinger Bands (SMA 20, 2 population sigma) on `OfferSide.BID` with `Filter.WEEKENDS`, normalized bandwidth, the 20-bar squeeze minimum at `t-1`, the open-inside / close-outside band cross, the middle-band exit, and the skipping of zero-volume bars. The signal logic is only reached through a `signal()` method that returns `ENTER_LONG`, `ENTER_SHORT`, `EXIT` or `NONE`.
- **Remove ATR-14.** It only served TSR-3's stop and size, and both now come from daily N. Warm-up becomes two independent gates. The 120-host-bar gate is kept so that eligible signals line up with TSR-3; the 150-daily-bar gate is what computing N requires.
- Implement Turtle position management as the spec describes it:
  - N: 20-period Wilder on 150 daily BID bars, frozen at entry.
  - Unit size `U`, floored to 1,000 units, with quote-to-USD conversion.
  - Adds triggered by ticks at +1/2 N, up to 4 Units.
  - A common 2N stop placed server-side on every Unit and ratcheted forward on each add fill.
  - A 20x leverage cap and annual-anchor drawdown scaling.
  - The three modes `FIXED`, `UNITS_ONLY` and `FULL`, with validation of `mode`, `riskPerN` and `fixedUnits` in `onStart`.
- Implement the pure arithmetic as a static nested `TurtleMath` class. It is checked by `onStart` self-checks that stop the run on any mismatch, instead of by JUnit. The self-checks cover the arithmetic in spec §11 tests 1-7 and 12.
- Implement the spec's diagnostics:
  - a run header;
  - per-fill and per-position logs;
  - P&L by Units at exit and the summed P&L of added Units;
  - binding rates, a skip log with reasons, and `Cov(N, z)`;
  - per-run statistics and a lookahead assertion;
  - the matched `fixedUnits` value printed in `onStop` so R0 can be configured;
  - the directive's run assertions.
- Deliver the evaluation as 60 manual Historical Tester runs: 4 instruments (EURUSD, USDJPY, GBPUSD, USDCHF) x 5 host timeframes (5m, 15m, 1h, 4h, 1d) x 3 modes. Each combination runs in the order R1, then R0, then R2.

**Non-goals:**
- Comparison against the TSR-3 benchmark. Only R0/R1/R2 are compared.
- Correlation-group, book and direction limits, and any cross-instrument risk.
- Live trading and restart persistence.
- A JUnit harness.
- A reusable host/module split into separate files.
- Scalability work and parameter optimisation.

## Capabilities

### New Capabilities
- `squeeze-breakout-signal`: indicator basis, bar eligibility, normalized bandwidth, the squeeze pre-condition, the long and short entry signals, the exit signals, and the 120-host-bar warm-up. It is exposed only as the host signal and never touches orders.
- `turtle-position-management`: N computation and freezing, the daily warm-up, Unit sizing with conversion and flooring, pyramiding, the common ratcheting stop, the leverage cap, drawdown scaling, the position state machine, precedence, and the three evaluation modes with their parameter validation.
- `run-diagnostics`: the run header, the `onStart` self-checks, per-fill and per-position logs, the aggregate diagnostics, the skip log, the lookahead assertion, the matched-size output for R0, and the run assertions.

### Modified Capabilities

None. This project has no existing specs.

## Impact

- **New code:** one Java source file compiled by the JForex platform. There is no build tooling, no dependency change, and no test code outside the strategy's own self-checks and printed assertions.
- **Docs:** `docs/directive.md` loses its ATR-14 indicator, and its warm-up section is rewritten to describe the two gates.
- **Platform:** the JForex Historical Tester in "Every tick" mode. The account currency is USD and starting equity is identical for every run. Tester leverage must be above the 20x module cap so the platform never truncates an order the module accepted. Daily BID history must reach 150 trading days before the test start. The strategy subscribes the conversion instruments it needs.
- **Operator workload:** 60 runs. R0 of each combination can only be configured after its R1 has printed `fixedUnits`. The tester date range is set in the UI and must be identical across all runs. The run header is the only record linking a result to its settings.
- **Existing work:** the TSR-3 strategy `strategies/bb-breakout-benchmark-jforex/src/BbSqueezeBreakout.java` is the source for the ported signal code. It is read, not modified.
