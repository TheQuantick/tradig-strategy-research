<!-- Stage-ordered. Each stage's acceptance tests live in that stage's section. -->

Sixteen tests are named in `model-spec-intake.md` and the brief: six contractual (C1–C6,
from specification Section 11) and ten engineering (E7–E16). Each appears in the section of
the stage that created the behaviour it checks, never batched at the end. Identifiers are
carried through so no test is silently dropped.

## 0. Preconditions

- [x] PROJECT_ROOT confirmed: `/home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-standard`
- [x] No escalation item is OPEN and blocking — ESC-01, ESC-02, ESC-04 and ESC-06 are resolved; ESC-03, ESC-05, ESC-07, ESC-08 and ESC-09 are OPEN, non-blocking, each with a provisional choice recorded
- [x] `config/frozen_params.yaml` written from `model-spec-intake.md` and committed
- [x] `config.py` computes the SHA-256 of the frozen params at run start; `paths.py` resolves every path from the root
- [x] `pyproject.toml` + `uv.lock` committed; run header records resolved library versions
- [x] `data/raw/` populated by hand from Dukascopy: 12 instruments × 5 timeframes × bid+ask, spanning 2015-01-01 → 2026-08-31 **plus at least 119 bars of pre-2015 warm-up per combination**. Acquisition is manual and out of scope for this change; the pipeline validates what it finds and does not fetch.
- [x] `errors.py` defines `SpecificationGapError`, `DataQualityError`, `StateMachineError`
- [x] `data/raw/` and `outputs/` git-ignored

## 1. Data quality

- [x] `dataio.py`: loader → UTC-aware timestamps, ascending sort, `RangeIndex` reset, float64, Parquet writer to `data/interim/` partitioned instrument/timeframe/side, config hash in file metadata
- [x] `quality.py` structural checks: monotonic non-duplicate index, timeframe-grid alignment, OHLC coherence, finite and strictly positive values, bid/ask timestamp-set identity, `ask >= bid`
- [x] Gap classification against `pandas-market-calendars` `CME_FX`: scheduled, holiday, thin-liquidity, genuine outage. Never forward-fill; drop and record
- [x] Warm-up provenance: assert ≥119 bars before 2015-01-01 per combination; publish the first tradeable index as the first bar on or after the IS start
- [x] Conversion-instrument coverage: exact-timestamp match counts and nearest-prior fallback counts for USDJPY, GBPUSD, USDCAD, USDCHF against every traded instrument's signal bars; fail above the declared fallback threshold
- [x] Intrabar proxy coverage: assert each instrument's 5m series has no defect-class gap over any holding window it must resolve
- [x] Distributional sanity: annualised vol band, kurtosis, >10σ returns listed individually with timestamps, price-level plausibility (catches the USDJPY decimal error), spread distribution median/p90/p99 per instrument and timeframe
- [x] `QualityReport` to `outputs/quality/` as JSON + CSV, one row per (instrument, timeframe, side) with PASS/FAIL
- [x] Gate wiring: `DataQualityError` halts the run before any feature is computed
- [x] **Test:** a synthetic mid-session outage halts the pipeline; a weekend gap does not
- [x] **Test:** no forward-filled bar is ever inserted — post-quality bar count equals observed bar count
- [x] **Test:** a DST-duplicated timestamp is reported and fails the check rather than being deduplicated
- [x] **Test:** a negative spread is reported by count and timestamp, not clipped
- [x] **Test:** a 1D series starting exactly on 2015-01-01 fails the warm-up pre-history check

## 2. Feature calculation

- [x] `features.py`: middle band `rolling(20).mean()`; **population** stdev `rolling(20).std(ddof=0)`; upper/lower at ±2.0σ; BandWidth `(upper-lower)/middle`
- [x] Squeeze threshold `rolling(100).quantile(0.10, interpolation="linear")`, window inclusive of the current bar; `squeeze = bandwidth <= threshold`
- [x] True Range per Eq. (14); Wilder ATR as `ewm(alpha=1/14, adjust=False).mean()` — not a 14-bar simple mean
- [x] All computed on the **bid** series; float64 throughout; no numeric literals outside config
- [x] Record the implementation tier per indicator (expected: all Tier 1 numpy/pandas). Any Tier 2 or Tier 3 entry is a finding for the notebook table
- [x] Warm-up NaNs preserved unfilled; assert first non-NaN index per indicator; publish first tradeable index 119
- [x] Persist feature tables to `data/interim/` with config hash in metadata
- [x] **Test (C4, part):** assert `BW_t == 4*s_t/BB0_t` to floating-point tolerance on a full real series, and that a deliberately mismatched band multiplier fails it
- [x] **Test:** population vs sample stdev fixture — a `ddof=1` variant fails the assertion (factor `sqrt(20/19)`)
- [x] **Test:** Wilder ATR fixture distinguishes it from a 14-bar simple mean of TR
- [x] **Test:** percentile interpolation fixture where the 10th percentile falls between observations
- [x] **Test (E14):** every Tier 2 indicator agrees with a Tier 1 reference on a fixture to a stated tolerance — skipped as vacuous only if the tier table records no Tier 2 indicator, and recorded as vacuous rather than as passing
- [x] **Test:** indicator functions do not mutate their input DataFrame

## 3. Signal generation

- [x] `signals.py`: ungated `S(t)` per Eq. (3) — the entry predicate **without** the `state = FLAT` conjunct — and `D(t)` per Eq. (4); persisted before any gating
- [x] Squeeze term read as `Sq_{t-1}`, never `Sq_t`
- [x] Crossing semantics: current-bar band condition **and** prior-bar non-condition, so a sustained excursion fires once
- [x] Boundary operators exactly as written: strict `>`/`<` on the breakout bar, non-strict `<=`/`>=` on the prior bar and on the squeeze predicate
- [x] Middle-band exit predicates per Eqs. (18)/(19), same crossing semantics
- [x] Sparse event index via `flatnonzero`; per-combination fired-event count table emitted before gating
- [x] **Test (C4, part):** `C_t == BB+_t` exactly is **not** a breakout; `BW_t == Q_t` exactly **is** a squeeze — explicit exact-equality fixtures on both sides
- [x] **Test (C6a):** the 5-bar toy replay — closes at `[Upper-0.0002, Upper-0.0001, Upper+0.0001, Upper+0.0003, Middle-0.0001]` against constant Upper/Middle — fires the long entry exactly at bar 3 and the long exit crossing exactly at bar 5, bar for bar
- [x] **Test:** direction legs are mutually exclusive on every bar; a corrupted fixture with upper below lower raises rather than silently assigning a direction
- [x] **Test:** a sustained four-bar excursion beyond the band produces exactly one event
- [x] **Test:** `Sq_t = 1` with `Sq_{t-1} = 0` does not fire
- [x] **Test (E16, part):** a combination firing zero events reports zero here, not an exception three stages later

## 4. Execution

- [x] `execution.py` fill archetype **A**: entry at `open[i+1]`; signal on the final row is dropped and counted, never filled at its own close
- [x] Price side: buys at ask, sells at bid, joined by timestamp; `entry_side_used` recorded. Signals stay on bid throughout
- [x] Sizing per Eq. (23): `floor(Equity * 0.005 / (2.0 * ATR_t * FX_quote_to_USD(t)))` to 1 whole base-currency unit, with **`ATR` and the FX rate both read at the signal bar `t`** (ESC-01)
- [x] FX conversion per Eq. (24) via `merge_asof` on `bar_start_ts`, direction backward; `fx_fallback_used` set and counted on every nearest-prior substitution
- [x] Stop level fixed at entry: `entry_px ∓ 2.0 * ATR_t`; time-stop deadline `signal_bar_idx + 100`
- [x] `take_profit_level` set to `None` and asserted `None` for the whole run
- [x] Leverage cap 20:1 enforced pre-trade; remedy is skip-and-log with a distinct reason (ESC-03 provisional)
- [x] Record `quantisation_drag` and `equity_at_entry` per candidate
- [x] **Test (E8):** sizing round trip — `stop_distance * size_units * fx_rate == Equity * 0.005` to within one unit, on every trade, for all 12 instruments including the six non-USD-quoted ones
- [x] **Test:** ATR read index is the signal bar — substituting `ATR[i+1]` produces a different stop and size
- [x] **Test:** FX conversion joins by timestamp, not row position — two series with gaps in different places still align correctly
- [x] **Test:** a signal on the final row produces no trade and is counted as dropped
- [x] **Test:** floor rounding means realised risk is always ≤ 0.5% of equity, never above
- [x] **Test (E12, part):** no position ever carries a non-null `take_profit_level`
- [x] **Test:** JPY-quoted pairs use pip size 0.01 wherever a pips figure is converted

## 5. Position management

- [x] `positions.py`: frozen `Position` record capturing side, entry ts/idx, entry px, size, stop, `take_profit=None`, deadline, fx rate, `equity_at_entry`, config hash
- [x] Immutability guards raising on any post-entry change to `stop_level`, `size_units`, `take_profit_level` or `side`
- [x] Mark-to-market on the most recent closed bar for diagnostics only; never feeds back into an open position's size or stop
- [x] **Test (E11):** mutating `stop_level` mid-position raises
- [x] **Test:** mutating `size_units` mid-position raises — no pyramiding, no scaling out
- [x] **Test (E12):** absent mechanisms asserted absent — no take-profit, no trailing stop, no session filter, no news blackout, no forced Friday flattening; a position open across a Friday close stays open
- [x] **Test:** portfolio equity moving while a position is open leaves that position's size and stop unchanged, while the *next* entry's size does reflect the new equity

## 6. Exit resolution

- [x] `exits.py` barrier set: middle-band conditional exit (signal-timeframe close cadence, fills at next open), protective stop (5m cadence, fills per Eq. 21), time stop (bar count, fills at next open)
- [x] 5m proxy required for every timeframe; for the 5m sleeves the proxy is the signal series itself
- [x] First-touch: `searchsorted` on the 5m index for the first proxy bar strictly after the entry fill, then one `flatnonzero` pass per trade over the holding window
- [x] Eq. (21) stop fill: `min(Stop, O_u)` long / `max(Stop, O_u)` short; `gap_fill_applied` set where the open was worse
- [x] Precedence: earliest timestamp at the finest available resolution wins; on exact equality the conditional exit takes precedence over the time stop
- [x] 5m intrabar ambiguity: stop assumed first when one bar contains both events; `intrabar_ambiguity_flag` set
- [x] Exit fill side: longs sell at bid, shorts buy at ask
- [x] Trade-log writer to `outputs/trades/` matching the `design.md` schema exactly, partitioned by instrument and timeframe; parallel skip log with `skip_reason`
- [x] `END_OF_DATA` trades written, reported separately, excluded from completed-round-trip statistics
- [x] **Test (E9):** gap-fill correctness — a synthetic 5m bar opening beyond the stop fills at the open, not the level, for both long and short
- [x] **Test:** a stop breach mid-4H-bar exits at that 5m bar, not at the next 4H close or open
- [x] **Test:** cadence precedence — a stop at 09:35 and a middle-band close at 12:00 in one holding period resolve to `STOP`
- [x] **Test:** a coincident conditional exit and time-stop deadline resolve to `CONDITIONAL`
- [x] **Test:** an ambiguous 5m bar (low breaches stop, close back through middle) books `STOP` with the flag set; no combination above 5m ever carries the flag
- [x] **Test (E15):** trade log matches its declared schema exactly, no nulls in required fields, `exit_reason` confined to the closed enum

## 7. State machine

- [x] `engine.py`: explicit three-state machine (`FLAT`, `LONG`, `SHORT`) looping the **sparse event index** over numpy arrays, never `iterrows`/`itertuples`
- [x] At a permitted entry: open, resolve the exit via Stage 6, advance the cursor past the exit fill; count swallowed events
- [x] Every transition checked against the Section 3 state table; unlisted transitions raise `StateMachineError` rather than being logged and skipped
- [x] Reversal forbidden: on a coincident exit and opposite entry, only the exit executes; the entry is re-evaluated no earlier than the next bar
- [x] Minimum one flat bar enforced between an exit fill and the next legal entry
- [x] No position before row index 119
- [x] Returns **candidate** trades, explicitly not realised trades
- [x] **Test (C3):** every observed transition appears in the state table; a forced `LONG → SHORT` raises
- [x] **Test (C1):** minimum `signal_bar_idx` across all 60 combinations is ≥119
- [x] **Test (C6b):** the ≥120-bar synthetic warm-up chain (flat → contracting → breaking out) lands the first legal signal no earlier than bar 119 and activates the squeeze percentile logic as hand-verified
- [x] **Test:** consecutive trades in one combination always have entry `signal_bar_idx` strictly greater than the previous exit bar index
- [x] **Test:** events firing while a position is open are swallowed and counted, never traded
- [x] **Test (C2, part):** two runs in independent fresh processes hash to identical per-combination candidate logs

## 8. Portfolio aggregation

- [x] `portfolio.py` Pass 1: Stages 2–7 per combination independently, parallel across combinations, producing candidates
- [x] Pass 2: merge all candidate entries and exits into one chronological stream under the total order — fill timestamp ascending, then coarsest timeframe first, then instrument alphabetically (ESC-05)
- [x] Pass 2 **recomputes sizes** against running shared portfolio equity; never reuses Pass 1 sizes (ESC-02)
- [x] 5% aggregate risk-at-stop cap: skip and log, never queue; set `portfolio_constraint_binding_flag`
- [x] Cross-timeframe suppression: at most one open position per **instrument** across all five timeframes (ESC-04); skip and log with its own reason
- [x] Leverage-cap skips recorded with a distinct reason so the three constraints stay separable
- [x] Shared portfolio equity curve emitted alongside the final trade log
- [x] **Test (E13):** a synthetic scenario forcing the 5% cap to bind produces exactly the expected skipped entries, each flagged, and no others
- [x] **Test:** a second timeframe cannot open an instrument another sleeve holds; the merged open set never contains an instrument twice, in either direction
- [x] **Test:** the slot frees on exit and the next candidate on that instrument can open
- [x] **Test:** a skipped trade changes subsequent sizes — Pass 2 sizes differ from Pass 1 candidates downstream of any skip
- [x] **Test:** simultaneous candidates on one instrument resolve to the same sleeve across two independent runs
- [x] **Test:** the eight-of-ten short-JPY scenario binds no additional constraint, confirming the cap is flat and the concentration is reported rather than prevented

## 9. Metrics and diagnostics

- [x] `metrics.py` conventions pinned in config before any number: daily `CME_FX` common equity grid for all 60; calendar year basis (365.25); fixed-fractional shared-equity compounding; Sharpe annualised from the common grid; risk-free rate 0% shared with quantstats
- [x] Performance per combination, **IS and OOS separately**: trade count, win rate, avg win/loss, profit factor, expectancy in account currency and return units, net CAGR, annualised vol, Sharpe gross and net, Sortino, MDD with duration and recovery, MAR reported beside absolute MDD, log-equity R² and K-ratio scored against the randomised control, time in market, turnover, annual cost drag
- [x] Cost model per instrument per timeframe: empirical half-spread from bar-level `(ask_close − bid_close)` (median — ESC-07 provisional, mean reported alongside), commission 35/1e6 per side, assumed slippage 0.2 pip per side with correct per-instrument pip size (ESC-08 provisional)
- [x] Slippage sensitivity sweep over {0.0, 0.1, 0.2, 0.5} pip, so the ESC-08 threshold crossing is visible without a re-run
- [x] `C/σ(T)` per combination with an explicit first-order / intermediate / second-order regime verdict, and the assumed slippage stated beside it
- [x] `diagnostics.py`: exit-reason binding rates; signals fired vs traded with ratio; fixed-horizon signal test at `h ∈ {5,20,100}` with standard errors over all ungated events; turnover and cost drag per year; time in market, trade count, holding-period median/p90/max in bars and wall-clock; intrabar-ambiguity fraction; gap-fill incidence; quantisation-drag distribution; constraint binding rates per constraint; concurrency distribution; realised correlation among simultaneously open positions; cross-timeframe suppression count per instrument; ESC-05 tie count
- [x] Conditioned random-entry benchmark: entry instants and holding lengths held fixed, direction randomised, 1,000 draws from `numpy.random.default_rng(base_seed + stable_combination_index)`; report the realised Sharpe's percentile and p-value
- [x] DSR and PSR; `SE(SR) ≈ 1/sqrt(y)` reported beside every Sharpe with the note that it does not improve with finer sampling
- [x] Accept/reject scoring: `<30` OOS trades → INSUFFICIENT DATA; PASS requires positive OOS net Sharpe **and** clearing `α = 0.05/60 ≈ 0.00083` **and** beating the benchmark at the same threshold. Report family size, nominal level and adjusted threshold, plus the caveat that ESC-04 suppression makes the 60 sleeves non-independent so the correction is conservative — `m` is not adjusted after the fact
- [x] vectorbt cross-check on the restricted subset (close-based exits only, one combination, fixed size, no constraints); reconcile trade count, entry/exit indices and gross returns; report any divergence and state plainly what the cross-check does not cover — `vectorbt`'s import failure against `plotly>=7` (a removed graph-object property) is fixed by pinning `plotly<7` in `pyproject.toml`; the cross-check now actually runs on real data. It finds a genuine, root-caused ~7% trade-count divergence on EURUSD/1H (see design.md's "Backtesting layer" section for the explanation: delaying only the *price* series to approximate a next-bar fill inside vectorbt's same-bar signal model frees a slot for re-entry one bar earlier than the exact state machine does) — reported with its cause attached, not forced to match
- [x] quantstats tearsheet to `outputs/tearsheets/` with a reconciliation table against `metrics.py`; the metrics module is the source of truth — wired into `run()` behind an opt-in `write_tearsheets` flag (each render costs ~2s; off by default so tests and iteration stay fast). Found and fixed two real environment defects along the way: quantstats' default matplotlib backend needs Tk, which this headless sandbox does not have (forced to `Agg`), and `qs.stats.sharpe` returns a length-1 `Series` instead of a float once `qs.reports.html` has rendered in the same process (undocumented quantstats side effect) — `run()` now reconciles before rendering, and `reconcile_tearsheet` coerces defensively regardless
- [x] **Test (C5):** total realised cost equals turnover × unit cost to 1e-8 in return units
- [x] **Test (E7):** look-ahead injection — shifting the price series forward one bar changes the trade log materially
- [x] **Test:** the automated look-ahead assertion — no predicate at row `i` reads row `i+1` or later, and every `entry_ts` is strictly after its `signal_ts`
- [x] **Test (E16):** degenerate inputs — a zero-signal combination yields an empty trade log and an INSUFFICIENT DATA verdict, no exception and no division-by-zero NaN; a combination with no losing trades reports profit factor as undefined, not infinity
- [x] **Test (C2):** determinism — two runs in independent fresh processes produce identical trade-log SHA-256 per combination, benchmark null distributions included — `test_stage7_engine.py` covers the trade-log side; `test_stage9_metrics.py` adds a matching subprocess-based test for the benchmark's own null distribution
- [x] **Test:** JPY pip size 0.01 in cost conversion; a 0.0001 variant is 100× wrong
- [x] **Test:** every 5m and 15m combination carries an explicit cost-regime label — verified on the real 60-combination run (every row of `cost_table` carries one of `first_order`/`second_order`/`intermediate`)

## 10. Notebook

- [x] `notebooks/research_report.ipynb`, Sections 0–9 plus the tearsheet appendix, per `specs/research-notebook/spec.md`
- [x] Section 0 provenance: config hash, frozen parameter set printed in full, resolved PROJECT_ROOT, data file inventory with checksums, run timestamp, library versions
- [x] Section 1 data quality **before** any performance output: coverage table plus gap timeline with defect-class gaps in a distinct colour
- [x] Section 2 indicator tier table plus an overlay chart (price, bands, entry/exit markers) over a few hundred bars for one representative combination
- [x] Section 3 cost model: measured spread distributions, the commission figure, the assumed slippage stated **as assumed**, and the `C/σ(T)` heatmap with regime boundaries marked
- [x] Sections 4 and 5: IS then OOS — per-combination metrics tables, log-axis equity curves, underwater plots, Sharpe heatmaps, IS/OOS boundary drawn at 2023-01-01 on every time-series chart (drawn whenever the chart's own x-range actually spans it; a strictly-IS or strictly-OOS chart has nothing to mark)
- [x] Section 6 diagnostics: stacked exit-reason composition, holding-period histograms, signals fired vs traded, fixed-horizon test with error bars, quantisation drag, intrabar-ambiguity and gap-fill incidence, constraint binding rates, concurrency distribution
- [x] Section 7 statistical evaluation: null distribution with the realised statistic marked, raw p-value, Bonferroni threshold, DSR, `SE(SR)`, and the pre-registered accept/reject table with an explicit PASS / FAIL / INSUFFICIENT DATA verdict per combination
- [x] Section 8 findings in plain prose — what was found, what could not be determined, which stated falsification conditions were met. No opinion on whether the strategy should be traded
- [x] Section 9 reproduces the escalation register with each open item's provisional choice and sensitivity
- [x] No strategy logic in any cell — imports, calls, renders only. First cell states the Restart Kernel and Run All requirement; `matplotlib` backend `Agg` when headless
- [x] Every figure comes from a `plots.py` function returning a `Figure` and is saved to `outputs/figures/` with the config hash in its caption; every table written to `outputs/metrics/`
- [x] Charting conventions: log equity axis, fixed per-instrument colours across all figures, explicit zero lines, units on every axis, no dual-axis charts
- [x] **Test:** notebook code cells contain no strategy-logic definitions — `tests/test_stage10_notebook.py`, checked with `ast` (a recursive `def`/`class`/`lambda` scan, plus a stricter recursive scan into `for`/`with` bodies confirming every statement at every nesting depth is an import/call/assignment/expression/loop/scope, never an `if`/`while`/`try`)
- [x] **Test:** Restart Kernel and Run All reproduces the archived figures and the accept/reject table — verified directly (not wired into the routine suite, for the same reason `quality.run()`'s own ~280s real-universe check isn't): `jupyter nbconvert --to notebook --execute --inplace` completed with exit code 0 and zero error outputs on four full runs — two of an intermediate 58-cell draft, one of the 61-cell notebook before the I1/I2/I4 plots.py fixes, and one after; only the last of these is the artifact committed here, and all four agreed on the identical trade count (119,653) and verdict distribution (0 PASS / 48 FAIL / 12 INSUFFICIENT_DATA); see `tests/test_stage10_notebook.py`'s own module docstring for the precise scope of what was and wasn't run twice
