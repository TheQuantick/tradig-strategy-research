## Context

- **Motivation and scope:** see `proposal.md`. The rules are in `docs/directive-s3.md` and the three study 3 specs. This design covers how to build and run them.
- **What already exists and is frozen at `mw-s2-freeze`:**
  - `engine/s2.py`: `run_s2` produces one trade per counted crossover in the window, with version masks over those trades. Its `Signals` holds the integer SMA sign, the counted crossovers and Wilder's ATR.
  - `engine/s2_daily.py`: `DailyTriples`, the per-trade daily mark-to-market values.
  - `analysis/s2_controls.py`: `Pool` and `random_filter`. They work on any dict of named masks, with the same long and short counts per pair.
  - `analysis/s2_decision.py`: seeds, the power statement and the Holm use of `analysis.decision.holm`.
  - `java/src/MwS2Reference.java`: BARS mode, and TICKS mode, which replays one version's BARS trades with real tester orders. It runs through `java/tester/` (`ref-s2.sh`).
  - S2's USDJPY development outputs in `outputs/s2/usdjpy/`.
- **Also available, not frozen:** `analysis/manual_run_usdjpy.py` has `buy_and_hold` and the JForex report parsing used in the manual runs.
- **Since `mw-s2-freeze`**, `engine/` and `analysis/` are unchanged. Only `java/jforex/` gained files (the manual-run strategies).
- **Directive wording:** the directive says S2-0 "was validated against `MwS2Strategy`". The S2 BARS-mode validation was in fact against `java/src/MwS2Reference.java`; `MwS2Strategy` is the GUI strategy used in the manual runs. The frozen S2-0 is what the specs mean. Study 3's Java strategy doesn't use either class (see D7).
- **Python environment:** the root `pyproject.toml` run with `uv`. Tests run with `uv run --with pytest pytest`, as for S1 and S2.

## Goals / Non-Goals

**Goals:**
- Add only what is new: the MA gap, the opposite-direction outcomes, the stability grouping, and the study 3 statistics and report. S2-0 comes from the frozen engine unchanged.
- Make it impossible to compute a test statistic or a performance figure before `mw-s3-freeze`.
- Finish the whole run in minutes on one machine. The TICKS-mode tester run is the exception, as it was for the manual runs.

**Non-Goals:**
- Any edit to S1 or S2 files, including fixes. A bug found in frozen code is logged in `docs/deviations-s3.md` and worked around in study 3 code.
- A general-purpose filter or regime library.

## Decisions

### D1. Layout: new files beside S1's and S2's

```
engine/     study3.py           MA gap, S2-0G mask, opposite-direction outcomes, periods
analysis/   study3_tests.py     p_rd, p_rf (via s2_controls), Holm, power, falling years
            study3_run.py       the one study run: guard, S2-0 15m/1h, S2-0G, tests, outputs
java/jforex/MwStudy3Strategy.java   one file: local tester and manual JForex runs
java/tester/ref-study3.sh
tests/      test_study3_*.py, vectors/study3/*.json
docs/       run-sheet-s3.md, deviations-s3.md, findings-s3.md
outputs/    study3/validation/, study3/run/, study3/ticks/
notebooks/  build_notebook_study3.py, study3_report.ipynb
```

- *Why "study3" in names and not "s3":* `engine/s3.py` already exists. It is S1's swing benchmark, frozen at `mw-s1-freeze`.

### D2. S2-0 and S2-0G from one `run_s2` call

`run_s2` is called on USDJPY 15m and 1h with an all-zero breakout array. S2-0 takes every counted crossover and never reads breakouts, so its mask and trades don't depend on them. `engine/study3.py` then:

1. computes the MA gap at each traded crossover bar from the same bid closes and the same `Signals.atr`. The two averages are rolling means of bid closes in price units, as floats; they are not the integer sums S2 uses for the sign test.
2. builds the S2-0G mask over S2-0's trades: `gap >= 0.042`.

S2-0G's trades are S2-0's trades under that mask. This mirrors how S2-A was built, and it makes the spec's "subset" requirement true by construction.

- *Why not a new engine with the filter inside:* S2-0 must equal the frozen run field by field. Calling the frozen function is the only way to guarantee that without re-validating the whole engine.
- *Check:* a test-only bar-by-bar state machine for S2-0G, adapted from `tests/s2_state_machine.py`. It must give the same trades as the mask on every vector and on USDJPY 1h.
- *Check against the frozen outputs:* the 15m and 1h S2-0 trades must equal those in `outputs/s2/usdjpy/` field by field. This is a trade-list comparison, which the freeze rule allows.

### D3. Opposite-direction outcomes for p_rd

For each S2-0 trade, `engine/study3.py` computes the opposite-direction trade on the same crossover:
- the entry fill at its own side's open;
- the stop at 3 × the same ATR from that fill;
- the stop scan, the exit at the open after the next counted crossover, and the end-of-data close.

The logic follows `run_s2`'s trade loop line for line, with the direction flipped. Its net return uses the frozen `trade_return` and swap lookup.

- **The result:** two arrays per timeframe, `ret_long` and `ret_short`, one value per crossover. A replication is `where(coin, ret_long, ret_short).mean()`. 10,000 replications × about 7,000 crossovers on 15m is a 70-million-element operation, done in chunks.
- *Why not re-run the engine with forced directions:* the S2-0 exit never depends on earlier trades, so each crossover has exactly two possible trades. Computing both once is exact and fast.
- *Check:* for every crossover, the outcome in S2-0's own direction computed by the new code must equal S2-0's real trade return within 1e-12. This guards the copied loop.

### D4. p_rf reuses S2's random filter

The study builds a one-pair `Pool` from S2-0 1h's trades, with masks `{"S2-0": all, "S2-0G": gap mask}` and a zero momentum score, then calls the frozen `random_filter(pool, "S2-0G", ...)`. The extra H2 from 2021-03-01 builds a second `Pool` from the trades entered from that date.

- *Why reuse it:* `random_filter` already keeps the long and short counts per pair, and was validated for S2. One pair is a special case it already handles.

### D5. Seeds and annualisation

- **Base seed:** `20261013`.
  - p_rd: base + 1 on 15m, base + 2 on 1h.
  - p_rf: base + 3.
  - The extra H2 from 2021-03-01: base + 4.
- **Annualisation:** `s2_controls.annualisation`, so Sharpe ratios are comparable with S2's.
- **Power statement:** SE is the standard deviation of the replications' statistics. The smallest detectable effect is (2.128 + 0.842) × SE. For p_rd it is reported in % per trade above the null mean; for p_rf in Sharpe above the null mean.

### D6. Periods, falling years and buy-and-hold

- **Periods:** P1, P2 and P3 are assigned from each trade's `entry_t`, converted to New York time. They are constants in `engine/study3.py`, covered by boundary vectors.
- **Falling years:** computed from the 1h bid closes, by New York calendar year. 2014 starts at the window's first bar and 2026 ends at its last. The per-year P&L comes from the daily mark-to-market series, split by trade direction.
- **Buy-and-hold:** `analysis/manual_run_usdjpy.buy_and_hold` is copied into `analysis/study3_tests.py` rather than imported. That module isn't frozen, and the study's result must not change if it is edited later.
- **Time in the market:** the share of 15-minute bars in the period during which the strategy holds a position.

### D7. Java strategy: one self-contained JForex module

`java/jforex/MwStudy3Strategy.java` is written from the directive and specs. The same file must run in two places: the local headless tester (`java/tester/`) and, later, manually in the JForex platform. So it is one self-contained file, like `MwS2Strategy.java`. It imports nothing from `MwS1Reference` or `MwS2Reference`.

All market data comes from JForex. The strategy builds no bars of its own:
- **Bars:** JForex's 1h bid and ask candles, from `onBar` and from `IHistory` for the warm-up, with weekends filtered.
- **Indicators:** JForex's built-in SMA and ATR, through `IIndicators` on the 1h bid candles:
  - SMA(20) and SMA(50) of bid closes;
  - ATR(14). JForex's ATR starts like `engine/s2.wilder_atr`: the mean of the first 14 true ranges, then Wilder's smoothing.
- **Crossover:** SMA20 > SMA50, compared as doubles. A crossover counts only if it points the other way from the last counted one.
- **MA gap:** |SMA20 − SMA50| ÷ ATR(14), all read at the crossover bar's close. S2-0G takes the crossover if the gap is ≥ 0.042.
- **Stop:** 3 × ATR(14) from the entry fill.

One parameter, `version`, picks S2-0 or S2-0G. A second parameter, `fillMode`, picks how trades are filled. The signals are the same in both modes:
- **BARS:** no orders. Each trade is logged with fills at the next 1h candle's open (ask for buys, bid for sells) and the stop checked on the candles. Used for the check against Python.
- **TICKS:** real orders, with tick-by-tick fills in the tester. This is also the mode for manual runs in the platform.

Every crossover, gap decision and trade is printed to the console as one JSON line (`MW_EVENT …`, `GAP bar=… t=… gap=… take=…`), so a manual run leaves the same record as a tester run. `java/tester/ref-study3.sh` runs it through `HeadlessRunner`. In the tester, the warm-up starts at 2013-07-01, the same first bar as the study data.

- **Self-check:** the hand-made vectors in `tests/vectors/study3/` hold synthetic bars, which aren't in JForex's feed. So the self-check passes the vector bars to the same JForex SMA and ATR indicators through `IIndicators.getIndicator(...)`, and runs the vectors through the same decision code. It runs only when the `vectorDir` parameter is set. Manual runs leave it empty.
- *Why this is still an independent check:* JForex's indicators and the Python code are separate implementations, so a mistake in one won't be repeated in the other. Agreement within 1e-9 on the gap is the check the spec asks for.
- *Why the crossover can differ from Python's:* the frozen Python S2-0 compares whole-number sums (`50 × sum20 > 20 × sum50`). The Java strategy compares decimal averages. The two can disagree only when the averages are tied or nearly tied. The validation handles this with the tie rule in spec `study3-validation`.

### D8. Vectors

The study 3 vectors live in `tests/vectors/study3/`, in the S2 JSON style. They hold bars in, and the expected gaps, decisions, trades and opposite-direction outcomes out. The Python tests and the Java self-check at start-up read the same files. Each case listed in the spec "Shared test vectors" has a named vector.

### D9. Guard and the study run

`analysis/study3_run.py` has two modes:

- **`check`** (allowed before the freeze):
  - runs S2-0 and S2-0G;
  - writes trade lists and gap lists to `outputs/study3/validation/`;
  - compares S2-0 with `outputs/s2/usdjpy/`.

  It computes no returns summary, statistic or performance figure.
- **`run`** (after the freeze only): stops unless all of these hold:
  - the tag `mw-s3-freeze` exists;
  - `HEAD` is at or after it;
  - `engine/`, `analysis/` and `tests/vectors/study3/` are clean.

  It then writes the commit hash into every output, and computes the tests, Holm, power, all reported results and the extra H2 into `outputs/study3/run/`.

The TICKS run happens after the freeze. Its JForex output is parsed and re-priced with the historical swap table into `outputs/study3/ticks/`.

### D10. Report

`notebooks/build_notebook_study3.py` builds `notebooks/study3_report.ipynb` from `outputs/study3/run/` and `outputs/study3/ticks/` alone. `docs/findings-s3.md` summarises it. Its first section is the exploratory statement required by spec `study3-tests`.

## Risks / Trade-offs

- **[The copied trade loop in D3 drifts from `run_s2`]** → The own-direction outcome must equal S2-0's real return for every crossover. The opposite-direction vectors cover the stop, gap and end-of-data branches.
- **[Float MA gap at exactly 0.042]** → Values within 1e-6 of the cut-off are listed with both implementations' values. Python and Java must agree on the decision, not just the value.
- **[Mid vs bid averages]** → The cut-off was found with mid prices, and the rule uses bid, as the directive fixes. A constant spread cancels in SMA20 − SMA50, so few decisions should differ. This is accepted, and the findings repeat the directive's note.
- **[Decimal vs whole-number crossover]** → A near-tie between the averages can be a crossover in one implementation and not in the other. The tie rule in spec `study3-validation` logs it as a deviation. Any other disagreement still fails validation.
- **[JForex candles differ from the exported bars]** → Python uses the CSV export; Java uses JForex's 1h candles. In BARS mode with `logBars`, the Java log prints every candle it used (`MW_BAR`), so `analysis/study3_run.py check` runs Python's engine on those candles too. That "same candles" comparison decides the pass. On the exported bars, decisions must still agree and every other difference must trace to a differing candle; those are logged as deviations, not fixed by changing either side.
- **[JForex's ATR asked for one value]** → `IIndicator.calculate(n-1, n-1)` on ATR seeds Wilder's recursion only 14 bars back, a plain 14-bar mean. The strategy calculates over its whole 1,000-candle window and takes the last value. The vector `atr_wilder_from_first_bar` guards this.
- **[Low power]** → Stated in the power statement and in the findings, as the directive requires.
- **[The study looks rigorous but can't confirm anything]** → The "What a pass means" requirement and the findings' opening section say so first.
- **[The TICKS run takes hours over 12.75 years of ticks]** → It runs after the freeze and doesn't gate the tests. If the tester fails, that is logged as a deviation and the report shows the gap as missing.
- **[`random_filter` behaves differently with one pair]** → A test runs it on a one-pair pool and checks that every replication keeps S2-0G's long and short counts.

## Migration Plan

Nothing migrates. All new files are under `strategies/MW-patterns-forex/`. Rollback is deleting them and reverting the change's commits. Before each commit, `git diff mw-s2-freeze -- engine analysis java/src/MwS2Reference.java java/src/MwS1Reference.java` must show additions of new study 3 files only, and no other strategy folder may have changes.
