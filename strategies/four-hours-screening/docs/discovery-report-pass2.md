# Pass 2 — the 10–15 pip anchor removed

**Status: still no find**, and this time the search got close enough to be interesting about
*why*. Confirmation remains unspent.

Pass 1 ([`discovery-report.md`](discovery-report.md)) is the record of what was known before this
run and has not been rewritten. This document is the delta.

| | Pass 1 | Pass 2 |
|---|---|---|
| Barriers | fixed 10–15 pip target, 8–18 pip stop | **$a \times$ ATR14, $b \times$ ATR14**, $a,b \in \{0.5, 1, 1.5, 2, 3\}$ |
| Realised barrier range | 10–18 pips | **15–93 pips** |
| Holding cap | flat 24 h | **scales with the stop**, 24 h → 572 h |
| Median time in market | 1.75 h | **2.1 h → 68 h**, by geometry |
| Trials | 3,240 | 9,000 (**cumulative $N$ = 12,240**) |
| $M_\text{eff}$ | 756 | **2,434 cumulative** |
| Best net expectancy | −0.156 pips/trade | **+18.96 pips/trade** |
| Cells surviving multiplicity | 0 | **0** |

---

## 1. What changed, and why

**The anchor is gone.** The brief's 10–15 pip target is removed; barriers revert to the house ATR
convention (the Bollinger spec sets its stop at 2.0 × ATR14) and the multiple becomes the search
axis. ATR is read at the signal bar and acted on at the open of bar $t+1$, so the barrier distance
is known before it is used.

**The holding cap had to move with it.** A flat 24 h cap against a 93-pip stop would mean the clock,
not the barrier, ended most trades — the measurement would be of the cap. The cap is therefore
$F \times (\mathrm{SL}/\sigma_\text{bar})^2$ bars, the expected first-passage time of a driftless
walk to that barrier, floored at 6. $F$ was calibrated on **unconditional** entries — no signal is
consulted, so it cannot bias which cells survive: $F=4$ still bound 6% of trades, $F=10$ binds
≤0.46%. **$F=10$ is frozen.**

**The trial count did not reset.** Per Operating principle 2 and the rule the committed README puts
in writing, every correction below is computed against **12,240** cumulative trials, not pass 2's
9,000.

Everything else is unchanged: same two instruments, same 180 signal cells, same Discovery window,
same cost model, same conditioned random-entry control, same Confirmation lock. The scalar barrier
path was regression-tested against pass 1 and reproduces it exactly (18,703 valid entries, mean
gross −0.1397 pips, 38 ambiguous bars).

---

## 2. The result that wasn't

Run as pass 1 was run — every armed bar a trade — pass 2 looks like a breakthrough:

> 513 cells shortlisted. Best net **+16.45 pips/trade** at $z = 10.63$, hit rate 0.5873 against a
> break-even of 0.5093, sign-stable in 3 of 4 sub-periods. Comfortably inside the original brief's
> 10–15 pip objective, which pass 1 missed by 83%.

**It is an artefact of trade overlap, and pass 1's own text is what flags it.** Pass 1 justified
counting every armed bar on the grounds that *"at the measured holding times (median 1.75 h against
4 h bar spacing) overlap is minor"* — coverage was 0.14 simultaneous positions. At pass 2's holding
times that justification is void:

| Stop multiple | Median simultaneous open positions | Max |
|---|---:|---:|
| 0.5 × ATR | 0.40 | 1.8 |
| 1.0 × ATR | 0.88 | 4.8 |
| 1.5 × ATR | 1.31 | 7.8 |
| 2.0 × ATR | 1.63 | 10.9 |
| 3.0 × ATR | **2.28** | **15.8** |

Overlapping trades share a price path, so randomising their directions *independently* understates
the null variance — the control is invalid exactly where the result is strongest. The per-trade P&L
is also not tradeable: earning +16.45 pips/trade at 16 simultaneous positions means 8% of equity at
risk, against a house portfolio cap of 5%.

**The fix is the FLAT gate pass 1 did not need:** an armed bar is traded only if the previous trade
has closed. Applied to the headline cell:

| | Events | Net pips/trade | Hit rate | Control $z$ | $p$ |
|---|---:|---:|---:|---:|---:|
| Overlapping (invalid) | 2,983 | +16.45 | 0.5873 | **10.98** | 0.0005 |
| One position at a time | **180** (94% gated) | **+14.86** | 0.5667 | **2.28** | 0.0120 |

**The expectancy survives. The significance does not.** Across the whole grid the median $z$
shrinks by **0.40×** once gated, and the maximum falls from **10.63 to 3.65**.

![overlap artefact](../outputs/figures/pass2_overlap_artifact.png)

Both ledgers are kept — `trial_ledger_pass2_overlap.parquet` and `trial_ledger_pass2_seq.parquet` —
so the size of the artefact is auditable rather than asserted. **Everything below uses the gated
ledger.** The overlapping one is a diagnostic, not a result.

---

## 3. Discovery search log (gated)

9,000 trials. Step-5 criteria are the ones pre-declared in pass 1, unchanged:

| Criterion | Threshold | Cells passing |
|---|---|---:|
| Net edge over control | net > 0 **and** raw $p < 0.05$ | 230 / 9,000 |
| Adequate trade count | $n \ge 200$ | 8,237 / 9,000 |
| Parameter-neighbourhood stability | neighbour median net > 0 | 1,289 / 9,000 |
| **Shortlisted** | all three | **95** |

Full geometry table: `outputs/metrics/pass2_geometry_summary.csv`. The headline trade-off:

![anchor trade-off](../outputs/figures/pass2_anchor_tradeoff.png)

| Stop | Best net (pips/trade) | Median hold | Median events | Gated away |
|---|---:|---:|---:|---:|
| 15 pips (0.5 × ATR) | +2.33 | 2.1–6.5 h | 1,116–2,146 | 27–63% |
| 31 pips (1.0 × ATR) | +9.76 | 3.7–18.8 h | 536–1,589 | 48–82% |
| 46 pips (1.5 × ATR) | +7.72 | 4.8–30.7 h | 348–1,233 | 59–88% |
| 62 pips (2.0 × ATR) | +13.66 | 5.5–43.8 h | 271–1,029 | 66–91% |
| 93 pips (3.0 × ATR) | **+18.96** | 6.2–68.1 h | 199–797 | 74–93% |

**Removing the pip anchor does buy expectancy — and the price is time in market and trade count.**
Net expectancy rises monotonically with stop width, exactly as pass 1's coverage gradient predicted.
But "shortest practical time in market" is abandoned to get there: 68 h against pass 1's 1.75 h, and
the trade count collapses from ~3,000 to ~200 because 93% of armed bars are gated away.

---

## 4. Shortlist and multiplicity — Step 6 verdict

**Nothing survives.**

| | |
|---|---|
| Cumulative $N$ | 12,240 |
| $M_\text{eff}$ (Li & Ji, cumulative) | 2,434 |
| Bonferroni needs | $z \ge 4.46$ |
| $M_\text{eff}$ needs | $z \ge 4.10$ |
| **Best $z$ observed anywhere in pass 2** | **3.65** |
| Cells clearing either correction | **0** |
| Max deflated Sharpe | 0.595 (convention: 0.95) |

And the cleanest way to say it, which needs no threshold at all:

$$\mathbb{E}[\max z] \;\approx\; \sqrt{2\ln M_\text{eff}} \;=\; \sqrt{2\ln 2434} \;=\; \mathbf{3.95}$$

**The best cell in a 12,240-trial search scores 3.65. Pure noise, searched this hard, is expected to
hand you 3.95 for free.** The search did not beat what searching itself produces.

![best vs noise](../outputs/figures/pass2_best_vs_noise.png)

### 4.1 The 95 shortlisted cells are not 95 findings

| Direction | Cells | Median net | Max $z$ |
|---|---:|---:|---:|
| Reversion | **85** | +3.84 | 3.60 |
| MA constructions | 9 | +4.81 | 2.55 |
| Momentum | 1 | +3.61 | 1.69 |

The shortlist is one claim — *fade the trailing move when the barriers are wide* — wearing 85
different gates. The mirror-image momentum cells are mechanically the negative of the reversion
ones (same events, flipped sign), which is why they fill the bottom of the ledger at −21.90.

### 4.2 The gates are inert

If a regime gate carried information, its high and low tercile would differ in a **consistent
direction** across instruments. They do not:

![gate inertness](../outputs/figures/pass2_gate_inertness.png)

The high-minus-low net expectancy, averaged over all 25 geometries, **disagrees in sign between
EURUSD and USDJPY in 8 of 12** statistic/direction pairs. EURUSD's skew gate favours the low tercile
by 2.11 pips; USDJPY's favours the high tercile by 1.75. Narrowing to the single strongest geometry
(3 × ATR both sides, reversion) makes it starker: mean $|$high − low$|$ there is **3.47 pips**
against a mean net level of **+1.15 pips** and a 5.67-pip spread across cells — the choice of
tercile moves the number around three times more than the number itself is worth, in whichever
direction that instrument's sample happened to fall.

**What the study actually measured, then, is not a conditional edge.** It is unconditional
wide-barrier reversion in two pairs over one seven-year window, with 180 decorrelated observations,
at $z = 2.3$. The regime-gate half of the search space contributed nothing.

---

## 5. Pre-registration and Confirmation — the decision, and the reasoning

**Confirmation was not touched. It remains locked and unread.** This is a judgement call, not a rule
the workflow forced, so the reasoning is exposed rather than buried:

1. **Step 6 failed.** The shortlist exists only on raw $p$-values. Corrected for the search that
   produced it, nothing clears.
2. **The best cell is weaker than noise's expected best** (3.65 vs 3.95). There is no candidate here
   whose Discovery evidence would make a Confirmation result interpretable in either direction.
3. **The gates are inert**, so there is no *rule* to freeze — only a direction and a barrier width.
4. **Confirmation is a one-shot asset.** Spending it on a sub-threshold candidate destroys it for a
   better-specified pass, and this pass has produced a much better specification (§6).

The standing criteria frozen in pass 1 §3 are unchanged and still govern whatever earns a shortlist
next. Cumulative $N$ carried forward is now **12,240**.

**If you want Confirmation run anyway, say so and I will run it once, on the top gated candidate,
against the pre-registered criteria — and it will be the only look.** My recommendation is not to.

---

## 6. What pass 2 establishes

1. **The brief's objective is reachable in magnitude — at a horizon it excluded.** +10 to +19 pips
   net per trade exists at 60–90 pip stops and 30–70 hour holds. Pass 1 proved it does not exist at
   8–18 pip stops and 2 hour holds. The 10–15 pip anchor was not an incidental constraint; it was
   the binding one.
2. **It is not reachable *reliably*.** Once trades are made non-overlapping, the best evidence in
   12,240 trials is $z = 3.65$ against a noise expectation of 3.95.
3. **The regime-gate families are exhausted.** Both search families, 180 constructions, two windows
   of instrument — the gates do not replicate across two pairs. Further grid search over gates of
   this type is not worth funding.
4. **The overlap correction is now mandatory house practice at 4H.** Any future pass with holds
   beyond a few bars must gate to one position at a time before quoting a control $p$-value. Pass 2
   produced a 10.63 that was really a 3.65.

---

## 6.1 A process gap found after the run, and closed

The stage-0 quality gate covered 4H and 1H. It did **not** cover the 5-minute series — which
resolves every barrier and therefore decides every trade's P&L in both passes — while it did cover
1H, which no stage of the pipeline reads. The gate has been extended and the series checked:

| Series | Bars | OHLC-incoherent | Zero-range | Negative spread | NaN | Duplicate ts |
|---|---:|---:|---:|---:|---:|---:|
| EURUSD 5m Ask/Bid | 897,900 | 25 (0.0028%) | 2,065 (0.23%) | 29 | 0 | 0 |
| USDJPY 5m Ask/Bid | 897,900 | 2 (0.0002%) | 726 (0.08%) | 0 | 0 | 0 |

**No conclusion changes** — 25 defective bars in 897,900 cannot move a per-trade expectancy, the
negative-spread bars are Bid-side and the barriers read Ask only, and the zero-range bars are
illiquid holiday minutes. It is recorded because an ungated input is a process defect whether or not
it happened to be clean, and because the next pass should not have to rediscover it.

### The source was also moved, for provenance rather than for data

Both passes originally read `data/raw` — gitignored, untracked, no provenance metadata
beyond "written by pyarrow 25.0.1 on 2026-09-14", and no download or conversion script
anywhere in the repo. The Dukascopy attribution came entirely from a claim in a sibling
strategy's spec, inherited rather than verified.

Bars now come from **`bb-breakout-standard/data/interim`**, which carries a quality report
with a config hash, an `overall_passed` flag and per-series defect counts. Its counts
independently confirm this study's own gate — it records 25 excluded OHLC defects and 29
excluded negative-spread bars on EURUSD 5m, the same numbers §6.1 found from scratch.

**The switch changed no result, and that was verified rather than assumed:**

| Check | Result |
|---|---|
| Raw vs interim, 20 series read | **bit-identical** — 0 differing OHLC cells, 0 rows only in one side |
| Pass 1 ledger, 3,240 rows re-run | identical; best net −0.156 pips, 0 positive cells, max $z$ 4.272 |
| Pass 2 overlap ledger, 9,000 rows | **exactly identical**, max $\lvert$diff$\rvert$ = 0 |
| Pass 2 gated ledger, 9,000 rows | **exactly identical**, max $\lvert$diff$\rvert$ = 0 |

Two residual deltas, both strictly improvements: `rw_hit_rate` moves by 3.3 × 10⁻¹⁶ (one
float path now averages a per-bar array where it previously used a scalar — machine
epsilon, invisible at the 4 decimals anything is reported to), and `p_param_meff` moves
by 8 × 10⁻⁸ because the module now reads the exact $M_\text{eff}$ from the JSON where a
one-off script had hard-coded 756.

That one-off script was itself the defect worth naming: the parametric $p$-values in
pass 1 §2.2 were originally produced by an ad-hoc inline command, not by a module, so
re-running the pipeline silently dropped them. They are now computed in
`run_diagnostics.enrich()` and regenerate with everything else.

## 7. Open questions for the originator

Pass 1's questions 1 and 2 (commission tier, slippage) are **no longer load-bearing** — at +19 pips
gross against a 1.5-pip cost floor, cost is second-order for the first time in this program. They
are superseded. Question 3 (target vs expectancy) is resolved: this pass adopted the target reading
and removed it entirely. What remains:

1. **Is a 60–90 pip stop and a 1–3 day hold still your strategy?** This is the live question. Pass 2
   found expectancy only by abandoning both of the brief's qualitative constraints. If that horizon
   is acceptable, the next pass should be specified there *from the start* — with a pre-registered
   hypothesis, non-overlapping trades, and the 8-pair set — rather than discovered by grid search.
   If it is not acceptable, pass 1 already settled the short-hold question and the program should
   stop searching this space.

2. **Should the next pass test the unconditional claim directly?** The gates are inert, so the
   honest hypothesis is not "gate X predicts reversion" but "4H FX reverts at wide barriers." That
   is **one** pre-registered test, not 9,000 — which is worth roughly 4 orders of magnitude of
   multiplicity correction and is the only realistic way anything in this space clears a threshold.
   It is also directly testable on the untouched Confirmation window.

3. **Do you want the 8-pair replication run on Discovery before anything is pre-registered?** The
   reversion claim currently rests on two pairs. Six more are loaded, cost-modelled and never
   touched by any grid. Replication there would cost no Confirmation data and would settle whether
   §4.1's single claim is real before it is worth pre-registering.

---

## Quality bar — verification

- [x] Setup Declaration delta stated before the run: barrier convention, holding-cap rule and its
      calibration, cumulative trial count.
- [x] $N$ traceable and cumulative: 3,240 + 9,000 = 12,240, carried into Bonferroni, $M_\text{eff}$
      and the deflated Sharpe.
- [x] MA constructions still checked against the vault's TMA rejection; `trend_alignment` remains
      logged as replication and appears nowhere in the shortlist.
- [x] Cost feasibility unchanged from pass 1 and re-read, not re-derived; at pass 2's barrier widths
      cost falls further into second-order.
- [x] Negative results at full completeness: both ledgers retained, the invalid one published
      alongside the valid one so the artefact is measurable.
- [x] No edge claimed. The strongest result is reported as weaker than noise's expected maximum, and
      Confirmation is untouched.
