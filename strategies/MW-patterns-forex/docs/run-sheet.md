# Run sheet: S1-modified (directive v1)

Record of the runs, checks and decisions of OpenSpec change `s1-modified-go-nogo`, in the order they happen. Times are UTC unless stated.

## Spikes on USDJPY (tasks 2.1–2.4)

### 2.1 Bar export, one month (2026-10-08)

- **Run:** `java/tester/run.sh strategy=BarExporter instrument=USDJPY from='2019-04-01 00:00' to='2019-04-01 01:59' loading=TICKS_WITH_TIME_INTERVAL p.exportFrom='2019-03-01 00:00' p.exportTo='2019-04-01 00:00' p.outDir=data/spike/export`
- **Month:** March 2019, chosen inside the `data/raw/` overlap and containing the New York daylight-saving change (10 March).
- **Exported:** 2,976 bid and 2,976 ask 15-minute candles (31 days × 96, no filter), with identical open times on both sides.
- **Against `data/raw/USDJPY_15 Mins_{Bid,Ask}_2014.09.01_2026.09.01.parquet`:**
  - The export's 956 extra bars per side are exactly the bars opening between Friday 17:00 and Sunday 17:00 New York, all with zero volume. `data/raw/` has none of them.
  - Every other exported bar (2,020 per side) is in `data/raw/`, and `data/raw/` has no bar outside them.
  - Open, high, low, close and volume are identical on all 2,020 bars, on both sides.
- **Result:** pass, with no differences besides the weekend flat bars. The unfiltered export keeps the weekend bars, as D3 requires; the shared filter in spec `market-data` removes them.

### 2.2 Tester bars against history candles, same month (2026-10-08)

- **Run:** `java/tester/run.sh strategy=TesterBarLogger instrument=USDJPY from='2019-03-01 00:00' to='2019-03-31 23:59' loading=ALL_TICKS p.outDir=data/spike/tester`, logging every 15-minute bid and ask bar passed to `onBar`.
- **Delivered:** 2,975 bars per side, weekend flat bars included.
- **Against the 2.1 export:** all 2,975 bars have the same open time and identical open, high, low, close and volume, on both sides. The export's one extra bar (31 March 23:45) closes at 1 April 00:00, after the tester window ends, so the tester never delivered it.
- **Result:** no difference between tester-built bars and history candles in this month. D5 (the Java reference reads history candles) stands as designed. If the two sources diverge elsewhere, that can only show up in the TICKS-mode gap.

### 2.3 Swap probe, USDJPY 2014 and 2023 (2026-10-08)

- **Runs:** `java/tester/run.sh strategy=SwapProbe instrument=USDJPY loading=TICKS_WITH_TIME_INTERVAL tickInterval=60000 p.side={LONG,SHORT}`, 1,000 units, for October 2014 and March 2023.
- **Month in 2014:** March 2014 was tried first and could not run: its ticks are not in the local cache, and Dukascopy answered every tick request with 202 (primary) and 429 (fallback), so the tester kept stepping back in time without starting. October 2014 is cached and was used instead; the spec asks for a month in 2014.
- **What the tester applies:** one adjustment per trading day at 17:00 New York (21:00 or 22:00 UTC, following daylight saving), three days' worth on Wednesdays, 23 rollovers per month on each side.
- **Resolution:** the daily values vary from day to day (22 and 23 distinct values per month), so a 1,000-unit position shows no rounding and the probe size stays at 1,000 units.
- **Values** (per day of swap, Wednesday rollovers divided by 3; annualised as pips × pip ÷ price × 365):

| Month | Price | Long | Short | (L − S)/2 | −(L + S)/2 |
|---|---|---|---|---|---|
| October 2014 | 109.55 | +0.708 pips (+2.358%/yr) | −0.993 pips (−3.308%/yr) | 2.833%/yr | 0.475%/yr |
| March 2023 | 136.21 | +0.876 pips (+2.347%/yr) | −1.229 pips (−3.293%/yr) | 2.820%/yr | 0.473%/yr |

- **Pass condition (spec `reference-validation`):** historical rates require the long-minus-short adjustment to be near zero in 2014 (US and Japanese policy rates were both about 0.1%) and clearly positive for longs in 2023. The adjustment is the same annual rate in both months, about 2.83% differential and 0.47% markup per side, with longs credited in 2014. The 2014 pips are smaller only because the price is lower.
- **Result: fail. The tester applies current swap rates, converted at each day's price.** The fallback in spec `market-data` applies: swaps from central-bank policy-rate differentials plus a fixed markup, recorded before the freeze and stated in the report. The markup and the policy-rate source are open (see below).

### 2.4 Commission, one TICKS-mode trade (2026-10-08)

- **Run:** `java/tester/run.sh strategy=CommissionCheck instrument=USDJPY from='2023-03-01 00:00' to='2023-03-01 02:00' loading=ALL_TICKS deposit=50000 leverage=30 p.amountUnits=100000 p.holdMinutes=30`: a 100,000-unit long, opened at 00:00 (136.352) and closed at 00:30 (136.361). 100,000 units rather than 1,000, so that 18 USD per million is 1.80 USD per side and a mismatch would show in cents.
- **Expected:** USD volume 100,000 on each side (USD-base pair) × 18 / 1,000,000 × 2 = 3.60 USD.
- **Tester:** `getCommissionInUSD()` = 3.60 USD. P&L 6.59 USD = 900 JPY at 136.361.
- **Result:** pass, equal to the cent, with the directive's account (USD 50,000, leverage 30); the same at a 100,000 deposit.

### Open after the spikes

- **Swap fallback (2.3):** the markup and the source of historical policy rates must be fixed and recorded here before the freeze.

### Swap fallback decided (2026-10-08)

- **Markup:** per pair, m = −(L + S)/2 from the tester's current-rate adjustments, measured by the probe on one cached month per pair (task 3.3). USDJPY: 0.47%/yr per side.
- **Policy rates:** BIS dataset WS_CBPOL, daily, downloaded once and checksummed in the data manifest.
- **JPY gap:** BIS reports no BoJ policy rate from 2013-04-04 to 2016-09-20. JPY is 0.05% to 2016-02-15 (midpoint of the BoJ's last 0–0.1% overnight guideline), −0.10% from 2016-02-16 (rate on policy-rate balances), BIS from 2016-09-21.
- **Schedule:** one rollover per trading day, 3 swap days on the pair's triple weekday from the probe, holidays not modelled.
- **Size of the approximation:** today's BIS rates give a USD − JPY differential of 3.875 − 1.25 = 2.63%; the tester's current swaps imply 2.83%.
- Spec `market-data` (swap requirement), design D4 and task 3.3 are updated accordingly. This replaces the "open after the spikes" item above.
- **Rule readings:** the seven interpretations in `tests/vectors/README.md` were accepted and added to specs `swing-pattern-detection` and `trade-execution`.

## Data (tasks 3.1–3.3)

### 3.1 Export of the eleven pairs (2026-10-08)

- **History API blocked:** exporting July 2013 through `BarExporter` returned no candles. Dukascopy's datafeed answered every request from this machine with "429 Too Many Requests", including 2019 files that had downloaded earlier, most likely after the thousands of tick requests of the failed March 2014 swap runs.
- **Source used instead:** the user exported 1-minute bid and ask candles for the eleven pairs from JForex, 2013-07-01 00:00 to 2026-09-30 23:59 UTC, into `/media/mchiuminatto/sdisk/dukascopy` (22 CSVs, 4,956,655 minutes each, identical times in all files). The export skips weekends (Friday 17:00 to Sunday 17:00 New York) and market closures (25 December from 03:00 New York, 31 December 17:00 to 1 January 17:00) and keeps zero-volume minutes.
- **Check against JForex history:** USDJPY March 2019, the 1-minute candles summed per 15-minute slot against `BarExporter`'s 15-minute history candles (2.1): all 2,020 bars with volume identical (open, high, low, close; volume within 2e-12) on both sides. The history's other 956 bars per side are the weekend flat bars, all with zero volume. The source is therefore the same candles as the history API.
- **Build:** `uv run python -m engine.build_bars /media/mchiuminatto/sdisk/dukascopy` writes `data/bars/{PAIR}_15m.parquet` (11 files, both sides, 330,444 bars each, 2013-07-01 00:00 to 2026-09-30 23:45 UTC) and `data/manifest.json` with the sha256 of the 22 source CSVs and the 11 parquet files. The manifest is committed; the bars are not.
- **Provisional end date:** 2026-09-30, last complete month. It is fixed at the freeze (8.4).
- Spec `market-data` (export requirement) and design D3 are updated to this source.

### 3.2 Data-quality checks (2026-10-08)

- **Run:** `uv run python -m engine.quality`, on the raw 15-minute bars of all eleven pairs. Reports in `outputs/data-quality/{PAIR}.md`; they state data properties only.
- **Gaps:** none longer than 4 hours outside the weekend window and the holiday windows (Christmas 24 Dec 17:00 to 25 Dec 17:00, New Year 31 Dec 17:00 to 1 Jan 17:00, New York). 705 gaps per pair are weekends and closures.
- **Failures found (128 bars over the eleven pairs, all accepted):**
  - **10 October 2024 incident (121 bars):** from about 23:07 UTC on 9 October to 23:59 UTC on 10 October, the JForex 1-minute candles of all eleven pairs have opens or closes slightly outside their high-low range (at most 0.3 pips on the 15-minute bars), and on EURUSD some ask closes below the bid close (at most 0.1 pip).
  - **Stale 23:59 UTC minutes (7 bars; EURUSD 3, USDJPY, AUDUSD, NZDUSD, NZDJPY 1 each, July-September 2026):** the 15-minute bar's close is the 23:59 UTC minute, in which one side had no ticks and kept its old price while the other moved: ask close 0.3 to 1.4 pips below the bid close.
- **Resolution (user decision, 2026-10-08):** the bars are kept exactly as exported. Every affected bar is listed with its check, size and cause in `docs/data-quality-exceptions.csv`, built by `engine.quality --write-exceptions`, which refuses any failure that matches neither cause. A pair passes when every failing bar is on that list.
- **Result:** all eleven pairs pass.

### 3.3 Swap probe on the eleven pairs and swap tables (2026-10-08)

- **Probe:** `java/tester/run-swap-probes.sh`, 22 runs (long and short, 1,000 units) on windows whose ticks are cached (the datafeed was still rate-limiting): August 2026 for EURUSD, USDJPY, GBPUSD, EURGBP, AUDJPY, AUDUSD and USDCAD; 1-28 September 2026 for USDCHF; 1-3 September 2026 for EURJPY and NZDJPY (three rollovers, the only cached days); November 2020 for NZDUSD. Missing GUI-cache months were copied into the headless cache first.
- **Per-pair markup** m = −(L + S)/2 (%/yr per side) and **triple weekday** (New York session): EURUSD 0.483 Wed, USDJPY 0.491 Wed, GBPUSD 0.527 Wed, EURGBP 0.525 Wed, EURJPY 0.476 Wed, AUDUSD 0.662 Wed, NZDUSD 0.798 Wed, AUDJPY 0.675 Wed, NZDJPY 0.753 Wed, USDCAD 0.652 **Thu** (T+1 settlement), USDCHF 0.510 Wed. All values are in `data/manifest.json` (`swap_probe`).
- **USDJPY against the 2.3 spike:** markup 0.491%/yr (August 2026) against 0.473-0.475 (October 2014, March 2023). The tester's rates shift slightly with the probed month; the difference is 0.02%/yr, about 0.01 pip a day. Reported, not acted on.
- **NZD rollover time (deviation from the directive):** the tester rolls NZDUSD (22:01 UTC in November 2020) and NZDJPY (21:01 UTC in September 2026) at 17:00 New York, like every other pair, not at 19:00/18:00 GMT. User decision: follow the tester. Spec `market-data` updated; to be listed in the report as a deviation from the directive.
- **Tables:** `uv run python -m engine.swaps` writes `data/swaps/{PAIR}_swaps.parquet`, one row per trading session from 2013-07 to 2026-09 (about 4,140 per pair; 692 triple-day rollovers on USDJPY), with the BIS rates, markup, swap days, long and short pips and ref_bid. The BIS file and the 11 tables are in the manifest. Example, USDJPY: 2015-06-10 (triple) long −0.42 pips, short −0.57; 2023-03-15 (triple) long +4.64, short −5.72.

### 3.1 revised: JForex 15-minute export as the source (2026-10-08)

- **Why:** the user then exported JForex's own 15-minute bid/ask candles for the eleven pairs (`{PAIR}_15 Mins_{Bid|Ask}_2013.07.01_2026.09.30.csv`, same folder). Compared over the whole window on all eleven pairs, the 1-minute export summed to 15 minutes differed from them on 700 to 1,800 values per side and pair, mostly the open (up to 1.5 yen on USDJPY) of the bar at the Sunday open and around 21:00-22:45 UTC. Cause: a 1-minute candle without ticks carries the previous price, and JForex's tick-built 15-minute candles ignore those minutes. Counting only minutes with ticks leaves 1-2 differing bars per side. March 2019 (the 2.1 check) happened to have no such bar.
- **Change:** `engine/build_bars.py` now converts the JForex 15-minute CSVs unchanged; the 1-minute route is dropped. Same coverage: 330,444 bars per pair, 2013-07-01 00:00 to 2026-09-30 23:45 UTC. The manifest lists the 22 15-minute source CSVs. The Java reference reads the same CSVs. Spec `market-data` (export requirement) and design D3 are updated.
- **Downstream reruns:** data-quality checks (all eleven pairs pass; 132 accepted exceptions: 125 from the 2024-10-10 incident, at most 0.3 pips, which is also in JForex's 15-minute candles, and the same 7 stale 23:45 UTC closes, at most 1.4 pips; `docs/data-quality-exceptions.csv` regenerated) and the swap tables (ref_bid from the new bars). All tests pass.

## Java reference (tasks 6.1, 6.2)

### 6.1 BARS mode (2026-10-08)

- `java/src/MwS1Reference.java`, written from the specs and `tests/vectors/README.md`: reads JForex's 15-minute CSVs (the study's source; the history API was unusable, see 3.1), filters and aggregates in New York time with `java.time`, computes σ in the same summation order as Python, and runs swings, setups and the BARS ledger with costs and the swap table (CSV). It logs every turning point, setup event and trade in the shared JSON-lines format.
- **Self-check:** all 20 shared vectors pass at start-up, in the tester (`java/tester/run.sh strategy=MwS1Reference ...`) and from the command line (`java/tester/ref.sh selfcheck tests/vectors`). BARS mode sends no orders.
- **First comparison:** USDJPY 4h, entries 2014-01-01 to 2026-09-30, against the Python engine (`uv run python -m analysis.validation trades ...`): identical, 629 turning points, every setup event and 126 trades.
- Same author caveat: both implementations were written by the same agent. The Java code was written from the specs, not translated from Python, but a misreading shared by both would not be caught; the hand-derived vectors are the guard against that (design, Risks).

### 6.2 TICKS mode (2026-10-08)

- Entries depend only on bid closes, so TICKS mode replays the window's BARS trades with real tester orders: a market order at the first tick of the entry bar with a stop-loss order at the stop level, closes at the first tick of opposite-turning-point and time exits, tester stops left to the tester (fallback close at the end of the BARS stop bar). Notional 100,000 USD; fills captured at fill time because the tester shifts open prices to apply swaps.
- **Check:** USDJPY 15m, week of 2019-06-02 17:00 to 2019-06-07 17:00 New York, all ticks: six orders, matching the reference's own six trades in count and direction (short, long, short, long, long, short). All six fill at the same prices as BARS mode, including the stop at 107.97; return gap 0.
- **Commission finding (for 7.3):** the tester charged 5.00 USD per round trip on 100,000 units in this week (4.30 on the first trade), not the 3.60 of 18 USD per million per side; the 2.4 check in March 2023 gave exactly 3.60. To be examined and reported in 7.3; it does not enter the decision, which uses the directive's 18 USD per million.

## Validation (tasks 7.1-7.3)

- **7.1 (2026-10-08):** Python and Java aggregated USDJPY bars identical over the whole window: 1h 82,609 bars, 4h 20,659, 1d 3,449. Details in `outputs/validation/README.md`.
- **7.2 (2026-10-08):** BARS-mode trade-by-trade match on USDJPY 15m, 1h and 4h. The 2019-2020 sample matched but had no stop filled on a gap; by the D8 rule it was extended a year earlier at a time, and 2015-01-01 to 2020-12-31 is the final sample: 922, 229 and 62 trades, all matching, with every edge case present. **Python results may now be used for decisions.** Details and logs in `outputs/validation/`.
- **Swap-table bug found and fixed (2026-10-08):** `engine/swaps.py` derived the trading sessions from bar open times with the rule for instants (17:00 ends a session), so the bar opening at Sunday 17:00 created a Sunday session and a rollover at the week's open: every position held over a weekend paid one extra day of swap. Both engines read the same table, so the 7.2 match could not catch it; the daily series did (no bars on a Sunday session). Fixed to the bar rule (a bar opening at 17:00 starts the next session): USDJPY now has 3,449 rollovers, Monday to Friday, one per daily bar. Tables rebuilt, tests pass (new test), and the 7.2 comparison rerun on 2015-2020: still a match on 15m, 1h and 4h.

## Development pair (task 8.3)

### 8.3 USDJPY, all four timeframes (2026-10-08)

- **Run:** `uv run python -m analysis.study usdjpy`; entries 2014-01-01 to 2026-09-30 (end date), 10,000 random-direction replications and 10,000 bootstrap resamples per timeframe, seeds from base 20261007 (timeframe k: base + 100k for method B, +1 method A, +2 bootstrap). Outputs in `outputs/usdjpy/{tf}/` (S1 and S3 trades, daily series, tests.json). No pooled pair was run.
- **Fix found on the way:** an S3 or S1 position closed at the last bar's close (17:00 New York on the end date) was filed under the next session in the daily series; an exit filled at a bar's close now belongs to the session it ends (`engine/costs.py`, new test). Daily series sum to the trade returns for S1 and S3 on every timeframe.
- **Results (development pair, reported on its own, not part of the GO rule):**

| TF | S1 trades | S1 net mean/trade | S3 net mean/trade | p_rd | p_A | p_S3mean | p_S3sharpe | p_TF |
|---|---|---|---|---|---|---|---|---|
| 15m | 1,970 | −0.009% | −0.005% | 0.612 | 0.801 | 0.743 | 0.480 | 0.743 |
| 1h | 501 | +0.006% | +0.003% | 0.338 | 0.349 | 0.454 | 0.503 | 0.503 |
| 4h | 126 | −0.056% | +0.014% | 0.602 | 0.720 | 0.758 | 0.773 | 0.773 |
| 1d | 28 | +0.487% | +0.148% | 0.374 | 0.173 | 0.221 | 0.331 | 0.374 |
- **7.3 (2026-10-08):** TICKS mode on USDJPY 4h and 1h, 2015-2020: the tester's orders reproduce the BARS trades (62 and 229), with zero return gap on all but two 1h stops slipped 0.2 and 3.9 pips. Commission follows Dukascopy's equity tier (18 USD per million while equity is at least 50,000 USD, 25 below). The tester's USD P&L is not reproducible to the cent (up to 4.15 USD per trade). Details in `outputs/validation/README.md`.

## Freeze (task 8.4)

- **Date:** 2026-10-08. **End date: 2026-09-30** (last complete month before the freeze; the last bar is the one ending 2026-09-30 17:00 New York). The bars already end there, so nothing was re-exported or trimmed.
- **Frozen commit:** tagged `mw-s1-freeze`. It holds the directive, the specs (with the readings and deviations decided before the freeze), the Python engine and analysis code including `analysis/confirmatory.py`, the Java reference, the data manifest (sha256 of the 22 source CSVs, the 11 bar files, the BIS rates and the 22 swap tables; all checked against the files on disk), the validation evidence (`outputs/validation/`) and the data-quality reports (`outputs/data-quality/`, `docs/data-quality-exceptions.csv`).
- **Seeds:** base 20261007; timeframe k of (15m, 1h, 4h, 1d): method B base + 100k, method A + 1, bootstrap + 2; per-pair secondaries + 1000 + pair index.
- Its hash is recorded below after tagging (a commit cannot contain its own hash), and in every output of the confirmatory run.
- **Freeze hash: `036d25afabbbeae31d4c65e5993f67e8f4daded3`** (tag `mw-s1-freeze`).

## Confirmatory run (tasks 9.1, 9.2)

- **9.1 (2026-10-08):** `analysis/confirmatory.py` (written before the freeze so it is part of the frozen code). Check: with a scratch change in `engine/__init__.py` it stopped with "REFUSED: uncommitted changes in the strategy folder" before reading any pooled bars and wrote no output; the change was reverted.
- **9.2 (2026-10-08, 22:22-22:26):** `uv run python -m analysis.confirmatory`, run once from the freeze commit (HEAD = tag), 3.5 minutes. Outputs in `outputs/confirmatory/` (decision.json; per timeframe tests.json, S1 trades, daily series; the S3 trade lists are not committed because of their size and are regenerated exactly from the freeze). Every output carries the freeze hash. A rerun with the same seeds (outputs moved aside so the tree was clean, rerun into a scratch folder) gave identical p-values, per-pair p-values and decision. No problem occurred; nothing was re-run for a fix, and `docs/deviations.md` has no post-freeze entry.

### Result: NO-GO on all four timeframes

| TF | S1 trades | S1 net mean/trade | S3 net mean/trade | p_rd | p_S3mean | p_S3sharpe | p_TF | Holm threshold | GO |
|---|---|---|---|---|---|---|---|---|---|
| 15m | 19,570 | −0.022% | −0.025% | 0.841 | 0.116 | 0.000 | 0.841 | 0.025 | NO-GO |
| 1h | 5,072 | −0.032% | −0.022% | 0.741 | 0.824 | 0.294 | 0.824 | 0.0167 | NO-GO |
| 4h | 1,362 | −0.081% | −0.042% | 0.881 | 0.890 | 0.628 | 0.890 | 0.05 | NO-GO |
| 1d | 244 | −0.008% | −0.226% | 0.466 | 0.190 | 0.089 | 0.466 | 0.0125 | NO-GO |

- **Net mean per trade is negative on every timeframe**, so condition 1 of the GO rule fails everywhere; no p_TF is anywhere near its Holm threshold.
- **Sign flip (method A, reported only):** p_A = 1.000, 0.998, 0.985, 0.403; it never rejects where random direction does not, so there is no sign of an edge from the exit rules either.
- **Power (minimum detectable net mean per trade at 80% power, at each timeframe's Holm threshold):** 15m 0.006%, 1h 0.026%, 4h 0.080%, 1d 0.60%. All are below the reference note's +1.50% per trade, so these NO-GOs do rule out an edge of that size, including on 1d.
- **Secondaries:** long and short both negative on 15m, 1h and 4h (1d: long −0.027%, short +0.009%). Per pair: no pair passes Holm across the ten on any timeframe; the best per-pair p-values are 0.030 (AUDJPY 15m), 0.031 (USDCHF 1h), 0.263 (EURJPY 4h) and 0.087 (GBPUSD 1d), against 0.005 for the best pair. Trades closed at end of data: 1, 1, 2, 1.
- On 15m, S1-modified's Sharpe beats S3's (p_S3sharpe < 0.0001) only because S3 trades 92,000 times and loses more to costs; S1-modified's own net mean is negative and its direction is no better than random (p_rd 0.84).
