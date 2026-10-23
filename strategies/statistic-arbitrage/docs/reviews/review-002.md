# Documentation Review — 002

**Date:** 2026-10-22
**Docs scanned:** 1 file (`docs/statarb-kalman-spec.md`, rev. 2, after review 001)
**Issues found:** 7

Scope note: second pass on the same file, after the fixes of `review-001.md`. Same scope as before: the study keeps its documents in `docs/`, and this record is stored in `docs/reviews/`.

---

## Issues

### J-001 · Inconsistency · `statarb-kalman-spec.md` (Section 9, power statement, lines 409–421)

**Description:** Review 001 added a note saying that the power table leaves out commission and swaps, and that the power per cell after costs is roughly 4% to 23% (full effect) and below 2% (half effect). The paragraph right after it still quotes the optimistic figures as the plain-language conclusion ("16% to 35%", "3.5% to 6%"). The Sharpe comparison above the table (0.49 to 0.67 against 0.78 needed) is also before commission and swaps. And the definition of "power" comes after the numbers it defines.

**Original text:**
> "Power" here is the chance of passing the first Holm step on one cell. Plainly: **this design can falsify the lead but is unlikely to confirm it, even if the effect is real.** If the edge is real at the discovery size, a cell has a 16% to 35% chance of passing. At half size, which is the realistic case after a search, the chance is 3.5% to 6%.

**Suggestion:**
1. Move the sentence "'Power' here is the chance of passing the first Holm step on one cell." to just before the table.
2. Rewrite the "Plainly" paragraph: "Plainly: **this design can falsify the lead but is unlikely to confirm it, even if the effect is real.** After commission and swaps, a cell has roughly a 4% to 23% chance of passing if the edge is real at the discovery size, and below 2% at half size, which is the realistic case after a search. The chance of a GO is roughly 40% to 50% and 4% to 5%."
3. Add to the Sharpe sentence: "(before commission and swaps)".

**Decision:** Accepted as suggested (2026-10-23). The definition of power now comes before the table, the Sharpe sentence says "(before commission and swaps)", and the "Plainly" paragraph quotes the after-cost figures.

---

### J-002 · Broken reference · `statarb-kalman-spec.md` (Section 8, item 16)

**Description:** Under the path rule added in review 001, `engine/controls.py` would mean `strategies/statistic-arbitrage/engine/controls.py`, which does not exist. The file is the BB study's.

**Original text:**
> same method as the BB study (`engine/controls.py`)

**Suggestion:** `strategies/bb-mean-reversion/engine/controls.py`.

**Decision:** Accepted as suggested (2026-10-23). The reference points to `strategies/bb-mean-reversion/engine/controls.py`, the method's source. (This study now has its own `engine/controls.py`, copied from it.)

---

### J-003 · Outdated content · `statarb-kalman-spec.md` (Section 8, intro, line 317)

**Description:** The intro still says the remaining items are "proposals for the originator to confirm or change in the spec review". Review 001 took place without changing items 2, 6–8, 10–16, 18–20 and 22–25. Before the freeze, the register should show nothing as still open.

**Original text:**
> All other items are proposals for the originator to confirm or change in the spec review.

**Suggestion:** "All other items were proposed in this spec and confirmed by the originator, unchanged, in spec review 001 (2026-10-22)." Keep each item's "Proposed:" wording as the record of where it came from.

**Decision:** Accepted as suggested (2026-10-23).

---

### J-004 · Missing context · `statarb-kalman-spec.md` (front matter and top of the document)

**Description:** The spec is labelled rev. 2, but nothing says what changed from rev. 1. The changes are spread over many sections, with only some marked "(rev. 2)". For a pre-registered spec, a short change log makes the frozen version traceable.

**Original text:**
> date: "2026-10-22 (rev. 2)"

**Suggestion:** Add a short "Revision history" block after the source note:
- *rev. 1 (2026-10-22): first version from directive 2, Phase 1.*
- *rev. 2 (2026-10-22): H2 compares the full Kalman and regression systems (run O dropped); the null outcome shape corrected; run R kept as written, its justification corrected; commission settled; a pre-registered action after a NO-GO (criterion 6); the Phase 0 gate fixed in the directive; exact-17:00 rollover tests; the fixes of spec reviews 001 and 002.*

**Decision:** Accepted as suggested (2026-10-23). The block also records rev. 3, the run R calibration change decided at the same review (see the note at the end).

---

### J-005 · Inconsistency · `statarb-kalman-spec.md` (Section 6, line 299)

**Description:** "Both legs pay at every rollover" contradicts the swap table just above it: EURUSD short earns +0.10 bp/day, and AUDJPY, NZDJPY and GBPJPY long earn. The next sentence admits that the sign depends on direction.

**Original text:**
> Both legs pay at every rollover, so a typical trade pays about 0.3 to 0.5 bp per day in total.

**Suggestion:** "On most legs and sides both legs pay at the rollover, so a typical trade pays about 0.3 to 0.5 bp per day in total."

**Decision:** Accepted as suggested (2026-10-23).

---

### J-006 · Unclear structure · `statarb-kalman-spec.md` (Section 1, Terminology)

**Description:** Two terms are used throughout without being defined. "Cell" (one pair on one timeframe) drives the criteria and the NO-GO trigger. "Run F" and "run S" appear in Section 2, but the runs are only defined in Section 9.

**Original text:**
> - *Holm correction*: a step-down adjustment of p-values ...

**Suggestion:** Add two entries to the Terminology list:
- *Cell*: one pair on one timeframe, for example EURUSD/GBPUSD on 1h. The study has 12 cells, and each cell is one trial.
- *Runs F, S, R and D*: F is the model itself; S is the same model with the rolling-regression hedge (for H2); R and D are control runs with random entries and random directions. Section 9 defines them.

**Decision:** Accepted as suggested (2026-10-23).

---

### J-007 · Missing context · `statarb-kalman-spec.md` (Section 9, frozen parameters table)

**Description:** The freeze says the seeds are committed before the run, but the frozen parameter table lists only the H1 seed (20261022). The other four seeds are scattered through Sections 9 and 10: 20261023 (run R scored), 20261024 (run R pilots), 20261025 (H2) and 20261026 (run D).

**Original text:**
> | Bootstrap | 10,000 resamples, seed 20261022 |

**Suggestion:** Replace the row with "| Seeds | H1 bootstrap 20261022 (10,000 resamples); run R scored replays 20261023 (10,000); run R pilots 20261024 (1,000); H2 bootstrap 20261025 (10,000); run D 20261026 (10,000) |".

**Decision:** Accepted as suggested (2026-10-23). The five seeds match `engine/controls.py: SEEDS`.

---

## Note: a rule change decided at this review (rev. 3)

None of J-001 to J-007 changes a rule, a parameter or a seed (design D12).

Separately, at the same session (2026-10-23), the originator changed one rule before the freeze: run R's calibration may take **at most 25 steps instead of 10**. On the development pair the 10-step rule had needed 8, 6 and 7 steps on 15m, 1h and 4h, so a confirmation cell could run out of steps and leave a CONFIRMED cell without a robustness label. The update rule, the 1% tolerance, the pilot count and the seeds are unchanged, and the change can only affect run R's label, never a verdict. It was recorded in the OpenSpec change first (design D13, spec `study-decision`), then in the spec as rev. 3, then in the engine (`engine/controls.py: CALIBRATION_STEPS`). No indicator had been computed on a confirmation pair.

