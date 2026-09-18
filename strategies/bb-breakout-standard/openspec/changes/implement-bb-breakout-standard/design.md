## Layout

Everything under `PROJECT_ROOT` =
`/home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-standard`.
`paths.py` is the only module that knows directory names; it takes the root as its single
input and returns everything else. No absolute path appears outside `config/`.

```
{PROJECT_ROOT}/
  strategy/
    __init__.py
    paths.py          # resolves every path from PROJECT_ROOT; the only place names live
    config.py         # loads frozen_params.yaml + hashes it; no numeric literals elsewhere
    errors.py         # SpecificationGapError, DataQualityError, StateMachineError
    dataio.py         # Stage 1: load, parse, normalise, Parquet write
    quality.py        # Stage 1: gap classification, coverage, sanity; the gate
    features.py       # Stage 2: BB, BandWidth, squeeze threshold, Wilder ATR
    signals.py        # Stage 3: ungated S(t), D(t), middle-band exit predicate
    execution.py      # Stage 4: fill, sizing, FX conversion, stop level, leverage
    positions.py      # Stage 5: position record + immutability guards
    exits.py          # Stage 6: barrier first-touch, Eq. (21) fill, trade log
    engine.py         # Stage 7: gated state machine over the sparse event index
    portfolio.py      # Stage 8: two-pass merge, constraints, shared equity
    metrics.py        # Stage 9: performance + statistical metrics (source of truth)
    diagnostics.py    # Stage 9: the Section 10 mandated diagnostics
    plots.py          # every figure, as a function returning a Figure
  tests/              # pytest; 16 acceptance tests, co-located by stage
  config/
    frozen_params.yaml
  data/
    raw/              # immutable, exactly as downloaded from Dukascopy; never written by code
    interim/          # normalised Parquet, partitioned instrument/timeframe/side
  notebooks/
    research_report.ipynb
  docs/
    bollinger-squeeze-breakout-fx-spec.md   # the frozen input; never edited
    evaluation-report-template.md
  outputs/            # regenerable; git-ignored
    quality/  trades/  metrics/  figures/  tearsheets/
  pyproject.toml, uv.lock
```

`data/raw/` and `outputs/` are the two directories that grow; both are git-ignored. If raw
data outgrows the disk, it becomes a symlink — never a second root parameter.

**Configuration hashing.** `config.py` computes the SHA-256 of `frozen_params.yaml` at
run start and writes it into every output artefact, Parquet file metadata and figure
caption. A chart whose hash does not match the configuration on disk is stale.

**Note on the specification filename.** The brief's layout names it `docs/specification.md`;
the frozen file here is `docs/bollinger-squeeze-breakout-fx-spec.md`. `paths.py` resolves
the name from configuration, so the file is not renamed — renaming a hashed, frozen input
to satisfy a layout convention would be the wrong trade.

## Module contracts

| Module | Input schema | Output schema | Pure? |
|---|---|---|---|
| `paths.py` | `root: Path` | `Paths` dataclass of resolved directories | Yes |
| `config.py` | `Paths` | `FrozenParams` frozen dataclass + `config_hash: str` | Yes |
| `dataio.py` | `Paths`, instrument, timeframe, side | `DataFrame[bar_start_ts: datetime64[ns, UTC], open, high, low, close: float64]`, `RangeIndex` | Yes (reads only) |
| `quality.py` | dict of raw `DataFrame`s + `FrozenParams` | `QualityReport` (per-series rows, gap classes, PASS/FAIL) | Yes; raises `DataQualityError` on defect |
| `features.py` | bid `DataFrame` + `FrozenParams` | input + `middle, upper, lower, stddev, bandwidth, sq_threshold, squeeze: bool, tr, atr` | Yes |
| `signals.py` | feature `DataFrame` | `event_idx: int64[]`, `direction: int8[]`, `exit_pred_long/short: bool[]` | Yes |
| `execution.py` | event index + features + FX series + equity | `EntryCandidate` records (fill px/ts, size, stop, deadline, fx rate, drag) | Yes |
| `positions.py` | `EntryCandidate` | `Position` frozen record; guards raise on mutation | Yes |
| `exits.py` | `Position` + signal-tf features + 5m proxy | `ExitResolution` (ts, px, reason, flags) | Yes |
| `engine.py` | event index + features + 5m proxy | candidate trade rows + swallowed-event count | Yes; raises `StateMachineError` |
| `portfolio.py` | all candidate trade rows | final trade log + shared equity curve + skip log | Yes; sequential |
| `metrics.py` | trade log + equity curve + `FrozenParams` | metrics table, IS and OOS separately | Yes |
| `diagnostics.py` | trade log + ungated events + features | diagnostic tables | Yes |
| `plots.py` | any of the above | `matplotlib.Figure` | Yes |

"Pure" means no hidden state, no mutation of inputs, and deterministic given its arguments.
Every module is pure in that sense; `dataio` reads the filesystem and `portfolio` carries a
running equity accumulator internally, but neither mutates what it is handed.

**Two contracts worth stating explicitly, because they are where this pipeline differs from
a naive one:**

1. `engine.py` returns **candidate** trades, not traded trades. It cannot know whether an
   entry survives the portfolio constraints. Nothing downstream of `portfolio.py` may treat
   an `engine.py` output as a realised trade.
2. `exits.py` takes the 5-minute proxy as a required argument for every timeframe, not an
   optional one. For the 5m sleeves the proxy is the signal series itself, and the module
   sets `intrabar_ambiguity_flag` accordingly.

## Map / scan split

| Stage | Form | Implementation |
|---|---|---|
| 1 Data quality | Map + reduce | Vectorised structural checks; `reindex` against the `CME_FX` expected grid, set-difference, run-length classification |
| 2 Features | Map | Fully vectorised: `rolling(20).mean()`, `rolling(20).std(ddof=0)`, `rolling(100).quantile(0.10, interpolation="linear")`, `ewm(alpha=1/14, adjust=False)` |
| 3 Ungated events | Map | Fully vectorised boolean algebra over shifted series; `flatnonzero` to the sparse event index |
| 4 Execution per candidate | Map | Vectorised over the event index; FX conversion is a `merge_asof` on `bar_start_ts`, direction backward |
| 5 Position management | Map | Assertions only — nothing to compute |
| 6 Barrier first touch | Map, per trade | `searchsorted` on the 5m index to find the window start, then one `flatnonzero` per trade over the holding window |
| 7 Gated state machine | **Scan** | Explicit loop over the **sparse event index**, on numpy arrays, never `iterrows`/`itertuples` |
| 8 Portfolio constraints | **Scan** | Single chronological pass over the merged candidate stream |
| 9 Metrics | Map / reduce | Vectorised; duckdb over the Parquet trade logs for cross-combination aggregation |

**Justifying the two scans.** Both are genuine: output `t` cannot exist before output
`t-1`.

- *Stage 7* is a scan because the entry predicate contains `state_t = FLAT`, and state is a
  function of the machine's own prior decisions. There is no correct vectorised form. The
  common fake — computing entries and exits independently and pairing them afterwards —
  produces overlapping positions the state table forbids. The loop is kept cheap by
  iterating the sparse event index and jumping the cursor past every event swallowed by an
  open position: hundreds of iterations per combination rather than up to 850,000.
- *Stage 8* is a scan because shared fixed-fractional equity (ESC-02) makes each entry's
  size depend on the realised P&L of everything that closed before it, and because
  cross-timeframe suppression (ESC-04) makes an entry's legality depend on which instrument
  slots are occupied at that instant. Both couplings run strictly forward in time.

**Justifying the maps that might look like scans.** Wilder's ATR is recursive in form
(Eq. 15) but is a linear recurrence with fixed coefficients, so `ewm` computes it in one
vectorised pass — it is a map. Barrier first-touch looks sequential per trade but each
trade's window is independent of every other trade's, so Stage 6 is a map over trades even
though it is a scan within one.

**Performance expectation.** Stages 1–6 and 9 vectorised, Stage 7 sparse, Stage 8 one pass
over roughly the total trade count. A full 60-combination run should complete in minutes on
one machine. If it does not, profile before optimising; the remedy for a slow Stage 7 is
`numba.njit` over the numpy arrays, never a vectorised approximation.

## Backtesting layer

The decision rule from the brief, applied item by item rather than summarised.

| Condition | Applies? |
|---|---|
| Sizing depends on an indicator read at a specific bar | **Yes.** Eq. (23) sizes off `ATR` at the signal bar (ESC-01), and the FX conversion rate is read at that same bar on a *different instrument's* series, joined by timestamp. |
| Stop evaluated on a finer series than the signal series | **Yes.** The protective stop is monitored on the 5-minute series for all four coarser timeframes — a second, denser index per trade. |
| Level-triggered fills with a gap convention | **Yes**, on exits. Entries are archetype A (market at next open) and carry no level, but the stop is a level barrier filled per Eq. (21) at the worse of level and open. |
| Portfolio constraint couples combinations | **Yes, twice.** The 5% aggregate risk cap, and cross-timeframe suppression per instrument (ESC-04). Under shared fixed-fractional equity (ESC-02) the coupling is bidirectional: skips change equity, equity changes sizes, sizes change which later entries breach. |
| Intrabar ordering convention must be flagged per trade | **Yes.** On the 5m sleeves, the stop is assumed to trigger first when one bar contains both events, and every such trade carries `intrabar_ambiguity_flag`. |

**Five of five apply.** The rule says two or more is sufficient to build the custom engine.

**Choice: custom engine, with vectorbt as an independent cross-check on the restricted
subset it can express.**

The cross-check is deliberately narrow, and its narrowness is the point. vectorbt is given
the boolean entry and exit arrays for the **close-based exits only** — the middle-band
crossing and the time stop — on a **single combination in isolation**, with **fixed
position size** and **no portfolio constraints**. Under those restrictions vectorbt's
portfolio reduction and the custom engine must produce the same trade count, the same entry
and exit bar indices, and the same gross returns to floating-point tolerance. Any
divergence is a defect in one of the two and is resolved before delivery, not tolerated as
a note.

What the cross-check deliberately cannot cover: the 5m stop resolution, Eq. (21) gap fills,
ATR-based sizing, FX conversion, the portfolio constraints, and the intrabar ambiguity
convention. Those are exactly the five conditions above — the reasons vectorbt was not
chosen as the primary layer. Two implementations agreeing on the subset is evidence about
the subset; it is not evidence about the parts only one of them implements, and the
notebook must say so rather than let the cross-check imply broader agreement than it has.

**Result on the real universe (`metrics.vectorbt_cross_check`, EURUSD/1H, close-based exits
only).** A genuine, root-caused divergence: 1,272 vectorbt trades against 1,194 from the
custom close-based-only replay (`metrics.close_based_only_replay`), about 7% higher. Cause:
the cross-check delays only the *price* series (`price = open.shift(-1)`) to approximate
Archetype A's signal-at-close/fill-at-next-open convention, since vectorbt's `Portfolio.
from_signals` has no native notion of a delayed fill against an on-time signal. Signals
themselves stay pinned to their original bars, so vectorbt's own internal bar bookkeeping
frees an instrument's slot for re-entry as of the *signal* bar — one bar earlier than the
custom engine's own swallow rule, which frees the slot only strictly after the *fill* bar
(`engine.py`'s cursor resumes at `event_idx > exit_bar_idx`, and `exit_bar_idx` is the fill
row, not the signal row). That one-bar timing gap lets vectorbt accept a handful of
re-entries per thousand events that the exact state machine would still be swallowing. Not a
defect in either implementation — it is the same limitation this section's own decision rule
already named ("vectorbt … becomes awkward or inexact" once a fill archetype is not
same-bar) — and it is exactly why the custom engine, not this one, is primary. Reported by
`vectorbt_cross_check` with this explanation attached; never silently forced to match by
further massaging the cross-check's own inputs, which would just be reimplementing the state
machine a second time and defeating the point of an independent check.

backtrader is not used. It would handle the event-driven exits but not the portfolio
coupling or the shared-equity feedback loop any more directly than the custom engine, and
it would add a second execution model to reconcile for no gain.

## Trade-log schema

One row per trade, Parquet under `outputs/trades/`, partitioned by instrument and
timeframe. Everything downstream is a reduction of this, so it must be complete enough that
any metric can be recomputed without re-running the engine.

| Column | dtype | Notes |
|---|---|---|
| `instrument` | `category` | One of the 12 |
| `timeframe` | `category` | One of `5m,15m,1H,4H,1D` |
| `side` | `int8` | `+1` long, `-1` short; never `0` |
| `signal_ts` | `datetime64[ns, UTC]` | Close time of the signal bar `t` |
| `signal_bar_idx` | `int64` | Row `i`; always `>= 119` |
| `entry_ts` | `datetime64[ns, UTC]` | Open time of row `i+1`; strictly after `signal_ts` |
| `entry_px` | `float64` | `open[i+1]`, ask for longs, bid for shorts |
| `entry_fill_archetype` | `category` | Constant `A_MARKET_NEXT_OPEN` for this specification |
| `entry_side_used` | `category` | `ASK` or `BID` |
| `gap_fill_applied` | `bool` | True where an exit filled at the open rather than the level |
| `atr_signal_bar` | `float64` | `ATR[i]` — the ESC-01 provenance field |
| `size_units` | `int64` | Floored to whole base-currency units |
| `notional_account_ccy` | `float64` | For the leverage check |
| `fx_conversion_rate` | `float64` | Eq. (24) at `signal_ts` |
| `fx_fallback_used` | `bool` | True where a nearest-prior bar was substituted |
| `equity_at_entry` | `float64` | Shared portfolio equity used to size this trade (ESC-02 provenance) |
| `stop_level` | `float64` | Fixed at entry; immutable |
| `take_profit_level` | `float64` | Always null. Asserted null for the whole run |
| `time_stop_deadline_idx` | `int64` | `signal_bar_idx + 100` |
| `exit_ts` | `datetime64[ns, UTC]` | |
| `exit_px` | `float64` | Bid for long exits, ask for short exits |
| `exit_reason` | `category` | Closed enum: `CONDITIONAL, STOP, TIME, END_OF_DATA` |
| `exit_bar_idx` | `int64` | On the signal timeframe |
| `exit_proxy_idx` | `int64` | Index on the 5m series for `STOP` exits; null otherwise |
| `bars_held` | `int64` | Signal-timeframe bars between fills |
| `gross_return` | `float64` | Direction-adjusted, fill to fill, per Eq. (5) |
| `gross_pnl_account_ccy` | `float64` | |
| `spread_cost` | `float64` | Account currency |
| `commission_cost` | `float64` | Account currency; 35/1e6 per side |
| `slippage_cost` | `float64` | Account currency; **assumed**, per ESC-08 |
| `net_pnl_account_ccy` | `float64` | |
| `quantisation_drag` | `float64` | Risk budget minus realised risk-at-stop |
| `intrabar_ambiguity_flag` | `bool` | 5m sleeves only |
| `portfolio_constraint_binding_flag` | `bool` | Set on skipped candidates in the skip log |
| `config_hash` | `str` | SHA-256 of `frozen_params.yaml` |

A parallel **skip log** with the same key columns plus `skip_reason`
(`AGGREGATE_RISK_CAP`, `LEVERAGE_CAP`, `CROSS_TIMEFRAME_SUPPRESSION`, `LAST_ROW`) records
every candidate that did not become a trade. Without it the difference between candidate
and traded populations is invisible, and that difference is now large by construction.

## Metric conventions pinned

| Convention | Value | Why this one |
|---|---|---|
| Equity sampling grid | **Daily**, on the `CME_FX` session grid, identical for all 60 combinations | MDD only sees troughs present in the sampled series. One grid across all sleeves is what makes drawdown-based metrics comparable — which is the point of running sixty. It understates the intraday drawdown of the 5m and 15m sleeves, identically. ESC-09 records that a 5m common grid is the affordable alternative. |
| Year-count basis | **Calendar**, days ÷ 365.25 | FX trades continuously within weekday sessions; a 252-day trading basis is an equities convention and would misstate span here. Labelled on every annualised figure. |
| Compounding | **Fixed-fractional against shared portfolio equity** | ESC-02, resolved. Sizes are recomputed in Pass 2 against running equity. |
| Sharpe annualisation | From the daily common grid, `sqrt(252)` on daily FX-session returns | Puts a 5m and a 1D sleeve on the same footing. Stated explicitly beside every Sharpe. |
| Gross and net | Both, always, separately labelled | An unlabelled number is a defect |
| Risk-free rate | **0%**, stated | Same value in `metrics.py` and in the quantstats call, so the reconciliation table compares like with like |
| Sharpe standard error | `1/sqrt(y)`, `y` in calendar years ⇒ ≈0.52 OOS | Reported beside every Sharpe. Does not improve with finer sampling |
| Multiple comparison | Bonferroni, `α = 0.05/60 ≈ 0.00083` | ESC-06, resolved and pre-registered |
| MAR | Always reported beside absolute MDD | MAR is near-invariant across leverage while drawdown experience is not |
| Equity-curve R² | On **log** equity against time, scored against the randomised control, never an absolute threshold | A zero-edge random walk posts a high median R² over typical window lengths |

## Determinism

Two runs on the same data produce byte-identical trade logs. Concretely:

- **Seeds.** Every RNG is an explicit `numpy.random.default_rng(seed)` instance from
  `frozen_params.yaml`. Nothing touches global `numpy.random`. The 1,000-draw conditioned
  random-entry benchmark is the only stochastic component and is seeded per combination
  from a base seed plus a stable combination index, so adding a combination cannot change
  an existing one's draws.
- **Ordering.** The Stage 8 merge uses a total order — fill timestamp ascending, then
  timeframe coarsest-first, then instrument alphabetically (ESC-05). No dict or set
  iteration order affects any result. Combinations are enumerated from a sorted list.
- **Config hash.** Written into every Parquet file's metadata, every metrics table and every
  figure caption. A mismatch against the configuration on disk marks the artefact stale.
- **Verification.** Acceptance test 2 runs the pipeline twice in independent fresh
  processes and compares the SHA-256 of each trade log. The notebook records results only
  from Restart Kernel and Run All.
- **Float reproducibility.** float64 throughout; no float32 anywhere in the numeric path.
  Reduction order is fixed by the vectorised implementations, so no thread-count-dependent
  summation enters the trade log.
