# Findings: manual JForex runs on USDJPY (2026-10-09 to 2026-10-11)

Status: post-freeze cross-check, not part of the S1 or S2 verdicts. Nothing here changes the S2 NO-GO.

All numbers come from `analysis/manual_run_usdjpy.py`, which reads the tester's message CSVs and HTML reports in `outputs/manual-run/` and writes its tables to `outputs/manual-run/analysis-usdjpy/`.

## What was run

Thirteen JForex tester runs on USDJPY, from 2015-09-01 to 2026-09-22. Each trade is 100,000 USD; the test account starts at 50,000 USD.

- **`MwS2Strategy`**, the self-contained JForex version of S2, in its three versions on 4h, 1h and 15m (nine runs):
  - S2-0, the plain 20/50 moving-average crossover;
  - S2-A, which takes a crossover only if an M/W breakout confirmed it;
  - S2-B, which skips a crossover if a breakout pointed the other way.
- **`MwS0Native`**, the same S2-0 rule built only from JForex's own candles and indicators, on 4h, 1h, 15m and 5m (four runs). It exists to check that `MwS2Strategy` does not use future prices.

The rule in all of them: enter at the next bar's open after a crossover, a fixed stop at 3 × ATR(14) (ATR, the average true range, is how much price normally moves per bar), and exit at the opposite crossover or the stop.

## How the numbers are measured

- **Net P&L per trade** is the order's profit in USD (price move plus JForex's swaps) minus commission. This matches the HTML reports: final equity minus initial equity equals the sum over trades, and per-trade P&L agrees with the report within 0.48 USD on every run.
- **Returns** are in % of the 100,000 USD notional, summed over trades, as in the S2 study.
- **Sharpe** is computed on a daily series. Each trade is marked to market at the 17:00 New York close, and the series is annualised with √(sessions per year).
- **Maximum drawdown** is the largest fall of that cumulative daily series from its previous peak.
- **Swaps.** The JForex tester charges today's swap rates in every year, which is not realistic for 2015-2021. Each trade is therefore also re-priced with the project's historical swap table (`data/swaps`, built from central-bank policy rates plus a markup). Columns marked "hist. swaps" use that table.
- **Buy-and-hold benchmark.** Long 100,000 USD of USDJPY over the same window, with commission and historical swaps.
  - "Same exposure" scales it by the share of days the strategy held a position.

## Results

### S2 versions and the native S2-0

Net figures use JForex swaps. "p dir." is the direction-shuffle test explained under "Is it timing or drift?".

| Run | Trades | Net P&L | Net, hist. swaps | Mean/trade | Sharpe | Max DD | Win rate | Profit factor | Time in market | p dir. |
|---|---|---|---|---|---|---|---|---|---|---|
| S2-0 4h | 387 | −11.7% | −12.4% | −0.030% | −0.12 | −29.3% | 31% | 0.94 | 92% | 0.61 |
| S2-0 1h | 1514 | +37.4% | +37.0% | +0.025% | 0.41 | −17.9% | 34% | 1.12 | 96% | 0.05 |
| S2-0 15m | 6049 | +30.0% | +31.1% | +0.005% | 0.34 | −21.5% | 33% | 1.05 | 99% | 0.02 |
| S2-A 4h | 35 | +1.0% | +0.8% | +0.028% | 0.03 | −10.0% | 37% | 1.06 | 11% | 0.62 |
| S2-A 1h | 154 | +21.0% | +20.6% | +0.136% | 0.55 | −10.3% | 42% | 1.61 | 16% | 0.03 |
| S2-A 15m | 586 | +1.0% | +0.8% | +0.002% | 0.03 | −10.1% | 37% | 1.01 | 28% | 0.35 |
| S2-B 4h | 384 | −20.7% | −21.2% | −0.054% | −0.22 | −31.2% | 31% | 0.89 | 90% | 0.74 |
| S2-B 1h | 1499 | +36.6% | +36.3% | +0.024% | 0.40 | −17.9% | 34% | 1.12 | 96% | 0.05 |
| S2-B 15m | 5985 | +24.5% | +25.6% | +0.004% | 0.28 | −25.8% | 33% | 1.04 | 99% | 0.03 |
| Native 4h | 420 | −21.8% | −22.2% | −0.052% | −0.23 | −32.5% | 30% | 0.89 | 91% | 0.73 |
| Native 1h | 1494 | +40.0% | +39.6% | +0.027% | 0.44 | −18.8% | 34% | 1.13 | 96% | 0.04 |
| Native 15m | 6045 | +28.2% | +29.2% | +0.005% | 0.32 | −21.9% | 33% | 1.04 | 99% | 0.02 |
| **Buy-and-hold** | 1 | **+45.3%** | | | **0.44** | **−21.4%** | | | 100% | |
| Buy-and-hold, no swaps | 1 | +26.5% | | | 0.26 | −21.3% | | | 100% | |

The 5m native run is left out: it is not a valid result (see "Problems with the runs").

### Where the S2-0 money comes from (1h and 15m)

| | S2-0 1h | S2-0 15m |
|---|---|---|
| Price move | +44.0% | +55.5% |
| Commission | −6.0% | −22.2% |
| Swaps (JForex) | −0.6% | −3.3% |
| Swaps (historical) | −1.0% | −2.2% |
| **Net** | **+37.4%** | **+30.0%** |
| Longs, net (hist. swaps) | +53.7% | +38.8% |
| Shorts, net (hist. swaps) | −16.7% | −7.8% |
| Share of days long / short | 48% / 41% | 46% / 42% |

- On 15m, commission eats 40% of the price gain. The 15m strategy trades about 550 times a year.
- The swaps nearly cancel out. Longs earn about +9.7% in carry and shorts pay about −10.7% to −11.8%.
- The JForex swaps (today's rates) make longs look about 3 to 4 points better and shorts about 3 to 4 points worse than historical swaps. Because the two sides are almost balanced, the net effect is under 1.1 points on every run.

### P&L per year (S2-0 1h and 15m, marked to market, % of notional)

| Year | S2-0 1h | S2-0 15m | S2-A 1h | Buy-and-hold |
|---|---|---|---|---|
| 2015 (from Sep) | −2.8 | −3.5 | −1.3 | −0.6 |
| 2016 | +8.9 | +20.3 | +11.9 | −2.8 |
| 2017 | −7.2 | +7.5 | +1.8 | −3.1 |
| 2018 | +2.1 | −5.1 | +1.6 | −1.4 |
| 2019 | −7.0 | −5.8 | −2.7 | +0.9 |
| 2020 | +1.6 | −1.7 | +4.7 | −5.1 |
| 2021 | +8.6 | −4.3 | +3.2 | +10.6 |
| 2022 | +13.4 | +8.6 | −0.5 | +14.3 |
| 2023 | +9.9 | +1.8 | +1.5 | +11.9 |
| 2024 | +1.9 | +2.4 | −0.5 | +15.5 |
| 2025 | −0.3 | +7.4 | −1.2 | +2.9 |
| 2026 (to Sep 22) | +8.2 | +2.4 | +2.6 | +2.2 |

- S2-0 1h makes most of its money in 2016 and 2021-2023, the big USDJPY trends. It loses in 2017 and 2019.
- 15m depends heavily on 2016 (+20.3% of the +30.0%).
- In 2016, a year when USDJPY fell and then rose sharply, both timeframes made money while buy-and-hold lost. That is the only clear year where the timing beat simply holding the pair.

## What the results say

### 1. The rule does not beat holding USDJPY

Buy-and-hold made +45.3% with a Sharpe of 0.44 and a maximum drawdown of −21.4%. No S2-0 or S2-B run beats that on net P&L.
- S2-0 1h comes closest: +37.4%, Sharpe 0.41, drawdown −17.9%. It has a slightly smaller drawdown, but it is in the market 96% of the time, so the fair benchmark is close to the full buy-and-hold.
- On 4h the rule loses money (−11.7% to −21.8%).

### 2. The S2-0 rule shows some timing on 1h and 15m, all of it on the long side, and costs eat it

- **The test.** It shuffles which trades are long and which are short, keeping the counts, and asks how often a random assignment makes at least as much from the price moves.
- **The results.** On S2-0 15m this gives p = 0.02, and on 1h p = 0.05. On 4h it gives 0.61.
- **The longs.** They are in the market about 48% of the days on 1h, and they made +47% from the price alone. Holding the pair for that share of days would have made about 13%.
- **The shorts.** They roughly break even on price (−3.0% on 1h, +15.1% on 15m), then lose on commission and on the negative carry of a short USDJPY.

This matches the idea note (`docs/idea-usdjpy-trend-following.md`). The rule catches the big up-trends, and the short side gives back most of what that timing earns.

The test has two limits:
- **It only separates timing from drift, nothing more.** It shows that the longs fell on the up-moves more often than chance. It cannot say whether that will repeat.
- **The null is approximate.** Swapping a trade's direction does not swap its stop, so the shuffled trades are not exactly what a random-direction rule would have traded.

### 3. S2-A on 1h is the best-looking run, but the evidence is weak

- **The result.** S2-A 1h made +21.0% with only 154 trades and 16% time in market: a mean of +0.136% per trade, Sharpe 0.55 and drawdown −10.3%. Buy-and-hold scaled to the same exposure makes about +7.3%.
- **Against random filters.** Random subsets of the S2-0 1h trades with the same 88 longs and 66 shorts make +4.9% on average (SD 8.2%). They match or beat S2-A in 2.9% of 20,000 draws, so p_rf ≈ 0.029. This mirrors the S2 study's p_rf.

Why this is not a finding:
- **It fails the study's own bar.** With Holm over the three timeframes, the strictest threshold is 0.0167, and 0.029 does not pass it.
- **It is one pair out of eleven.** In the S2 confirmatory run on the ten other pairs, S2-A 1h was NO-GO (pooled p_rf 0.537). The best single-pair 1h p-value there was 0.0183 (EURGBP), lower than this one. One pair at about 0.03 is what chance alone produces.
- **USDJPY was the development pair.** These 2015-2026 bars have been looked at many times.
- **S2-A on 4h and 15m makes nothing** (+1.0% each, p_rf 0.45 and 0.60).

### 4. S2-B adds nothing over S2-0

S2-B vetoes about 1% of the crossovers. On 1h it is within 1 point of S2-0. On 15m and 4h it is 5.5 and 9 points worse.

### 5. Losses cluster in some hours of the day, but avoiding them doesn't pay

The details are in `notebooks/manual_run_usdjpy.ipynb`, section 6. Each trade's P&L is split over the 15-minute bars it was open in, with positions marked at the mid price, and grouped by New York hour.

- **Execution loses in every hour, worst at two moments.**
  - At 08:00 New York, around the US data releases, stops are hit on news spikes: −38.0% on 15m, −14.6% on 1h.
  - At the 17:00 rollover, the median spread is 1.94 basis points against about 0.28 the rest of the day: −19.8% on 15m.
- **Holding a position loses at 11:00 New York (the London 4 pm fix) on 1h.** That hour lost −19.7%, about −11.5 points in each half of the sample, with t = −3.8. It is the only 1h hour past a Bonferroni cut-off over 24 hours (|t| > 3.08). It is also S2-A 1h's worst hour in both halves.
- **On 15m,** 16:00 and 17:00 New York lose beyond the cut-off, and the hourly profiles of the two halves correlate at 0.47.
- **On 4h,** the hourly shape is noise: the two halves correlate at −0.06.
- **Skipping entries in the hours that lost in 2015-2021 does not help in 2021-2026.** On 1h it cuts the second half from +36.1% to +14.1%. On 15m it goes from +21.9% to +18.2%.
- **Stepping aside at 11:00 every day saves little.** Closing and reopening costs a round trip each day (0.63 basis points). With hindsight, that leaves +4.0% over 11 years, about 0.36% a year.

**Conclusion.** The hypothesis is partly true: losses do cluster in a few hours. But those losses come from costs and frictions (spread, news slippage, the fix), not from a pattern a filter can exploit. The one change worth pre-registering is mechanical: no market orders from about 16:55 to 17:10 New York.

## Cross-checks

### JForex S2 against the Python engine (same window)

| Run | JForex trades | Python trades | Same entry minute | JForex net, hist. swaps | Python net |
|---|---|---|---|---|---|
| S2-0 4h | 387 | 386 | 384 | −12.4% | −12.9% |
| S2-0 1h | 1514 | 1513 | 1504 | +37.0% | +38.3% |
| S2-0 15m | 6049 | 6054 | 6028 | +31.1% | +38.0% |
| S2-A 1h | 154 | 154 | 152 | +20.6% | +20.8% |
| S2-B 15m | 5985 | 5990 | 5964 | +25.6% | +32.5% |

- **The signals agree.** Over 99% of the trades enter in the same minute, in the same direction and at the same fill. The S2 Java port reproduces the Python engine.
- **Exits differ on stops.** On the 15m S2-0 trades matched in both:
  - JForex is 6.8 points worse in total. The stop exits explain all of it: −0.30 basis points (hundredths of a percent) per stop, about −7.2 points over 2,398 stops.
  - The crossover exits differ by +0.02 basis points each, which is nothing.
  - On 1h the stop gap is −0.41 basis points per stop, about −2.3 points in total.
- **Why stops differ.** The tester fills a stop tick by tick, with real slippage. The worst cases are US data releases, for example 2022-09-13 and 2024-02-13 at 13:30 UTC. The Python engine fills a stop at the stop price, or at the bar's open if price gapped through it.
- **What this means.** The Python engine's stop fills were a little optimistic. On 15m, where stops are tight, the cost is about 0.6 points a year. This does not change any S2 verdict: S2-0 was the yardstick there, and S2-A would get the same treatment.

### Native S2-0 against `MwS2Strategy` S2-0

| Timeframe | Native trades | S2-0 trades | Same entry minute | Native net | S2-0 net |
|---|---|---|---|---|---|
| 4h | 419 | 387 | 0 | −20.5% | −11.7% |
| 1h | 1493 | 1514 | 1486 | +39.9% | +37.4% |
| 15m | 6044 | 6049 | 6011 | +28.7% | +30.0% |

- **1h and 15m.** The native strategy, built only from JForex's own candles and indicators, takes almost the same trades with similar results. This supports the claim that `MwS2Strategy` does not peek at future prices.
- **4h.** No trade matches, because the bars are cut differently. JForex 4h candles start at 00:00 GMT, while the study's 4h bars start at 17:00 New York. The same rule on the two bar grids gives −20.5% and −11.7%. So the 4h result also depends on where the bars start, one more reason not to read anything into it.
- **Missed entries.** The native strategy loses a few entries (9 on 4h, 20 on 1h, 6 on 15m). Its orders sent at the Friday close are rejected with "System offline".

## Problems with the runs

- **Native 5m is not valid.** It lost about 49,000 USD by October 2018, almost the whole 50,000 USD account. From 2018-05-18 on, 13,884 orders were rejected with "No margin available", and some earlier trades were cut below 100,000 USD for lack of margin. Up to that point it had lost −49.2% of the notional. On 5m, commission alone (−25.6%) is larger than any edge.
- **The account size limits the other runs too.** The account is 50,000 USD for a 100,000 USD position. A long losing stretch, such as the −32% drawdowns on 4h, comes close to what the account can carry. The % of notional figures above ignore this.
- **The JForex swaps are today's rates.** The "hist. swaps" columns correct for this. The difference to the net result is at most 1.1 points.
- **The final trade of each run** is closed when the test ends (`strategy_stop`), not by the rule.

## Caveats

- **This is in-sample.** USDJPY 2015-2026 is the development pair and data that S1 and S2 have already used. None of these numbers can confirm an edge.
- **Thirteen runs, one pair, picked after the fact.** The p-values are not corrected for that. They describe the runs; they do not test a hypothesis.
- **The Sharpe ratios are for one pair, unlevered on the notional, over 11 years.** A Sharpe of 0.4 over 11 years is about 1.3 standard errors from zero.

## What would make this worth testing

Follow `docs/idea-usdjpy-trend-following.md`:
- new data, either USDJPY before 2014 or a forward period;
- the frozen S2-0 rule on 1h (and 15m), fixed before looking;
- buy-and-hold with historical swaps as the main benchmark;
- the direction-shuffle test as the timing control.

These runs add two points to that plan:
- Use the JForex tester, or a stop-fill model with slippage, for the verdict. The Python engine flatters tight stops.
- If S2-A 1h is to be tested at all, it must be named as a hypothesis before the new data is seen, not picked from this table.
