# Turtle Position Sizing on 4H FX — No Holding Cap

**Change from the previous study:** the 3-bar holding cap is removed. Positions now
exit only on the Turtle exit (opposite 10-bar Donchian channel) or the 2N stop.
**Added:** the Turtle position-sizing method, at portfolio level across all 12 pairs.
**Date:** 2026-09-20. Companion to the three prior documents in this folder.

---

## 1. Bottom line

| Question | Answer |
|---|---|
| Does removing the cap help? | **It enlarges both outcomes.** In-sample per-trade edge roughly triples; out-of-sample loss grows ~40%. Longer holds mean bigger moves per trade, which dilutes the spread — but the signal is still wrong out-of-sample. |
| Does Turtle sizing help? | **No, and it cannot.** Sizing is a monotone transform of an existing edge. Applied to these signals it converts a slow bleed into a wipe-out. |
| Does pyramiding help? | **No — it makes expectancy worse in every signal and in both windows,** roughly doubling the out-of-sample loss. This is a genuine strategy change, not a sizing overlay, and it is strictly harmful here. |
| At the Turtle's own 1% risk per N? | **Total loss.** Every configuration ends at or near zero equity; several ruin outright. |

The one structurally interesting result is §6: **fixed-fractional sizing cannot bankrupt
you, but it guarantees you decay to zero on a negative edge.** Constant sizing does go
bankrupt — and does so faster. Neither is a fix for a signal that does not work.

---

## 2. What was implemented

Rules per Dennis/Eckhardt as documented in Faith, *Way of the Turtles*, adapted to a
4H bar clock. Every adaptation is stated rather than assumed.

| Rule | Implementation |
|---|---|
| **N** | 20-bar Wilder ATR on 4H. The Turtles used a 20-**day** ATR on daily bars; the timeframe analogue here is 20 bars of the trading timeframe. |
| **Unit size** | `(risk_frac × Equity) / (N × USD per price unit)`. Turtle standard `risk_frac` = 1%. |
| **Stop** | 2N from entry. So one unit risks **2% of equity** at its stop — the authentically aggressive part of the method. |
| **Pyramiding** | Add one unit every +½N in favour, to a maximum of 4 units per market. |
| **Stop roll-up** | On each add, the stop for the **whole** position moves to 2N from the most recent unit's entry. |
| **Unit caps** | 4 per market; 6 per correlated bloc (USD bloc, JPY bloc); 12 long and 12 short in aggregate. |
| **Exit** | Close through the opposite 10-bar Donchian channel. **No time stop of any kind.** |
| **Equity** | Running mark-to-market, so `turtle` sizing compounds. A `constant` mode sizing off the *initial* equity is run alongside as the control. |

Execution conventions unchanged from the earlier studies: signals form at the close of
*t* and fill at the open of *t+1*; longs buy the ask and sell the bid; stop and
pyramid triggers are resting stop orders filling at the **worse** of level and the
touch bar's open; the stop is assumed first when a bar contains both.

**Two deliberately conservative choices**, because 4H bars cannot show the intrabar path:

- **At most one pyramid add per bar.** Crediting several adds inside one bar would
  assume a favourable path the data cannot verify. (Before this constraint, the engine
  was opening 4-unit positions inside the entry bar.)
- **The rolled-up stop is re-checked against the same bar** that triggered the add, so
  an add followed by an immediate reversal is not given a free pass.

Currency conversion: P&L accrues in the quote currency and converts to USD at a rate
from the same bar. All 12 pairs share one timestamp grid, so the join is exact and
never positional. Verified: 1 pip on 100k units is $10.00 for EURUSD and GBPUSD,
$8.71 for USDJPY, and $13.11 for EURGBP (GBP quote, correctly worth more than $10).

---

## 3. Removing the holding cap

Per-trade expectancy in units of N, measured at negligible risk (0.1%) so compounding
cannot distort it — this is the **sizing-free** measure of signal quality:

| Signal | IS | OOS |
|---|---|---|
| Donchian 20-bar breakout | +0.034 N (t 0.69) | **−0.202 N (t −3.68)** |
| BB breakout | +0.074 N (t 1.47) | **−0.177 N (t −3.15)** |
| BB breakout, low-ATR gated | +0.313 N (t 3.42) | **−0.341 N (t −4.27)** |

Compared with the capped results from the previous study (BB breakout: +0.021 / −0.125
in ATR units at a 12-bar cap), removing the cap **roughly triples the in-sample edge
and enlarges the out-of-sample loss by about 40%**. That is exactly what the
holding-cap study predicted: the cap shrinks whatever is there, in both directions.
Longer holds capture bigger moves per trade, so the fixed spread matters less — but
the direction is still wrong after 2022, so the bigger move is a bigger loss.

Note the Turtle entry itself (20-bar Donchian breakout) is **the weakest of the three**
in-sample (+0.034 N, t = 0.69) and among the worst out-of-sample. The Turtle entry is
not better than the Bollinger entry on this data; it is slightly worse.

---

## 4. Pyramiding makes it worse — everywhere

Same sizing-free measure, with and without the ½N pyramiding:

| Signal | | No pyramid | **With pyramid** |
|---|---|---|---|
| Donchian | IS | +0.034 N | **−0.056 N** |
| | OOS | −0.202 N | **−0.368 N** |
| BB breakout | IS | +0.074 N | **−0.045 N** |
| | OOS | −0.177 N | **−0.421 N** |
| BB low-ATR | IS | +0.313 N | **+0.271 N** |
| | OOS | −0.341 N | **−0.796 N** |

**Six out of six comparisons get worse**, and the out-of-sample loss roughly doubles
in every case. This is not a sizing artifact — it is measured per trade in N units,
independent of account size.

The mechanism is the stop roll-up. Pyramiding adds size at successively worse prices
(½N, 1N, 1½N above entry) and then moves the stop for the *entire* position to 2N
below the **latest** entry. A position that advances 1½N and then retraces is
converted from a modest winner into a larger loser, because the rolled-up stop now
sits above the original entry's risk point while carrying four units of size.

Pyramiding pays only when trends persist for several N without a 2N retracement. The
earlier studies established that 4H FX does not do this reliably — and does the
opposite in 2023 and 2025. Pyramiding is a leveraged bet on exactly the property this
market has been missing.

---

## 5. What the sizing does to the equity curve

100,000 USD start. `constant` sizes off the initial equity; `turtle` compounds off
running equity. No pyramiding in this table (pyramiding is uniformly worse, per §4).

| Signal | Risk per N | Sizing | IS return | IS max DD | OOS return | OOS max DD | Final |
|---|---|---|---|---|---|---|---|
| BB low-ATR | 0.10% | constant | +51.9% | −6.9% | −24.3% | −26.8% | $114,967 |
| BB low-ATR | 0.10% | turtle | +64.0% | −8.6% | −31.6% | −34.4% | $112,245 |
| BB low-ATR | 0.25% | turtle | +215.3% | −20.3% | −62.6% | −66.3% | $118,111 |
| BB low-ATR | 0.50% | turtle | +659.5% | −37.4% | −87.5% | −89.7% | $95,057 |
| **BB low-ATR** | **1.00%** | **turtle** | **+2124.3%** | **−64.0%** | **−99.0%** | **−99.3%** | **$22,014** |
| BB breakout | 1.00% | turtle | −89.8% | −97.6% | −100.0% | −100.0% | $3 |
| Donchian | 1.00% | turtle | −97.7% | −99.3% | −100.0% | −100.0% | $0 |
| Donchian | 1.00% | turtle +pyr | −100.0% | −100.0% | −100.0% | −100.0% | $0 |

The BB low-ATR row at 1% is the textbook shape: **+2124% in-sample, then −99%
out-of-sample, finishing at $22,014 on a $100,000 account.** The in-sample number is
not evidence of anything — it is a modest per-trade edge (+0.313 N) multiplied by
enough leverage to produce a 64% in-sample drawdown, and the same leverage then
removes it all.

At the Turtle's own 1% per N, the two signals with near-zero per-trade edge
(Donchian, BB breakout) are **destroyed in-sample as well**. Sizing amplifies; it does
not discriminate.

---

## 6. Constant vs fixed-fractional: two ways to lose

This is the one genuinely structural result, and it is worth separating from the
strategy findings:

| Sizing | Behaviour on a losing edge | Can equity go negative? |
|---|---|---|
| **Constant** (fixed size off initial equity) | Size stays fixed as equity falls, so each loss is a larger *fraction* of what remains. Accelerates into ruin. | **Yes.** Donchian at 1% with pyramiding ruins on **2019-04-11**; several configurations end with a negative balance. |
| **Turtle** (fixed-fractional, compounding) | Size shrinks with equity, so losses shrink in absolute terms. Never reaches zero, but decays toward it. | **No.** Verified: minimum equity $0.00 across every run. |

Fixed-fractional sizing is genuinely safer in the narrow sense that it cannot blow
through zero — but "cannot go bankrupt" is not "will not lose everything". On a
negative edge it converts bankruptcy into an asymptotic decay, which looks better on a
chart and is equally fatal.

**A concentration warning that applies regardless of edge.** Peak concurrent exposure
reached **11 units without pyramiding and 16 with it**, and peak open risk reached
**77–90% of equity** at the 1% setting. The Turtle bloc caps (6 per correlated group)
are too loose for 12 FX pairs, which are far more correlated than the original Turtle
portfolio of currencies, bonds, metals and grains. A USD-bloc shock moves eight of
these twelve pairs at once. If this sizing is ever used, the correlation caps need to
be rebuilt around a measured correlation matrix, not asset-class labels.

*(The >100% "peak open risk" figures in the raw output for constant sizing are a
metric artifact near ruin — risk measured against an equity base approaching zero.)*

---

## 7. Verification

18 acceptance tests, all passing (`verify_turtle.py`):

**Sizing arithmetic** — a unit risks exactly 1% of equity per N and 2% at the 2N stop,
checked across five pairs spanning all four quote currencies; a single-unit stop-out
reconstructed from its own P&L recovers the intended risk to the dollar.
**Currency conversion** — 1 pip on 100k units: $10.00 EURUSD and GBPUSD, $8.71 USDJPY,
$13.11 EURGBP (correctly above $10 for a GBP quote).
**Engine invariants** — pyramiding never exceeds 4 units; exits are a closed set;
every trade exits at or after entry.
**Look-ahead** — the entry bar is always exactly the bar after the signal bar; trades
completed before a truncation point are bit-identical when all later bars are
destroyed (3,019 vs 3,019 trades).
**Ruin handling** — fixed-fractional sizing never goes negative; after a constant-sizing
ruin the curve is frozen with no further trading.
**Determinism** — two runs give identical equity curves.

**Limitations:** exits resolved at 4H, not the 5m data on disk; no commission beyond
the spread; N computed on bid bars; the ½N add levels are checked against bar extremes,
which the one-add-per-bar rule mitigates but does not eliminate.

---

## 8. Conclusion

Neither change rescues these signals, and the reasons are different in kind:

- **Removing the cap was directionally right** and confirms the holding-cap study's
  mechanism — longer holds mean bigger moves per trade and less cost drag. It
  triples the in-sample edge. It cannot fix a signal whose sign is wrong out-of-sample.
- **Turtle sizing is not a strategy input.** It is a monotone amplifier of whatever
  edge exists. Applied to +0.31 N in-sample it produces +2124%; applied to the same
  signal's −0.34 N out-of-sample it produces −99%. Any positive result from a sizing
  change should be read as leverage, not alpha.
- **Pyramiding is a real strategy change, and it is harmful here** — worse in 6 of 6
  comparisons, roughly doubling the out-of-sample loss. It is a leveraged bet on trend
  persistence, which is precisely the property these studies have repeatedly failed to
  find at this horizon.

The binding constraint has not moved. Across four studies it remains: **no reliable
directional edge at 4H after 2022**, against a spread that costs ~0.06 ATR per round
trip. Position sizing operates downstream of that constraint and cannot relieve it.

If the Turtle framework is of interest, the honest place to test it is the timeframe
it was designed for. The Turtles traded **daily** bars with holding periods of weeks to
months, where a 20-period N spans a month of price action rather than three days. The
`1D/` data is already on disk, and the same 2N stop and ½N pyramiding become a far
more plausible bet when the underlying move is measured in weeks.

---

## 9. Reproduction

| File | Purpose |
|---|---|
| `turtle.py` | N, unit sizing, USD conversion, portfolio scan, pyramiding, caps, ruin handling |
| `turtle_study.py` | signal construction (Donchian / BB / BB low-ATR) and Turtle exits |
| `turtle_grid.py` | §5 — risk × sizing × pyramid grid |
| `verify_turtle.py` | §7 — 18 acceptance tests |

Outputs: `turtle_grid.csv`, `turtle_curves.pkl`.
Environment: Python 3.11, pandas 3.0.2, numpy 2.4.4. Deterministic.
