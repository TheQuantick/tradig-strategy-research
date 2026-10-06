## Why

TSR-9 tested the frozen regime filter on six USD FX pairs, with one Unit (R1) and with pyramiding (FULL). It never had an edge: H0 was not rejected in any of the four tests, and its point estimates were zero or negative. The filter was derived only on FX trades, so a different asset class gives a fully unseen test: no BTC/USD or ETH/USD window has been used. Crypto also trends harder and trades seven days a week, which is a fair setting for a breakout-plus-trend filter.

The FX strategy, `strategies/bb-breakout-turtles-jforex` (`BbTurtleBreakout`), cannot run crypto:
- Unit size floors to 1,000-unit FX lots. With 50,000 USD, 1% risk per N and a BTC daily N near 1,000 USD, the size rounds to 0, so every entry would be a `U=0` skip.
- Orders are sent in millions of units, an FX convention.
- Every price window drops weekend bars, and daily bars fold Sunday into Monday. For a market that trades seven days, that discards two real trading days a week.

**The FX strategy stays untouched:** its code, specs, tooling, analysis and results are not modified. Crypto gets its own strategy, ported from the FX one.

## What Changes

- **New strategy:** `strategies/bb-breakout-turtles-crypto-jforex`, class `BbTurtleBreakoutCrypto`, ported from `BbTurtleBreakout` at `876bbe1` (`.java` sha256 `c52ff11e…`, the build behind every TSR-9 result). It has its own copies of the headless tooling (`tester/`), the analysis modules (`analysis/`) and its own OpenSpec root. Its baseline specs are a copy of the FX strategy's specs at that point. This change states only what differs.
- **Instrument profile (new):** at run start, after login, the strategy reads the instrument's trading calendar (5-day FX or 7-day), its minimum trade amount and amount increment, and its order-amount unit, and logs them in `RUN_PARAMS`. For FX instruments the profile reproduces the FX strategy's values.
- **Unit size:** floors to the instrument's own amount step instead of 1,000 units. Sizes may be fractional (e.g. 0.37 BTC).
- **7-day calendar for crypto:** no weekend filter on host or daily windows, and no Sunday merge, for N, the 500-bar volatility rank and the daily SMA50.
- **Port check:** run on EUR/USD, the new strategy must reproduce exactly the FX strategy's TSR-9 headless filter-off logs for EUR/USD 4h in R1 and FULL. That shows the port is faithful before any crypto run.
- **Data and smoke check:** find the first Dukascopy BTC/USD and ETH/USD history headless, and run one short smoke run per pair checking sizes, fills and margin.
- **Grid:** BTC/USD and ETH/USD × 4h and 1h × filter off/on × R1/FULL = 16 headless runs, from the first usable data (after warm-up history) to 2026-09-22.
- **Pre-registered tests (design D5):** R1 filter-on and FULL filter-on, each H0: μ ≤ 0, using TSR-9's stratified bootstrap at **α = 0.025** each.

**Non-goals:**
- Any change to `strategies/bb-breakout-turtles-jforex`.
- Changing the filter, its thresholds or the signal.
- Other crypto pairs, or crypto-specific tuning of the 2N stop, the N/2 add step or the 1% risk.
- Live trading or sizing decisions from these results.

## Capabilities

The new strategy's baseline specs are a copy of the FX strategy's `squeeze-breakout-signal`, `turtle-position-management`, `regime-filter` and `run-diagnostics`. Against that baseline:

### New Capabilities

- `instrument-profile`: per-instrument trading calendar, amount step and order-amount unit, read at run start and used by sizing, orders and every price window.

### Modified Capabilities

- `turtle-position-management`: Turtle N uses the instrument's calendar (Sunday merge for 5-day instruments only); Unit size floors to the instrument's amount step.
- `regime-filter`: the volatility window and the daily trend use the instrument's calendar, so there is no weekend filter or Sunday merge for 7-day instruments.
- `run-diagnostics`: `RUN_PARAMS` names the instrument profile.

## Impact

- **New files only**, under `strategies/bb-breakout-turtles-crypto-jforex/`:
  - `src/BbTurtleBreakoutCrypto.java`: ported, then changed for the profile, sizes and calendar;
  - `tester/`: copies of `HeadlessRunner.java`, `run.sh`, `run-holdout.sh` and `holdout-watchdog.sh`, pointed at the new class and folder;
  - `analysis/`: copies of the needed modules, with `unitSize` read as a float and a `HOLDOUT_CRYPTO` study;
  - `docs/run-sheet-holdout-crypto.md`, the notebook builder and the findings.
- **Shared, not modified:** the headless tick cache (`~/JForex4/.cache-headless`) and the demo credentials.
- **Repository:** `.gitignore` ignores the new strategy's `outputs/`.
- **Run time:** the crypto tick data must be downloaded first. That took about 3–4 hours per pair for a fresh FX 4h run, and likely more here. After that come 16 runs on cached data.
