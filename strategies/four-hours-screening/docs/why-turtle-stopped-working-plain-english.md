# Why the Turtle Trading System Worked Then but Not Now — In Plain English

**Plain-language version of `why-turtle-stopped-working.md`.** Same findings, same
numbers, no jargon. Every abbreviation is spelled out the first time it appears.

---

## A few words you'll need

**The Turtle system.** A famous set of trading rules taught by Richard Dennis and
William Eckhardt to a group of beginners in the 1980s. The students were nicknamed
"the Turtles," and several made large fortunes. The rules are simple and completely
mechanical: buy when the price climbs above its highest point of the last 20 days,
sell short when it falls below its lowest point of the last 20 days, cut the trade if
it moves against you by a set amount, and otherwise hold on and let the move run.

**"N".** The Turtles' own name for a typical daily price swing — technically the
*Average True Range* over the last 20 days, which is just the average distance
between a day's high and low. It matters because it lets you compare a Japanese yen
trade to a British pound trade fairly. Saying "this trade made 2 N" means "this trade
made twice the size of a normal day's move." Throughout this document, results are
measured in N rather than in money, so that position size and leverage can't flatter
or distort them.

**Foreign exchange (FX).** The currency market. Your data covers 12 currency pairs
(euro/US dollar, British pound/Japanese yen, and so on) from 2014 to 2026.

**Breakout.** The moment the price pushes past its recent high or low. The whole
Turtle idea rests on the belief that when a price breaks out, it tends to keep going.

---

## 1. The starting assumption needs correcting

The question assumed the Turtle system used to work on your data and then stopped. It
didn't. **It never worked on your data at all.**

Here is the average result per trade, year by year, measured in N (remember: 1 N is
one normal day's price movement). Positive is profit, negative is loss:

| Year | Result | Year | Result |
|---|---|---|---|
| 2014 | −0.21 | 2021 | −0.26 |
| 2015 | **+0.24** | 2022 | −0.50 |
| 2016 | −0.46 | 2023 | −0.41 |
| 2017 | −0.27 | 2024 | −0.08 |
| 2018 | −0.33 | 2025 | −0.73 |
| 2019 | −0.11 | 2026 | −0.75 |
| 2020 | **+0.18** | | |

It lost money in **11 of the 13 years**, including every single year from 2016 through
2019. There was never a good early stretch that later went bad. The last two years are
worse than the rest, but that's a bad system getting worse, not a good system breaking.

So the real question isn't "what changed recently?" It's "why does a system with a
legendary reputation lose money on 12 currency pairs over 12 years?"

---

## 2. The core problem, in one sentence

**The system needs its winning trades to be about 2.4 times bigger than its losing
trades. They are only 1.8 times bigger.**

Here's why that ratio matters. The Turtle system wins only **29.7%** of the time — it
loses roughly seven trades out of ten, by design. That's fine, as long as the three
winners are much larger than the seven losers. Do the arithmetic: to merely break even
while losing 70% of the time, your average win has to be about **2.37 times** your
average loss.

What actually happens:

| | |
|---|---|
| Share of trades that make money | 29.7% |
| Size of winner needed to break even | **2.37 times the average loss** |
| Size of winner actually achieved | **1.77 times the average loss** |
| Average winning trade | +2.79 N |
| Average losing trade | −1.58 N |

That gap — needing 2.37 and getting 1.77 — is the entire explanation. Everything else
in this document is about *why* the winners aren't big enough.

**Importantly, the design isn't broken.** People often assume a losing trend system
must have a faulty stop-loss or be getting chopped up. Not here. The shape of the
results is exactly what the Turtle rules are supposed to produce:

- The biggest single winner made **+25.4 N**. The worst single loss was only **−2.56 N**
  — the protective stop-loss is doing its job, capping damage at about ten times less
  than the best win.
- The best 10% of trades made **+723 N** between them. Since the whole system lost
  −349 N overall, that means the other 90% of trades lost more than a thousand N
  between them. A small handful of huge winners carrying everything is precisely the
  pattern trend-following is meant to have.

So the machine works. The market just isn't feeding it moves that are big enough,
often enough. And a shortfall of roughly 25% in the win-size ratio is not something
you fix by adjusting settings — it's a statement about the market, not the rules.

---

## 3. The basic ingredient was missing from the start

Strip away the stop-losses, the exit rules and the trading costs, and ask the simplest
possible question: **after a price breaks above its 20-day high, does it actually keep
going?**

| How long you wait after the breakout | Average move in the breakout's direction |
|---|---|
| 10 days | −0.08 N |
| 20 days | −0.17 N |
| 40 days | −0.10 N |

Every number is negative — meaning that on average, after a breakout, price drifted
*backwards*, not forwards.

Splitting the sample in two:

| Period | Average move 20 days after a breakout |
|---|---|
| 2014–2019 | **−0.02 N** (essentially zero) |
| 2020–2026 | **−0.30 N** (a clear reversal) |

In the earlier years, a breakout told you **nothing** — price was as likely to go one
way as the other. In the later years it was an actively misleading signal. At no point
in twelve years did a breakout in these currency pairs reliably lead anywhere.

That's worth sitting with: the Turtle system's single central belief — that breakouts
continue — simply isn't true of this market, and wasn't true even in the "good" years.

---

## 4. Twelve currency pairs are really only about three bets

If you lose 70% of your trades, you need a lot of genuinely different bets running at
once, so that the good ones have a chance to show up while the bad ones cancel out.
Twelve pairs sounds like plenty. It isn't.

Currency pairs move together. When the US Federal Reserve surprises the market, the
euro/dollar, pound/dollar, Australian dollar/dollar and several others all lurch in
the same direction at the same moment. They look like separate positions on your
screen, but economically they're mostly one big bet on the dollar.

Measuring this properly (using the mathematical structure of how the pairs move
together), your 12 pairs behave like roughly **3.5 truly independent positions** — and
that has drifted down slightly over the years, from about 4.2 in 2014 to 3.2 now.

The original Turtles didn't have this problem. They traded grain, metals, oil,
interest rates, government bonds **and** currencies — markets driven by genuinely
different forces. A drought affects wheat but not Japanese interest rates. Running
the same rules on 12 currency pairs gives you roughly a third of the spread of bets
that made a 30% win rate survivable in the first place.

There's a related point. Using a standard measure of how "trendy" a market is (where
1.0 would be a perfectly straight trend and 0 would be pure random noise), your
currency pairs score **0.22** — meaning about 78% noise — and that number has been
flat for all 13 years. It hasn't got worse. Currencies simply don't trend cleanly,
and never did over this period.

---

## 5. What my analysis can and can't tell you

Everything above is measured on your data: 12 currency pairs, 2014 to 2026. But the
original Turtles traded **futures contracts** (agreements to buy or sell commodities
and financial instruments at a future date) in **1983 to 1988**. I have no data from
that era or those markets, so what follows is background knowledge rather than
something I've verified here:

- **The type of market is probably the main reason.** Commodities trend because real
  physical things drive them — a drought, a supply shortage, the cost of storing oil.
  Those forces push prices in one direction for months. A currency pair is just the
  relative price of two government-managed currencies, and central banks actively
  lean against moves they dislike. The Turtle rules were built for the first kind of
  market, not the second.
- **The 1980s were an unusually good time for trends.** That period covered the US
  dollar's historic rise, its dramatic reversal after the 1985 Plaza Accord (an
  international agreement to weaken the dollar), falling inflation and a long decline
  in interest rates — an exceptional run of long, persistent moves.
- **Too many people now use it.** Trend-following went from a handful of traders to a
  large industry. A simple, publicly known, purely mechanical rule is exactly the kind
  of thing that stops paying once everyone is doing it.

**One number in your own data points strongly at the first explanation.** The year
2022 was widely reported as an outstanding year for professional trend-following
funds — known as Commodity Trading Advisors, or CTAs — who made money in interest
rates, energy and commodities. In your currency-only data, 2022 was one of the
system's **worst** years, losing 0.50 N per trade.

Same rules. Same year. Opposite outcome. That's very hard to explain by saying
"trends stopped existing," and very easy to explain by saying "the trends were
happening somewhere other than currencies."

---

## 6. The bottom line

A Turtle-style system needs three things to be true. Your data provides one of them:

| What's required | Is it there? |
|---|---|
| A few enormous winners to pay for many small losses | ✅ **Yes** — best trade +25.4 N, worst −2.56 N, top 10% of trades carry everything |
| Breakouts that actually lead somewhere | ❌ **No** — roughly zero in 2014–2019, negative since |
| Enough genuinely separate bets to survive a 30% win rate | ❌ **No** — about 3.5, not 12 |

The engine is fine. The fuel isn't there.

The practical conclusion: don't try to fix the Turtle rules. They aren't broken, and
tinkering with the settings can't manufacture breakouts that lead somewhere or
independence between currencies that doesn't exist. Either apply the rules to a
genuinely mixed set of markets — commodities, interest rates, bonds — where the
missing two conditions may hold, or drop the trend-following idea for currencies
altogether.

And specifically: **adding more currency pairs will not help.** They would add
correlation, not diversification — more positions that all lose on the same day.
