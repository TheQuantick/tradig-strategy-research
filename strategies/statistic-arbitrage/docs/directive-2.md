# Statistical Arbitrage: Directive 2, Confirming the Kalman Lead

## Goal

Decide whether the one lead from the exploratory work is real, using a pre-registered test on data it has not seen.

The lead comes from the follow-up to directive 1 (`notebooks/research-2-kalman-horizons.ipynb`, Jira TMR-51):

- **Pair:** AUDUSD/USDCAD.
- **Windows:** sized to a one-month horizon. Correlation and spread z-score over one month, hedge ratio over eight months, maximum holding time four months.
- **Hedge ratio:** from a Kalman filter, which updates the hedge ratio a little at every bar instead of refitting it on a rolling window.
- **Result:** +6.5 to +17 bp net per trade on all five timeframes. On 1h and 4h it is positive in both halves of the sample, stays positive without its 5 best trades, and is positive in 8-9 of 12 years. The rolling-regression hedge on the same windows is around zero or negative.

It is only a hypothesis so far, for three reasons:

- it was found by searching 48 combinations;
- the five timeframes share the same price history, so they are not five independent results;
- swaps (the overnight financing cost of holding a position) were not included.

## The constraint: statistical power

Statistical power is the chance that a test detects an effect that is really there. It decides how this study must be designed.

On 4h bars the lead trades about 24 times a year. The net P&L per trade averages +12 bp, but its standard deviation is about 120 bp. To detect a +12 bp edge with 80% power (one-sided test at 5%), the test needs about 600 trades:

| Timeframe | Mean net bp | Std dev bp | Trades / year | Trades needed (full effect) | Years needed on one pair | Years needed if the effect is half |
|---|---|---|---|---|---|---|
| 1h | 11.0 | 112 | 29 | 637 | 22 | 87 |
| 4h | 12.0 | 120 | 24 | 612 | 25 | 101 |
| 1d | 17.2 | 153 | 15 | 491 | 33 | 132 |

Effects found by a search usually shrink when tested again, so the "half" column is the realistic one. **AUDUSD/USDCAD alone can never confirm this lead.** The test has to pool several pairs that have not been used, and preferably a longer history.

## Steps

Each phase ends with a gate. If the gate fails, stop and record the outcome.

### Phase 0. Cheap checks on the existing data (about one session)

This phase uses data that has already been looked at. It can rule the lead out, but it cannot confirm it.

Because the data has been seen, the gate below is a set of kill rules on the sign of each result, not a significance test. It is fixed before any neighbour is computed (2026-10-22).

**Scope**

- Pair: AUDUSD/USDCAD, Kalman hedge, the lead's rules.
- Timeframes: 15m, 1h and 4h, the timeframes of the confirmation test. 5m and 1d are not run.
- Costs: exactly those of the confirmation spec (`docs/statarb-kalman-spec.md`, Section 6): bid/ask fills, commission of 0.0035% of each leg's notional per fill, and swaps. Swaps reuse `strategies/bb-mean-reversion/engine/swaps.py`. The trades last weeks, so swaps could erase the +12 bp.
- Report each cost layer separately: bid/ask only, then plus commission, then plus swaps.

**Steps**

1. **Add commission and swaps** to the lead (the base setting).
2. **Check neighbouring settings.** Change one thing at a time:

   | Axis | Low | High | What stays fixed |
   |---|---|---|---|
   | Kalman memory | M = 4H | M = 16H | H, and the maximum hold of 4H |
   | Entry | 1.5 <= \|z\| < 3.5 | 2.5 <= \|z\| < 3.5 | exit at z = 0, stop at \|z\| = 3.5 |
   | Horizon | H = 10 trading days | H = 30 trading days | M = 8H and maximum hold = 4H, as in `research/statarb.py: params_for` |

   A real effect should look like a plateau, with the neighbours positive too. A spike at exactly the current settings points to luck. The discovery run already showed a one-week horizon at about 0 bp net, so the two-week neighbour may well come out weak.

**Common scoring window.** The settings need different warm-ups, and the longest is the 2x memory: 16H = 336 trading days of bars. Every setting, the base included, is scored only on trades whose signal bar comes after that point, so all seven share one calendar. The base is also reported on its own full window, next to the discovery numbers.

**Gate.** A setting is **positive** if its net mean P&L per trade, after all costs, is above 0 on at least 2 of the 3 timeframes. (The three timeframes are about 0.88 correlated, so asking for all 3 would mostly measure noise.) Continue only if all three rules hold:

- **A. Base:** the base setting is positive.
- **B. Plateau:** at least 4 of the 6 neighbours are positive.
- **C. No spike:** on every axis, at least one of its two neighbours is positive.

Otherwise close TMR-12 with a NO-GO. If the gate passes, no parameter changes, even if a neighbour looks better than the base.

### Phase 1. Pre-registered specification

Write the specification with the `trading-model-spec` skill and review it with the `spec-review` skill, as for the BB mean reversion study. It fixes the following in advance.

**Hypotheses**

- **H1:** spread mean reversion with one-month windows and a Kalman hedge has a positive net mean P&L per trade, after bid/ask and swaps, on correlated FX pairs.
- **H2:** the Kalman hedge beats the rolling-regression hedge, measured as a paired difference on the same signals.

**Confirmation set.** Pairs not used so far, all strongly correlated:

- NZDUSD/USDCAD and EURUSD/GBPUSD (USD majors);
- AUDJPY/NZDJPY and EURJPY/GBPJPY (crosses already in `data/raw`).

These pairs share currencies, so their trades are not fully independent. The test must allow for this, for example by resampling whole blocks of time instead of single trades.

**Primary timeframe.** 4h. The other timeframes are reported for information only, to avoid testing many things at once.

**Parameters.** Exactly the current rules, with no tuning:

- correlation and z-score windows of one month;
- Kalman memory of eight months;
- entry at 2 <= |z| < 3.5;
- exit at z = 0;
- stop at |z| >= 3.5;
- maximum holding time of four months;
- fills at the next bar's open, at bid/ask, plus swaps.

**Verdict rule**

- A one-sided bootstrap p-value on the pooled net mean per trade, Holm-corrected if there is more than one primary test.
- A random-entry control, as in the earlier studies.
- A power statement written down before the run.

**Decisions for the user before the spec is written**

1. Which pairs go into the confirmation set.
2. Whether those pairs are pooled into one test.
3. The primary timeframe (4h proposed).
4. Whether to add the older history from Phase 2.

### Phase 2. Data (optional, but it improves power a lot)

Download 2004-2014 bars from Dukascopy for the confirmation pairs, and for AUDUSD/USDCAD. The older AUDUSD/USDCAD data gives a true out-of-sample check on the original pair. This roughly doubles the history.

- Run the same data-quality checks as for `data/raw`.
- To get around the data-server throttle, copy the JForex GUI cache, as in the breakout trend filter study.

### Phase 3. Build and freeze

1. Create an OpenSpec change and Jira subtasks under TMR-12, one subtask per section of `tasks.md`.
2. Build the engine with tests. Reuse the parts of `strategies/bb-mean-reversion/engine/` that fit: swaps, controls and the decision logic.
3. Tag the frozen code (for example `statarb-freeze`) before the confirmation data is touched.

### Phase 4. Frozen run and report

Run once on the confirmation set. Then write a report notebook and an outcome memo, as for the earlier studies.

### Phase 5. Only if it passes

1. Write a native JForex strategy: `onBar` with the feed's `IIndicators`, and no candle arrays of its own. Use it to check fills and swaps in JForex.
2. Forward-test on new data as it arrives.

## Housekeeping

Before Phase 0, push the `TMR-12-statistical-arbitrage-research` branch and open a PR, so the later phases start from a merged base.

## References

- `directive-1-research.md`: directive 1.
- `notebooks/research.ipynb`: directive 1 results (Jira TMR-50).
- `notebooks/research-2-kalman-horizons.ipynb`: the Kalman and calendar-window follow-up where the lead was found (Jira TMR-51).
- `docs/FOREX Statistical Arbitrage Trading.md`: the reference document.
