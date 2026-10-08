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
