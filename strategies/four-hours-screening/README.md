# four-hours-screening

Atheoretic pattern-discovery pass over 4H FX return data, looking for a short-hold, low-risk rule
around a 10–15 pip target. Discovery pass only — it produces a ranked, multiplicity-corrected
shortlist pending confirmation, never a validated strategy.

**Outcome: no find.** 3,240 logged trials, 0 with positive net expectancy, empty shortlist, and the
Confirmation window (2022-04-01 → 2026-09-02) deliberately left unspent.

## Read in this order

1. [`docs/prompt.md`](docs/prompt.md) — the brief this pass answers.
2. [`docs/setup-declaration.md`](docs/setup-declaration.md) — every ambiguity resolved, before any
   data was touched.
3. [`docs/discovery-report.md`](docs/discovery-report.md) — pass 1: search log, shortlist,
   pre-registration, confirmation decision, handoff, open questions.
4. [`docs/discovery-report-pass2.md`](docs/discovery-report-pass2.md) — pass 2: the pip anchor
   removed, the trade-overlap artefact, and why Confirmation is still unspent.
5. [`docs/replication-report.md`](docs/replication-report.md) — the 8-pair replication: the
   cost-aware null, the 4x cross-instrument correlation inflation, and the claim's death.
6. [`notebooks/research_report.ipynb`](notebooks/research_report.ipynb) — all of it, rendered.

## Data

Bars come from **`strategies/bb-breakout-standard/data/interim`**, the Bollinger study's
quality-gated layer (`{instrument}/{timeframe}/{ask|bid}/bars.parquet`) — not from `data/raw`,
which is untracked and carries no provenance. Every series is pinned by SHA-256 in
[`outputs/quality/provenance_manifest.json`](outputs/quality/provenance_manifest.json), alongside
the upstream gate's config hash and pass flag.

| Series | Role |
|---|---|
| 4H Ask | signals, features, entry fills |
| 5m Ask | resolves every barrier (48 bars inside each 4H bar) |
| 4H Bid | spread term of the cost model only — never touches a signal |

**Origin is asserted, not verified.** The Dukascopy attribution comes from
`bb-breakout-standard/docs/bollinger-squeeze-breakout-fx-spec.md` §7 and has not been checked
against an independent source by this study.

## Reproduce

```bash
# from strategies/  -- the venv carries pandas / numpy / scipy / matplotlib / pyarrow
PY=five-min-exploring/.venv/bin/python
run () { PYTHONPATH=four-hours-screening $PY -m "screening.$1"; }

run provenance            # pin every input by SHA-256, cross-check raw   (~1 min)
run run_stage0            # data-quality gate + cost-feasibility gate   (~30 s)
run run_discovery         # pass 1: the 3,240-trial fixed-pip grid      (~2 min)
run run_diagnostics       # pass 1 summaries, sensitivity, figures      (~1 min)
run run_discovery_atr     # pass 2: the 9,000-trial ATR grid            (~8 min)
run run_diagnostics_pass2 # pass 2 overlap artefact, Step-6 verdict     (~1 min)
run replication           # 8-pair replication, 101 frozen hypotheses   (~4 min)

# the notebook: structure is generated, never hand-edited; results only from Run All
PYTHONPATH=four-hours-screening $PY four-hours-screening/notebooks/build_notebook.py
cd four-hours-screening/notebooks && $PY -m jupyter nbconvert --to notebook \
    --execute --inplace --ExecutePreprocessor.timeout=600 research_report.ipynb
```

Stage 0 must run before the grid: the cost-feasibility gate is a precondition of the search, not a
post-hoc check, and `run_discovery` reads its cost model from `outputs/metrics/`.

## Layout

| Path | What |
|---|---|
| `screening/config.py` | Every Setup Declaration decision as a frozen constant. Unchanged since the grid ran. |
| `screening/dataio.py` | Loading from the interim layer + the data-quality gate. 4H drives signals; 5m resolves barriers; 1H is gated but unused. |
| `screening/provenance.py` | SHA-256 manifest of every input, plus a bit-for-bit cross-check against `data/raw`. |
| `screening/costs.py` | Cost model (house Eq. 27) and $C/\sigma(T)$ feasibility (Eq. 26). |
| `screening/barriers.py` | First-touch resolution on the 5m proxy, pre-tabulated per instrument. |
| `screening/features.py` | Causal rolling features for both search families. |
| `screening/grid.py` | The 180 signal cells and their arming/direction predicates. |
| `screening/evaluate.py` | Per-cell statistics, one-position-at-a-time gate, Rademacher control, $M_{\text{eff}}$, deflated Sharpe. |
| `outputs/trial_ledger_discovery.parquet` | Pass 1: 3,240 rows. Wins and losses alike. |
| `outputs/trial_ledger_pass2_seq.parquet` | Pass 2: 9,000 rows, trades gated to one at a time. **The valid ledger.** |
| `outputs/trial_ledger_pass2_overlap.parquet` | Pass 2 ungated — retained only so the overlap artefact is auditable. |
| `outputs/replication_ledger.parquet` | Replication: 808 rows, 101 frozen hypotheses x 8 pairs. |
| `screening/replication.py` | Frozen hypothesis set, cost-aware null, instrument clustering. |
| `screening/notebook_api.py` | Everything the notebook calls. The notebook itself holds no logic. |
| `outputs/metrics/`, `outputs/figures/` | Summary tables and the report's figures. |

## The one rule this directory exists to enforce

The trial count $N$ does not reset. Any future pass over an overlapping search space inherits these
**12,240** trials and must compute its multiplicity correction against the cumulative count.
