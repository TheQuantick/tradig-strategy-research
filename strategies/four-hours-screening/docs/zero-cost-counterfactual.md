# The Zero-Cost Counterfactual

**Question:** how do the results change if trading cost were zero?
**Method:** every strategy in the programme run twice on identical signals — once on
the real bid/ask book, once on a synthetic book with `bid = ask = mid`. Signals,
brackets, state machine and splits are identical; only the spread changes.
**Date:** 2026-09-20. Sixth document in this series.

---

## 1. Answer, and a correction

**Zero cost rescues almost nothing.** Across 28 strategy-window combinations, removing
the spread entirely flips exactly **two** from losing to winning, and neither is
statistically significant.

| | Net-positive | Gross-positive | Flipped by zero cost |
|---|---|---|---|
| In-sample | 8 / 14 | 9 / 14 | 1 (t = 0.46) |
| **Out-of-sample** | **1 / 14** | **2 / 14** | **1 (t = 0.60)** |

Fifteen of the 28 combinations are negative **even at zero cost** — the signal is
simply wrong, and no execution improvement can help.

**This corrects a claim I made in three earlier documents.** I repeatedly described
cost as "the binding constraint" and recommended chasing cheaper execution. That is
true for exactly one finding in the whole programme (§3). For everything else the
constraint is that the signal does not predict direction out-of-sample, and the spread
is a secondary detail. The earlier framing overstated cost's role.

---

## 2. Full results

Per trade, in ATR units. Turtle rows are in N units (N = 20-period ATR).

| TF | Strategy | Window | Trades | Net | Gross | Cost | Verdict |
|---|---|---|---|---|---|---|---|
| 4H | S1 breakout | IS | 7,464 | +0.021 | +0.070 (t 4.41) | 0.049 | positive either way |
| 4H | S1 breakout | **OOS** | 4,808 | −0.125 | **−0.042 (t −2.17)** | 0.083 | signal wrong |
| 4H | S2 squeeze breakout | OOS | 1,642 | −0.112 | −0.027 (t −0.81) | 0.085 | signal wrong |
| 4H | S3 low-ATR breakout | IS | 2,422 | +0.055 | +0.111 (t 3.88) | 0.056 | positive either way |
| 4H | S3 low-ATR breakout | **OOS** | 1,659 | −0.161 | **−0.053 (t −1.58)** | 0.108 | signal wrong |
| 4H | S4 fade | OOS | 5,256 | −0.071 | −0.001 (t −0.07) | 0.069 | signal wrong |
| 4H | S5 low-ATR fade | **OOS** | 1,791 | −0.081 | **+0.020 (t 0.60)** | 0.100 | *cost-killed, not significant* |
| 4H | S6 straddle | OOS | 4,762 | −0.583 | **−0.482 (t −25.3)** | 0.101 | signal wrong |
| 4H | spec frozen | OOS | 978 | −0.151 | −0.095 (t −1.24) | 0.056 | signal wrong |
| 1D | BB breakout | OOS | 671 | −0.180 | **−0.151 (t −3.08)** | 0.029 | signal wrong |
| 1D | Donchian-20 | OOS | 762 | −0.202 | **−0.170 (t −3.76)** | 0.032 | signal wrong |
| 1D | MR composite | OOS | 257 | +0.327 | +0.339 (t 2.35) | 0.012 | positive either way |
| 4H | Turtle | OOS | 2,690 | −0.202 | **−0.139 (t −2.50)** | 0.063 | signal wrong |
| 4H | Turtle + pyramid | IS | 3,085 | −0.056 | +0.064 (t 0.46) | 0.119 | *cost-killed, not significant* |
| 1D | Turtle | IS | 882 | −0.204 | −0.151 (t −1.60) | 0.054 | signal wrong |
| 1D | Turtle | **OOS** | 357 | −0.473 | **−0.314 (t −2.53)** | 0.159 | signal wrong |
| 1D | Turtle + pyramid | OOS | 260 | −1.203 | **−1.105 (t −4.02)** | 0.097 | signal wrong |

Three things stand out.

**The breakout failures are real, not cost artifacts.** S1 remains significantly
negative out-of-sample at zero cost (t = −2.17), as do the 1D breakout (t = −3.08),
the 1D Donchian (t = −3.76) and the Turtle on both timeframes. Free trading would not
save any of them.

**The straddle is untouched.** −0.583 net becomes −0.482 gross. Cost accounts for only
0.10 of a 0.58 ATR loss; the remaining 83% is the strategy being genuinely adverse.

**The 1D strategies were already nearly cost-free.** With liquid execution their cost
is 0.012–0.032 ATR, so zero cost barely moves them. This settles a question left open
in the 1D study: the MR composite's failure had nothing to do with cost — it fails on
the VALID window, the long-only asymmetry and the dollar concentration, all of which
survive at zero cost unchanged.

---

## 3. The one genuine cost-killed finding

The wick-continuation signal (4H, long upper wick → higher forward return, 3-bar time
exit) is the single case where cost is the whole story:

| Split | Gross | Net |
|---|---|---|
| TRAIN | **+0.0279 (t 2.37)** | −0.0276 (t −2.35) |
| VALID | +0.0095 (t 0.63) | −0.0580 (t −3.83) |
| TEST | **+0.0418 (t 3.07)** | −0.0479 (t −3.49) |

Positive and significant in TRAIN and TEST at zero cost; negative and significant in
all three windows once the spread is paid. This is a real, three-split-consistent
directional edge that is **entirely consumed by the bid-ask spread** — the effect is
roughly half the round-trip cost.

It is also the only such case. One genuine signal out of 55 features, four strategy
families and two timeframes sits in the band where execution quality decides the
outcome. Everything else is either comfortably wrong or, in the MR composite's case,
comfortably cheap and still unproven.

---

## 4. What this means

1. **Cheaper execution is worth pursuing for its own sake, not as a rescue.** The
   liquid-window finding from the 1D study still stands — it saves ~0.08 ATR per round
   trip and improves every strategy. But it improves losing strategies into slightly
   less losing ones. It does not create edge.

2. **Stop attributing failures to costs.** For 15 of 28 combinations the gross result
   is negative, often significantly. When a backtest loses, the first diagnostic should
   be the gross/net decomposition — it takes one run on a mid-price book and
   immediately tells you whether you have an execution problem or a hypothesis problem.
   In this programme it was almost always the latter.

3. **The wick effect is the only thing worth a costs conversation.** If it is to be
   pursued, the question is not "is the signal real" — at zero cost it is significant
   in two of three splits — but "can it be captured for under ~0.03 ATR round trip".
   That is an execution-venue and order-type question (passive fills, tighter-spread
   brokers, avoiding the rollover), not a research question. Note that a passive fill
   introduces its own adverse selection, which this study does not model.

4. **The magnitude/direction asymmetry survives the counterfactual.** Zero cost does
   not make any directional signal work out-of-sample. The conclusion from the 1D
   study is unchanged and now better supported: the robust finding in this data is
   about magnitude, and magnitude alone does not pay in spot.

---

## 5. Reproduction

| File | Purpose |
|---|---|
| `zero_cost.py` | §2 — every strategy run on the real book and on a `bid = ask = mid` book |

Output: `zero_cost.csv`. The wick figures in §3 come from the same `midify()` helper
applied to `wick_sim.py`'s configuration.
Environment: Python 3.11, pandas 3.0.2, numpy 2.4.4. Deterministic.
