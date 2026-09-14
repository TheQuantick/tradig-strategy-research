## Why

The Technical Analyst has delivered a frozen, pre-registered model specification for a
Bollinger squeeze-breakout system across 12 FX instruments × 5 timeframes (60
combinations). Every interpretive decision in it is closed — the parameter set, the
IS/OOS dates and the cost inputs are frozen, and Section 13 lists no open questions.

Nothing can be learned from it until a pipeline exists that executes it exactly. This
change builds that pipeline: an importable `strategy/` package plus a research notebook
that answers the specification's own pre-registered question and makes the answer
auditable.

The value of the exercise comes entirely from the pre-registration being honoured. That
puts an unusual constraint on this work: the pipeline must be *specification-exact*, not
merely plausible. Two properties therefore rank above feature completeness — no
look-ahead by construction and asserted by test, and byte-identical trade logs across
runs. Both are deliverables, not hygiene.

Now, rather than later, because the OOS window (2023-01-01 → 2026-08-31) is already in
the past and the archive covers it. There is no waiting period; the only thing standing
between the specification and a scored result is the machine.

## Model specification

| Field | Value |
|---|---|
| Title | Model Specification: Bollinger Band Squeeze-Breakout (Multi-Instrument, Multi-Timeframe) |
| Path | `docs/bollinger-squeeze-breakout-fx-spec.md` (relative to `PROJECT_ROOT`) |
| SHA-256 | `b639a8203ee06e84ded0a4ce1aff0c92ed3789c7c339ec73536c62619567fdf0` |
| Size | 391 lines / 58,654 bytes |
| Status | All open questions resolved (Section 13); parameters, IS/OOS dates and cost inputs frozen |

This document is an **immutable input**. It is never expressed as an OpenSpec delta and
is never edited by this change. If it must change, that is a new pre-registration by the
Technical Analyst and a new change.

**Path discrepancy, recorded rather than silently reconciled:** `openspec/config.yaml`
and the implementation brief's project layout both name the frozen spec
`docs/specification.md`. The file on disk is `docs/bollinger-squeeze-breakout-fx-spec.md`.
This change uses the on-disk name and does not rename the file — renaming a frozen,
hashed input to satisfy a layout convention is the wrong trade. `paths.py` resolves the
specification path from configuration, so the convention costs nothing to deviate from.

## Scope

All nine pipeline stages plus the notebook deliverable. A partial pipeline produces no
pre-registered answer, so there is no useful subset to ship first.

| Stage | In scope | Notes specific to this specification |
|---|---|---|
| 1 — Data quality | Yes | 60 combinations × bid+ask; `CME_FX` calendar; warm-up (119 bars) drawn from before the IS start; conversion-instrument and 5m-proxy coverage checks |
| 2 — Feature calculation | Yes | BB(20, 2.0, **population** stdev), BandWidth, 100-bar 10th-percentile threshold (linear interpolation), Wilder ATR(14) |
| 3 — Signal generation | Yes | The **ungated** event series `S(t)` and direction `D(t)` first — required by the specification's own signals-fired-vs-traded diagnostic |
| 4 — Execution | Yes | Archetype A (market at next bar's open); vol-targeted sizing with FX→USD conversion joined by timestamp; floor to 1 unit; 20:1 leverage cap |
| 5 — Position management | Yes | Deliberate no-op with immutability assertions — the stop is fixed at entry and never recalculated |
| 6 — Exit resolution | Yes | Three barriers of two different cadences; 5m intrabar proxy for the stop; Eq. (21) gap convention; 5m-timeframe ambiguity flag |
| 7 — Gated state machine | Yes | Three states, reversal forbidden, ≥1 flat bar between exit and re-entry |
| 8 — Portfolio aggregation | Yes | Mandatory here: the 5% aggregate risk cap and the per-instrument cross-timeframe suppression both couple combinations |
| 9 — Metrics and diagnostics | Yes | Pinned conventions; the six Section 10 diagnostics; Bonferroni-adjusted accept/reject |
| Notebook | Yes | Sections 0–9 plus the reconciled quantstats appendix |

Also in scope: the frozen-parameter configuration file and its SHA-256 hash stamped into
every artefact and figure caption, and the sixteen acceptance tests (six contractual from
Section 11, ten engineering).

## Out of scope

- **Data acquisition.** The specification confirms fully manual download from Dukascopy's
  export tool, explicitly no download script. The pipeline reads `data/raw/` and validates
  what it finds; it does not fetch. Files arriving under `data/raw/` are a precondition,
  not a task.
- **Editing the model specification.** Immutable input, per above.
- **Any mechanism the specification does not define.** Concretely and asserted in code:
  no take-profit, no trailing stop, no pyramiding or scaling out, no session filter, no
  news blackout, no forced Friday flattening. The middle-band exit is a conditional exit
  evaluated at bar close, *not* a take-profit barrier, and is implemented as such.
- **Parameter search of any kind.** One frozen set applied identically to all 60
  combinations. The parameter axis contributes zero trials to the multiple-comparison
  burden and must keep contributing zero.
- **Walk-forward or rolling re-fitting.** The specification pre-registers a single
  IS/OOS split, not a walk-forward design. The brief's harness is built only where a
  specification calls for it; this one does not.
- **A per-currency-factor sub-cap.** Explicitly declined by the originator for this phase
  (Ambiguity Register #9). The resulting factor-concentration exposure is a logged,
  accepted limitation and is reported as a diagnostic, not remedied.
- **Live trading, broker integration, order routing.** Including the venue lot-step
  question, which the specification defers until a venue exists.
- **Streaming / partial-bar handling.** The specification assumes a purely historical,
  closed-bar dataset and puts the forming-bar check out of scope, flagging it only so it
  is not forgotten if the loader is repurposed.

## Impact

**Modules created** (all new — the repository currently contains only `__init__.py`):
`strategy/` with `paths.py`, `config.py`, `dataio.py`, `quality.py`, `features.py`,
`signals.py`, `execution.py`, `positions.py`, `exits.py`, `engine.py`, `portfolio.py`,
`metrics.py`, `diagnostics.py`, `plots.py`, `errors.py`; `tests/`;
`config/frozen_params.yaml`; `notebooks/research_report.ipynb`.

**Data volumes.** 60 combinations × 2 price sides = 120 series over ~11.7 years
(2015-01-01 → 2026-08-31, warm-up drawn from before it). The 5m series dominate: roughly
850k bars per instrument per side, so ~20M rows across the twelve 5m bid+ask pairs, with
all coarser timeframes together adding under 10% of that. Parquet under
`data/interim/` should land in the low single-digit GB. The 5m series carry double duty —
tradeable sleeve *and* universal intrabar stop proxy for every coarser timeframe of the
same instrument — so they are loaded once and shared.

**Expected runtime.** Minutes, not hours, on one machine. Stages 2–3 are fully vectorised
maps; Stage 6 is `searchsorted` + `flatnonzero` per trade; Stage 7 loops the sparse event
index rather than bars. The two genuinely sequential passes are Stage 7 per combination
and Stage 8's single chronological merge. If it does not finish in minutes, profile before
optimising — a vectorised approximation of the gated state machine is not an option.

**Dependencies added:** pandas, numpy, pyarrow, duckdb, scipy, statsmodels,
pandas-market-calendars, matplotlib, plotly, quantstats, pytest, PyYAML. vectorbt is
added only if the Stage 8 design retains it as an independent cross-check (see
`design.md`); TA-Lib only if an indicator falls to Tier 2 — on current reading all four
indicator families are Tier 1 (numpy/pandas), so TA-Lib may not be needed at all.

**Runtime coupling worth flagging up front.** Two decisions taken during intake —
shared fixed-fractional equity, and cross-timeframe suppression per instrument — mean the
60 combinations cannot be run independently and concatenated. Stage 8 is a mandatory
two-pass architecture that re-sizes as it walks. This is the single largest architectural
consequence of this change and is recorded in `escalation-register.md` (ESC-02, ESC-04)
and worked out in `design.md`.
