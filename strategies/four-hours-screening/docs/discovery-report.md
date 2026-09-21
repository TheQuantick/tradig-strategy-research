# 4H FX Pattern Discovery — Discovery Log, Shortlist, and Confirmation Decision

**Status: no find.** 3,240 logged trials, zero with positive net expectancy, empty shortlist,
Confirmation window deliberately left unspent.

> **Superseded in part by [pass 2](discovery-report-pass2.md)**, which removed the 10–15 pip anchor
> and searched ATR-scaled barriers. Pass 2 also invalidates one methodological choice made here:
> §1.1's ungated trade population was safe at pass 1's 1.75 h holds (0.14 simultaneous positions)
> but is not at pass 2's. This document is left as the record of what was known at the time.

| | |
|---|---|
| Instruments (Discovery) | EURUSD, USDJPY |
| Discovery window | 2014-09-01 → 2021-12-31 (11,435 4H bars; 9,195 after warm-up) |
| Purge gap | 2022-01-01 → 2022-03-31 (385 bars, 90 days) |
| Confirmation window | 2022-04-01 → 2026-09-02 (6,892 bars) — **locked, never read** |
| Trials logged, $N$ | **3,240** (2 instruments × 180 signal cells × 9 barrier geometries) |
| $M_{\text{eff}}$ (Li & Ji) | **756** |
| Corrected thresholds | Bonferroni $\alpha=1.54\times10^{-5}$; $M_{\text{eff}}$ $\alpha=6.61\times10^{-5}$ |
| Cells with positive net expectancy | **0 / 3,240** |
| Best net expectancy | **−0.156 pips/trade** |
| Max deflated Sharpe over all trials | **0.020** |

Setup Declaration: [`setup-declaration.md`](setup-declaration.md). Code: [`../screening/`](../screening).
Full ledger: `outputs/metrics/stage1_trial_ledger_discovery.csv` (3,240 rows, one per trial).

---

## 1. Discovery search log

### 1.1 What was searched

Every cell shares one execution rule, so cells are comparable and the only thing that varies is
the signal: signal forms on the close of 4H bar $t$; fill at the **open of bar $t+1$**; symmetric
TP/SL barriers; force-exit at the open of bar $t+1+6$; **barriers resolved on the 5-minute Ask
series** (897,900 bars/instrument), with gap-through-stop filling at the bar open per house
Eq. (21) and ties inside one 5m bar resolved **stop-first**. That tie convention bit a median of
**0.28%** of trades across the ledger (max 1.18%) and is logged per cell (`ambiguous_share`), not hidden. Costs are charged round-trip at entry, from the measured
cost model, never gross.

| Family | Construction | Trials | Novelty | Median events | Best gross | Best net | Best edge coverage | Min control $p$ |
|---|---|---:|---|---:|---:|---:|---:|---:|
| B | `ma_distance_continuation` | 360 | novel | 1,245 | +1.316 | **−0.156** | 0.862 | 0.0010 |
| A | `vol_tercile` | 360 | novel | 3,087 | +1.239 | −0.232 | 0.814 | 0.0005 |
| A | `acf1_tercile` | 360 | novel | 3,054 | +1.026 | −0.468 | 0.604 | 0.0005 |
| B | `ma_gap_momentum` | 270 | novel | 3,334 | +0.929 | −0.564 | 0.517 | 0.0005 |
| A | `kurt_tercile` | 360 | novel | 3,112 | +0.902 | −0.591 | 0.476 | 0.0010 |
| B | `ma_distance_reversion` | 360 | novel | 1,245 | +0.868 | −0.626 | 0.588 | 0.0455 |
| A | `mean_tercile` | 360 | novel | 3,003 | +0.741 | −0.741 | 0.505 | 0.0005 |
| A | `acf4_tercile` | 360 | novel | 3,041 | +0.751 | −0.742 | 0.470 | 0.0060 |
| A | `skew_tercile` | 360 | novel | 3,048 | +0.703 | −0.790 | 0.431 | 0.0010 |
| B | `trend_alignment` | 90 | **replication** | 9,195 | +0.518 | −0.976 | 0.281 | 0.0010 |

*Edge coverage* = (realised hit-rate excess over the random walk) ÷ (hit-rate excess required to
cover the round-trip cost). It is 1.0 at break-even. **No construction anywhere reached 0.87.**

All 3,240 net expectancies: mean −1.449, median −1.436, p25 −1.674, p75 −1.236,
min −2.767, max −0.156 pips/trade. **The distribution does not touch zero.**

### 1.2 Holding-period distribution — the objective was met, and it did not help

At the 12/12 reference geometry, across all 360 cells: median holding **1.75 h** (cell range
0.58–2.67 h), p90 **7.38 h** (max 10.03 h), longest single trade 24.00 h (the cap). The **time stop
binds on a median 0.21% of trades** (max 1.41%) — the barriers, not the cap, end almost every trade. "Shortest time in market" is therefore evidenced by the realised distribution,
not merely asserted by the existence of a cap. It is also not the binding constraint on the result:
loosening it would not create an edge, because nothing is being truncated.

![holding period](../outputs/figures/discovery_holding_period.png)

### 1.3 Why every cell failed — one number

Under symmetric first-touch barriers the random walk fixes the hit rate at $\mathrm{SL}/(\mathrm{TP}+\mathrm{SL})$,
and the cost fixes what you must beat:

$$p_{\text{breakeven}} = \frac{\mathrm{SL} + 2c_{\text{one-way}}}{\mathrm{TP} + \mathrm{SL}}$$

The search is therefore a search for hit-rate excess. The best cell in the study realised
**+3.70 pp** of excess against a requirement of **+4.46 pp** — 83.0% of the way.

![hit rate gap](../outputs/figures/discovery_hit_rate_gap.png)

Best cell: USDJPY `ma_distance_continuation` (slow=20, k=2.0), TP 15 / SL 18, n=594.
Hit rate 0.5825 vs random walk 0.5455 vs break-even 0.5901. Gross +1.316 pips against a
1.472-pip cost floor. **Net −0.156 pips/trade.**

![gross vs cost](../outputs/figures/discovery_gross_vs_cost.png)
![net by construction](../outputs/figures/discovery_net_by_construction.png)

### 1.4 Barrier geometry: "low risk" and "net pips" pull against each other

| TP | SL | RW hit rate | Break-even | Best realised | Best net | Best coverage | Positive net |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 15 | 18 | 0.5455 | 0.5904 | 0.5845 | −0.156 | 0.862 | 0 |
| 10 | 18 | 0.6429 | 0.6958 | 0.6855 | −0.272 | 0.799 | 0 |
| 12 | 18 | 0.6000 | 0.6494 | 0.6364 | −0.362 | 0.741 | 0 |
| 15 | 8 | 0.3478 | 0.4123 | 0.3876 | −0.557 | 0.622 | 0 |
| 10 | 12 | 0.5455 | 0.6128 | 0.5854 | −0.626 | 0.588 | 0 |
| 12 | 8 | 0.4000 | 0.4741 | 0.4414 | −0.644 | 0.562 | 0 |
| 15 | 12 | 0.4444 | 0.4994 | 0.4749 | −0.646 | 0.551 | 0 |
| 12 | 12 | 0.5000 | 0.5618 | 0.5330 | −0.703 | 0.531 | 0 |
| 10 | 8 | 0.4444 | 0.5268 | 0.4848 | −0.745 | 0.494 | 0 |

Coverage is **monotone in stop width**: the widest stop (18 pips) tops every column and the
tightest (8 pips) bottoms it. This is structural, not incidental — a tighter stop raises the
required hit-rate excess faster than it raises the realised one, because the cost is a fixed pip
charge divided by a shrinking $\mathrm{TP}+\mathrm{SL}$. **The brief's "low risk" clause and its
"10–15 pips net" clause are in direct tension**, and the tension is quantified above.

### 1.5 The MA-family non-novelty check (Operating principle 4)

The vault's five-study, 8-pair pre-registered test of a **triple-MA ribbon crossover** on H4 FX
majors rejected all five hypotheses (portfolio Sharpe −0.328). Each MA-based construction was
checked against it before it earned trials:

| Construction | Verdict | Argument |
|---|---|---|
| `trend_alignment` (close vs EMA + slope sign) | **Not distinct — logged as a deliberate replication attempt, 90 trials** | It is a trend-alignment gate. Different arithmetic from a three-MA ordering, but the same signal-generation idea: be long when the trend is up by an MA criterion. Claiming novelty here would be the exact failure mode the principle names. |
| `ma_distance_reversion` / `ma_distance_continuation` | Distinct | Fires on a **standardised distance threshold** ($\lvert z\rvert \ge k$, $k\ge1.0$), not on an ordering change. A crossover fires at the zero-crossing of an MA difference; these fire deep inside an established displacement and are silent at the crossing. Different event population, not different periods on the same one. |
| `ma_gap_momentum` | Distinct **only because $k>0$** | At $k=0$ this *is* the rejected crossover family. $k \in \{0.5,1.0,1.5\}$ excludes the zero-crossing event by construction; $k=0$ was deliberately not run, and would have been logged as a replication if it had been. |

**Result of the replication attempt:** `trend_alignment` is the **worst construction in the study** —
best net −0.976 pips/trade, best coverage 0.281, and its 9,195 events per cell make that the most
precisely measured failure in the ledger. The vault's rejection replicates at 4H on an independent
construction and an independent pair set. This is a confirmatory negative, reported at the same
completeness as any positive would have been.

---

## 2. Shortlist and multiplicity-corrected significance

### 2.1 The shortlist is empty

Step-5 criteria, all fixed before the grid ran:

| Criterion | Threshold | Cells passing |
|---|---|---:|
| Net edge over the conditioned random-entry control | net > 0 **and** control $p < 0.05$ | **0 / 3,240** |
| Adequate trade count | $n \ge 200$ in Discovery | 3,240 / 3,240 |
| Parameter-neighbourhood stability | neighbour median net > 0 | **0 / 3,240** |
| **Shortlisted** | all three | **0** |

The first criterion is what bites, and it bites on the economic leg, not the statistical one: no
cell has positive net expectancy, so nothing can be shortlisted regardless of significance.

### 2.2 The statistical leg, reported separately, because it did not fail

The control is direction-randomisation at the same arming instants, so its $p$-value tests
**direction**, not profitability — a constant cost shifts the observed statistic and the null by the
same amount. Reported on its own terms, the gross directional signal is not uniformly dead:

| Gate | Cells clearing |
|---|---:|
| Raw $p < 0.05$ (uncorrected) | 455 / 3,240 parametric (458 empirical) |
| $M_{\text{eff}}$-corrected ($\alpha = 6.61\times10^{-5}$) | 10 |
| Bonferroni-corrected ($\alpha = 1.54\times10^{-5}$) | **3** |

**Methodological limit, stated rather than glossed:** at $B=2000$ Rademacher resamples the smallest
attainable empirical $p$ is $1/(B{+}1) = 5.0\times10^{-4}$, which is *above* both corrected
thresholds. No cell could have cleared the correction empirically at this $B$. The three counts
above therefore use the **parametric** $p$ from the control $z$-score, which is not resolution-limited.
A future pass that intends to clear a Bonferroni threshold at this $N$ needs $B \gtrsim 10^{5}$.

All three Bonferroni-clearing cells are the **same construction**: EURUSD, lag-1 autocorrelation over
120 bars in its bottom trailing tercile, traded *with* the sign of the trailing 120-bar return.

| Geometry | n | Gross | Net | $z$ | $p$ (parametric) | Bonferroni $p$ | Sub-period sign stability |
|---|---:|---:|---:|---:|---:|---:|---:|
| TP 12 / SL 8 | 3,133 | +0.666 | −0.827 | 4.27 | $9.7\times10^{-6}$ | 0.031 | 0 / 4 |
| TP 10 / SL 18 | 3,133 | +0.918 | −0.575 | 4.24 | $1.1\times10^{-5}$ | 0.036 | 0 / 4 |
| TP 15 / SL 8 | 3,133 | +0.689 | −0.804 | 4.24 | $1.1\times10^{-5}$ | 0.037 | 0 / 4 |

**Raw vs. corrected, so the deflation is visible:** raw $p \approx 10^{-5}$ looks like a find.
Multiplied by $N=3{,}240$ it becomes $p=0.031$ — still nominally significant, which is why the
economic and stability legs matter. Deflated Sharpe for this cell is **0.0000**; the maximum DSR
across all 3,240 trials is **0.020**, against a 0.95 convention. Nothing in this study has a
deflated Sharpe worth reporting as anything but zero.

### 2.3 Why the surviving cell is noise, by three independent pre-declared tests

This is the one candidate that could have been mistaken for a find. It fails everything the
Step-5 filters were written to catch:

**(a) Parameter-neighbourhood: a lone spike.** The window axis is $\{12, 30, 60, 120, 240\}$, and
only 120 is alive:

| EURUSD, `acf1` low-tercile momentum, by window | $z$ max | $z$ median | Best gross | Best net |
|---|---:|---:|---:|---:|
| 12 | 1.91 | 1.24 | +0.462 | −1.031 |
| 30 | 1.65 | 0.98 | +0.501 | −0.992 |
| 60 | 2.05 | 1.47 | +0.563 | −0.930 |
| **120** | **4.27** | **4.05** | **+1.026** | **−0.468** |
| 240 | 0.43 | −0.10 | +0.181 | −1.312 |

Its two immediate neighbours sit at $z \approx 2.0$ and $z \approx 0.4$. A real regime effect does not
switch on at 120 bars and off at 60 and 240.

**(b) Cross-instrument: no replication.** The identical construction on USDJPY, same Discovery
window, all nine geometries: $z \in [-0.38, +0.24]$, best gross **+0.036 pips**, best net −1.436.
It is not a weaker version of the EURUSD effect; it is absent.

**(c) Sub-period sign stability:** at best **1 of 4** equal Discovery sub-periods has a positive net
mean, and 0 of 4 at the strongest geometry.

**(d) Serial-correlation robustness (supplementary).** Independent Rademacher assumes the direction
choices are exchangeable across events; a regime gate arms in runs, so they are not. Re-running the
control with the sign held constant over blocks of 30 consecutive events widens the null and moves
every strong cell the same way — e.g. the top gross/cost cell (USDJPY `vol_tercile`) goes
$p: 0.0005 \to 0.0035$, $z: 3.68 \to 2.88$. The independent-Rademacher $p$-values above are therefore
**optimistic**, not conservative. Full table: `outputs/metrics/stage2_block_control.csv`.

The construction is geometry-robust (all nine geometries agree) and sample-large (3,133 events),
which is exactly the profile that makes a single-cell artefact convincing. It is recorded here so
that it is **not** rediscovered and promoted by a later pass that does not carry this ledger.

---

## 3. Pre-registration block for the confirmatory test

**Nothing was pre-registered from this pass, because nothing qualified.** With an empty shortlist
there is no parameter set to freeze and no candidate to test. Pre-registering the best-of-a-losing-set
in order to have something to run would be the multiple-comparisons problem with extra steps.

**The Confirmation window was therefore not touched, and remains available.** Disclosure of the one
place Confirmation-era bars were read at all: the data-quality gate (§ `stage0_data_quality.csv`)
counted bars, gaps and OHLC defects over the full 12-year span. No return, signal, feature, cost
estimate or performance statistic in this study was computed on a post-2021-12-31 bar.

**Standing criteria, frozen now, inherited by whatever pass earns a shortlist next** — recorded here
so a future candidate cannot have its bar set after its Discovery result is known:

1. **Test:** one-sided conditioned random-entry (Rademacher) control on Confirmation data, the
   direction randomised at the candidate's own arming instants, $B \ge 10^{5}$.
2. **Statistical accept:** control $p$, corrected for the *cumulative* trial count carried forward
   (this pass's 3,240 plus whatever the next pass adds), below 0.05.
3. **Economic accept:** net expectancy $> 0$ **and** within the brief's own objective — i.e. the
   candidate must actually meet what it was commissioned to meet, not merely be non-negative.
4. **Minimum trade count:** $n \ge 400$ in the Confirmation window.
5. **Blocked-control robustness:** the result must survive the block-30 variant, not only the
   independent one.
6. **One look.** No re-tuning after the result, in either direction.

**Detectability of the Confirmation window, stated in advance** (per-trade net s.d. ≈ 12 pips at the
12/12 geometry; Confirmation span is 60% of Discovery):

| Discovery event count | Confirmation events (est.) | Minimum detectable edge, one-sided 95% |
|---:|---:|---:|
| 3,929 (p90) | ~2,369 | **+0.41 pips/trade** |
| 3,028 (median) | ~1,826 | **+0.46 pips/trade** |
| 1,090 (p10) | ~657 | **+0.77 pips/trade** |

So: the Confirmation window would **validate, not merely falsify**, a candidate that actually meets
the brief — a 10-pip-per-trade edge sits 20–40 standard errors above zero there, depending on the cell's event count. It can only
**weakly resolve** the sub-pip edges this search actually produced, which is a second reason not to
have spent it on one.

---

## 4. Confirmatory result

**No confirmatory test was run.** No candidate survived Step 5, so Step 8 had no input.

Reported against the prompt's own framing: the outcome is a **fail at Discovery**, not a fail at
Confirmation. The distinction matters for what it licenses. This study establishes that within the
declared search space — two pairs, two families, 180 signal cells, nine barrier geometries, 7.33
years — there is no rule meeting the brief. It does **not** establish that no such rule exists at 4H,
and the Confirmation window retains its full evidentiary value for a future, differently-specified pass.

### 4.1 Cost sensitivity — reported because it is load-bearing, not used for selection

Two of the three cost components are **assumed rather than measured**: the commission tier is frozen
at Dukascopy's *most expensive* Self Trader rate ($35/M, sub-$5k equity), and slippage is a flat
0.2 pips/side assumption. Together they are 1.19 of EURUSD's 1.49-pip round-trip floor — 80% of the
cost that killed the study. Pricing the alternatives:

| Commission tier | Slippage/side | EURUSD RT cost | Best net (EURUSD) | Cells > 0 (EURUSD) | Best net (USDJPY) | Cells > 0 (USDJPY) |
|---|---:|---:|---:|---:|---:|---:|
| **$35/M (frozen)** | **0.2** | **1.493** | **−0.206** | **0** | **−0.156** | **0** |
| $35/M | 0.0 | 1.093 | +0.194 | 6 | +0.244 | 3 |
| $16/M ($250k–500k) | 0.2 | 1.063 | +0.225 | 7 | +0.263 | 3 |
| $16/M | 0.0 | 0.663 | +0.625 | 56 | +0.663 | 32 |
| $5/M ($3M+) | 0.2 | 0.813 | +0.474 | 24 | +0.506 | 14 |
| $5/M | 0.0 | 0.413 | +0.874 | 218 | +0.906 | 155 |

**How to read this.** The sign of the conclusion is not robust to the cost assumptions: the study
sits within roughly 0.2–0.5 pips of the zero line, and the assumed-slippage term alone is 0.4 pips.
**No candidate is promoted on the strength of this table** — re-scoring a completed search under a
more generous cost model is exactly the selection-on-the-outcome failure the whole ledger exists to
prevent. If a different tier is the right frozen input, that is a **different cost model and a new
pre-registered pass**, and the Confirmation window is still unspent for it.

**What the table does settle, decisively:** even in its most generous corner — top commission tier,
zero slippage, best of 3,240 trials — the maximum net expectancy is **+0.91 pips/trade**. The brief
asked for 10–15. Under *no* admissible cost assumption does this search space come within an order
of magnitude of the objective. That conclusion **is** robust, and it is the one that should govern
what happens next.

---

## 5. Handoff package

**No candidate survived Confirmation, so there is no strategy to hand to the
`trading-model-spec` pipeline.** Producing one anyway is the failure mode the brief names.

What *is* worth carrying forward, as pre-registration inputs rather than as a strategy:

1. **The measured 4H cost floor**, per instrument, Discovery window, in pips round-trip:
   EURUSD 1.493 · USDJPY 1.472 · EURJPY 1.995 · AUDUSD 1.919 · NZDUSD 1.984 · USDCHF 2.181 ·
   GBPUSD 2.328 · USDCAD 2.414. Components in `outputs/metrics/stage0_cost_model.csv`.
2. **The cost-feasibility result**: $C/\sigma(T) = 0.013$–$0.021$ across all eight pairs at $T=6$ —
   **second-order everywhere**. Any future negative result at 4H cannot be attributed to cost drag
   being first-order, which is the opposite of the vault's 5-minute finding and is the single most
   useful thing this pass establishes about the timeframe.
3. **The break-even identity** $p_{\text{breakeven}} = (\mathrm{SL} + 2c)/(\mathrm{TP}+\mathrm{SL})$
   and the measured fact that coverage is monotone in stop width — so any future brief pairing a
   tight stop with a pip-expectancy target should have that tension resolved *before* a grid is run.
4. **The trial ledger itself** (`outputs/trial_ledger_discovery.parquet`, 3,240 rows). Per Operating
   principle 2 this $N$ does not reset: a future pass over an overlapping space inherits it, and its
   correction must be computed against the cumulative count.
5. **The near-miss dossier** (`outputs/metrics/stage2_nearmiss_dossier.csv`): the EURUSD
   ACF(1)/120 construction, recorded so it is recognised as an already-rejected artefact rather than
   rediscovered as a novel find.
6. **The replicated TMA rejection**: the vault's trend-alignment rejection now holds at 4H on an
   independent construction and an independent pair set, with 9,195 events per cell.

---

## 6. Open questions for the originator

Four, each of which would materially change the search — not a wishlist.

1. **Which Dukascopy commission tier is real?** The house model freezes $35/M (sub-$5k equity). That
   single input is 0.79 of EURUSD's 1.49-pip floor. At $5/M several hundred cells turn positive
   (best +0.91 pips/trade). This does not rescue the brief's 10–15 pip objective at any tier, but it
   decides whether a *sub-pip* edge at 4H is worth a further pass. **Highest-value answer.**

2. **Is 0.2 pips/side of slippage defensible at 4H entries?** It is assumed, not measured, and it is
   27% of the EURUSD cost floor — large enough to straddle the sign on the best cells. If bar-level
   data cannot support a better estimate, the honest alternative is to carry it as an explicit
   uncertainty band on every net figure rather than as a point estimate, which would change how a
   marginal candidate is adjudicated.

3. **Is "10–15 pips net profit per trade" a target distance or an expectation?** This pass adopted
   the target-distance reading (§ Setup Declaration). Under the expectation reading the brief is
   arithmetically self-defeating: a 12-pip take-profit caps expectancy at 10.5 pips net even at a
   100% hit rate, and removing the cap would require a conditional drift of 0.24 σ(T) — against a
   best observed 0.034 σ(T). If the expectation reading was intended, the objective needs restating
   before any further search is funded.

4. **Is "low risk" negotiable in the direction of a wider stop?** Edge coverage is monotone in stop
   width across all nine geometries (0.49 at SL=8 → 0.86 at SL=18). Extrapolating is not evidence,
   but the gradient is consistent and un-exhausted at the edge of the declared grid. A brief that
   permitted SL up to, say, 30 pips at unchanged 0.5% equity risk (smaller position, same risk
   budget) would be searching a materially different and, on this evidence, more promising space —
   at the cost of a longer expected time in market.

---

## Quality bar — verification

- [x] Setup Declaration resolves every ambiguity, with both objective definitions as numbers:
      "low risk" = 0.5% equity at stop with an 8–18 pip bounded loss; "shortest time in market" =
      6 × 4H bars = 24 h cap, realised median 1.75 h, p90 7.38 h, cap binding on 0.21% of trades.
- [x] $N=3{,}240$ is traceable to the grid actually run (2 × 180 × 9, enumerated in
      `screening/grid.py` and `config.TP_GRID_PIPS`/`SL_GRID_PIPS`) and is carried into both the
      Bonferroni and $M_{\text{eff}}$ corrections and into the deflated Sharpe.
- [x] Every MA-based candidate was checked against the vault's rejected TMA ribbon findings;
      `trend_alignment` was logged as a deliberate replication (not a novel candidate) and
      `ma_gap_momentum` excludes $k=0$ precisely because $k=0$ is that family.
- [x] $C/\sigma(T)$ was computed in stage 0, before `grid.py` enumerated a single cell, and is
      reported for all eight pairs including the six the grid never touched.
- [x] Negative results are reported at full completeness: the family table, the geometry table and
      the ledger contain every losing cell, and the worst-performing construction is the one whose
      rejection was most expected.
- [x] No claim of edge is made anywhere in this document. The only statistically surviving signal is
      reported *as a rejected artefact*, with the three pre-declared tests it fails.
