# Performance analysis of run F, out of sample

This folder holds a formal performance analysis of the frozen study (tag `bb-mr-freeze`). It uses run F's
out-of-sample positions, from 2022-08-01 to 2026-09-02. Each timeframe is treated as one portfolio of the 12 pairs.
Open `index.html` for the side-by-side summary, and `report_<tf>.html` for the full report of each timeframe.

The % figures in the reports are against a notional 50,000,000 USD, so the equity never goes negative. At the real
base of 600,000 USD (12 pairs × 50,000), the 5m, 15m and 1h portfolios lose more than their whole capital. Read the
ratios, the R values and the USD totals instead of the percentages.

## Files

- `build_trades.py` writes the trade lists `oos_<tf>.csv` from `outputs/runs/<tf>/F/<PAIR>/`. The lists are
  gitignored because they are large; rebuild them with this script.
- `notes.py` writes the verdict bullets `notes_<tf>.html` from `summary_<tf>.json` and the trade lists.
- `summary_<tf>.json` holds the numbers the report script computed.
- `report_<tf>.html` is the full report for each timeframe. Each one is compared with another timeframe:
  - 5m with 15m;
  - 15m with 1h;
  - 1h with 4h;
  - 4h with 1h.
- `index.html` is the summary page.

## Rebuild

The report script is `~/.claude/skills/tqtk-trading-performance-report/scripts/build_report.py`. It needs pandas,
numpy and scipy, but the project venv has no scipy.

```bash
python outputs/report/performance/build_trades.py
cd outputs/report/performance
B=~/.claude/skills/tqtk-trading-performance-report/scripts/build_report.py
for pair in "5m 15m" "15m 1h" "1h 4h" "4h 1h"; do set -- $pair
  python $B oos_$1.csv "BB mean reversion + ADX · 12 FX pairs · $1 · run F OOS" report_$1.html \
    --capital 50000000 --map gross=gross_pnl --local-offset -3 --local-label Montevideo \
    --dump summary_$1.json --compare oos_$2.csv "$2"
done
python notes.py
# Run the loop again with --notes notes_$1.html added, so the verdict appears in each report.
```
