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
