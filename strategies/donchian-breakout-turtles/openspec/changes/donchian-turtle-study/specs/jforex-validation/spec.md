## Purpose

Defines the native JForex strategy that implements the same model, and the parity checks against the Python pipeline. These checks show that the research results come from the specified rules and not from how one platform happens to implement them.

## ADDED Requirements

### Requirement: Native single-file strategy

There SHALL be one Java source file, `java/src/DonchianTurtle.java`, that implements the model without other strategy files. It SHALL be native:

- `onBar` drives 4h signals, E2 and shadow tracking;
- `onTick` drives adds;
- stops are server-side stop-loss orders;
- channels and ADX come from feed-based `IIndicators` calls anchored at the bar time, with inputs for `t-1` taken from the element before the last;
- ADX is requested over about 1,000 values;
- N comes from `history.getBars(instr, Period.DAILY, OfferSide.BID, Filter.WEEKENDS, 150, previousDailyBarStart, 0)` and the recursion of spec Section 3.2.

The strategy SHALL keep no candle arrays of its own. At start it SHALL subscribe its instrument and the one conversion pair it needs (USDJPY, GBPUSD, USDCAD or USDCHF; none for a USD-quoted pair). *Why:* every subscribed pair makes the tester load its ticks, and with all four pairs subscribed the first smoke run failed on throttled tick downloads (HTTP 429, 2026-10-20).

#### Scenario: Compiles alone
- **WHEN** `java/src/DonchianTurtle.java` is compiled against the JForex jars with no other strategy sources
- **THEN** it compiles

#### Scenario: Manual run
- **WHEN** the same file is loaded in the JForex Historical Tester
- **THEN** it runs without code changes and logs the same events as a headless run over the same period

### Requirement: Parameters and logs

The strategy SHALL expose `@Configurable` parameters: `filtersOn` (true = run F, false = run U), `riskPerN` (default 0.01), and the frozen values of spec Section 9 as defaults. Through `context.getConsole()` it SHALL log, in this order:

1. a run header: strategy, parameters, instrument, period, dates, starting equity;
2. every 4h bar used (time and bid OHLC);
3. every daily window's first and last bar time and N;
4. every signal with its inputs;
5. every fill, shadow event, `lastWinner` change, skip and exit reason;
6. a final `RUN_SUMMARY`.

#### Scenario: Complete run
- **WHEN** a headless run finishes
- **THEN** the log starts with the run header and ends with `RUN_SUMMARY`

### Requirement: Order handling

Amounts SHALL be sent in millions of base currency, so 64,000 units is 0.064. After every add, every Unit's stop loss SHALL be moved to the new stop, rounded to the instrument's precision. When the last Unit closes, `lastWinner` SHALL be set from the position's gross P&L.

#### Scenario: Stop moved on all Units
- **WHEN** the second add fills
- **THEN** all three Units' stop-loss prices equal the new fill − 2N (long)

### Requirement: Headless runs

The strategy SHALL run through `java/tester/run.sh` (which compiles `java/src/*.java`) in every-tick mode. The tooling copied into `java/tester/` SHALL be used as it is, and the original tooling elsewhere SHALL NOT be modified. A run SHALL count as complete only if `RUN_SUMMARY` is printed.

#### Scenario: Missing summary
- **WHEN** a run ends without `RUN_SUMMARY`
- **THEN** it is treated as failed and its results are not compared

### Requirement: Python JForex-grid mode

For validation only, the Python pipeline SHALL have a JForex-grid mode with two changes:

- 4h bars are rebuilt from the `data/raw` 5-minute bars on 00:00 UTC boundaries;
- daily bars are rebuilt to match the daily bars JForex serves with `Filter.WEEKENDS`.

If the rebuilt bars do not match the bars JForex logs, the Python rebuild SHALL be changed to match JForex, never the reverse. Research results SHALL always use the `data/raw` grid.

#### Scenario: Grid mode is validation-only
- **WHEN** the research runs F, U and R are produced
- **THEN** they use the `data/raw` grid, and the manifest says so

### Requirement: Validation runs and parity

The validation SHALL run in run F mode with a 50,000 USD deposit on EURUSD, USDJPY and EURGBP, from 2019-01-01 to 2021-12-31. It SHALL check, in order:

1. **Bars:** at least 99% of logged 4h bars equal the Python JForex-grid bars on all four prices to 1e-9, and every mismatch is listed.
2. **Indicators:** on matching bars, channels are exactly equal and N is within 1e-9 relative. JForex's feed ADX is TA-Lib's ADX seeded only about 136–141 candles back, whatever count or range is requested (measured 2026-10-20), so it cannot match the full-history ADX to 1e-6. The ADX criterion is therefore that JForex's ADX[t-1] equals TA-Lib's ADX on the same bars seeded k candles back, for some k from 130 to 150, to 1e-9. The gap to the full-history ADX that Python uses is reported, and any signal divergence at an ADX near 20 is traced to it (user decision, 2026-10-20).
3. **Signals:** the same signal bars, directions and skip/shadow/failsafe decisions, up to the first divergence. Any divergence is traced to a fill difference from point 4.
4. **Trades:** at least 95% of JForex positions match a Python position with the same entry signal bar, direction, Units at exit and exit reason. On matched positions:
   - market fills (entries and E2 exits) are within 0.1 pip;
   - stop and add fills are within 1.0 pip;
   - gross P&L per pair is within 2%.

Swaps and commission SHALL be excluded from parity and reported side by side. A failed criterion SHALL block the research results until it is explained in a deviations note. Fill gaps that come from JForex filling market orders at the next tick (entries sent from `onBar`, adds sent from `onTick` once a tick crosses the level) are kept under these tolerances and explained in that note, not by widening them (user decision, 2026-10-20).

#### Scenario: Parity pass
- **WHEN** all four criteria hold on the three pairs
- **THEN** the validation report marks the research results as unblocked

#### Scenario: Parity fail
- **WHEN** trade parity on USDJPY is 93%
- **THEN** the research results stay blocked until a deviations note explains the gap
