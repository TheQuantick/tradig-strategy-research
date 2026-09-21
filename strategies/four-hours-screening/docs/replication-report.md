# 8-pair replication on Discovery

**Status: the claim does not replicate.** Six instruments no grid has ever touched;
one frozen hypothesis set; result indistinguishable from zero edge. Confirmation still
unread.

This answers pass 2's own [open question 3](discovery-report-pass2.md#7-open-questions-for-the-originator).
Notebook: [`../notebooks/research_report.ipynb`](../notebooks/research_report.ipynb).

| | |
|---|---|
| Hypotheses (frozen before the run) | **101** — 93 from pass 2's shortlist + 8 ungated headline |
| Unseen instruments | GBPUSD, AUDUSD, NZDUSD, USDCAD, USDCHF, EURJPY |
| Reference instruments (not evidence) | EURUSD, USDJPY |
| Trials logged | 808 → **cumulative $N$ = 13,048** |
| Positive on unseen pairs | 153 / 606 (25.2%) |
| Expected under **zero edge** | **130.6 (21.6%) ± 9.4** |
| Clustered by instrument | **t(5) = +0.59, one-sided p = 0.29** |
| Instruments positive | **3 of 6** (sign-test p = 0.66) |

---

## 1. This is a replication, not a search

The distinction is the whole point, and it changes the statistics. The hypothesis set
was read out of pass 2's shortlist **before this module ran**; no parameter is scanned
here. A max-of-N deflation therefore does not apply to the replication test — the
question is not "does the best of N cells look good" but "does a pre-specified claim
hold on instruments it was never fitted to." The 808 trials are still logged, because
Operating principle 2 requires it, but they do not deflate anything.

**What is being replicated.** Pass 2 §4.1 showed its 95-cell shortlist was one claim
wearing 85 different gates, and §4.2 showed the gates were inert. So the honest target
is the *ungated* claim — **at wide ATR-scaled barriers, 4H FX reverts** — carried at
3×ATR/3×ATR and 2×ATR/3×ATR over windows {30, 60, 120, 240}. The 93 gated shortlist
hypotheses are carried too, so the gated and ungated readings are tested side by side.

---

## 2. The null has to include the cost floor

A Binomial(0.5) sign test is **mis-specified here, and generously so.** "No edge" does
not mean net expectancy zero — it means net expectancy equal to *minus the round-trip
cost*. With a ~2.1 pip cost floor and ~410 trades per cell, a genuinely edgeless
hypothesis is net-positive well under half the time.

The conditioned random-entry control already measures that distribution per cell:
`control_mean_pips` is the coin-flip expectation at that cell's own arming instants
(which absorbs the cost) and `control_sd_pips` is its dispersion. So the correct
per-cell null is

$$P(\text{net} > 0 \mid \text{no edge}) \;=\; \Phi\!\left(\frac{\text{control mean}}{\text{control sd}}\right)$$

This matters for how the result reads. **1 of 101** hypotheses replicates on ≥5 of 6
unseen instruments:

| Null used | Expected | Observed | Reading |
|---|---:|---:|---|
| Naive Binomial(0.5) | 11.0 | 1 | "catastrophic — 10× worse than chance" |
| **Cost-aware, from the control** | **0.7** | **1** | **"exactly what zero edge predicts"** |

The second is the truth. The first is what I reported to myself on the first pass
through these numbers, and it was wrong in the direction of overstating the finding.

![sign agreement](../outputs/figures/replication_sign_agreement.png)

---

## 3. Pooling 606 correlated trials inflates the result 4×

Pooled across all 606 unseen trials: 153 observed against 130.6 expected, Poisson-binomial
sd 9.4 → **z = +2.38**, nominally p ≈ 0.009. That looks like a weak but real effect.

It is not. The 606 trials share 6 instruments and 101 overlapping constructions, and the
instruments themselves share a USD leg. Treating each **instrument** as one cluster — the
dominant correlation unit — is the conservative reading:

| Instrument | Hypotheses | Positive | Expected (no edge) | $z$ | Median net | Cost |
|---|---:|---:|---:|---:|---:|---:|
| GBPUSD | 101 | 48 | 26.6 | **+5.14** | −0.27 | 2.33 |
| USDCHF | 101 | 31 | 15.9 | **+4.39** | −1.22 | 2.18 |
| EURJPY | 101 | 40 | 25.8 | **+3.50** | −1.25 | 1.99 |
| AUDUSD | 101 | 15 | 20.6 | −1.49 | −1.95 | 1.92 |
| NZDUSD | 101 | 11 | 21.0 | −2.64 | −2.11 | 1.98 |
| USDCAD | 101 | 8 | 20.8 | **−3.36** | −3.04 | 2.41 |

**Mean within-instrument $z$ = +0.93, sd 3.83, $n$ = 6 → t(5) = +0.59, one-sided
p = 0.29.** Three instruments positive, three negative; sign-test p = 0.66.

The heterogeneity is the tell. A real effect at this horizon would not be +5.14 on
GBPUSD and −3.36 on USDCAD. That spread is instrument-specific sampling noise, and the
pooled z was measuring the spread, not a shared edge.

![per instrument](../outputs/figures/replication_per_instrument.png)
![correlation inflation](../outputs/figures/replication_correlation_inflation.png)

---

## 4. The ungated headline claim, on its own terms

| Window | TP | SL | Positive / 6 unseen | Mean net (unseen) | Worst | Best | Mean net (reference) |
|---|---|---|---:|---:|---:|---:|---:|
| 120 | 3×ATR | 3×ATR | 3 | +0.24 | −4.95 | +6.43 | +1.28 |
| 120 | 2×ATR | 3×ATR | 3 | −1.43 | −5.87 | +2.65 | +2.49 |
| 60 | 3×ATR | 3×ATR | 2 | +2.08 | −3.70 | +11.97 | +1.55 |
| 60 | 2×ATR | 3×ATR | 2 | −0.32 | −3.03 | +3.71 | +2.15 |
| 30 | 2×ATR | 3×ATR | 2 | −0.99 | −4.73 | +3.20 | +0.39 |
| 240 | 2×ATR | 3×ATR | 2 | −2.17 | −4.88 | +1.22 | −0.90 |
| 30 | 3×ATR | 3×ATR | 1 | −1.78 | −4.93 | +5.85 | +0.10 |
| 240 | 3×ATR | 3×ATR | 1 | −2.19 | −5.08 | +2.40 | +1.24 |

**No variant exceeds 3 of 6.** Every one is positive on the two pairs it was derived
from and fails to carry. That pattern — strong on the discovery pairs, absent
elsewhere — is the signature of a fit, not an effect.

---

## 5. What this settles

1. **The wide-barrier reversion claim is dead.** It was the only survivor of 12,240
   discovery trials and it does not replicate out-of-instrument. No further work on it
   is warranted, and it should not be rediscovered by a later pass — it is in the
   ledger.
2. **The regime-gate families are exhausted**, now on eight pairs rather than two.
3. **Confirmation remains unread** and should stay that way. Nothing in this program has
   produced a candidate whose Discovery evidence would make a Confirmation result
   interpretable in either direction.
4. **A third correlation correction joins house practice.** Pass 2 added
   one-position-at-a-time gating before any control $p$-value (inflation 2.9×). This
   pass adds clustering by instrument for any cross-sectional claim (inflation 4.0×).
   Both were large enough on their own to turn a "find" into a null.

## 6. Open questions

Pass 2's questions 1–3 are settled or superseded. One remains, and it is now a
programme question rather than a research one:

1. **Is there anything left to search at 4H with these families?** Two barrier regimes,
   180 constructions, eight pairs, 13,048 trials, and the one surviving claim failed
   out-of-instrument. My recommendation is to stop searching this space and spend the
   untouched Confirmation window on a hypothesis that arrives with a prior — from
   microstructure, from a calendar or flow effect, or from a different timeframe —
   rather than on another grid.

## Quality bar — verification

- [x] Hypothesis set frozen before the run, read programmatically out of pass 2's
      shortlist (`replication.frozen_hypotheses`), not chosen by hand.
- [x] Trials logged and carried into the cumulative count (13,048), with the reason a
      max-of-N deflation does **not** apply stated explicitly.
- [x] Null specified to include the cost floor, and the mis-specified Binomial(0.5)
      version reported alongside so the difference is visible.
- [x] Cross-instrument correlation corrected by clustering, with the uncorrected number
      shown so the 4× inflation is visible.
- [x] Negative result reported at full completeness; the per-instrument table shows the
      three instruments that favoured the claim as prominently as the three that did not.
- [x] Confirmation window untouched.
