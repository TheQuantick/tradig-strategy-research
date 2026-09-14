# exit-resolution

Stage 6. Which exit fires first, on which bar, at what price — across three barriers of two
different evaluation cadences.

## ADDED Requirements

### Requirement: Evaluate the protective stop on the 5-minute proxy series

The pipeline SHALL evaluate the protective stop against the 5-minute series of the same
instrument for every combination above 5m, locating the first 5m bar strictly after the
entry fill whose range breaches the level, and SHALL NOT restrict the stop to the
close-based cadence of the signal timeframe.

A level barrier can fire *between* close-based evaluations. Resolving it in the same pass
as the conditional exits biases results in the strategy's favour, because adverse paths get
truncated later than they really would.

#### Scenario: A stop fires between two signal-bar closes

- **WHEN** a 4H position's stop level is breached by a 5m bar in the middle of a 4H bar
- **THEN** the exit is booked at that 5m bar, not at the next 4H close or open

#### Scenario: The 5m series serves every coarser timeframe of the same instrument

- **WHEN** positions are open on the 15m, 1H, 4H and 1D sleeves of one instrument
- **THEN** all four resolve their stops against that instrument's single loaded 5m series

### Requirement: Fill stops at the worse of level and open

The pipeline SHALL price a stop exit as `min(Stop, O_u)` for a long and `max(Stop, O_u)`
for a short, where `O_u` is the open of the triggering 5m bar, and SHALL set
`gap_fill_applied` on any trade where the open was worse than the level.

Eq. (21) exists because "the stop filled at the stop price" is the single most common way a
bar-data backtest flatters itself. In FX a gap through the stop means most Sunday opens and
every fast news move.

#### Scenario: A bar gapping through the stop fills at the open

- **WHEN** a long position's triggering 5m bar opens below the stop level
- **THEN** `exit_px` equals that bar's open, `gap_fill_applied` is true, and the realised
  loss exceeds the nominal 0.5% risk budget

#### Scenario: A bar trading through the stop fills at the level

- **WHEN** a long position's triggering 5m bar opens above the stop and its low breaches it
- **THEN** `exit_px` equals the stop level and `gap_fill_applied` is false

#### Scenario: Gap-fill incidence is reported

- **WHEN** the diagnostics run
- **THEN** the fraction of stop exits with `gap_fill_applied` is reported per combination

### Requirement: Resolve first touch across barriers of differing cadence

The pipeline SHALL, per trade, locate the first 5m index at which the stop is breached, the
first signal-timeframe bar at which the middle-band exit predicate holds, and the time-stop
deadline, then compare them by timestamp at the finest available resolution and take the
earliest.

The computation is `searchsorted` to locate the window start plus one vectorised
`flatnonzero` pass per trade, keeping the stage `O(trades × log n)` rather than `O(bars)`.

#### Scenario: The earliest barrier by timestamp wins

- **WHEN** a stop breach at 09:35 and a middle-band close at 12:00 both occur within one
  holding period
- **THEN** the trade exits by `STOP` at 09:35

#### Scenario: The time stop fires when nothing else has

- **WHEN** neither the stop nor the middle-band exit has fired within 100 bars of entry
- **THEN** the position exits at the open of the next signal-timeframe bar with
  `exit_reason` of `TIME`

#### Scenario: A signal exit and a coincident time stop resolve to the signal exit

- **WHEN** the middle-band exit predicate holds on the same bar the time-stop deadline is
  reached
- **THEN** `exit_reason` is `CONDITIONAL`, per the specification's stated precedence

### Requirement: Apply the 5m intrabar precedence convention and flag it

The pipeline SHALL, on the 5m combinations only — where no finer series exists — assume the
stop triggered first whenever one 5m bar's range contains both the stop level and a
satisfied close-based exit condition, and SHALL set `intrabar_ambiguity_flag` on every
trade resolved that way.

The order of the two events inside the bar is unknowable from the data. The specification
picks the conservative reading, which books the loss rather than the friendlier close-based
exit, and requires the affected fraction to be visible rather than assumed away.

#### Scenario: An ambiguous 5m bar books the stop

- **WHEN** a 5m bar's low breaches the stop and its close is back through the middle band
- **THEN** the trade exits by `STOP` at the Eq. (21) price and
  `intrabar_ambiguity_flag` is true

#### Scenario: No coarser combination carries the ambiguity flag

- **WHEN** the trade log is filtered to timeframes above 5m
- **THEN** `intrabar_ambiguity_flag` is false on every row, because the 5m proxy resolves
  the ordering there

#### Scenario: The affected fraction is reported per combination

- **WHEN** the binding-rate diagnostic runs
- **THEN** the intrabar-ambiguity fraction is reported separately from the exit-reason
  composition, so a reader can judge how much weaker the 5m evidence is

### Requirement: Exit on the correct side of the market

The pipeline SHALL close longs at the bid and shorts at the ask, the mirror of the entry
convention.

#### Scenario: A long exit prices at the bid

- **WHEN** a long position exits for any reason
- **THEN** `exit_px` comes from the bid series at the exit timestamp

#### Scenario: A short exit prices at the ask

- **WHEN** a short position exits for any reason
- **THEN** `exit_px` comes from the ask series at the exit timestamp

### Requirement: Emit a complete trade log

The pipeline SHALL write one row per trade to Parquet under `outputs/trades/` carrying at
minimum: `instrument, timeframe, side, signal_ts, signal_bar_idx, entry_ts, entry_px,
entry_fill_archetype, entry_side_used, gap_fill_applied, size_units,
notional_account_ccy, fx_conversion_rate, fx_fallback_used, atr_signal_bar, stop_level,
take_profit_level, time_stop_deadline_idx, exit_ts, exit_px, exit_reason, exit_bar_idx,
bars_held, gross_return, gross_pnl_account_ccy, spread_cost, commission_cost,
slippage_cost, net_pnl_account_ccy, quantisation_drag, intrabar_ambiguity_flag,
portfolio_constraint_binding_flag, config_hash`.

This is the pipeline's primary artefact. Everything downstream is a reduction of it, so it
must be complete enough that any metric can be recomputed without re-running the engine.

#### Scenario: The trade log matches its declared schema

- **WHEN** a trade log is written
- **THEN** its columns and dtypes match the declared schema exactly, with no nulls in
  required fields

#### Scenario: exit_reason is a closed enumeration

- **WHEN** any trade log row is read
- **THEN** `exit_reason` is one of `CONDITIONAL`, `STOP`, `TIME`, `END_OF_DATA`

#### Scenario: Open trades at the window end are separated

- **WHEN** a position is still open when the data window ends
- **THEN** it is written with `exit_reason` of `END_OF_DATA`, reported separately, and
  excluded from every statistic that assumes a completed round trip
