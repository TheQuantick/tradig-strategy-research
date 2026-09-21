# Price Action & Classic Indicators on 4H FX — Exploratory Findings

**Scope:** `data/interim`, 12 FX pairs, 4H bid/ask bars, plus 1D bars for higher-timeframe context.
**Span:** 2014-09-01 → 2026-09-02 (18,712 bars per pair).
**Date of analysis:** 2026-09-20.
**Status: EXPLORATORY.** No Bollinger inputs are used anywhere in this study.
Companion document: `4h-large-move-pattern-research.md`.

---

## 0. What changed versus the previous study

The Bollinger study used a two-way IS/OOS split and still produced 70 "in-sample
positive" configurations, none of which survived. That is a split design that makes
selection too cheap. This study therefore uses a **three-way split**:

| Window | Dates | Role |
|---|---|---|
| **TRAIN** | 2014-09-01 → 2019-12-31 | 8,312 bars/pair. Feature selection happens here **only**. |
| **VALID** | 2020-01-01 → 2022-12-31 | 4,683 bars/pair. Survivors filtered here. |
| **TEST** | 2023-01-01 → 2026-09-02 | 5,717 bars/pair. Read **once**. |

Two further changes, both of which mattered:

- **Non-overlapping sampling.** With a 12-bar horizon and one observation per bar,
  observations overlap 12-fold and t-statistics inflate by roughly √12. Every number
  below samples every *H*-th bar instead. This is the single easiest way for a screen
  of this kind to fool itself.
- **The headline test is sign retention, not significance.** Of the features selected
  on TRAIN, how many keep their sign on VALID and then TEST? Under the null that is
  50% at each stage. This is robust to the cross-pair correlation that makes pooled
  t-statistics optimistic across 12 correlated FX pairs.

As with the previous study, this one **reads inside the frozen specification's OOS
window** (2023-01-01 onward, per `../../bb-breakout-standard/docs/bollinger-squeeze-breakout-fx-spec.md` §9). Treat
everything here as hypothesis generation requiring a genuinely unseen window.

---

## 1. Bottom line

| Question | Answer |
|---|---|
| Does any price-action or indicator feature predict 4H direction? | **No — nothing survives all three splits with a tradeable effect size.** |
| Does combining all 55 features help? | **No.** Ridge IC decays 0.034 → 0.004 → −0.011; validation chose maximum shrinkage. |
| Is anything statistically real? | **Yes — wick continuation at 12h.** Sign-consistent across all three splits. But it is **~half the size of the spread**, so it loses money in every split including TRAIN. |
| Is there a pattern in the failures? | **Yes, and it is the most useful result here.** Trend/momentum features invert systematically — but the inversion is a 2023–2025 episode, and 2026 has already flipped back. |

A methodological finding worth as much as any of the above: **the first version of this
analysis contained a look-ahead leak that produced a t-statistic of 16.** It is
documented in §2 because the same bug is latent in any project that joins daily bars
to intraday bars by calendar date.

---

## 2. A look-ahead bug, and why it is worth reporting

The first run of the screen produced three spectacular features — daily price
vs. daily EMA20, daily 5-day return, daily RSI — at t ≈ 14–16 on TRAIN, an order of
magnitude stronger than anything else tested.

They were leaking. **Dukascopy daily bars start at 21:00 or 22:00 UTC of the previous
calendar day**, so the bar labelled `2014-01-01 22:00` actually covers 22:00 Jan 1 →
22:00 Jan 2. Joining daily to 4H on calendar date therefore hands a 4H bar at 09:00 a
daily bar that will not close until 22:00 that night — thirteen hours of future
information. Shifting by one day does not fix it; it still leaves the whole trading
day overlapping.

The fix is an as-of join on the daily bar's **availability time** — the timestamp of
the *next* daily bar, since a daily bar is only complete when its successor begins:

```python
out["avail"] = d.bar_start_ts.shift(-1)          # complete only when the next one starts
pd.merge_asof(df, out, left_on="ts", right_on="avail", direction="backward")
```

After the fix those three features are ordinary — and at H=12 they are *negative* on
TEST. A regression test now asserts both that the naive join reads the future
(it does, for **100%** of rows) and that the shipped join never does (verified against
as-of truth for all 18,712 bars).

This matters beyond this study: any feature built from `1D/` and merged onto `4H/`,
`1H/`, `15m/` or `5m/` by date is exposed to the same bug, and it flatters results
enormously rather than subtly.

---

## 3. Feature library

55 features, all strictly causal, none Bollinger-derived.

**Price action (25):** momentum at 1/3/6/12/24/60 bars (ATR-normalised); body, upper
wick, lower wick and close-location-value as fractions of bar range; bar range / ATR;
gap from prior close; consecutive up/down run length; inside, outside and engulfing
bars; pin-bar measure (lower wick − upper wick); Donchian position, distance to the
20- and 50-bar high/low, and Donchian breakout flags — all computed on windows ending
at *t−1* so the current bar cannot help define the level it is tested against.

**Indicators (18):** RSI(14) and RSI(4); Stochastic %K; Williams %R; MACD and MACD
histogram (ATR-normalised); ADX(14) and the ±DI difference; CCI(20); Kaufman
efficiency ratio; price vs EMA20/EMA50; EMA20−EMA50 and EMA50−EMA200 spreads; EMA20
slope; Keltner position; ATR percentile rank; ROC(10).

**Calendar (5):** 4H session slot (DST-corrected), day of week, day of month,
month-end flag, month.

**Daily context (4):** daily price vs EMA20, daily EMA slope, daily RSI, daily 5-day
return — joined as-of daily completion (§2).

**Cross-sectional (3):** USD-factor momentum and JPY-factor momentum expressed in each
pair's own direction, and 12-bar relative strength versus the 12-pair average.

Target: forward **mid** return over *H* bars, divided by ATR at the signal bar.
Mid prices are used so the measurement is not confounded by the spread; costs are
then added back explicitly in §6.

---

## 4. The screen: nothing survives

Metric: decile long-short spread of the forward return, in ATR units, deciles computed
per pair within each split.

**Sign retention, selecting on TRAIN:**

| Horizon | Top-5 kept on VALID | on TEST | Top-20 on VALID | on TEST | (null) |
|---|---|---|---|---|---|
| H=6 (24h) | 1/5 | **0/5** | 7/20 | **2/20** | 2.5 / 10 |
| H=12 (48h) | 2/5 | 1/5 | 11/20 | **4/20** | 2.5 / 10 |

Not merely "no better than chance" — **materially worse**. Applying the filter
"TRAIN |t| > 2 **and** VALID same sign with |t| > 1" leaves **2 of 55** features at
H=6 and **2 of 55** at H=12, and both sets then fail on TEST.

The strongest raw TRAIN signals and what became of them:

| Feature | TRAIN spread (t) | VALID spread (t) | TEST spread (t) |
|---|---|---|---|
| `pa_mom12` (12-bar momentum) | +0.134 (2.26) | −0.073 (−0.96) | **−0.322 (−4.61)** |
| `in_macd_hist` | +0.128 (2.20) | +0.039 (0.53) | **−0.191 (−2.83)** |
| `in_ema20_slope` | +0.124 (2.14) | +0.009 (0.12) | **−0.218 (−3.13)** |
| `in_stoch` / `in_wpr` | +0.144 (2.37) | −0.096 (−1.23) | −0.142 (−2.01) |
| `pa_donch20` | +0.109 (1.76) | −0.093 (−1.19) | −0.160 (−2.27) |
| `xs_usd_mom12` | +0.194 (2.64) | +0.303 (3.15) | −0.107 (−1.16) |

Note `xs_usd_mom12`: it is the one feature that got *stronger* from TRAIN to VALID
(t 2.64 → 3.15) and would have passed any two-way IS/OOS design. It then fails on TEST.
That is precisely what the third split is for.

---

## 5. The real finding: systematic inversion, and its timeline

Among features with a genuine TRAIN signal (|t| > 1.5), sign retention on TEST:

| Horizon | Features | Sign kept on TEST | Binomial p |
|---|---|---|---|
| H=3 (12h) | 15 | 7 | 1.00 |
| **H=6 (24h)** | 17 | **2** | **0.0023** |
| **H=12 (48h)** | 21 | **4** | **0.0072** |
| H=24 (96h) | 5 | 3 | 1.00 |

The inversion is real, significant, and **concentrated at the 1–2 day horizon** —
exactly the holding period a 4H breakout system uses. It does not appear at 12 hours
or at 4 days. This independently reproduces the Bollinger study's central result on a
completely different feature set.

**But the timeline matters more than the fact.** 12-bar momentum decile spread by year:

| Year | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | **2023** | 2024 | **2025** | **2026** |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Spread (ATR) | +0.64 | −0.05 | −0.00 | +0.42 | +0.34 | +0.49 | +0.71 | **−0.89** | −0.26 | **−0.58** | **+0.33** |
| t | 2.69 | −0.19 | −0.01 | 1.54 | 1.40 | 1.72 | 2.65 | **−3.22** | −0.85 | **−2.39** | **1.24** |

Three things follow, and the third is the important one:

1. **2022 was strongly trend-positive** (+0.71, t=2.65). That is why momentum features
   still looked healthy through the VALID window and only broke in TEST.
2. **2023 and 2025 were sharply trend-negative.** 2023 (−0.89, t=−3.22) is the same
   year the Bollinger study isolated as catastrophic — now confirmed on an independent
   feature set, which rules out a strategy-specific explanation.
3. **2026 has flipped back positive** (+0.33). So this is **regime oscillation, not a
   structural death of momentum.** Any conclusion of the form "trend-following no
   longer works on 4H FX" is contradicted by the most recent data in the file — and,
   equally, building a contrarian system on the 2023–2025 inversion would be fitting
   to a regime that has already turned.

---

## 6. The one sign-consistent candidate — and why it still loses

Ranking by the **weakest** split rather than the strongest (score = min |t| across all
three, sign required to match) leaves one candidate with any strength: **wick
continuation at H=3 (12 hours).**

| Feature | TRAIN | VALID | TEST |
|---|---|---|---|
| `pa_uwick` (upper wick fraction) | +0.100 (t 3.21) | +0.060 (t 1.55) | +0.072 (t 2.04) |
| `pa_pin` (lower − upper wick) | −0.042 (t −1.30) | −0.062 (t −1.61) | −0.079 (t −2.27) |
| `pa_lwick` (lower wick fraction) | −0.074 (t −2.34) | −0.035 (t −0.88) | −0.018 (t −0.50) |

A long **upper** wick precedes a **higher** forward return; a long **lower** wick a
lower one. This is the opposite of the textbook pin-bar reversal reading — the
rejection continues rather than reverses. Per-pair: positive in 9/12 (TRAIN),
7/12 (VALID), 10/12 (TEST).

It is also real but **small, and only in the extreme decile** (the bottom decile is
inconsistent), and it roughly halves when measured on mid rather than bid bars
(TEST +0.072 → +0.040), so part of it is a bid-side measurement artifact.

**The economics kill it:**

| Quantity | Value |
|---|---|
| TEST decile long-short spread (gross, mid) | **+0.072 ATR** |
| One-sided share a single trade can capture | ≈ **0.036 ATR** |
| Mean round-trip cost (spread paid twice) | **0.062 ATR** |

The gross edge is about **60% of the cost of capturing it**. Traded through the same
execution engine as the previous study — signal at close of *t*, fill at open of *t+1*,
longs buy the ask and sell the bid, thresholds frozen on TRAIN:

| Scheme | TRAIN | VALID | TEST |
|---|---|---|---|
| A: 3-bar time exit | −0.028 ATR (t −2.35) | −0.058 (t −3.83) | −0.048 (t −3.49) |
| B: 1 ATR stop / 2 ATR target / 12 bars | −0.042 ATR (t −3.10) | −0.036 (t −2.00) | −0.098 (t −6.05) |

**Negative in every split, including the one it was selected on.** This is the cleanest
result in the study: a statistically genuine, three-split-consistent, economically
worthless pattern. At 4H on these pairs, an effect must exceed roughly 0.06 ATR
(≈ 2 pips on a 31-pip ATR) before it is worth anything, and almost nothing in the
price-action or indicator literature clears that bar at this frequency.

---

## 7. Combining the features does not rescue it

Ridge regression on all 55 features, pooled across pairs; standardisation frozen on
TRAIN, penalty chosen on VALID, TEST read once.

| Horizon | | TRAIN | VALID | TEST |
|---|---|---|---|---|
| **H=3** | Spearman IC | 0.0339 | 0.0045 | **−0.0109** |
| | Decile spread (ATR) | +0.191 | +0.067 | **−0.070** |
| | Traded, net of spread | +0.019 (t 1.44) | −0.005 (t −0.26) | **−0.106 (t −6.84)** |
| **H=12** | Spearman IC | 0.0434 | 0.0037 | **−0.0178** |
| | Decile spread (ATR) | +0.508 | −0.029 | **−0.291** |
| | Traded, net of spread | +0.127 (t 2.93) | −0.006 (t −0.10) | **−0.146 (t −2.99)** |

The information coefficient decays to zero by VALID and turns negative on TEST. The
validation step selected the **largest penalty offered (1e5)** — i.e. maximum
shrinkage — which is the optimiser saying the features carry almost nothing that
generalises. Even in TRAIN, where the model is fitted, the traded edge is marginal.

---

## 8. Verification

12 acceptance tests, all passing (`verify2.py`):

**Look-ahead** — RSI, ADX, CCI, efficiency ratio, ATR, momentum and Donchian position
at bar *t* are bit-identical when every bar after *t* is destroyed; targets `y3`/`y12`
reproduced by hand from future bars only; daily features change only on the first 4H
bar at or after a daily close (21:00/22:00 UTC, or 01:00/02:00 across a DST shift).
**Regression test for the §2 bug** — asserts the naive calendar-date join *would* read
unclosed daily bars (100% of rows), and that the shipped as-of join never does,
checked against as-of truth for all 18,712 bars.
**Split hygiene** — TRAIN ends before VALID starts, VALID before TEST; TRAIN-frozen
thresholds unchanged when VALID and TEST are destroyed; sampled indices spaced exactly
*H* apart.

The execution engine is unchanged from the previous study and retains its own 14
passing tests (correct bid/ask sides, gap fills, no stop better than −1R, no
overlapping positions, determinism, null calibration).

**Limitations:** exits resolved at 4H, not the 5m data available on disk; no commission
modelled beyond the spread, so all results are optimistic; portfolio correlation across
12 pairs is not modelled, and the pooled t-statistics are therefore optimistic — which
is why sign retention, not significance, is the headline test.

---

## 9. What this means for the project

**Ruled out at 4H on these 12 pairs:** momentum, trend, oscillator, Donchian breakout
and candlestick-pattern features as standalone directional signals, individually
(55 features × 4 horizons) and in combination (ridge). The failure is not marginal —
the combined model's IC is *negative* on TEST.

**What the evidence actually supports:**

1. **The binding constraint at 4H is cost, not signal discovery.** The one honest
   pattern found is 0.036 ATR against a 0.062 ATR round trip. Before testing any new
   4H idea, ask whether its plausible effect size clears ~0.06 ATR; most classical
   technical signals do not. This argues for moving *up* the timeframe — the 1D data
   is already on disk and carries the same spread against a much larger ATR — rather
   than testing more indicators at 4H.

2. **Direction at 4H looks regime-dependent rather than absent.** Momentum paid in
   2016, 2019–2022 and again in 2026; it was punished in 2023 and 2025. A regime
   classifier that decides *whether to be trend-following or contrarian* is a
   different and more promising problem than another entry signal — but note the
   previous study's finding that compression predicts magnitude and not direction, so
   the classifier will need an input that is not volatility-based.

3. **Do not build the contrarian version.** The inversion is significant
   (p = 0.002–0.007), which makes it tempting. But 2026 has already flipped back
   positive, so a system fitted to 2023–2025 would be fitted to a regime that has
   ended.

**Not recommended:** more single-indicator screens at 4H. This study covered the main
families with a stricter protocol than the previous one and the answer was uniformly
negative; the marginal value of a 56th feature is very low.

---

## 10. Reproduction

| File | Purpose |
|---|---|
| `features2.py` | 55-feature causal library, daily as-of join, three-way split |
| `screen2.py` | §4 — decile spread screen, sign-retention cascade |
| `consistency.py` | §5, §6 — rank by weakest split; inversion diagnostic |
| `wick.py` | §6 — the wick candidate: per-pair, mid-bar, economics |
| `wick_sim.py` | §6 — wick traded through the execution engine |
| `model.py` | §7 — ridge on all features |
| `verify2.py` | §8 — 12 acceptance tests incl. the leak regression test |
| `sim.py`, `common.py` | execution engine and loader, unchanged from the previous study |

Outputs: `screen2_H{6,12}.csv`, `consistency_H{3,6,12,24}.csv`.
Environment: Python 3.11, pandas 3.0.2, numpy 2.4.4. Deterministic; all RNGs seeded.
