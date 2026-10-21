## Purpose

Defines the native JForex strategy that implements the same model on any of the four timeframes, and the parity checks against the Python pipeline. These checks show that the research results come from the specified rules and not from how one platform happens to implement them.

## ADDED Requirements

### Requirement: Native single-file strategy

There SHALL be one Java source file, `strategies/bb-mean-reversion/java/src/BbMeanReversionAdx.java`, that implements the model without other strategy files. It SHALL be native:

- `onBar` on the configured period drives signals, target updates and E4;
- stops are server-side stop-loss orders, and targets are take-profit orders;
- bands, ADX and ATR come from feed-based `IIndicators` calls (`bbands`, `adx`, `atr`) anchored at the bar time, in the style of `strategies/MW-patterns-forex/java/jforex/MwStudy3Native.java`, with bar `t` as the last element and `t-1` the element before it;
- ADX and ATR are requested over about 1,000 values and the last one is taken;
- `C[t-1]`, `LB[t-1]` and `UB[t-1]` come from the same feed calls.

The strategy SHALL keep no candle arrays of its own. At start it SHALL subscribe its instrument and only the one conversion pair it needs (USDJPY, GBPUSD, USDCAD or USDCHF; none for a USD-quoted pair).

#### Scenario: Compiles alone
- **WHEN** `java/src/BbMeanReversionAdx.java` is compiled against the JForex jars with no other strategy sources
- **THEN** it compiles

#### Scenario: Manual run
- **WHEN** the same file is loaded in the JForex Historical Tester
- **THEN** it runs without code changes and logs the same events as a headless run over the same period

### Requirement: Parameters and logs

The strategy SHALL expose `@Configurable` parameters: `period` (one of `FIVE_MINS`, `FIFTEEN_MINS`, `ONE_HOUR`, `FOUR_HOURS`), `adxFilterOn` (true = run F, false = run U), and the frozen values of spec Section 9 as defaults. Through `context.getConsole()` it SHALL log, in this order:

1. a run header: strategy, parameters, instrument, period, dates, starting equity;
2. every bar used (time and bid OHLC);
3. every signal with its inputs;
4. every fill, every target-level update, every skip and every exit reason;
5. a final `RUN_SUMMARY`.

#### Scenario: Complete run
- **WHEN** a headless run finishes
- **THEN** the log starts with the run header and ends with `RUN_SUMMARY`

### Requirement: Order handling

Each position SHALL be two orders, half A and half B, with amounts in millions of base currency (a half of 128,000 units is 0.128). Both SHALL carry the same server-side stop loss, set at the fill ∓ 1.5 ATR and never moved. Each order's take-profit SHALL be set at entry and moved at every close with `setTakeProfitPrice` to the new band. If the new level is already beyond the current price, the order SHALL be closed at market instead. Stop-loss and take-profit prices SHALL be rounded to the instrument's precision, and every rejected price SHALL be logged with its reason.

#### Scenario: Target moved at the close
- **WHEN** a bar closes with half B open on a long
- **THEN** half B's take-profit equals that bar's `UB`, rounded to the instrument's precision

#### Scenario: Level already crossed
- **WHEN** a long's new middle band is below the current bid
- **THEN** half A is closed at market and the event is logged

#### Scenario: Stop unchanged after half A
- **WHEN** half A closes at its target
- **THEN** half B's stop-loss price is unchanged

### Requirement: Headless runs

The strategy SHALL run through `strategies/bb-mean-reversion/java/tester/`, a copy of `strategies/donchian-breakout-turtles/java/tester/`, in every-tick mode. The original tooling SHALL NOT be modified. A run SHALL count as complete only if `RUN_SUMMARY` is printed.

#### Scenario: Missing summary
- **WHEN** a run ends without `RUN_SUMMARY`
- **THEN** it is treated as failed and its results are not compared

### Requirement: Bar grid for validation

On 5m, 15m and 1h, the JForex runs SHALL be compared directly with the Python run on the `data/raw` bars, because both use the same grid. On 4h, the Python pipeline SHALL run in a JForex-grid mode for validation only: 4h bars rebuilt from the `data/raw` 5-minute bars on 00:00 UTC boundaries. If the rebuilt bars do not match the bars JForex logs, the Python rebuild SHALL be changed to match JForex, never the reverse. Research results SHALL always use the `data/raw` grid.

#### Scenario: Grid mode is validation-only
- **WHEN** the research runs F, U and R are produced
- **THEN** they use the `data/raw` grid, and the manifest says so

### Requirement: Validation runs and parity

The validation SHALL run headless, every tick, in run F mode, sized from 50,000 USD (no compounding), on EURUSD, USDJPY and EURGBP, all inside IS. The tester deposit SHALL be 1,000,000 USD, so that margin never binds: with fixed sizes a losing account's equity falls below the margin a 20× position of 50,000 USD needs at the tester's 1:30 leverage, and the tester then rejects entries (1,474 rejections on EURUSD 5m with a 50,000 USD deposit). The deposit changes no size and no rule.

| Timeframe | Window |
|---|---|
| 1 hour, 4 hours | 2019-01-01 → 2021-12-31 |
| 15 minutes | 2020-01-01 → 2021-12-31 |
| 5 minutes | 2021-01-01 → 2021-12-31 |

That is 12 runs. Each SHALL be checked, in order:

1. **Bars:** at least 99% of logged bars equal the Python bars on all four prices to 1e-9, and every mismatch is listed.
2. **Indicators:** on matching bars, the bands within 1e-9 relative. JForex's feed ADX and ATR are seeded only a limited number of candles back, whatever count is requested (the Donchian study measured about 136–141 candles for ADX on 2026-10-20), so they cannot match the full-history values that Python uses to 1e-6. The criterion for ADX and for ATR is therefore that JForex's value at `t` equals TA-Lib's value on the same bars seeded k candles back, to 1e-9: for ADX with k from 125 to 155, for ATR with k from 100 to 150. The 12 validation runs measured k = 126–151 for ADX (126–151 on 15m, 132–147 elsewhere) and k = 100–130 for ATR (user decisions on both ranges, 2026-10-20). The gap to the full-history value is reported, and any signal divergence at an ADX near 25 or 30 is traced to it (user decision, 2026-10-20, following the Donchian study; a deviation from spec rev. 3, which asked for ADX within 1e-6 and ATR within 1e-9 relative).
3. **Signals:** the same signal bars and directions up to the first divergence. Any divergence is traced to a fill difference from point 4.
4. **Trades:** at least 95% of JForex positions match a Python position with the same entry signal bar, direction and exit reason per half. On matched positions, market fills (entries and E4 exits) are within 0.1 pip, and stop and target fills within 1.0 pip. Gross P&L per pair is within 2%.

Swaps and commission SHALL be excluded from parity and reported side by side. A failed criterion SHALL block the research results for that timeframe until it is explained in a deviations note.

#### Scenario: Parity pass
- **WHEN** all four criteria hold on the three pairs of one timeframe
- **THEN** the validation report marks that timeframe's research results as unblocked

#### Scenario: Parity fail
- **WHEN** trade parity on USDJPY 15m is 93%
- **THEN** the 15m research results stay blocked until a deviations note explains the gap

### Requirement: Stop-first bias on the 5-minute run

For the three 5-minute validation runs, the report SHALL give the share of positions where JForex (ticks) and Python (stop first on the 5-minute bar) disagree on whether the stop or a target came first, and the resulting difference in mean R. This SHALL be reported and SHALL NOT be a pass criterion.

#### Scenario: Bias reported
- **WHEN** the 5-minute validation report is written
- **THEN** it includes the disagreement share and the mean-R difference for each of the three pairs
