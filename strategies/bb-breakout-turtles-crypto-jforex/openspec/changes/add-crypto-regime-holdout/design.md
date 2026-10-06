## Context

- **Source to port:** `strategies/bb-breakout-turtles-jforex/src/BbTurtleBreakout.java` at `876bbe1` (sha256 `c52ff11e…`, the TSR-9 build). The FX strategy is not modified by this change; everything here is a new file under `strategies/bb-breakout-turtles-crypto-jforex/`. The ported class has three FX assumptions:
  - **Sizing:** `TurtleMath.units` returns `1000 × floor(riskPerN × E_s / (1000 × DV))` as a `long`, and `LOT_STEP_UNITS = 1000` is also the `fixedUnits` step.
  - **Orders and logs:** orders are sent as `unitSize / 1_000_000` and fills are logged as `amount × 1_000_000`, both in millions of units.
  - **Weekends:** every window uses `FILTER = Filter.WEEKENDS`, and daily bars go through `TurtleMath.mergeSundays`, for N (150 days), the daily SMA50 and the 500-bar volatility rank.
- **Instrument metadata:** offline, `Instrument.BTCUSD` reports the same values as EUR/USD (minimum 1,000, increment 1, no group). These are library defaults; the platform supplies the real values after login. Nothing about crypto amounts can be trusted until a logged-in run reads them.
- **Data:** Dukascopy's public feed rate-limited every probe (HTTP 429), so the first available BTC/USD and ETH/USD history is not yet known. It is probably around 2017; the logged-in headless client is the reliable way to find it.
- **What is already known:** TSR-9 tested this frozen filter on six USD FX pairs over 2014–2020: R1 p = 0.5059 and 0.9263, FULL p = 0.9434 on the new pairs and not rejected on the original ones. None found an edge. The filter was derived from 2020–2026 FX benchmark trades, so **every crypto window is unseen by it**.
- **Headless engine:** validated against the GUI for FX in R1 and FULL (TSR-9). Crypto is new to it. The tick cache (`~/JForex4/.cache-headless`) and demo credentials are shared with the FX strategy, read-only from its point of view.

## Goals / Non-Goals

**Goals:**
- Run the same strategy and frozen filter on BTC/USD and ETH/USD with sizes, orders and windows that fit those instruments.
- A faithful port, proven by a port check: on EUR/USD the new strategy reproduces the FX strategy's logs exactly.
- No change to the FX strategy's files.
- Two pre-registered tests, fixed before any filter-on crypto run.

**Non-Goals:**
- Crypto-specific tuning: the 2N stop, N/2 add step, 1% risk, 500-bar window, 2/3 threshold and SMA50 stay as frozen.
- Other crypto instruments, or other asset classes.
- Any change to `strategies/bb-breakout-turtles-jforex` or to earlier results.

## Decisions

### D0. Port, without touching the FX strategy

- **Copy, then change.** Copy `BbTurtleBreakout.java` at `876bbe1` to `src/BbTurtleBreakoutCrypto.java`, renaming only the class, its constructor and `STRATEGY_NAME` (`BbTurtleBreakoutCrypto`). Commit that copy alone first, so the crypto edits (D1–D3) show as one reviewable diff against the FX source.
- **Tooling copies:** `tester/HeadlessRunner.java` (pointed at `BbTurtleBreakoutCrypto`), `run.sh`, `run-holdout.sh` and `holdout-watchdog.sh`, with this folder's defaults (sheet `docs/run-sheet-holdout-crypto.md`, logs `outputs/messages-holdout-crypto`). The driver's build check covers this folder's `src/` and `tester/`.
- **Process names:** the watchdog finds its driver and JVM by process name. The crypto copies use the same script names in a different folder, so the watchdog must match on this folder's path too. That way an FX grid and a crypto grid can never be confused, even though only one should run at a time.
- **Analysis copies:** `tester_logs.py`, `regime_holdout.py`, `regime_crosscheck.py` and `plots.py`, copied into this folder's `analysis/`. The changes for crypto (float `unitSize`, the `HOLDOUT_CRYPTO` study) are made in the copies only.
- **Specs:** the baseline specs are a copy of the FX strategy's four specs at the same point. This change's deltas apply to that copy.

### D1. Instrument profile

At `onStart`, after the platform has loaded the instrument, the strategy builds a profile:
- **Calendar:** `7DAY` for the instruments in an explicit set, `{BTCUSD, ETHUSD}`; `5DAY` for every other instrument.
  - *Why an explicit set rather than inference:* offline metadata has no group, and a calendar inferred from data could flip on a holiday gap. An explicit, logged set is auditable. The smoke run (D4) confirms that crypto weekend bars carry volume.
- **Amount step `S` and minimum:** `S` is the instrument's **minimum trade amount**, read after login and converted to base-currency units (contracts × amount per contract). For FX `S` stays the FX strategy's 1,000.
  - *Measured (task 3.1 probes):* after login BTC/USD and ETH/USD both report a minimum of 0.01 and an increment of 1. EUR/USD reports 1,000 and 1. The increment is evidently not in the minimum's unit, so it is logged but not used. The first rule, `max(minimum, increment)`, gave a 1-coin step that sized every Unit to 0. It was replaced by the minimum (user decision, 2026-10-05).
  - *Measured (task 3.2 smoke runs and an order-amount probe):* the JForex tester rejects every BTC/ETH order below 1,000 units (`Invalid amount value, amount must be >= 1000.00`). One unit is one coin: a 1,000-unit BTC order opened at 10,286.06 and closed at 10,214.90, and the platform booked −71,200 USD (1,000 × the move); 2,000 units booked exactly twice that. The reported minimum of 0.01 does not apply in the tester.
  - **Rule (user decision, 2026-10-05, "scale the account"):** for 7DAY instruments the step is the tester's enforced **1,000 coins**, as for FX. Crypto runs use a scaled account so that Turtle sizing produces valid orders (D7). The platform's minimum and increment are still logged.
  - If either value is missing, zero or not finite, the run stops (spec `instrument-profile`).
- **Order-amount unit:** the factor `k` with `order amount = units / k`. FX keeps `k = 1,000,000`. For crypto, `k` is whatever makes an order for `U` coins fill as `U` coins. D4 checks it: the P&L of a filled Unit must equal `U × price change`.
- **Log:** the profile is written in `RUN_PARAMS` as `calendar=… amountStep=… minAmount=… amountUnit=…`.

### D2. Sizes as amounts, FX bit-identical

- `TurtleMath.units` returns a `double`: `S × floor(riskPerN × E_s / (S × DV))`. For FX (`S = 1000`) every value is a whole number of units, and identical to today's `long`.
- **Formatting:** every log field that prints a size (`ENTER units`, `FILL units`, `POSITION_CLOSED unitSize`, `MATCHED_SIZE`, …) prints whole numbers without a decimal part when the size is integral. On FX instruments the new strategy's logs therefore match the FX strategy's byte for byte, which the D6 port check verifies. Fractional sizes print with the step's precision.
- `fixedUnits` (R0, FX only) keeps its 1,000-unit validation and is not used for crypto.
- **Cap for 7DAY (task 3.2 finding, user decision 2026-10-05):** the tester also rejects crypto orders above 100,000 coins (`can't be more than maximum allowed: 0.10000000`). So 7DAY Units are capped at 100,000, which is a multiple of the 1,000 step. On the scaled account (D7), almost every Unit is capped, so crypto positions are effectively a fixed 100,000 coins and risk per position is not 1% of equity.
  - *Why the tests are unaffected:* `pnl_n = net / (unitSize × dv)` divides each position by its own Unit size, so it does not depend on the size. Size feeds only the USD equity path and drawdown scaling, which no test uses.
  - *Logged:* `ENTER` shows `sizedUnits` and `capped`; `RUN_SUMMARY` counts `unitsCapped`; `RUN_PARAMS` shows `maxUnits`. All three are written for 7DAY instruments only, so FX logs stay byte-identical. Findings disclose the cap.
- **Leverage cap:** unchanged (20× equity in USD notional). It already handles USD-quoted instruments as `units × price`, which is the crypto case.

### D3. Calendar-dependent windows

- `FILTER` becomes the profile's filter: `Filter.WEEKENDS` for `5DAY`, `Filter.NO_FILTER` for `7DAY`. It applies to the bands, the host bars and ATR for the volatility rank, and the daily bars for N and the trend.
- `mergeSundays` runs only for `5DAY`. For `7DAY` the daily series is used as fetched, and the raw fetch size stays sufficient: 150 + 5 days for N, and 80 days for the 50-day SMA, since no bars are merged away.
- The zero-volume bar skip in `onBar` stays. It still drops any maintenance gap in a crypto feed.
- **Self-checks:** a `7DAY` daily series passes through unmerged; a `5DAY` series merges as today. The existing `sundayMerge` check is unchanged.

### D4. Data, smoke runs and margin (before the grid)

1. **First available data and the 7-day switch (measured):** June probes per year (task 3.1) found:
   - BTC/USD: no data in 2016; data from 2017.
   - ETH/USD: no data in 2016 or 2017; data from 2018.
   - Both feeds traded **weekdays only** in June 2017 and 2018 (128–130 4h bars a month), and **every day** from June 2019 on (167–179 bars).

   One-week probes per month, July 2018 to May 2019, find the switch month.

   **Window (user decision, 2026-10-05): the 7-day era only.** The tester start is the first day of the first month that begins **at least 150 days after both feeds trade 7 days a week**. Then N's 150 daily bars, the 50-day SMA and the 500-bar volatility rank (about 84 days on 4h, 21 on 1h) all lie wholly in the 7-day era, and no signal can fail `REGIME_AVAILABLE`. The weekday-only years are not used, not even as history.
2. **Smoke runs:** one R1 and one FULL, filter-off, 4h run per pair over the first full month of the chosen window. Accept them if:
   - `ASSERTIONS PASS` (with `FULL_FILL`), and there are no `ORDER_REJECTED` or margin messages;
   - `RUN_PARAMS` shows `calendar=7DAY` and the platform's crypto step and minimum;
   - on at least one closed position, `pnl ≈ U × (exit − entry)` within commission, which confirms the amount unit `k`;
   - Saturday and Sunday host bars are present with volume.
3. **Margin:** deposit 50,000 USD and `leverage=30` as for FX. If orders are rejected for margin, raise the tester leverage argument only, not the strategy's 20× cap, record it in the run sheet, and rerun the smoke runs.

These runs are not in any result.

### D5. Hypothesis tests (pre-registered)

- **Unit:** `pnl_n = net / (unitSize × dv)` per closed position, all Units included, as in TSR-9. `dv` is the USD value of a 1 N move per unit of base currency (`N × 1` for USD-quoted crypto). Positions still open at the end are not in the sample.
- **Primary R1:** all closed positions of the 4 R1 filter-on runs (BTC/USD and ETH/USD × 4h and 1h). H0: μ ≤ 0. H1: μ > 0.
- **Primary FULL:** all closed positions of the 4 FULL filter-on runs. Same hypotheses.
- **p-value:** TSR-9's stratified bootstrap of the pooled mean (resample within cell at the cell's size, 10,000 resamples, seed `20261002`). p is the share of resampled means ≤ 0.
- **α = 0.025 each** (Bonferroni over the two). This change is its own family: no crypto data has been tested before, so the earlier FX tests are not counted against it. Findings must say so.
- **Power, stated in advance:** the number of filter-on positions is not known until the window is fixed. With TSR-9's FX spreads (R1 SD ≈ 0.72–0.82 N, FULL ≈ 1.70–2.02 N), the minimum detectable mean at 80% power and α = 0.025 is `2.80 × SD / √n`: about 0.11–0.13 N (R1) and 0.27–0.32 N (FULL) at n = 380, and about 1.4 times those at n = 200. The realised n and SD are reported against this.
- **Decision:**
  - **Both not rejected:** the regime filter is closed for this signal on crypto too.
  - **R1 rejected:** the filter has a positive mean with one Unit on BTC/USD and ETH/USD over the window.
  - **FULL rejected (R1 not):** pyramiding the filter's trades has a positive mean there.

  Any rejection is crypto-specific, since FX showed nothing. Before anything moves to sizing or live trading, the next change would confirm it on later data or on other crypto pairs.

### D6. Port check on EUR/USD (exact)

The new strategy, run headless on EUR/USD 4h with the filter off and TSR-7's window, must reproduce the FX strategy's TSR-9 logs on every `POSITION_CLOSED` field and every shared `RUN_SUMMARY` field, byte for byte. Two fields are expected to differ and are excluded: `strategy=` (`BbTurtleBreakoutCrypto`) and the new `RUN_PARAMS` profile fields. The baselines are:
- **R1:** `outputs/messages-holdout/regression/EURUSD_FOUR_HOURS_UNITS_ONLY_regression_20261002_151324.log` (TSR-9 build `876bbe1`, EUR/USD 4h R1, 2020-09-01 → 2026-09-22).
- **FULL:** `outputs/messages-holdout-full/regression/EURUSD_FOUR_HOURS_FULL_regression_20261004_070329.log` (EUR/USD 4h FULL, same window).

A different `REGIME` line, fill or exit means the port changed FX behaviour. Then stop and fix before any crypto run.

### D7. Grid and tooling

- **16 runs:** BTC/USD and ETH/USD × 4h and 1h × filter off/on × R1/FULL. Window: 2019-07-01 00:00 → 2026-09-22 23:59 (D4). Settings as TSR-9 (`exitMode=MIDDLE_BAND`, `riskPerN=0.01`, `stopNTest=2.0`, leverage 30), except **`startingEquity` and the deposit are 100,000,000,000 USD** (D1).
  - *Why that scale:* sizes floor to 1,000 coins. With BTC's daily N up to about 5,000 USD, 1% of 100 billion gives about 200 steps at worst, so rounding stays under 0.5%. At 1 billion it would reach 50%.
  - *What it changes:* P&L in N per position, the test unit, does not depend on size, so the tests are unaffected. USD figures (net P&L, commission, drawdown) are 2,000,000 times a 50,000-USD account's; findings report them as such or as ratios. The tester models no market impact, so the size itself does not move fills.
- **Order:** R1 off, R1 on, FULL off, FULL on; 4h before 1h; BTC before ETH.
- **Execution:** this folder's `tester/run-holdout.sh` under this folder's watchdog, with `docs/run-sheet-holdout-crypto.md` and `outputs/messages-holdout-crypto/`, one JVM at a time, and never alongside an FX grid. The build check uses the new class's commit and `.java` sha256.
- **Analysis:** in this folder's copy of `tester_logs.py`, a `HOLDOUT_CRYPTO` study, with the mode taken from each sheet row as for the new pairs. `_positions` reads `unitSize` as a float. The port check's EUR/USD logs parse to the same numbers as with the FX copy.

### D8. Descriptive tables (no p-values)

As the new-pairs D4:
- a. filter on minus off, per cell and pooled, per mode;
- b. per-measure split (`volPass`, `trendPass`, `pass`) from the R1 filter-off runs, next to the FX values;
- c. FULL vs R1 pairing on the filter-on runs;
- d. per cell and year, with the mean after removing each cell's 5 best positions;
- e. costs (gross vs net, commission share) and adds and leverage skips;
- f. context: the 4 crypto cells' filter-on means next to the 12 FX cells'.

## Risks / Trade-offs

- **[The port changes FX behaviour]** → The exact D6 port check in R1 and FULL before any crypto run, plus integral-size formatting so the logs stay comparable byte for byte.
- **[Editing the FX strategy by mistake]** → All work is under the new folder. Before every commit, `git status strategies/bb-breakout-turtles-jforex` must be empty.
- **[Wrong amount unit for crypto orders]** → The D4 P&L-per-move check on smoke-run fills. A wrong `k` gives P&L off by orders of magnitude, which the check cannot miss.
- **[Crypto data gaps or short history]** → D4 finds the start headless. Zero-volume bars are still skipped, and `REGIME_UNAVAILABLE` fails a run rather than passing silently.
- **[One regime dominates a short window]** → For example, the 2017–2018 boom and bust. Secondary d reports by year, with the top-5-removed means.
- **[Costs differ from FX]** → Crypto spreads and commission are larger; secondary e reports them. Results are net of commission, with spread inside fills, as before.
- **[Margin rejections]** → D4's smoke check. Only the tester leverage argument may change, and the run sheet records it.
- **[Low power]** → Stated in D5 as a formula, with realised values reported. A non-rejection does not rule out a small edge.

## Migration Plan

Nothing migrates. The FX strategy, its runs, logs and analyses are untouched, because this change only adds files under `strategies/bb-breakout-turtles-crypto-jforex/` and a `.gitignore` line. Rollback is to delete that folder and revert the change's commits.
