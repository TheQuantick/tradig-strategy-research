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
3. [`docs/discovery-report.md`](docs/discovery-report.md) — search log, shortlist, pre-registration,
   confirmation decision, handoff, open questions.

## Reproduce

```bash
# from strategies/  -- the venv carries pandas / numpy / scipy / matplotlib / pyarrow
PY=five-min-exploring/.venv/bin/python
run () { PYTHONPATH=four-hours-screening $PY -m "screening.$1"; }

run run_stage0        # data-quality gate + cost-feasibility gate   (~30 s)
run run_discovery     # the 3,240-trial grid                        (~2 min)
run run_diagnostics   # summaries, sensitivity, figures             (~1 min)
```

Stage 0 must run before the grid: the cost-feasibility gate is a precondition of the search, not a
post-hoc check, and `run_discovery` reads its cost model from `outputs/metrics/`.

## Layout

| Path | What |
|---|---|
| `screening/config.py` | Every Setup Declaration decision as a frozen constant. Unchanged since the grid ran. |
| `screening/dataio.py` | Dukascopy 4H / 1H / 5m loading and the data-quality gate. |
| `screening/costs.py` | Cost model (house Eq. 27) and $C/\sigma(T)$ feasibility (Eq. 26). |
| `screening/barriers.py` | First-touch resolution on the 5m proxy, pre-tabulated per instrument. |
| `screening/features.py` | Causal rolling features for both search families. |
| `screening/grid.py` | The 180 signal cells and their arming/direction predicates. |
| `screening/evaluate.py` | Per-cell statistics, Rademacher control, $M_{\text{eff}}$, deflated Sharpe. |
| `outputs/trial_ledger_discovery.parquet` | The full 3,240-row trial ledger. Wins and losses alike. |
| `outputs/metrics/`, `outputs/figures/` | Summary tables and the report's figures. |

## The one rule this directory exists to enforce

The trial count $N$ does not reset. Any future pass over an overlapping search space inherits these
3,240 trials and must compute its multiplicity correction against the cumulative count.
