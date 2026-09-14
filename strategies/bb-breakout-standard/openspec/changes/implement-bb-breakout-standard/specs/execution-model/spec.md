# execution-model

Stage 4. Everything fixed at the moment of entry: fill price, position size, stop level and
the time-stop deadline.

## ADDED Requirements

### Requirement: Fill entries at the next bar's open, archetype A

The pipeline SHALL fill every entry at the `open` of row `i+1` where row `i` is the signal
bar, and SHALL drop rather than fill any signal occurring on the final row of a series.

The specification settles the archetype explicitly in Section 4: a simulated market order
at signal formation. The entry predicate is a **close** beyond the band, not a resting
order at the band edge, so no trigger level exists and an entry can never occur intrabar on
the signal bar.

#### Scenario: The fill price is the next row's open

- **WHEN** an event fires at row `i`
- **THEN** `entry_px` equals `open[i+1]` and `entry_ts` equals the timestamp of row `i+1`,
  and neither equals any value from row `i`

#### Scenario: A signal on the last row is dropped

- **WHEN** an event fires on the final row of a series
- **THEN** no trade is created, and the drop is counted and reported rather than being
  filled at that bar's own close

#### Scenario: A one-bar forward shift changes the results materially

- **WHEN** the price series is shifted forward by one bar in a look-ahead injection harness
- **THEN** the resulting trade log differs materially from the unshifted run; an unchanged
  result means the pipeline is not reading what it is believed to read

### Requirement: Fill on the correct side of the market

The pipeline SHALL fill buys at the ask and sells at the bid, taking the price from the
corresponding series joined by timestamp, while computing every signal on the bid series.

Computing signals and fills on the same series embeds half the spread as free profit on
every trade.

#### Scenario: A long entry fills at the ask

- **WHEN** a long entry fills at row `i+1`
- **THEN** `entry_px` is taken from the ask series at that timestamp and
  `entry_side_used` records `ASK`

#### Scenario: A short entry fills at the bid

- **WHEN** a short entry fills at row `i+1`
- **THEN** `entry_px` is taken from the bid series at that timestamp and
  `entry_side_used` records `BID`

#### Scenario: Only one price side available degrades explicitly

- **WHEN** only one price series exists for an instrument
- **THEN** that series is used for signals and the full spread is modelled at the cost
  layer instead, and the substitution is recorded per the specification's stated fallback

### Requirement: Size positions from the signal bar's ATR and conversion rate

The pipeline SHALL compute position size as
`floor( Equity * 0.005 / ( 2.0 * ATR_t * FX_quote_to_USD(t) ) )` to the nearest whole
base-currency unit, reading both `ATR_t` and the conversion rate at the **signal bar `t`**
— the last fully closed bar before the fill — and joining the conversion instrument's
series by `bar_start_ts`, never by row position.

Reading either input from the fill bar would be look-ahead: that bar's high, low and close
have not happened when the order fills at its open. This is the ESC-01 resolution.
Positional joining silently misaligns two series whose gaps fall in different places.

#### Scenario: The ATR read index is the signal bar

- **WHEN** a trade is created from a signal at row `i` filling at row `i+1`
- **THEN** the stop distance derives from `ATR[i]`, and a test substituting `ATR[i+1]`
  produces a different stop level and a different size

#### Scenario: Conversion joins by timestamp across instruments

- **WHEN** an EURJPY entry at a given `bar_start_ts` is sized
- **THEN** the USDJPY rate is looked up at that same `bar_start_ts`; where no exact match
  exists the nearest prior bar is used and the fallback is logged and counted

#### Scenario: The sizing round trip closes to within one unit

- **WHEN** any trade on any of the 12 instruments is sized
- **THEN** `stop_distance * size_units * fx_conversion_rate` equals `Equity * 0.005` to
  within one base-currency unit, and the residual is recorded as `quantisation_drag`

#### Scenario: Rounding never exceeds the risk budget

- **WHEN** the unrounded size is fractional
- **THEN** it is floored, so realised risk sits at or below 0.5% of equity and never above

### Requirement: Fix the protective stop at entry and never recalculate it

The pipeline SHALL compute the stop level once, as `entry_px - 2.0 * ATR_t` for a long and
`entry_px + 2.0 * ATR_t` for a short, store it as an immutable field on the position
record, and set the time-stop deadline to `entry_bar_index + 100`.

The specification's Ambiguity Register #4 fixes the stop as non-trailing, frozen at entry.

#### Scenario: The stop level is unchanged across the holding period

- **WHEN** a position is held for any number of bars
- **THEN** `stop_level` on every bar equals its value at entry

#### Scenario: A trailing stop cannot be introduced by a later refactor

- **WHEN** a test mutates `stop_level` mid-position
- **THEN** the immutability guard raises

### Requirement: Assert the absence of every unrequested mechanism

The pipeline SHALL set `take_profit_level` to `None` on every position and SHALL assert it
stays `None` for the whole run, and SHALL assert that no trade carries an exit reason of
`TAKE_PROFIT`, that no position's size changes after entry, and that no session filter,
news blackout or forced Friday flattening is applied.

The middle-band exit is a conditional exit evaluated at bar close and filled at the next
open. It is not a profit barrier and must not be modelled as one — the two have different
cadences and different fill rules.

#### Scenario: No take-profit exit reason ever appears

- **WHEN** the full trade log across all 60 combinations is inspected
- **THEN** `exit_reason` takes values only in `{CONDITIONAL, STOP, TIME, END_OF_DATA}`

#### Scenario: Position size is immutable after entry

- **WHEN** portfolio equity changes while a position is open
- **THEN** `size_units` for that position is unchanged, and no pyramiding or scaling out
  occurs

#### Scenario: No forced Friday flattening

- **WHEN** a position is open across a Friday close
- **THEN** it remains open into the following session and the weekend gap is carried as
  real P&L, per Ambiguity Register #7

### Requirement: Enforce the leverage cap pre-trade

The pipeline SHALL compute notional in account-currency terms before each entry, compare it
against a 20:1 notional-to-equity cap, and apply the register's recorded remedy — skip the
entry and log it with a distinct reason — flagging the trade so leverage-skips and
portfolio-cap skips are separable in the diagnostics.

The specification states the cap and that it is hard-enforced pre-trade, but not the
remedy; ESC-03 records the provisional choice and its sensitivity.

#### Scenario: A breaching entry is skipped and logged

- **WHEN** a sized position would put notional above 20× equity
- **THEN** the entry does not occur, a skip record is written with the leverage reason, and
  the combination's traded count reflects the skip

#### Scenario: A zero binding count is reported as such

- **WHEN** the leverage cap never binds across the whole run
- **THEN** the diagnostics report a binding count of zero, so the ESC-03 choice is visibly
  moot rather than appearing to have been validated
