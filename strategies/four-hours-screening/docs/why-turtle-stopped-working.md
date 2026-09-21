# Why the Turtle System Worked Then and Not Now

**Question:** the Turtle system made fortunes in the 1980s. Why does it fail on this data?
**Date:** 2026-09-20. Seventh document in this series.

---

## 1. The premise needs correcting first

The Turtle system did not "stop working" on this data. **It never worked on it.**

Per-trade result by year, 1D Turtle (20-day Donchian entry, 20-day N, 2N stop,
10-day channel exit, no pyramiding), measured in N units at negligible risk so
sizing cannot distort it:

| Year | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Mean N | −0.21 | **+0.24** | −0.46 | −0.27 | −0.33 | −0.11 | **+0.18** | −0.26 | −0.50 | −0.41 | −0.08 | −0.73 | −0.75 |
| Win rate | .30 | .33 | .25 | .29 | .31 | .35 | .33 | .33 | .26 | .33 | .36 | .21 | .21 |

**Negative in 11 of 13 years, including every year from 2016 to 2019.** There is no
early period in this sample where it worked and a later period where it broke. The
decline from roughly −0.25 N to roughly −0.6 N in the last two years is a worsening of
something that was already losing.

So the real question is not "what changed recently" but "why does a system with a
celebrated track record fail on twelve FX pairs over twelve years".

---

## 2. The arithmetic: the convexity is there, and it is about 25% short

Trend following is a deliberate low-win-rate bet. It survives because the winners are
far larger than the losers. Here the shape is right and the magnitude is not:

| Quantity | Value |
|---|---|
| Win rate | **29.7%** |
| Win/loss ratio **needed** to break even at that win rate | **2.37×** |
| Win/loss ratio **achieved** | **1.77×** |
| Average win | +2.79 N |
| Average loss | −1.58 N |
| Largest win / largest loss | +25.4 N / −2.56 N |
| Skew of trade outcomes | +2.73 |
| Contribution of the best 10% of trades | +723 N (of a total of −349 N) |

This is the whole failure in one line: **the system needs 2.37× and delivers 1.77×.**

Note what is *not* wrong. The payoff is strongly right-skewed (+2.73), the biggest
winner is ten times the biggest loser, and the top decile of trades produces +723 N
against a total of −349 N — meaning the other 90% of trades lose over a thousand N
between them. That is exactly the signature trend following is supposed to have. The
stop is doing its job; the tail exists. There simply isn't enough of it.

A 25% shortfall in the win/loss ratio is not something parameter tuning fixes. It is
the market not producing moves large enough, often enough.

---

## 3. The raw ingredient was already missing

Direction-adjusted move following a 20-day Donchian breakout, in N units, on mid
prices with no costs — the purest measure of whether breakouts lead anywhere:

| Horizon after breakout | Mean move |
|---|---|
| 10 days | −0.077 N |
| 20 days | −0.168 N |
| 40 days | −0.100 N |

| Era | n | Mean (H=20) |
|---|---|---|
| 2014–2019 | 2,285 | **−0.021 N** |
| 2020–2026 | 2,567 | **−0.299 N** |

In the early era, a breakout was followed by *nothing* — a statistical zero. In the
later era it was followed by reversal. At no point in twelve years did a 20-day
breakout in these pairs predict continuation. The Turtle entry had no edge to
harvest here even before the stop, the exit or the spread got involved.

---

## 4. Breadth: twelve pairs are really about three and a half bets

A 30% win rate is only survivable with enough independent bets that the law of large
numbers can work. This portfolio does not have them:

| Year | 2014 | 2016 | 2018 | 2020 | 2022 | 2024 | 2026 |
|---|---|---|---|---|---|---|---|
| Mean abs. correlation | 0.349 | 0.430 | 0.427 | 0.450 | 0.457 | 0.405 | 0.419 |
| **Effective independent bets** | **4.20** | 3.25 | 3.36 | 3.10 | 3.09 | 3.27 | **3.16** |

Computed from the eigenvalues of the daily-return correlation matrix. **Twelve FX
pairs behave like roughly 3.5 independent positions**, and breadth has fallen
modestly over the sample (4.2 → 3.2).

The original Turtle portfolio was grains, metals, energy, interest rate futures,
bonds *and* currencies — genuinely different economic drivers. Twelve FX majors share
a dollar factor and a risk-appetite factor; eight of them move together on a single
Fed surprise. Running the same rules on a third of the breadth means a third of the
diversification benefit that made a 30% win rate tolerable.

And the market is not trending in the first place. The 20-day Kaufman efficiency
ratio (1.0 = pure trend, 0 = pure noise) averages **0.221** and is flat across all
thirteen years — no decline, just consistently ~78% noise.

---

## 5. What this data cannot answer, and what it hints

Everything above is measured on 12 FX spot pairs, 2014–2026. The Turtles traded
diversified **futures** in **1983–88**. My data cannot test that period or those
markets, so the following is context rather than evidence, and I have not verified it
against sources here:

- **Asset class is the likeliest explanation.** Commodity futures trend because
  physical supply shocks, inventory cycles and storage costs produce multi-month
  directional moves. Spot FX majors are relative prices between two managed
  currencies, actively defended by central banks, and are structurally more
  mean-reverting. The Turtle rules were built for the former.
- **The era was extraordinary for trends.** 1983–88 spanned the dollar's historic
  rise, the 1985 Plaza Accord and its collapse, disinflation and a sustained fall in
  interest rates — an unusually strong run of persistent macro trends.
- **Crowding.** Trend following grew from a handful of traders into a large managed-
  futures industry. A widely-known, mechanically-specified rule is a natural candidate
  for premium compression.

**One observation in my data points firmly at asset class rather than era.** 2022 was
widely reported as an exceptional year for trend-following CTAs — driven by rates,
energy and commodities. In this FX-only sample, 2022 was one of the system's **worst**
years (−0.50 N per trade, t = −2.00). Same rules, same year, opposite result. That
divergence is hard to explain with "trends died" and easy to explain with "the trends
were not in FX".

---

## 6. What would actually have to be true

For a Turtle-style system to work, three things are needed. This data has one:

| Requirement | Status here |
|---|---|
| Right-skewed payoff with a fat winning tail | ✅ **Present** — skew +2.73, top decile carries everything |
| Breakouts that lead to continuation | ❌ **Absent** — −0.02 N early era, −0.30 N late |
| Enough independent bets to survive a 30% win rate | ❌ **~3.5**, not 12 |

The mechanism is intact; the inputs are not. That suggests the productive move is not
to modify the Turtle rules but to apply them where the second and third conditions
hold — a genuinely diversified futures universe — or to abandon the trend premise for
this instrument set. Adding more FX pairs would not help, because they would add
correlation rather than breadth.

---

## 7. Reproduction

All figures from `turtle.py` / `turtle1d.py` with `risk_frac=0.0001`, plus the
breakout-continuation and correlation-breadth calculations in this document's
analysis. Effective bets = (Σλ)² / Σλ² over the daily-return correlation eigenvalues.
Environment: Python 3.11, pandas 3.0.2, numpy 2.4.4.
