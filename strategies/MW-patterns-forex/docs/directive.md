# Goal

Get a GO/NO-GO for the strategy "S1, modified (directive v1)": the `S1 Neckline breakout` strategy based on M/W patterns, described here: `strategies/MW-patterns-forex/docs/Merrill's M and W Patterns.html`, with the modifications listed in the guidelines below. The backtest runs in a Python research engine on bid/ask bars exported from JForex, validated against a Java reference implementation on the JForex platform.


# Guidelines.

- The research engine (S1-modified, S3, random-direction controls, statistics and the GO decision) is implemented in Python and runs on bid/ask bars exported from JForex. It is validated against a Java reference implementation of S1-modified for JForex, run on a sample (see "Validation" below).
- The instruments to be traded are indicated in the section: `Instruments to trade` in the reference document.
- Find all context and specifications here: `strategies/MW-patterns-forex/docs/Merrill's M and W Patterns.html`  
- Swings are measured on high/low (ambiguity a)
- Bid price for pattern detection (ambiguity b)
- Overlapping setups (ambiguity c): one position per pair at a time. New setups are ignored while a position is open; an ignored setup is discarded, not deferred until the position closes. If two setups trigger an entry on the same bar, take the one that activated first. Double tops/bottoms use turning points P1-P4; head-and-shoulders use P1-P5.
  - A position whose exit is triggered on bar t (opposite turning point confirmed at the close of t, time stop, or a stop hit inside t) counts as closed for setup purposes at bar t, so a setup activated on bar t is kept. If that setup also triggers an entry on bar t, the exit and the new entry fill at the same next open, exit first.
- Stop loss at P4 for double tops and double bottoms; at P5 (the right shoulder) for head-and-shoulders. It stays fixed for the life of the trade. (ambiguity d)
- Neckline (ambiguity e):
  - Double top / double bottom: horizontal neckline at P3, as in the reference document.
  - Head-and-shoulders only: a flat line at P4 replaces the sloped P2-P4 line. H&S top (short) enters at the close of the bar crossing down P4; inverse H&S (long) at the close of the bar crossing up P4. A sloped line projection is more complex and could be a source of ambiguity and errors.
  - For all four setups, the activation bar itself can trigger the entry: if the bar that confirms the activating turning point also closes beyond the neckline, the entry fills at the next open.
- Ties and cancellation (ambiguity f):
  - f1. Head-and-shoulders head: strict inequalities. H&S top requires P3 > P1 and P3 > P5; inverse H&S requires P3 < P1 and P3 < P5. A head equal to a shoulder is not an H&S.
  - f2. Equal-price bars: the first bar wins. The running swing extreme moves only when price strictly exceeds it, so its timestamp (and the bar where σ is read for θ) is the first bar that reached the extreme.
  - f3. Setup cancellation level equals the stop level: P4 for double tops/bottoms, P5 for head-and-shoulders. Before entry, a long setup is cancelled by a close strictly below its stop level and a short setup by a close strictly above it (e.g. a double bottom is cancelled by a close strictly below P4, even when P4 is inside the 0.5θ tolerance of P2).
- Fill model (ambiguity g): the Java/JForex reference has a configurable parameter to use tick fills or bars only; bars only is the default. The Python research engine is bars only. Tick fills are used only for the TICKS-mode validation run on the sample.
  - Stop trigger side (bars mode): a long's stop triggers when the bid low trades strictly below the stop level and fills at the bid; a short's stop triggers when the ask high trades strictly above the stop level and fills at the ask. The fill is the worse of the stop level and that side's bar open. Stop levels are the bid-measured turning points (d). This matches JForex, where a sell order's stop is checked against the ask.
- Validation (Python engine vs Java/JForex reference):
  - Both read the same bars: the bid/ask bars exported from JForex, with the same alignment and weekend handling. A different bar source invalidates the comparison.
  - BARS mode: on the sample, the Python engine must reproduce the Java reference trade by trade: same entry and exit bars, fill prices within 0.1 pip, and each trade's return (net of commission and swaps, as defined under "Trade return") within 1e-8. Python results are used for the GO decision only after this passes.
  - TICKS mode: the Java reference also runs the same sample with tick fills (real tester orders), to measure the gap between the bar fill model and tick fills. This run also checks the commission (against the tester's getCommissionInUSD()) and USD P&L in cents. Reported, not part of the decision.
  - The sample (timeframes, period) is chosen in the design, on USDJPY only (the development pair, see "Windows"). It must contain at least one occurrence of each edge case: weekend gap, rollover spread spike, entry on the activation bar, setup cancellation, 60-bar time stop, stop hit on a gap.
- Windows (development pair instead of an in-sample period):
  - Development pair: USDJPY, all years. All engineering happens on it: debugging, smoke runs, the Java/Python validation sample. USDJPY is already outside the pooled test and is reported on its own.
  - Confirmatory data: the ten pooled pairs, from 2014-01-01 to a fixed end date set when the rules are frozen. All of it is out-of-sample. A trade counts if it is entered on or after 2014-01-01; σ warms up on the 100 bars before that date.
  - Start: the detector (σ, turning points, setups) runs from the start of the data, but no entries are made before 2014-01-01 (no warm-up trades). S3 opens its first position at the first turning point confirmed on or after 2014-01-01.
  - End: trades still open at the end date are closed at the last bar's close (bid for longs, ask for shorts), counted, and flagged as closed at end of data.
  - Freeze: the rules and the Python engine (validation passed) are frozen before the first strategy run on any of the ten pairs. Before the freeze, only data-quality checks of their exported bars are allowed, never strategy results. Any change after the freeze is logged as a deviation.
  - The report states the power for each timeframe, defined as the smallest true net mean per trade detectable with 80% power at that timeframe's Holm threshold, so that a NO-GO from too few trades is not read as evidence of no edge.
- Costs and sizing (taken from Dukascopy where Dukascopy defines them):
  - Spread: inside the fills (buys at ask, sells at bid on the exported bid/ask bars).
  - Commission: Dukascopy volume commission for JForex self-traders, 18 USD per 1 million USD traded, charged on each side (open and close). This is the tier for a USD 50,000 net deposit (Dukascopy fee schedule). In BARS mode both the Python engine and the Java reference apply it as defined under "Trade return"; the TICKS-mode validation run checks it against the tester's getCommissionInUSD().
  - Swaps: Dukascopy publishes only current swap rates, so the historical series is taken from the JForex tester with a swap probe: Java runs with hedging off, one holding 1,000 units long and a separate one holding 1,000 units short on each pair from the warm-up start to the end date and logs the daily rollover adjustment (long and short, in pips, including multiple-swap days). The Python engine applies that table on every rollover a trade is held through. Rollover is at 21:00/22:00 GMT (17:00 New York); for NZD pairs it is at 19:00/18:00 GMT.
    - Spike first, on USDJPY: check that the probe's swaps follow the historical interest-rate differential (near zero 2014-2021, large from 2022). If the tester only applies current rates, fall back to central-bank policy-rate differentials plus a fixed markup, and state this in the report.
    - The probe on the ten pooled pairs reads swap data only, not strategy results, so it is allowed before the freeze.
  - Notional: constant USD 100,000 per trade (as in the reference document's tables). Units = 100,000 / (USD value of one unit of the base currency), rounded to the 1,000-unit minimum step. Account: USD 50,000 deposit, leverage 30. Results are reported as percent of notional.
  - Trade return (unit-free, used by the GO rule, the bootstrap and the random-direction test): dir × ln(exit fill / entry fill), minus commission (2 × 18 / 1,000,000 = 0.0036% of notional per round trip) and minus swaps (for each rollover held: swap in pips × pip size / price at that rollover). No currency conversion is needed; USD P&L is illustrative only.
- Bars:
  - Source: 15-minute bid and ask bars exported from JForex for all eleven pairs, from 2013-07-01 (warm-up for 100 daily bars before 2014-01-01) to the end date.
  - Aggregation: 1h, 4h and 1d bars are built from the 15-minute bars, anchored at 17:00 America/New_York using the time-zone database (daylight-saving changes handled exactly). 4h bars start at 17, 21, 01, 05, 09 and 13 New York time, six full bars per trading day; a 1d bar runs from 17:00 to 17:00 New York. Bid and ask are aggregated separately (open, high, low, close per side).
  - The Python engine and the Java reference use the same aggregation; the Java reference subscribes to 15-minute bars and builds the larger bars itself, so it does not depend on JForex's own period alignment.
  - Weekends (Friday 17:00 to Sunday 17:00 New York) are dropped. 15-minute bars with no ticks (holidays, flat filler bars) are dropped before aggregation.
  - NZD pairs use the same 17:00 New York clock as the others, so a calendar date means the same thing on every pair in the pooled bootstrap. Swaps are applied at each pair's actual rollover time (21:00/22:00 GMT; 19:00/18:00 GMT for NZD pairs): a trade pays a swap if it is open across that time.
  - Bars from JForex history may differ slightly from the tester's tick-built bars; the BARS-mode validation on USDJPY catches this.
- Time frames to test are: 15m, 1h, 4h, 1d. The 60-bar time stop and 60-bar setup expiry are counted in bars of each timeframe and are not rescaled (on 15m they are 15 hours); the report notes this.
- Naming: the strategy under test is "S1, modified (directive v1)". The stop and neckline rules above (d, e) and the non-daily timeframes depart from the rules frozen on daily USDJPY, so a result supports this rule set, not a replication of the USDJPY study.
- GO rule: GO for a timeframe only if, on the pooled out-of-sample trades (the ten pairs other than USDJPY; USDJPY is reported on its own):
  1. the net mean return per trade is above 0;
  2. the random-direction test rejects (p-value p_rd, one-sided). p_rd comes from a re-simulation (method B):
     - One replication: at each actual S1-modified entry bar, draw long or short with probability 1/2; place the stop at the same distance as S1-modified's stop (entry ± |entry − stop|); exit at the first opposite confirmed turning point, the stop, or 60 bars; apply the same one-position-per-pair rule, fill model and costs.
     - 10,000 replications, fixed seed, pooled over the ten pairs. p_rd = (1 + number of replications whose net mean per trade ≥ the observed one) / (1 + 10,000).
     - The replications run in the Python engine, which must first pass the BARS-mode validation against the Java reference (see "Validation").
     - Cross-check (method A, reported, not part of the decision): a sign-flip test on the trade log, keeping each trade's entry and exit, flipping the sign of its gross return at random and charging costs either way. If A rejects and B does not, the edge comes from the exit rules rather than the pattern's direction.
  3. S1-modified beats S3 (always-in swing following, reference document §9) on net mean per trade and on Sharpe ratio, on the same bars and costs. "Beats" is judged with a paired block bootstrap:
     - Pairing: calendar dates are resampled in blocks, and each resampled block takes both strategies' results on all ten pairs for those dates, so the cross-pair and S1/S3 correlation is preserved.
     - Daily series: the pooled daily return is the sum over pairs of each pair's daily P&L as a percentage of the constant notional. Daily P&L is marked to market at each 17:00 New York close (longs at the bid close, shorts at the ask close), on the same log-return basis as the trade return, so open positions contribute every day. Sharpe is computed on it, annualised with the square root of the average number of trading days per year in the data (about 260 once weekends are dropped). Each trade's net return is assigned to its entry date for the mean-per-trade metric.
     - Blocks: stationary bootstrap (Politis & Romano 1994) with a mean block length of max(20 trading days, 60 bars of the timeframe), 10,000 resamples, fixed seed.
     - Bootstrap p-values (one-sided): p_S3mean and p_S3sharpe are the share of resamples in which (S1 − S3) ≤ 0 for net mean per trade and for Sharpe, respectively.
  - Per-timeframe p-value: conditions 2 and 3 must all hold together (an intersection-union test, Berger 1982), so each timeframe gets one p-value, p_TF = max(p_rd, p_S3mean, p_S3sharpe), with no correction inside the timeframe.
  - Across timeframes: Holm step-down (Holm 1979) over the four timeframes (15m, 1h, 4h, 1d), family-wise α = 0.05. Sort the four p_TF ascending; the k-th smallest must be below 0.05 / (4 − k + 1), i.e. 0.0125, 0.0167, 0.025, 0.05. Stop at the first failure; that timeframe and all later ones are NO-GO.
  - A timeframe is GO only if condition 1 holds and its p_TF passes the Holm step. Otherwise NO-GO. All four timeframes count in the family even if some are not reported.
- Secondary reporting (not part of the GO rule): long and short sides separately; per-pair results with Holm step-down across the ten pairs (the best pair must clear 0.05 / 10); USDJPY on its own.







