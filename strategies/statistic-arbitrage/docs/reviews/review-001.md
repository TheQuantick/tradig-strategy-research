# Documentation Review — 001

**Date:** 2026-10-22
**Docs scanned:** 1 file (`docs/statarb-kalman-spec.md`, rev. 2)
**Issues found:** 11

Scope note: the study keeps its documents in `docs/`, not `specs/`, so this review uses `docs/` and stores its record in `docs/reviews/`. File paths, functions, data starts, warm-up bars, last bars and row counts in Section 7 were checked against the repository and the `data/raw` files; all match except I-001.

---

## Issues

### I-001 · Broken reference · `statarb-kalman-spec.md` (References, line 531)

**Description:** `docs/directive-1-research.md` does not exist. The file is at the study root: `directive-1-research.md`.

**Original text:**
> `docs/directive-1-research.md`, `notebooks/research.ipynb`: directive 1 (TMR-50).

**Suggestion:** Change the path to `directive-1-research.md`.

**Decision:** Custom fix — move `directive-1-research.md` into `docs/` (`git mv`) and keep the spec's path `docs/directive-1-research.md`. `docs/directive-2.md` cites it by bare name, which resolves once both are in `docs/`. Mentions in `research/statarb.py`, `notebooks/build_research.py` and `notebooks/research.ipynb` are descriptive, not paths, and are left unchanged.

---

### I-002 · Inconsistency · `statarb-kalman-spec.md` (Sections 6, 7, References)

**Description:** Paths use two bases without saying so. `docs/`, `research/`, `notebooks/` and `outputs/` are relative to `strategies/statistic-arbitrage/`. `strategies/...` and `data/raw/...` are relative to the repository root (the bar files are in the repository's top-level `data/raw`, not in the study folder).

**Original text:**
> `data/raw/<PAIR>_<TF>_{Bid,Ask}_<start>_2026.09.01.parquet`

**Suggestion:** Add one sentence after the source note at the top: "Paths that start with `strategies/` or `data/` are relative to the repository root; all other paths are relative to `strategies/statistic-arbitrage/`."

**Decision:** Accepted suggestion

---

### I-003 · Inconsistency · `statarb-kalman-spec.md` (Section 10, line 435)

**Description:** The discovery stop share is quoted as 63% to 77%, which includes 5m. Section 2 quotes 63% to 71% for the spec's own timeframes (15m, 1h, 4h).

**Original text:**
> The discovery stop share was 63% to 77%.

**Suggestion:** "The discovery stop share was 63% to 71% on 15m, 1h and 4h."

**Decision:** Accepted suggestion

---

### I-004 · Inconsistency · `statarb-kalman-spec.md` (Section 6, "Reading the costs", line 285)

**Description:** The discovery's +10 to +12 bp is already net of AUDUSD/USDCAD's own bid/ask. Saying that bid/ask "can take most of" a +6 bp half-size edge counts the spread twice. The comparison should start from the gross edge.

**Original text:**
> A round trip costs 1.5 to 4.8 bp. The discovery edge was +10 to +12 bp net per trade, and the "half effect" case is about +6 bp. So bid/ask and commission alone can take a quarter to most of a half-size edge.

**Suggestion:** "A round trip costs 1.5 to 4.8 bp in bid/ask, and 2.5 to 6.5 bp with commission. The discovery edge was +13 to +16 bp gross per trade (+10 to +12 bp after its own bid/ask). At half size the gross edge is about 6.6 to 8.0 bp, so bid/ask and commission alone can take a third to nearly all of it."

**Decision:** Accepted suggestion

---

### I-005 · Missing context · `statarb-kalman-spec.md` (Section 9, power table, lines 411–419)

**Description:** The power table uses the discovery net figures (10.3 / 11.0 / 12.0 bp) as the "full effect". Those exclude commission and swaps, which this spec now charges. With about 1.5 bp of commission and 2 bp of swaps, the full-effect power per cell drops from 16–35% to roughly 4–23%, depending on the pair's spread. The trigger simulation below the table does subtract these costs, so the two parts of the power statement use different effect sizes.

**Original text:**
> Per trade, taking the discovery standard deviations and trade rates over 11.4 years:

**Suggestion:** Add after the table: "These effects are the discovery means before commission and swaps, so the table is optimistic. Starting from the discovery gross means and charging each pair's own bid/ask, commission and about 2 bp of swaps per trade, the full-effect power per cell is roughly 4% to 23%, and below 2% at half effect. The chance that at least one of the 12 cells is CONFIRMED (a GO) is roughly 40% to 50% at full effect and 4% to 5% at half effect (same simulation as the trigger below)."

**Decision:** Accepted suggestion

---

### I-006 · Ambiguity · `statarb-kalman-spec.md` (Section 10, run R step 2, line 451)

**Description:** The calibration stops after at most 10 steps, but the spec does not say what happens if the pilots are still not within 1% of run F's entries. Acceptance test 12 requires the 1%.

**Original text:**
> ... until they are within 1%, for at most 10 steps.

**Suggestion:** Add: "If they are not within 1% after 10 steps, the run stops and the case goes to the originator."

**Decision:** Accepted suggestion

---

### I-007 · Ambiguity · `statarb-kalman-spec.md` (Section 9, criterion 4, line 386)

**Description:** "Holm over 12" for run R does not say which 12 p-values. Run R "labels a CONFIRMED cell only", so it is unclear whether run R runs on all 12 cells (Holm over 12 run R p-values) or only on CONFIRMED cells (then the family is not 12).

**Original text:**
> A CONFIRMED cell is labelled **CONFIRMED (robust)** if its run R p-value is also below 0.05 after Holm over 12

**Suggestion:** "Run R is run on all 12 cells, and Holm is applied over its 12 p-values. A CONFIRMED cell is labelled **CONFIRMED (robust)** if its adjusted run R p-value is below 0.05 ..."

**Decision:** Accepted suggestion

---

### I-008 · Ambiguity · `statarb-kalman-spec.md` (Section 9, criterion 6, line 395)

**Description:** The NO-GO trigger counts "positive cells out of 12", but does not say how an INSUFFICIENT cell (fewer than 100 trades) counts.

**Original text:**
> **NO-GO, 6 or fewer positive cells** (net mean above 0, out of 12)

**Suggestion:** "(run F's net mean above 0, out of 12; an INSUFFICIENT cell counts as not positive)".

**Decision:** Accepted suggestion

---

### I-009 · Outdated content · `statarb-kalman-spec.md` (Section 8, item 21 and the register intro)

**Description:** The originator chose to keep run R as written (option a) on 2026-10-22, but item 21 is still marked "Proposed" and the register intro does not list it as settled.

**Original text:**
> | 21 | Random-entry control | Proposed: run R as in Section 10 ...

**Suggestion:** Mark item 21 "**Originator (rev. 2):** run R as written ... ; its justification in Section 10 states that it is a weak bar", and add 21 to the settled list in the intro.

**Decision:** Accepted suggestion

---

### I-010 · Outdated content · `statarb-kalman-spec.md` (Section 13, Q1, line 524)

**Description:** Q1 (accept the low power?) is the only open question left. It does not mention the NO-GO trigger added in rev. 2, which changes what a NO-GO leads to.

**Original text:**
> Do you accept a test that can falsify but will very probably not confirm? The alternatives are those turned down on 2026-10-22: pooling the pairs into one test, or adding the 2004–2014 history.

**Suggestion:** Mark Q1 answered: "*Answered (rev. 2): yes.* The low power is accepted. A NO-GO with 7 or more positive cells leads to one replication study on the 2004–2014 history (criterion 6)."

**Decision:** Accepted suggestion

---

### I-011 · Ambiguity · `statarb-kalman-spec.md` (Section 9, criterion 7, line 399)

**Description:** "Under the null every net mean is negative" reads as a statement about the observed means. Under the null the *expected* net mean is negative; an observed mean can still come out positive by chance (about 15% of cells, per the trigger simulation).

**Original text:**
> Under the null every net mean is negative (costs), so many positive cells point toward an effect

**Suggestion:** "Under the null every expected net mean is negative (costs), and only about 1 or 2 cells come out positive by chance, so many positive cells point toward an effect"

**Decision:** Accepted suggestion

---

## Summary

| Issue | Category | File | Decision |
|---|---|---|---|
| I-001 | Broken reference | statarb-kalman-spec.md | Custom fix: `directive-1-research.md` moved into `docs/` (`git mv`); spec path kept |
| I-002 | Inconsistency | statarb-kalman-spec.md | Accepted suggestion |
| I-003 | Inconsistency | statarb-kalman-spec.md | Accepted suggestion |
| I-004 | Inconsistency | statarb-kalman-spec.md | Accepted suggestion |
| I-005 | Missing context | statarb-kalman-spec.md | Accepted suggestion |
| I-006 | Ambiguity | statarb-kalman-spec.md | Accepted suggestion |
| I-007 | Ambiguity | statarb-kalman-spec.md | Accepted suggestion |
| I-008 | Ambiguity | statarb-kalman-spec.md | Accepted suggestion |
| I-009 | Outdated content | statarb-kalman-spec.md | Accepted suggestion |
| I-010 | Outdated content | statarb-kalman-spec.md | Accepted suggestion |
| I-011 | Ambiguity | statarb-kalman-spec.md | Accepted suggestion |

**Files modified:** `docs/statarb-kalman-spec.md`; `directive-1-research.md` moved to `docs/directive-1-research.md`
**Issues fixed:** 11 / 11
