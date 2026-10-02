## Context

See `proposal.md` (Why) for motivation and `specs/` for the behaviour contract. The two source documents are `docs/directive.md` for the signal and `docs/turtle-position-sizing-spec.md` rev. 6 for position management. Nothing here re-decides a rule from either one.

The approach is shaped by these constraints:

- **One compiled `IStrategy` file.** The strategy runs inside the JForex platform. There is no runner, configuration file, persistence layer or external build.
- **One run is one process.** Each run covers one instrument, one host period and one mode, and the evaluation is 60 manual runs. Nothing is shared between runs.
- **Costs come from the tester.** The strategy never models spread, commission or slippage.
- **Proven TSR-3 signal code.** `strategies/bb-breakout-benchmark-jforex/src/BbSqueezeBreakout.java` is proven signal code, and its design records platform behaviour found by experiment: synthetic weekend bars and bandwidth float jitter.
- **Three stages at most, minimum implementation.** This is set by the directive.

## Goals / Non-Goals

**Goals:**

- The signal is identical to TSR-3's bar for bar, so any difference between these runs and TSR-3 comes from position management.
- Position-management arithmetic can be checked before any trade, even though there is no unit-test harness.
- Every run output can be attributed to its settings and compared with the other 59 runs without anyone re-deriving numbers.

**Non-Goals:**

- A reusable host/module split across files. The spec's abstract `TurtleManagedStrategy` is a conceptual boundary here, not a class hierarchy.
- Restart persistence of `anchorEquity`. That trap only matters for live trading.
- Any output format beyond printed lines. Results are collated from the log, as in TSR-3.

## Decisions

### One file, with the host and module separated by a method, not by a class

The strategy class contains a private `signal()` method that returns the `Signal` enum. It is the only point where the host's code meets position management. A static nested `TurtleMath` class holds the pure arithmetic: TR and Wilder N, Unit size, sizing equity and `k`, the add and stop ladder, `L(k)`, and the matched size. `TurtleMath` has no platform imports in its body. A small nested `Position` holds the open Units, `N`, `U`, `P_last`, the next add level, the skipped-level latch and the pending-close flag.

*Why:* the directive requires a single module, and JForex compiles one file. Keeping `signal()` as the only coupling point preserves the spec's host interface. That means a future host could replace it without touching the position-management code.

*Alternative considered:* the spec's abstract base class with a subclass. Rejected because it needs two compilation units and adds nothing to a single-host benchmark.

### Arithmetic verified by self-checks in `onStart`, not by JUnit

`onStart` runs `TurtleMath` against the spec §11 fixtures: tests 1-7 and 12. It stops the run, naming the failing check, before the first bar. Tests 8-11 depend on platform behaviour: no reversal, determinism, modes and parameter validation. They are verified by tester replays in the tasks.

*Why:* JUnit needs either the JForex jar on a local classpath, or a second copy of `TurtleMath` kept in sync by hand. Self-checks keep one file and one source of truth. They also run on every one of the 60 runs, so a regression cannot slip into a run.

*Trade-off:* the fixture data lives in the strategy file, and the checks cost a few milliseconds per run.

### Signal code ported verbatim from TSR-3, minus ATR

The following are copied rather than rewritten: fetching bands at `t-1` from one `bbands` call per evaluation, the bandwidth window, the squeeze test, the four cross and exit tests, the zero-volume bar guard, and the 120-bar counter. The ATR request and everything that depends on it are deleted.

*Why:* TSR-3 already hand-verified these against platform charts. It also resolved two traps:
- `onBar` delivers synthetic zero-range weekend bars despite `Filter.WEEKENDS`.
- Bandwidth reads back with about 1e-9 jitter if it is sourced from different calls.

Rewriting the code would put both fixes at risk.

### Two independent warm-up gates

The host gate counts 120 eligible host bars. The daily gate requires 150 completed daily bars at each entry. Each has its own skip reason. The 120-bar value no longer has an indicator reason. It is kept so the first eligible signal matches TSR-3's.

*Why:* the two gates measure different series, and on intraday timeframes they bind at different times. Keeping them separate makes a skip attributable to one gate.

### N fetched per entry from `IHistory`, ending before the signal bar's daily bar

At each accepted entry, the strategy requests 192 daily BID bars with `Filter.WEEKENDS`, ending at `getPreviousBarStart(Period.DAILY, bidBar.getTime())`. `TurtleMath.mergeSundays` folds each Sunday bar into the Monday after it, and the newest 150 bars are kept. N is then computed in `TurtleMath`. The result is stored in `Position` and never recomputed.

The merge is needed because `Filter.WEEKENDS` removes only the flat Saturday bar. With plain `DAILY`, the ~3h Sunday session (21:00-24:00 GMT) stays in the window as its own bar. The first Stage 1 run (EUR/USD 1h, Aug 2026) showed it: 150 bars spanned 175 calendar days, and Monday signals used a Sunday bar as the last daily bar. About 1 bar in 6 was a stub with a small TR, which biased N down and oversized Units. A merged bar keeps Monday's start time and close, and takes the high and low across both sessions. A trailing Sunday is dropped, because its Monday has not closed. A leading Monday is also dropped, because its Sunday falls outside the fetch. 192 raw bars leave headroom over the ~180 needed.

`Period.DAILY_SUNDAY_IN_MONDAY` would do the same merge, but it is deprecated in API 4.8.13, and `Period.equals` treats it as equal to `DAILY`, so the platform may silently ignore it. The merge is done in code instead, so it can be checked in `selfCheck` (`sundayMerge`).

*Why:* the spec fixes this call. Fetching per entry costs nothing at these trade counts. It also avoids keeping a rolling daily series in sync with the host's bars.

*Note:* the lookahead assertion logs the signal-bar time and the last daily bar's time together. This makes the platform's daily-candle offset visible on the first run, not after 60.

### Units are separate orders; the ratchet runs from `onMessage`

Each Unit is its own `IOrder`, labelled with the position id and the Unit index. When `ORDER_FILL_OK` arrives for an add, the handler does three things:
1. records the actual fill price as `P_last`;
2. sets the next add level;
3. calls `setStopLossPrice` on every open Unit, with the price rounded to `pipScale + 1` decimals.

A stop-out generates up to four close messages. The position is marked flat when the last Unit closes, and the per-position log is written then.

*Why:* the spec requires server-side stops on every Unit, and the ratchet depends on the actual fill, which is only known in `onMessage`.

*Alternative considered:* merging Units into one order. Rejected because JForex order merging changes the open price, and it would lose the per-Unit P&L the spec's diagnostics require.

### Precedence enforced with a pending-close flag and a new-bar guard

When `EXIT` is decided in `onBar`, a `closing` flag is set before the close orders are submitted. `onTick` returns early while `closing` is set. It also returns early on a tick whose time is at or past the end of the current host bar that has not yet been processed.

*Why:* the spec's order is stop, then EXIT, then add, but EXIT is decided in `onBar` and adds in `onTick`. JForex does not document which of the two callbacks sees the bar-closing tick first. The guard makes the order irrelevant: an add can never fire on the tick that closes a bar.

*Observed (task 2.6):* in the JForex Historical Tester, `onBar` runs before `onTick` on the bar-closing tick. EUR/USD 1h, Every tick, 2025-09-21 to 2026-09-24: `callbackOnBarFirst=6301`, `callbackOnTickFirst=0`, and the first logged case is `CALLBACK_ORDER first=ONBAR barClose=2025-09-21 22:00:00 tick=2025-09-21 22:00:00`. So an EXIT decided in `onBar` sets `closing` before `onTick` sees that tick, and the new-bar guard never had to block an add (`addsBlockedNewBar=0`). The guard stays in place because the platform does not document this order.

### Orders due while the market is closed are sent at the reopen

If a signal bar closes while the market is closed (`IDataService.isOfflineTime` at the bar close), the entry or host-EXIT close is held and sent on the first tick after the reopen. This happens when a Friday bar closes after the weekly close, as the Friday daily bar always does. The log shows `ENTRY_DEFERRED` or `EXIT_DEFERRED`, then `ORDER_SUBMITTED` or `CLOSE_SENT` with the send time, and the fill reports `fillBar=LATER`. A rejected entry or close is retried the same way on the next tradable tick, up to 3 times, so a rejection at the close boundary that the offline check misses does not lose the order. If the retries run out, the entry is abandoned, or the `closing` flag is cleared so the next EXIT tries again; the server-side stop protects the Unit meanwhile. An EXIT that arrives while the entry is still held cancels the entry.

*Why:* an order sent while the market is closed is rejected ("System offline", seen in a 1d test run). Without deferral, a Friday entry was lost. A Friday EXIT would also leave `closing` set with the close rejected, which blocked every later EXIT. The first tick after the reopen is the next available price, which is what the entry rule asks for.

### Leverage notional in USD, derived from base and quote currency

Open notional equals the sum of Units x (1 if the base is USD, otherwise the price x the quote-to-USD rate). The candidate Unit is included. This expression covers all four instruments without special-casing any of them by name.

### Drawdown anchor set on the first eligible host bar of each year

`E_anc` is set from the module's mark-to-market equity (`startingEquity` plus the account's P&L since the start) on the first eligible host bar of the run, and again on the first eligible host bar whose calendar year (GMT) differs from the anchor's. `FIXED` computes the anchor but never uses it for size.

*Why:* this is the spec's "first bar of each calendar year". The host bar is the only bar clock the strategy has in every mode.

### `z` is the host trade's move; P&L is net of commission; spread cost is estimated

`z` for a position is Unit 1's price move from its fill to its exit, in units of the position's frozen N: `z = dir x (exit1 - fill1) / N`. It is a property of the host trade, not of the sizing or the pyramid, so the same trade has the same `z` in R0, R1 and R2. That is what hypothesis (A)'s `Cov(N, z)` needs.

Position and per-Unit P&L are net of commission. A Unit's gross P&L is computed as the tester report computes it: amount x (close - open), with the open price as the platform left it after overnight interest, converted to USD at the close price for a USD-base pair. `getProfitLossInAccountCurrency` was not used because it differed from the report by up to 0.33 per order (run F: 89 of 159 orders, -3.89 in total). With the report's formula every order matches the report, and net P&L matches the equity change to within 0.04 of commission rounding. Total costs are commission plus an estimated spread: ask minus bid at order submission, times the Unit size, converted to USD. The spread paid is implicit in the fills, so it cannot be read back exactly.

Max drawdown is measured on the module's mark-to-market equity, sampled on every counted host bar and on every position close.

*Why:* the spec defines `z` as "P&L in N units" without saying which fill it is measured from; with several Units the choice changes `Cov(N, z)`. Measuring from Unit 1 keeps (A) a statement about the host's trades.

## Risks / Trade-offs

- **[Stop set on an order that has already closed]** `onUnitFilled` calls `setStopLossPrice` before it writes the `FILL` line. If the order is already closed when its fill message is handled, the call throws "Order state immutable", the `FILL` line is lost, and the handler stops there. The ratchet loop has the same exposure. Seen only in a test run whose entries were stopped out on the fill tick (a since-removed `rejectTest` switch, 2026-09-27); in normal runs it needs an order to close before its own fill message is processed. → Left as is (known issue). Fix if it ever appears in a real run: write the log line first, set the stop only on `FILLED` orders, and catch the exception.
- **[The Historical Tester does not enforce its leverage setting]** A FIXED run with 800,000 units filled at a 1:10 setting (about 19x notional). The module's 20x cap is the only leverage limit in these runs.
- **[Short timeframes barely use the Turtle machinery]** On 5m and 15m, the host's middle-band exit is a few pips away, while the first add is about 32 pips away on EURUSD and the stop about 130 pips. So FULL will be almost identical to UNITS_ONLY, and the 2% initial-stop risk is nominal. → This is expected per spec §4. The binding-rate diagnostics measure it per timeframe, and it should be read as the result, not as a bug.
- **[Hypothesis (B) is only testable where trade counts are lowest]** Adds realistically happen on 4h and 1d, which also have the fewest trades. → Report the `insufficient data` flag and treat those cells as unmeasured, not negative.
- **[The cost confound against TSR-3 is out of scope but real]** Daily-N Units are 4-5 times smaller than TSR-3's 5m positions, so commissions fall by about the same factor. → Not measured: R0/R1/R2 all use daily-N-scale sizes, so the comparison within this change is unaffected. Recorded so nobody reads a 5m improvement as a Turtle effect when comparing informally against TSR-3.
- **[Tester leverage truncates orders]** If the tester account's leverage is below the module's 20x cap, the platform can cut an order the module accepted, and the run silently becomes a different strategy. → Set tester leverage above 20x before the runs. The full-fill assertion fails the run if this still happens.
- **[Daily history before the test start]** The daily warm-up needs about 7 months of daily BID data before the first host bar. If the tester does not load it, early signals are skipped as `WARMUP_DAILY`. → The skip is logged by reason. The first run of each instrument shows whether the history is available.
- **[60 manual runs with an R1 → R0 dependency]** A mistyped `fixedUnits`, the wrong instrument, or a shifted date range invalidates a cell without any error. TSR-3 had all three. → The run header is written first. The R0 value is printed in a form ready to paste. The observed date range is in the header, so collation can reject mismatches.
- **[Multiple comparisons]** 20 instrument x timeframe cells give about 1 spurious "edge" at 5%. → Record m = 20 with the results. Apply the Bonferroni or consistency rule from spec §9 before any finding is promoted.
- **[Bandwidth float jitter]** This is inherited from TSR-3. It is harmless only while the 20 window values come from one call. → Keep the ported fetch intact.
- **[Holiday short sessions remain in N's window]** The Sunday merge removes the weekly stub bar, but holiday sessions stay in the window as their own bars, for example 2024-12-25 (range 15 pips) and 2025-01-01 (11.5 pips) on EUR/USD. Their small TR pulls N down in the same way the Sunday bars did, though only a few days a year. → Not changed: whether to merge or drop them is a spec decision (see Open Questions). The window can be inspected with `dumpDailyWindow`.
- **[On 1d the Sunday session is a host signal bar]** `Filter.WEEKENDS` removes only the flat Saturday bar, so on a 1d host the Sunday stub has volume and is evaluated like any other bar. A 2025 EUR/USD 1d run evaluated 312 host bars, which is about 261 weekdays plus 52 Sundays. The stub counts toward the 120-bar warm-up and sits inside the 20-bar bands and squeeze window, which makes the 1d bands tighter than a weekdays-only series would. → Kept as is: the host signal is ported unchanged from TSR-3, so parity with TSR-3 holds. The Sunday merge applies to N only. Read 1d signal counts with this in mind.

## Migration Plan

None. This is a new strategy file. TSR-3 is read, not modified.

## Open Questions

- Holiday short sessions (24-25 December, 31 December - 1 January) stay in N's daily window as separate bars. The spec says only "weekends filtered". If they should be merged into the next session or dropped, `TurtleMath.mergeSundays` is the place to extend, with a matching self-check.
- The tester date range and tester leverage are chosen in the platform UI. They must be fixed before run 1 and held constant across all 60 runs. They change no spec, approach or task, and the run header records what was actually used. The account currency (USD) is fixed by `docs/directive.md` and set in the UI. Starting equity is the strategy parameter `startingEquity` (50,000, as `docs/directive.md` fixes; the tester deposit is 50,000 and cannot be raised): the module's equity is `startingEquity` plus the account's P&L since the start, so sizing and the drawdown anchor do not depend on the tester deposit. The deposit must be at least `startingEquity`, or the run aborts. The run header records both `startingEquity` and `accountEquity`.
