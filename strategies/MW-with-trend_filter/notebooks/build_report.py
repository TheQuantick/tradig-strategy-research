"""Builds `report.ipynb` via nbformat: the study report (task 9.1).

It reads only outputs (decision.json, oos/, min_gap.json, validation/, data-quality/, the data manifest)
through engine/report.py. No trade is recomputed.

Regenerate and execute (from the strategy root, `strategies/MW-with-trend_filter`):

    uv run python notebooks/build_report.py
    uv run python -m jupyter nbconvert --to notebook --execute --inplace \\
        --ExecutePreprocessor.timeout=900 notebooks/report.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("report.ipynb")
cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Neckline breakout with a trend filter: study report

**This study is exploratory.** Its window (2014-2026) was already seen through study 1, which tested the unfiltered
breakout rule on the same pairs. A pass here would only be a lead to confirm on fresh data, not a finding.

**The strategy** (`docs/breakout-trend-filter-spec.md`; OpenSpec change `breakout-trend-filter`; Jira TMR-13):
* **Entry:** a double top, double bottom, head-and-shoulders or inverse head-and-shoulders closes strictly beyond its
  neckline (the breakout), and SMA20 vs SMA50 of the bid close points the same way on that bar. Buy or sell at the
  next open.
* **Gap filter (the "gap on" version):** the breakout is also skipped when the MA gap, |SMA20 − SMA50| ÷ ATR(14), is
  below `min_gap`. ATR(14) is Wilder's 14-bar average true range, a measure of how much price normally moves per bar.
  `min_gap` is the 40th percentile of the gap on each pair's and timeframe's in-sample trades.
* **Exits:** the first of a fixed stop at the pattern's P4/P5, the first opposite confirmed turning point, or 60 bars.

**The tests**, per pair, on trades entered out of sample (OOS, from 2021-08-25), with spread, commission and swaps:
* **p_rd (random direction):** 10,000 replications with each trade's direction drawn at random.
* **p_rf (random filter):** 10,000 random subsets of the same size from the trades the filter chose among.
* Each member (timeframe × gap off/on) gets p = max(p_rd, p_rf). **Holm** runs within each pair over its 6 members
  (cut-offs 0.0083, 0.01, 0.0125, 0.0167, 0.025, 0.05). A member is a **LEAD** only with at least 30 OOS trades, a
  positive net mean per trade and a Holm pass; below 30 trades it is **INSUFFICIENT**.
* With 11 pairs each corrected on its own, the chance of at least one false pass is about 43% if no edge exists.
""")

code("""
import json
import pandas as pd
import matplotlib.pyplot as plt
import sys
sys.path.insert(0, '..')
from engine import report as r
from engine.bars import PAIRS, TIMEFRAMES
pd.set_option('display.float_format', lambda x: f'{x:.4f}')
pd.set_option('display.max_rows', 200)
dec = r.decision()
members = r.members_table(dec)
print('frozen commit:', dec['commit'], '| replications:', dec['replications'])
members['label'].value_counts()
""")

md("## Result per member")
code("""
members[['pair', 'tf', 'gap filter', 'OOS trades', 'net mean %', 'p_rd', 'p_rf', 'p', 'Holm pass', 'label']]
""")

md("""
## Holm steps, recomputed from the stored p-values

Each pair's six p-values in order, against their cut-offs. The stored Holm result must agree with the recomputation.
""")
code("""
steps = pd.concat([r.holm_steps(dec, p).assign(pair=p) for p in dec['pairs']])
recomputed = {}
for p, g in steps.groupby('pair'):
    ok, stop = {}, False
    for _, s in g.sort_values('step').iterrows():
        passed = not stop and s['p'] is not None and s['p'] < s['cut-off']
        stop = stop or not passed
        ok[s['member']] = passed
    recomputed[p] = ok
assert all(recomputed[p][k] == dec['pairs'][p][k]['holm_pass'] for p in dec['pairs'] for k in dec['pairs'][p])
steps[steps['step'] == 1][['pair', 'member', 'p', 'cut-off', 'Holm pass']]
""")

code("""
fig, ax = plt.subplots(figsize=(10, 4))
for (tf, gap), g in members.groupby(['tf', 'gap filter']):
    ax.scatter(g['pair'], g['p'], label=f'{tf} gap {gap}', s=25)
ax.axhline(0.05 / 6, color='grey', lw=1, ls='--', label='strictest Holm cut-off (0.0083)')
ax.set_ylabel('member p-value'); ax.set_ylim(0, 1); ax.set_title('Member p-values per pair (lower is stronger)')
ax.legend(fontsize=7, ncol=4, loc='upper center', bbox_to_anchor=(0.5, -0.12)); plt.xticks(rotation=45); plt.tight_layout()
""")

md("""
## Diagnostics (OOS)

Per member: how often each exit and each filter binds, activity, holding period (bars) and costs per year as % of
notional (commission, swaps paid, and half the bid/ask spread at each fill).
""")
code("""
diag = pd.DataFrame([r.diagnostics(p, tf, v) for p in PAIRS for tf in TIMEFRAMES for v in ('gap_off', 'gap_on')])
diag
""")
code("""
diag.groupby(['tf', 'version'])[['exit stop %', 'exit opposite_tp %', 'exit time %', 'rejected_trend %', 'rejected_gap %',
                                 'hold median', 'trades / year', 'spread %/yr', 'commission %/yr', 'swaps %/yr', 'net mean %']].mean()
""")

md("""
## Benchmarks (OOS, reported only)

The unfiltered breakout rule (study 1's rule on these bars) and always-in swing following.
""")
code("""
bench = pd.DataFrame([r.benchmarks(p, tf) for p in PAIRS for tf in TIMEFRAMES])
bench = bench.merge(members[members['gap filter'] == 'off'][['pair', 'tf', 'net mean %']].rename(columns={'net mean %': 'gap-off net mean %'}),
                    on=['pair', 'tf'])
bench
""")

md("""
## Extra result: gap-off version on the full window (no pass/fail)

All trades entered from 2014-01-01, in and out of sample. Reported only; it is not part of the decision.
""")
code("""
r.full_window_gap_off()
""")

md("## Calibration of `min_gap` (in-sample, before 2021-08-25)")
code("""
r.calibration_table()
""")

md("""
## Data and validation

* **Bars:** JForex's 15m candles (study 1's export, byte-identical); 1h and 4h aggregated on UTC boundaries.
* **Aggregation check:** JForex's own 1h and 4h candles matched exactly on six pairs; five pairs are **not checked**
  (the data server throttled the downloads), listed below.
* **Data hole:** the export has no EURUSD ticks for 2024-12-02 to 2024-12-06; accepted, so EURUSD runs without those days.
* **Validation:** the native JForex strategy matched the Python engine trade by trade on USDJPY 15m, 1h and 4h, gap off
  and on (`docs/validation.md`). The tester's swaps use current rates; their days charged (triple nights included)
  and markup match the swap table (`outputs/validation/tick_fill_report.json`).
""")
code("""
agg = r.aggregation_status()
agg[agg['status'] != 'passed']
""")
code("""
pd.DataFrame([{'run': f.stem.replace('compare_', ''), **{k: v for k, v in json.load(open(f)).items() if k in ('passed', 'breakouts', 'trades')}}
              for f in sorted(r.OUT.joinpath('validation').glob('compare_USDJPY_*.json'))])
""")

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
