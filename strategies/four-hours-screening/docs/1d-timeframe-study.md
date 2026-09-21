# The 1D Timeframe — Everything Re-Run on Daily Bars

**Scope:** the whole programme repeated on daily bars: data quality, cost structure,
compression, the 43-feature causal screen, strategy simulation, and the Turtle system.
**Span:** 2014-01-01 → 2026-09-01, 3,296 daily bars per pair, 12 FX pairs.
**Date:** 2026-09-20. Fifth document in this series.

---

## 1. Bottom line

**The recommendation I made in the two previous documents was wrong, and this study
refutes it.** I argued that moving to 1D would relieve the cost constraint because
"the same spread sits against a much larger ATR". The spread is *not* the same.

| | 4H | 1D |
|---|---|---|
| Median spread paid at entry | 0.85 pips | **5.72 pips** |
| Median ATR | 31 pips | 81 pips |
| **Round-trip cost** | **0.062 ATR** | **0.132 ATR** |

Daily bars are anchored to the 21:00/22:00 UTC rollover — the single widest-spread
moment of the day. ATR grows ~2.6× from 4H to 1D (volatility scales with √time), but
the spread at the daily boundary is ~6× the daytime level. **Trading the daily bar
open is 2.1× more expensive than 4H, not cheaper.**

The rest of the findings:

| Question | Answer |
|---|---|
| Can the cost penalty be avoided? | **Yes.** Deferring the fill into the 08:00–16:00 UTC window cuts the spread from 1.80 to 0.30 pips (EURUSD) for ~12 hours of delay, and improves every strategy tested. |
| Does compression→expansion hold on 1D? | Directionally yes (12/12 pairs on TEST) but **much weaker** — a 0.24 ATR gap vs 1.05 at 4H — and still symmetric. |
| Do breakouts work on 1D? | **No.** BB breakout OOS −0.180 ATR (t = −3.69), Donchian-20 −0.202 (t = −4.51). Same verdict as 4H. |
| Is anything different on 1D? | **Yes — momentum inverts consistently.** On daily bars the trend family is *negatively* signed in all three splits at every horizon. Sign retention on TEST is 10/12 (p = 0.039), **above** chance — the opposite of the 4H result. |
| Does that mean-reversion signal survive validation? | **No.** It is flat in VALID, entirely long-side, and is one correlated USD bet rather than 12 independent signals. |
| Does the Turtle work on 1D? | **No — it is worse than on 4H.** Negative in both windows (IS −0.204 N, OOS −0.473 N). |

---

## 2. Data quality

| Check | Result |
|---|---|
| Bars per pair | 3,296, identical grid across all 12 |
| Span | 2014-01-01 → 2026-09-01 |
| Duplicate / non-monotonic timestamps | 0 |
| OHLC coherence violations | 2 (EURGBP, USDCHF), sub-pip — repaired and recorded |
| Crossed spread | 1 bar (EURGBP) |
| Gaps | 24h weekdays, 72h weekends. No outages. |

**Verdict: PASS.** Daily bars start at 21:00/22:00 UTC of the *previous* calendar day
— the same convention that caused the look-ahead leak documented in the price-action
study, and the reason §3 matters.

---

## 3. The cost structure — why 1D is more expensive

Median entry spread by 4H session slot, averaged across the 12 pairs:

| UTC slot | 00-04 | 04-08 | 08-12 | 12-16 | 16-20 | **20-24** |
|---|---|---|---|---|---|---|
| Spread (pips) | 0.97 | 0.94 | 0.88 | 0.85 | 0.87 | **5.72** |

The 20–24 slot contains the daily bar boundary. The penalty is 6.5× and it is not
subtle. Per-pair round-trip cost in ATR units:

| Pair | 4H | 1D | 1D / 4H |
|---|---|---|---|
| EURUSD | 0.021 | 0.049 | 2.3× |
| USDJPY | 0.023 | 0.070 | 3.0× |
| GBPJPY | 0.065 | 0.151 | 2.3× |
| NZDJPY | 0.077 | 0.223 | 2.9× |
| **Mean** | **0.062** | **0.132** | **2.1×** |

Not one pair is cheaper on 1D.

### The fix: defer execution into the liquid session

A daily signal forms at the 22:00 close but nothing forces execution there. Deferring
the fill to the first 4H bar starting in the 08:00–16:00 UTC window (London and the
London–NY overlap) costs ~12 extra hours of delay — whose price drift is paid for
honestly, because the fill uses that later bar's actual price — and collapses the
spread:

| Mode | Fill hours | Median spread (EURUSD) | Median lag |
|---|---|---|---|
| `daily_open` | 21:00/22:00 | 1.80 pips | 24h |
| `liquid` | 09:00/10:00 | **0.30 pips** | 36h |

It improves **every** strategy tested, by 0.02–0.12 ATR per trade:

| Strategy | `daily_open` OOS | `liquid` OOS |
|---|---|---|
| BB breakout | −0.2519 | **−0.1800** |
| Donchian-20 | −0.2166 | **−0.2015** |
| MR trend fade | −0.0822 | **+0.0042** |

This is the one unambiguously actionable result in the document, and it applies to any
daily-signal system on this data. All subsequent sections use `liquid` execution.

---

## 4. Compression on 1D — much weaker

Mean forward 5-day range in ATR units, by ATR percentile bucket:

| ATR rank | TRAIN | VALID | TEST |
|---|---|---|---|
| 0.0–0.2 (compressed) | 2.435 | 2.426 | 2.349 |
| 0.4–0.6 | 2.243 | 2.285 | 2.200 |
| 0.8–1.0 (extended) | 2.191 | 2.322 | 2.104 |

The effect survives — 11/12, 10/12 and 12/12 pairs — but the compressed-minus-extended
gap is **0.24 ATR against 1.05 ATR at 4H**. Volatility clustering is largely an
intraday phenomenon; by daily bars most of it has been averaged away.

And it is still symmetric. Most-compressed quintile, TRAIN: MFE 1.170 vs MAE 1.265.
The 4H conclusion carries over unchanged — compression forecasts magnitude, not
direction.

---

## 5. The genuinely different result: momentum inverts on 1D

Sign retention when selecting on TRAIN (43 features, non-overlapping samples):

| Horizon | Features with \|TRAIN t\|>1.5 | Sign kept on TEST | Binomial p |
|---|---|---|---|
| 3 days | 8 | 5 | 0.73 |
| 5 days | 7 | 5 | 0.45 |
| **10 days** | **12** | **10** | **0.039** |
| 20 days | 2 | 2 | 0.50 |

At 10 days retention is **above** chance — the mirror image of the 4H result, where it
was significantly *below* chance. And a coherent family is sign-consistent across all
three splits, all **negative**:

| Feature | TRAIN | VALID | TEST |
|---|---|---|---|
| `in_roc10` | −0.782 | −0.482 | −0.438 |
| `in_ema50_200` | −0.685 | −0.295 | −1.152 |
| `in_macd_hist` | −0.331 | −0.824 | −0.631 |
| `w_px_vs_ema` | −0.393 | −0.319 | −0.714 |
| `in_ema20_50` | −0.315 | −0.353 | −0.695 |
| `pa_mom10` | −0.448 | −0.022 | −0.949 |

`in_ema50_200` is negative and consistent at *every* horizon tested (3, 5, 10 days).
Read plainly: **on daily FX, the stronger the medium-term trend, the lower the
forward return.** Trend exhaustion, not trend continuation.

The decile spreads (0.4–1.15 ATR) are an order of magnitude above the liquid-execution
cost, so unlike everything found at 4H, this clears the cost floor with room to spare.
It was worth taking seriously.

---

## 6. …and why it does not survive validation

Best configuration by IS (chosen on TRAIN+VALID only, from a 144-config sweep):
**MR composite, no stop, 3 ATR target, 20-day cap, liquid execution.**

Encouragingly, **11 of the 12 best-IS configurations are OOS-positive** — the first
time that has happened anywhere in this programme. Then the validation:

**The three splits read separately:**

| Split | n | Mean ATR | t | vs randomised-direction null |
|---|---|---|---|---|
| TRAIN | 405 | +0.209 | 1.42 | 93rd percentile |
| **VALID** | **245** | **−0.020** | **−0.10** | **51st percentile** |
| TEST | 257 | +0.327 | 2.26 | 98th percentile |

VALID sits *exactly* on its null. A strategy positive in the first and third windows
and null in the middle one is not a stable edge. (VALID is 2020–2022 — the COVID
dislocation and the 2022 dollar surge, the most strongly trending stretch in the
sample. A trend-fading strategy failing precisely there is mechanistically coherent,
but it makes the signal regime-dependent, not robust.)

**The edge is entirely one-sided:**

| Side | n | Mean ATR | t |
|---|---|---|---|
| Long | 381 | **+0.434** | **3.15** |
| Short | 526 | −0.003 | −0.02 |

A genuine mean-reversion effect should be roughly symmetric. This one is not.

**It is one macro bet, not twelve signals.** Decomposing by dollar exposure:

| USD side | n | Mean ATR |
|---|---|---|
| Long USD | 309 | **+0.321** |
| Short USD | 221 | −0.008 |

All of it is in long-dollar positions. In 42 of 139 active months, five or more pairs
took the *same* dollar side simultaneously; mean pairwise correlation of monthly P&L
across pairs is 0.163. With roughly six concurrent correlated positions, the effective
sample is smaller than the trade count by a factor of about √(1 + 5×0.163) ≈ 1.35,
which deflates the TEST t-statistic from 2.26 to roughly **1.67** — before accounting
for having selected from 144 configurations.

**Verdict: not established.** What looked like daily mean reversion is a single
directional dollar exposure, expressed twelve times, over a period in which the dollar
was broadly strong. Per-pair, no single pair reaches t = 1.8.

---

## 7. Breakouts and the Turtle on 1D

Breakouts fail exactly as they did at 4H (liquid execution, 1 ATR stop / 2 ATR target
/ 10-day cap):

| Strategy | IS | OOS |
|---|---|---|
| BB breakout | +0.0163 (t 0.48) | **−0.1800 (t −3.69)** |
| Donchian-20 breakout | +0.0091 (t 0.29) | **−0.2015 (t −4.51)** |

### The Turtle system on its native timeframe

The previous document recommended testing the Turtle on daily bars, "where it was
designed to work". It has now been tested — 20-day Donchian entry, 20-day N, 2N stop,
½N pyramiding to 4 units, 10-day channel exit — and it is **worse on 1D than on 4H**:

| | 4H (IS / OOS) | **1D (IS / OOS)** |
|---|---|---|
| No pyramiding | +0.034 N / −0.202 N | **−0.204 N / −0.473 N** |
| With pyramiding | −0.056 N / −0.368 N | **−0.353 N / −1.202 N** |

t-statistics on 1D: −2.19 (IS) and −4.18 (OOS) without pyramiding. Win rate 30%,
falling to 20% with pyramiding. Every equity configuration loses; at the Turtle's own
1% risk per N with fixed-fractional sizing the account ends at **$902 from $100,000**
(−92.8% in-sample alone). Pyramiding hurts on daily too, confirming the 4H finding on
an independent timeframe.

Two reasons this is not surprising in hindsight. The rollover-anchored spread (§3)
costs the Turtle 0.13 ATR per round trip on a signal with no edge. And the original
Turtles traded a genuinely diversified futures portfolio — grains, metals, bonds,
rates and currencies — in the 1980s; twelve FX spot pairs sharing a dollar factor is
neither the same universe nor the same diversification.

---

## 8. Verification

14 acceptance tests, all passing (`verify1d.py`):

**Causality** — daily RSI, ROC and ATR at bar *t* reproduced by hand from bars ≤ *t*;
forward targets `y5`/`y10` reproduced from future bars only; the weekly context is
never available before its own week has closed (0 leaking weeks of 662 — checked
directly after the analogous 4H bug).
**Execution bridge** — every fill is at or after the daily bar's close in both modes
(minimum lag 12h for `liquid`); liquid fills land inside 08:00–16:00 UTC; liquid
execution demonstrably pays a smaller spread (0.30 vs 1.80 pips).
**Split hygiene** — TRAIN < VALID < TEST with no overlap; TRAIN-frozen thresholds
unchanged when VALID and TEST are destroyed.
**Engine** — signal always precedes entry; entry precedes exit; longs fill at ask open
and shorts at bid open to machine precision; two runs produce identical trade logs.

**Limitations:** barriers resolved on 4H bars (finer than the daily signal cadence, so
better than the earlier daily-only resolution, but not tick level); no commission
beyond the spread; the deferred-execution drift is measured on this sample only.

---

## 9. Conclusions

1. **Correct the earlier recommendation.** 1D is not cheaper than 4H; it is 2.1×
   more expensive when traded at the bar boundary. Cost per trade must be measured at
   the actual fill moment, never inferred from timeframe.

2. **Execution timing is worth more than any signal found in five studies.** Moving
   the fill from the rollover into the London session saves ~0.08 ATR per round trip —
   larger than every edge measured anywhere in this programme. It costs nothing but
   patience. If one thing from this work goes into production, it is this.

3. **The direction of the anomaly flips with timeframe.** 4H momentum was positive
   pre-2022 then inverted; 1D momentum is *consistently negative* across all three
   splits. These are different phenomena, and any model spanning both timeframes needs
   to treat them separately rather than assuming a shared trend factor.

4. **The daily mean-reversion signal is a dollar bet.** It should not be traded as
   twelve independent positions, and its statistics should not be computed as though
   it were. If the underlying idea is worth pursuing, the honest form is a single
   USD-factor position sized once — which also makes its low effective sample size
   visible rather than hidden.

5. **The Turtle question is closed** for this data. It fails on 4H and fails worse on
   1D, before and independently of sizing.

**What would actually move this forward:** every negative result across five studies
is a failure to predict *direction*, while the one robust, repeatedly-confirmed
finding is that compression predicts *magnitude*. That asymmetry has been consistent
across two timeframes, 55 features, and four strategy families. It points away from
directional entry rules and toward instruments where magnitude alone pays — which in
FX means options rather than spot. Nothing in the spot data examined here is likely to
reward further entry-signal search.

---

## 10. Reproduction

| File | Purpose |
|---|---|
| `d1.py` | daily feature library, weekly as-of context, daily→4H execution bridge |
| `screen1d.py` | §4, §5 — compression and the three-way feature screen |
| `mr1d.py` | daily signals executed on 4H bars, both fill modes |
| `mr1d_sweep.py` | §6 — 144-configuration bracket sweep |
| `mr_validate.py` | §6 — three-way read, per-pair/year/side, mirrored-direction control |
| `turtle1d.py` | §7 — the Turtle system on daily bars |
| `verify1d.py` | §8 — 14 acceptance tests |

Outputs: `screen1d_H{3,5,10,20}.csv`, `mr1d_results.csv`, `mr1d_sweep.csv`,
`turtle1d_grid.csv`. Environment: Python 3.11, pandas 3.0.2, numpy 2.4.4. Deterministic.
