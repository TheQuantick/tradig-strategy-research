# Large-Move Prediction on 4H FX — Exploratory Findings

**Scope:** `data/interim`, 12 FX pairs, 4H timeframe, bid/ask/features.
**Span:** 2014-09-01 → 2026-09-02 (18,712 bars per pair; 224,544 bar-observations).
**Date of analysis:** 2026-09-20.
**Status: EXPLORATORY. Not a pre-registered test.** See §0 before using any number here.

---

## 0. Read this first — relationship to the frozen specification

`docs/bollinger-squeeze-breakout-fx-spec.md` contains a **frozen pre-registration**
(Section 9): parameters, cost model, and an in-sample/out-of-sample split of
**IS 2015-01-01 → 2022-12-31, OOS 2023-01-01 → 2026-08-31**.

Two consequences, both of which matter more than any result below:

1. **This document is exploratory.** It searched a space of predictors and brackets
   that the specification does not authorise. Nothing here may be used to re-fit,
   re-parameterise, or re-scope the frozen model. Doing so would convert the
   pre-registered OOS test into an in-sample one.

2. **This analysis has read data inside your frozen OOS window.** To answer the
   question as asked ("find patterns … simulate trades") the full 2014–2026 span was
   used, and §7 reports results *year by year inside 2023–2026*. That information is
   now known. Your pre-registered OOS test on this instrument set is, strictly,
   no longer blind. Recommended handling: treat §6 as the **pre-registered result
   read out early** (it runs the frozen config on the frozen split, nothing else),
   and treat everything else as hypothesis generation requiring a fresh,
   genuinely-unseen window — e.g. forward-testing from 2026-09-02 onward.

The exploratory sections use a **different, earlier split** (IS ≤ 2021-12-31,
OOS 2022-01-01+) specifically so that exploratory model selection did not happen on
the specification's own OOS window. §6 is the only section using the frozen split.

---

## 1. Bottom line

| Question | Answer |
|---|---|
| Is there a pattern that predicts large price movements? | **Yes, and it is robust.** Volatility compression predicts ATR-normalised range expansion, monotonically, in 12/12 pairs, in both windows. |
| Does it predict *direction*? | **No.** Expansion is close to symmetric: up-excursion ≈ down-excursion at every compression level. |
| Does it convert into a tradeable edge? | **Not with any Bollinger-breakout machinery tested.** Every variant is flat-to-positive in-sample and negative out-of-sample. |
| Does the frozen specification pass its own criteria? | **No, on the pooled read.** OOS Sharpe is negative (−0.063/trade), so it fails criterion (a) before the significance tests are even reached. |

The honest summary: **the data contains a strong magnitude signal and no directional
signal.** A breakout system needs both. This is the central finding, and it explains
every negative result below rather than each being a separate disappointment.

---

## 2. Data quality gate

Run before any strategy logic. All 12 pairs share an identical timestamp grid.

| Check | Result |
|---|---|
| Bars per pair | 18,712 — identical across all 12 |
| Duplicate / non-monotonic timestamps | 0 |
| OHLC coherence violations | 18 total across all pairs, **all ≤ 0.2 pip**, all clustered in Oct-2024 |
| Crossed spread (ask < bid) | 1 bar (EURGBP 2025-01-13 22:00, rollover) |
| Gaps > 72h | 4 per pair — all New Year closures (Dec-31 → Jan-03). Holiday class, not defects |
| Weekend/session gaps | 634 per pair (≈ 624 weeks + DST shifts) |
| Median spread | 0.3 pip (EURUSD) → 1.8 pip (GBPJPY) |

**Repairs applied:** the 18 sub-pip violations were clamped (`H = max(H,O,C)`,
`L = min(L,O,C)`); the crossed-spread bar was flagged. These are recorded rather than
silently fixed, and they match the defects already documented in
`docs/raw-data-ohlc-defects.md` and `docs/raw-data-negative-spread-exceptions.md`.

**Verdict: PASS.** No forward-filling was used anywhere (it would corrupt TR/ATR and
rolling σ, and therefore every band).

One structural note: the `features/features.parquet` indicators are computed on the
**bid** series — verified exactly (`max|features.close − bid.close| = 0.0`). All
simulations below therefore buy the ask and sell the bid, so the spread is paid twice
per round trip and is fully inside the reported numbers.

---

## 3. Finding 1 — compression predicts expansion (robust)

**Target.** For each bar *t*: `fwd_range_atr = (max High − min Low over t+1 … t+12) / ATR_t`.
Horizon 12 bars = 2 trading days. Normalising by `ATR_t` is essential — without it the
result is the trivial one that low volatility is followed by low volatility.
"Large move" = `fwd_range_atr` ≥ the 80th percentile, threshold estimated on IS only
(base rate: 20.0% IS, 19.9% OOS — stable).

**Predictor ranking** (per-pair deciles, pooled; decile 1 = most compressed):

| Predictor | D1 (IS) | D10 (IS) | Spread IS | D1 (OOS) | D10 (OOS) | Spread OOS | Monotonicity ρ |
|---|---|---|---|---|---|---|---|
| **ATR percentile rank** | 4.481 | 3.424 | **−1.057** | 4.305 | 3.339 | −0.966 | **−1.00** |
| BandWidth percentile rank | 4.234 | 3.499 | −0.735 | 4.044 | 3.491 | −0.552 | −1.00 |
| ATR / 50-bar mean ATR | 4.072 | 3.415 | −0.657 | 3.897 | 3.514 | −0.383 | −1.00 |
| Consecutive squeeze bars | 3.760 | 4.067 | +0.307 | 3.717 | 3.878 | +0.161 | +1.00 |
| BandWidth 6-bar slope | 3.885 | 3.742 | −0.143 | 3.767 | 3.783 | +0.016 | −0.88 |
| %B (position in band) | 3.836 | 3.820 | −0.017 | 3.817 | 3.777 | −0.041 | +0.07 |

Baseline mean `fwd_range_atr` = 3.787 (IS) / 3.732 (OOS).

The top three are **perfectly monotone across all ten deciles** (ρ = −1.00) and hold
their shape out-of-sample. P(large move) runs 28.1% → 15.0% from most- to
least-compressed decile in-sample, and 25.9% → 15.9% out-of-sample.

**Per-pair robustness** (mean forward range, most-compressed quintile minus
least-compressed quintile):

| | IS | OOS |
|---|---|---|
| Pairs with positive gap | **12 / 12** | **12 / 12** |
| Mean Spearman ρ(ATR rank, forward range) | −0.214 | −0.184 |

Per-pair gaps range from +0.550 (NZDJPY) to +1.022 (USDJPY) in-sample and +0.424 to
+1.055 out-of-sample. This is the most robust relationship in the dataset.

**The `squeeze` flag is a weaker version of the same thing.** It gives +0.284 ATR lift
IS / +0.178 OOS, versus ≈ +1.0 for the raw ATR-percentile extreme decile. The boolean
flag discards most of the information in the continuous variable.

**The BB breakout itself carries almost no magnitude information:** a close beyond the
upper band lifts forward range by just +0.059 ATR (IS) / +0.088 (OOS) — roughly a
twentieth of what compression gives you.

---

## 4. Finding 2 — the expansion is symmetric, so there is no direction to trade

This is the finding that kills the breakout premise.

Mean forward excursion by compression bucket (IS, H = 12 bars):

| ATR-rank bucket | n | Forward range | Up-excursion (MFE) | Down-excursion (MAE) | P(large) |
|---|---|---|---|---|---|
| 0.0 – 0.2 (most compressed) | 34,403 | 4.231 | 2.094 | 2.137 | 28.8% |
| 0.2 – 0.4 | 26,393 | 3.865 | 1.899 | 1.966 | 21.2% |
| 0.4 – 0.6 | 24,746 | 3.706 | 1.842 | 1.864 | 18.1% |
| 0.6 – 0.8 | 23,036 | 3.528 | 1.748 | 1.779 | 14.7% |
| 0.8 – 1.0 (least compressed) | 27,382 | 3.433 | 1.651 | 1.782 | 13.4% |

Compression raises **both** excursions by essentially the same amount. The move gets
bigger; it does not acquire a side.

**Directional screen.** Conditional forward return, direction-adjusted, in ATR units:

| Event | n (IS) | mean (IS) | t (IS) | n (OOS) | mean (OOS) | t (OOS) |
|---|---|---|---|---|---|---|
| Breakout up | 8,340 | +0.027 | +0.94 | 5,489 | −0.124 | **−3.75** |
| Breakout down | 8,450 | +0.110 | +4.14 | 4,907 | −0.115 | **−3.25** |
| Squeeze + breakout up | 2,595 | −0.014 | −0.26 | 1,731 | −0.053 | −0.88 |
| Squeeze + breakout down | 2,665 | +0.059 | +1.24 | 1,493 | −0.221 | **−3.31** |
| Low-ATR + breakout up | 2,654 | +0.171 | +3.10 | 1,828 | −0.117 | −1.89 |
| Low-ATR + breakout down | 2,366 | **+0.325** | **+5.59** | 1,445 | **−0.223** | **−3.37** |

Every apparently-significant in-sample directional edge **reverses sign
out-of-sample.** The most impressive in-sample result (t = +5.59) becomes t = −3.37.
That pattern — strong IS, inverted OOS — is the signature of in-sample selection, not
of a decaying edge.

---

## 5. Finding 3 — trade simulation

### 5.1 Execution conventions (pinned before any result)

- Signal forms at the **close of bar *t***; barrier distances use `ATR_t`, never the fill bar.
- Market entry at the **open of bar *t+1***. Longs buy the **ask**, shorts sell the **bid**;
  long exits sell the bid, short exits buy the ask.
- Stop fill = **worse of level and touch-bar open** (gap convention).
  Take-profit filled **at the level, no price improvement credited**.
- If one bar's range contains both stop and target, the **stop is assumed first**
  (flagged; 0.3–1.8% of trades).
- **One position per pair at a time**; signals during an open position are swallowed.
- P&L in **R units**, R = initial risk distance = `sl_mult × ATR_t`. Leverage-independent,
  so no equity/compounding convention is needed. No commission modelled — **spread only**,
  paid twice.

### 5.2 Results — bracket: 1 ATR stop, 2 ATR target, 12-bar time stop

| Strategy | Win | Trades IS | Exp IS (R) | t IS | Trades OOS | Exp OOS (R) | t OOS | PF OOS |
|---|---|---|---|---|---|---|---|---|
| S1 unconditional breakout | .37/.32 | 7,464 | +0.021 | +1.35 | 4,808 | **−0.125** | **−6.64** | 0.814 |
| S2 squeeze-gated breakout | .37/.32 | 2,609 | +0.020 | +0.76 | 1,642 | **−0.112** | **−3.45** | 0.833 |
| S3 low-ATR-gated breakout | .37/.30 | 2,422 | +0.055 | +1.94 | 1,659 | **−0.161** | **−5.00** | 0.769 |
| S4 fade the band | .33/.34 | 8,459 | −0.100 | −6.96 | 5,256 | −0.071 | −3.84 | 0.892 |
| S5 low-ATR fade | .31/.33 | 2,706 | −0.132 | −5.18 | 1,791 | −0.081 | −2.54 | 0.879 |

No strategy is significant in-sample. All are decisively negative out-of-sample. The
fade variants are the mirror image (bad IS, less-bad OOS) — which is what you would
expect if the IS "edge" was a regime artifact rather than structure.

### 5.3 Conditioned random-direction control

Entry instants and brackets held fixed; **direction randomised**. Each draw takes
either the realised outcome or its **exact mirror** — the same instant and bracket
traded the other way, resolved by the same engine. (A sign flip is *not* a valid null
for an asymmetric 2:1 bracket; the mirror is.)

| Strategy | Window | Observed | Null mean ± sd | Percentile |
|---|---|---|---|---|
| S1 breakout | IS | +0.021 R | −0.038 ± 0.013 | 1.000 |
| S1 breakout | **OOS** | −0.125 R | −0.099 ± 0.016 | **0.054** |
| S3 low-ATR breakout | IS | +0.055 R | −0.043 ± 0.024 | 1.000 |
| S3 low-ATR breakout | **OOS** | −0.161 R | −0.118 ± 0.028 | **0.067** |

Note the null itself is **negative** (−0.04 to −0.12 R): that is the cost drag plus the
adverse-first convention. In-sample the breakout clearly beats its null; out-of-sample
it sits near the *bottom* of it — i.e. OOS the signal is worse than picking a side at
random.

### 5.4 The compression straddle — the direction-free way to trade Finding 1

Since compression predicts magnitude but not direction, the natural trade is a
two-sided bracket: rest a buy stop at the upper band and a sell stop at the lower band
after a compressed bar, live for 6 bars. Levels come from bars ≤ *t* and are held fixed
across the trigger bar, so the breakout is not tautological.

| Gate | Trades IS | Exp IS (R) | t IS | Trades OOS | Exp OOS (R) | t OOS | Stop-out rate |
|---|---|---|---|---|---|---|---|
| Low ATR | 6,945 | **−0.501** | −32.8 | 4,762 | **−0.583** | −32.9 | 77–80% |
| Squeeze | 4,066 | −0.469 | −24.2 | 2,695 | −0.503 | −21.5 | 77–78% |
| Low BandWidth | 7,686 | −0.457 | −31.8 | 5,071 | −0.533 | −31.3 | 76–79% |
| Ungated | 16,149 | −0.447 | −44.8 | 10,451 | −0.517 | −43.0 | 75–78% |

**This is the most decisive result in the study.** A driftless random walk with a
−1R/+2R bracket would stop out ≈ 67% of the time for zero expectancy. These stop out
**77%** of the time for −0.50 R. Entering *at* the band on a stop order is
systematically adverse: you buy the spike and it reverts. Median holding time is
2 bars. The volatility expansion is real, and it is whipsaw.

---

## 6. The frozen specification, on its own frozen split

This is the only section using the specification's own configuration and dates.
Nothing was tuned; the parameters are read from Section 9 of the spec.

**Config:** entry = close outside ±2σ with squeeze required on *t−1*, fill next bar open;
exit = close back through the **middle band** (fill next open) **OR** fixed stop at
entry ∓ 2.0 × ATR14 **OR** 100-bar time stop. No take-profit exists in the spec.
**IS 2015-01-01 → 2022-12-31; OOS 2023-01-01 → 2026-08-31.** R = 2 ATR.

| Window | Trades | Win rate | Expectancy (R) | t | Sharpe/trade | PF | Total R | Max DD (R) |
|---|---|---|---|---|---|---|---|---|
| IS | 2,106 | 34.2% | **+0.0203** | +0.69 | +0.015 | 1.045 | +42.7 | −74.7 |
| OOS | 978 | 30.9% | **−0.0755** | −1.98 | **−0.063** | 0.837 | −73.8 | −95.5 |

**Against the specification's own pass criteria (Section 9):**

> *"A combination passes only if: (a) OOS net-of-cost Sharpe is positive, (b) it clears
> the multiple-comparison-adjusted significance threshold, (c) the conditioned-random-entry
> benchmark is beaten at the same threshold."*

- **(a) fails on the pooled read** — OOS Sharpe is −0.063 per trade. (b) and (c) are not
  reached.
- Per-pair: all 12 pairs clear the ≥ 30-trade minimum, but only **4 / 12** have positive
  OOS expectancy (AUDJPY +0.012, EURJPY +0.029, NZDUSD +0.027, USDJPY +0.128), and none
  approaches a Bonferroni-adjusted threshold over a 12-pair — let alone the spec's
  60-combination — family.
- In-sample was never significant either (t = +0.69), so this is not "an edge that
  decayed"; it is an edge that was never established.

**Required spec diagnostics:**

| Diagnostic | Value |
|---|---|
| Exit binding: middle-band cross | 77.0% IS / 77.5% OOS |
| Exit binding: protective stop | 23.0% / 22.5% |
| Exit binding: 100-bar time stop | **0.0% / 0.0%** — never binds |
| Holding period (median / p90) | 12 / 29 bars |
| Intrabar-ambiguity fraction | 17.9% / 17.5% |
| Round-trip cost | ≈ 0.063 ATR (IS) / 0.071 ATR (OOS) |

Two notes on these:

1. **The 100-bar time stop never binds.** Per the spec's own guidance ("a stop or
   time-stop binding on <10% of exits should be reported as such"), it can be removed
   without changing the system. The middle-band exit always fires first — median hold
   is 12 bars against a 100-bar cap.

2. **The ambiguity fraction is material (17.6%)** — these are bars where the stop was
   touched *and* the middle-band condition was satisfied, and 4H data cannot order them.
   The spec calls for 5-minute resolution here, and **you have 5m data in
   `data/interim/*/5m/`.** Re-running with it would resolve these properly. However,
   the conclusion does not depend on the convention — flipping to the favourable
   reading (condition-first) makes results *slightly worse*, not better:

   | Convention | IS expectancy | OOS expectancy |
   |---|---|---|
   | Adverse-first (used above) | +0.0203 R | −0.0755 R |
   | Condition-first (favourable bound) | +0.0034 R | −0.0903 R |

---

## 7. Why it failed — regime, and a 2023 concentration

Breakout follow-through, measured on **mid prices with no exit machinery and no costs**
(direction-adjusted return at H = 12 bars over all ungated breakout events):

| Period | n | Mean (ATR) | t |
|---|---|---|---|
| 2014 – 2021 | 16,799 | **+0.070** | +3.57 |
| 2022 – 2026 | 10,387 | **−0.117** | −4.85 |
| **2022 – 2026, excluding 2023** | 8,218 | **−0.029** | **−1.03** |
| **2023 alone** | 2,169 | **−0.452** | **−9.22** |

This materially qualifies the story. The correct reading is **not** "momentum
inverted". It is:

- The in-sample edge (+0.070 ATR) was modest and decayed to **statistically zero**
  (−0.029, t = −1.03) across 2022, 2024, 2025 and 2026.
- **2023 was a single catastrophic year** for breakout continuation: −0.452 ATR,
  t = −9.22, hitting **11 of 12 pairs** and **both directions** (longs −0.374,
  shorts −0.538). Only USDCAD was positive.

Because this is measured on mid prices with zero costs, it cannot be a cost artifact.
And 2023 is unremarkable on every data dimension — ATR 34 pips, spread 1.08 pips,
BandWidth 0.0132, squeeze rate 13.8%, 1,557 bars — so it is not a data defect either.
It was a genuine market regime of range-bound, false-breakout FX.

Return persistence supports this (mean across 12 pairs, Lo-MacKinlay variance ratio;
VR < 1 = mean-reverting at that horizon):

| Year | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| VR(12 bars) | 0.972 | 0.983 | 1.039 | 1.014 | **0.896** | 0.974 | **0.851** | 0.981 | 0.997 |

The 2-day horizon — exactly the breakout holding period — turned mean-reverting in
2022 and 2024.

**Caveat worth stating plainly:** a conclusion resting substantially on one year of
one 3.7-year OOS window is fragile in both directions. It is not evidence that
breakouts work outside 2023 (the ex-2023 estimate is zero, not positive), but neither
is it evidence of a permanent structural inversion.

---

## 8. Parameter sweep — the selection test

To check that the negative result is not an artifact of one arbitrary bracket:
4 stops × 4 targets × 3 time stops = 48 configurations × 4 strategies = **192 configs**.
Selection made on **IS only**; OOS reported, never used to choose.

| | Result |
|---|---|
| Configs with positive IS expectancy | **70 / 192** |
| Of the 12 best-IS configs, how many are OOS-positive | **0 / 12** |
| Best IS config overall | S3, sl 1.0 / tp 3.0 / 24 bars: **+0.114 R, t = +3.04** |
| …its OOS result | **−0.197 R, t = −4.87** |
| Bonferroni-adjusted 5% threshold (family = 192) | \|t\| > 3.65 |

The single best configuration out of 192 does not clear the multiple-comparison
threshold **even in-sample** (t = 3.04 < 3.65), and then loses at t = −4.87 out-of-sample.
Per-strategy, the IS-best config's OOS result: S1 −0.128, S3 −0.197, S4 −0.036,
S6 −0.148. There is no corner of this parameter space that works.

---

## 9. Verification

14 acceptance tests, all passing (`verify.py`):

**Look-ahead** — forward label reproduced by hand from bars *t+1…t+H* only; label
unchanged when all bars after *t+H* are destroyed; all nine predictors at *t* unchanged
when every bar after *t* is destroyed.
**Fill realism** — entry bar is exactly signal bar + 1 (no other offset observed);
longs fill at ask open and shorts at bid open, to machine precision; no stop exit
better than −1R (max −1.0000R); no take-profit above +2R; exit never precedes entry.
**State machine** — no overlapping positions; stop level immutable and equal to
`entry − side × R` for every trade (no trailing stop crept in).
**Determinism** — two runs produce identical trade logs.
**Negative controls** — a random signal sits mid-distribution of its own null
(pct = 0.129, i.e. the engine does not manufacture edge); displacing the real signal in
time destroys the IS edge (+0.055 R → −0.039 R), confirming the IS result was attached
to the signal rather than to the bracket geometry.

**Known limitations:** exits resolved at 4H rather than the spec's 5m (§6, 17.6% of
trades affected, bounded and shown not to change the conclusion); no commission
modelled (spread only — adding the spec's $35/million makes every result worse);
no portfolio-level correlation or the spec's 5% aggregate risk cap, since results are
reported per-trade in R rather than as a compounded portfolio equity curve.

---

## 10. What this rules out, and what is worth trying next

**Ruled out** (on this data, at 4H, for these 12 pairs):

- Bollinger band-cross entries as a *directional* signal — in every gating variant,
  every bracket in a 192-config sweep, and with the exit machinery removed entirely.
- The two-sided compression straddle, which is not merely unprofitable but
  substantially *worse than random* (77% stop-out vs 67% for a random walk).
- The `squeeze` boolean as the best available compression measure — the continuous
  ATR percentile rank dominates it on every metric tested.

**Worth trying**, in rough order of expected value:

1. **Sell the expansion rather than buy it.** The one robust finding is that
   compression predicts a large *symmetric* range. That is a long-gamma/short-gamma
   statement, not a direction. The straddle result shows the long-breakout side is
   heavily negative — which mechanically implies the *short* side of that same
   structure (fading band touches with a wide stop, or writing options if the account
   permits) is where the compensation sits. Note S4/S5 already hint at this: the fade
   was the less-bad side out-of-sample. Test it properly rather than as the mirror
   artifact it currently is.

2. **Supply the direction from somewhere else.** Compression tells you *when*;
   it provably cannot tell you *which way*. A separate directional input — carry/rate
   differential, higher-timeframe trend state from the `1D` data already in
   `data/interim`, or a macro calendar filter — combined with compression as a
   *timing* gate, is the only version of this family that is not contradicted by §4.

3. **Use the continuous compression variable for position sizing, not entry.**
   ATR-rank predicts forward range with ρ = −1.00 monotonicity in 12/12 pairs. That is
   a genuine, exploitable volatility forecast — it just belongs in the risk model
   (sizing, stop placement, expected-excursion targets) rather than in the entry rule.

4. **Re-run §6 at 5m resolution** to remove the 17.6% ambiguity, since the data is
   already on disk. This will not change the verdict, but it closes the one
   methodological gap against the spec.

**Not recommended:** further parameter search on this strategy family. §8 shows the
search space has been covered and the IS/OOS relationship is not a tuning problem.

---

## 11. Reproduction

Scripts, run in order. Deterministic; all RNGs explicitly seeded.

| File | Purpose |
|---|---|
| `common.py` | Loading, Stage-1 data-quality gate |
| `prep.py` | Repairs, forward large-move label, predictor construction |
| `screen.py` | §3 — predictor screen |
| `direction.py` | §4 — directional and asymmetry screen |
| `sim.py` | Execution, exit resolution, state machine, metrics, mirrored null |
| `run_strats.py` | §5 — S1–S5 |
| `straddle.py` | §5.4 — compression straddle |
| `spec_run.py` | §6 — frozen specification config on the frozen split |
| `diag.py` / `regime.py` | §7 — cost regime, fixed-horizon test, persistence |
| `sweep.py` | §8 — 192-config sweep |
| `verify.py` | §9 — 14 acceptance tests |

Environment: Python 3.11, pandas 3.0.2, numpy 2.4.4, pyarrow 25.0.1.
