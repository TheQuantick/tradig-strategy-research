"""Builds `research_report.ipynb` via nbformat.

The notebook is never hand-edited cell by cell -- this script is the single source of
truth for its structure. Every code cell is an import, a call into `screening`, or a
render; no computation is defined inline (research-notebook spec).

Regenerate and execute:

    PYTHONPATH=. python notebooks/build_notebook.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=600 notebooks/research_report.ipynb
"""

from pathlib import Path

import nbformat as nbf

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# 4H FX Pattern Discovery — Research Report

**Verdict: no find, across two discovery passes and an 8-pair replication.**
13,048 cumulative trials. The Confirmation window (2022-04-01 → 2026-09-02) has never
been read and remains available.

This notebook presents results only. Every number comes from the `screening` package;
no cell below defines an indicator, a signal, an execution rule or a statistic.

> **Results are accepted only from Restart Kernel and Run All.** A notebook is not a
> unit of reproducibility — cells execute out of order and carry stale kernel state.
> The package is.
""")

code("""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path.cwd().parent))
from screening import notebook_api as api
""")

# --- 0 ---------------------------------------------------------------------
md("""
## 0. Provenance

What produced these numbers.
""")
code("api.show(api.environment(), 'Environment and frozen-parameter hash')")
md("""
### 0.1 The frozen parameter set, verbatim

Printed in full rather than summarised, so a reader can check any claim below against
the constant that produced it.
""")
code("api.show(api.frozen_params(), 'screening/config.py — every constant')")
md("""
### 0.2 Where the bars come from

Bars are read from the Bollinger study's **quality-gated interim layer**, not from
`data/raw`. That layer carries a config hash, a pass flag and per-series defect counts;
`data/raw` is untracked and carries none.

**The Dukascopy origin is asserted by the Bollinger spec §7 and has not been
independently verified by this study.** It is recorded as an assertion, not a checked
fact — stated here rather than buried, because every number below rests on it.
""")
code("api.show(api.source_provenance(), 'Source and chain of custody')")
code("api.show(api.data_inventory().head(12), 'Input series pinned by SHA-256 (first 12 of 36)')")

# --- 1 ---------------------------------------------------------------------
md("""
## 1. Data quality and the split

Quality first: a reader who cannot see the data-quality report cannot interpret
anything that follows.

The 5-minute series resolves every barrier and so decides every trade's P&L. It was
**not** gated in the first version of this study — that gap was found late, closed, and
is reported here rather than quietly patched. The series is clean: 25 OHLC-incoherent
bars in 897,900 on EURUSD (0.0028%), 2 on USDJPY, no NaNs, no duplicate timestamps,
gaps are weekends.
""")
code("api.show(api.data_quality(), 'Stage 0 data-quality gate')")
md("""
### 1.1 Chronological split — Confirmation is locked

Discovery ends 2021-12-31. A 90-day purge gap (385 bars) exceeds both the longest
lookback in the grid (240 bars ≈ 40 days) and the longest holding time, so no Discovery
trade's outcome can overlap a Confirmation bar.
""")
code("api.show(api.split_table(), 'Discovery / purge / Confirmation')")

# --- 2 ---------------------------------------------------------------------
md("""
## 2. Cost feasibility — computed before the grid existed

Cost drag decided this program's 5-minute study before any signal did. The gate runs
first here, so a negative result cannot be blamed on costs after the fact.

$$\\frac{C}{\\sigma(T)} = \\frac{c_\\text{one-way}}{\\sigma_\\text{bar}\\sqrt{T}}$$

**All eight pairs land second-order (< 0.05).** The search was not structurally
infeasible; it may proceed.
""")
code("api.show(api.cost_model(), 'Measured cost model, Discovery window (pips)')")
code("api.show(api.cost_feasibility(), 'C/σ(T) at the holding cap')")

# --- 3 ---------------------------------------------------------------------
md("""
## 3. Pass 1 — the brief as written (10–15 pip target)

3,240 trials: 2 instruments × 180 signal cells × 9 fixed-pip barrier geometries.

**Result: 0 of 3,240 cells has positive net expectancy.** Best is −0.156 pips/trade.

Under symmetric first-touch barriers the whole search reduces to one number — the
hit-rate excess over the random walk, against the excess the cost floor demands. The
best cell realised 83% of what it needed.
""")
code("api.show(api.pass1_family_summary(), 'Pass 1 by construction — nothing crosses zero')")
code("api.figure('discovery_hit_rate_gap.png', 'Every one of the 3,240 cells sits below the break-even line.')")
code("api.figure('discovery_net_by_construction.png', 'trend_alignment — the deliberate replication of the vault\\'s rejected TMA family — finishes last.')")

# --- 4 ---------------------------------------------------------------------
md("""
## 4. Pass 2 — the pip anchor removed

Barriers become $a\\times$ATR14 / $b\\times$ATR14, $a,b\\in\\{0.5,1,1.5,2,3\\}$ — 9,000
trials. Realised barriers span 15–93 pips, so pass 1's band sits at the bottom edge.

**Removing the anchor does buy expectancy**: +18.96 pips/trade at 3×ATR, inside the
brief's original objective. The price is both of the brief's qualitative constraints —
68 h median hold against pass 1's 1.75 h.
""")
code("api.figure('pass2_anchor_tradeoff.png', 'Expectancy rises with stop width; time in market rises with it.')")
md("""
### 4.1 Most of the apparent significance was trade overlap

Pass 1 counted every armed bar as a trade, justified by a 1.75 h median hold — 0.14
simultaneous positions. At pass 2's holds that justification is void: coverage reaches
15.8. Overlapping trades share a price path, so randomising their directions
*independently* understates the null variance exactly where the result looks strongest.

Gating to one position at a time keeps the expectancy and destroys the significance.
""")
code("api.show(api.pass2_overlap_effect(), 'The size of the artefact')")
code("api.figure('pass2_overlap_artifact.png', 'Nothing crosses the corrected thresholds once trades are made non-overlapping.')")
md("""
### 4.2 The best cell is weaker than noise's expected best

With $M_\\text{eff}=2{,}434$ effective tests, pure noise is expected to hand you
$\\sqrt{2\\ln M_\\text{eff}} = 3.95$ for free. The best cell of 12,240 scores **3.65**.
""")
code("api.figure('pass2_best_vs_noise.png', 'The search did not beat what searching itself produces.')")
md("""
### 4.3 The regime gates are inert

If a gate carried information, its high and low tercile would differ in a *consistent*
direction across instruments. They disagree in sign in **8 of 12** statistic/direction
pairs — so what pass 2 measured is not a conditional edge but unconditional
wide-barrier reversion, in two pairs, over one window.
""")
code("api.show(api.pass2_gate_inertness(), 'High-tercile minus low-tercile net expectancy (pips)')")
code("api.figure('pass2_gate_inertness.png', 'The gate moves the number around more than the number is worth.')")

# --- 5 ---------------------------------------------------------------------
md("""
## 5. The 8-pair replication

§4.3 leaves one testable claim: **at wide ATR-scaled barriers, 4H FX reverts.** This
section carries it to six instruments no grid has ever touched.

This is a **replication, not a search**. The hypothesis set — 93 distinct
construction × parameter × geometry combinations from pass 2's shortlist, plus 8 ungated
headline variants — was frozen before the module ran. No parameter is scanned, so a
max-of-N deflation does not apply to the replication test itself.
""")
code("api.show(api.replication_headline(), 'The ungated headline claim on the 6 unseen pairs')")
md("""
### 5.1 The null has to include the cost floor

A Binomial(0.5) sign test is **mis-specified** here, and generously so. "No edge" does
not mean expectancy zero — it means expectancy equal to *minus the round-trip cost*. So
under no edge the chance a cell's realised net is positive is well below 50%.

The conditioned random-entry control already measures that distribution per cell, so
the correct null is $P(\\text{net}>0) = \\Phi(\\text{control mean}/\\text{control sd})$.

Observed **153 / 606 positive (25.2%)**. A genuinely edgeless hypothesis set would have
produced **130.6 (21.6%)**.
""")
code("api.show(api.replication_cluster(), 'Per unseen instrument, against the cost-aware no-edge null')")
md("""
### 5.2 Pooling 606 correlated trials inflates the result 4×

Treating all 606 as independent gives z = +2.38, which looks significant. They are not
independent: they share 6 instruments and 101 overlapping constructions, and the
instruments share a USD leg. Clustering by instrument — the dominant correlation unit —
is the conservative reading.

**t(5) = +0.59, one-sided p = 0.29. Three of six instruments positive (sign-test
p = 0.66).** The replication is indistinguishable from no edge at all.
""")
code("api.figure('replication_per_instrument.png', 'Enormous heterogeneity: +5.14 on GBPUSD, −3.36 on USDCAD. That spread is the tell.')")
code("api.figure('replication_correlation_inflation.png', 'The same lesson as §4.1, in the cross-section instead of in time.')")
md("""
### 5.3 And the replication rate is exactly what zero edge predicts

**1 of 101** hypotheses replicates on ≥5 of 6 unseen instruments. Against the naive
Binomial(0.5) null that looks like a catastrophic shortfall (11.0 expected). Against the
*correct* cost-aware null the expectation is **0.7** — and 1 is what we got.
""")
code("api.figure('replication_sign_agreement.png', 'Observed ≈ expected under no edge.')")

# --- 6 ---------------------------------------------------------------------
md("""
## 6. Verdict and what it licenses
""")
code("api.show(api.verdict_table(), 'Four stages, one conclusion')")
code("print(api.cumulative_trials())")
md("""
**Confirmation was never read**, and on this evidence should not be: there is no
candidate whose Discovery evidence would make a Confirmation result interpretable in
either direction, and the window is a one-shot asset.

### What this study establishes

1. **The brief's objective is unreachable at the horizon it specified.** Pass 1 settles
   the 10–15 pip / short-hold question: 0 of 3,240, best covering 83% of its cost
   requirement.
2. **It is reachable in magnitude at 60–90 pip stops and 1–3 day holds — but not
   reliably.** Pass 2 found +19 pips/trade and could not distinguish it from noise.
3. **The regime-gate families are exhausted.** Both search families, 180 constructions,
   eight pairs: the gates do not replicate. Further grid search over gates of this type
   is not worth funding.
4. **Two correlation corrections are now mandatory house practice at 4H** — trades
   gated to one position at a time before any control p-value (inflation 2.9×), and
   cross-instrument results clustered by instrument (inflation 4.0×). Both were large
   enough here to turn a "find" into a null.

### The methodological point worth keeping

Three times in this study a result looked significant and was not, each for a different
reason, and each caught by a check that was declared before the number was seen:

| Apparent | Actual | Cause |
|---|---|---|
| z = 10.63 | z = 3.65 | overlapping trades shared a price path |
| z = 3.65 | below 3.95 | 2,434 effective tests; noise's expected best is higher |
| z = +2.38 | t(5) = +0.59 | 606 trials are 6 correlated clusters |
""")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata.update({
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"},
})
out = Path(__file__).parent / "research_report.ipynb"
nbf.write(nb, str(out))
print(f"wrote {out}  ({len(cells)} cells: "
      f"{sum(c.cell_type=='code' for c in cells)} code, "
      f"{sum(c.cell_type=='markdown' for c in cells)} markdown)")
