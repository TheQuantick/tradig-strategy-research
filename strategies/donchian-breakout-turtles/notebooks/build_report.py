"""Builds notebooks/report.ipynb, the study's results notebook (task 10.1).

The notebook only reads the frozen outputs (outputs/report, outputs/controls, outputs/runs,
outputs/validation); it never reruns the engine, so it shows exactly what the frozen run
produced. Build and execute:

    python notebooks/build_report.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/report.ipynb
"""

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

cells = [
    md("# Donchian breakout with Turtle management: results\n\n"
       "Pre-registered study of `docs/donchian-breakout-spec.md` rev. 5 on 12 FX pairs, 4h bars. The verdict uses "
       "run F's out-of-sample (OOS) positions only, from 2022-08-01. Every number below is read from the frozen "
       "outputs; nothing is recomputed here."),
    code("import json\nfrom pathlib import Path\n\nimport numpy as np\nimport pandas as pd\n\n"
         "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n"
         "OUT = ROOT / 'outputs'\n"
         "verdict = json.loads((OUT / 'report' / 'verdict.json').read_text())\n"
         "print('commit', verdict['commit'], 'tag', verdict['tag'])\nprint('seeds', verdict['seeds'])"),
    md("## 1. Verdict per pair (run F, OOS)\n\n"
       "INSUFFICIENT if fewer than 30 OOS positions; LEAD if the net mean R is above 0 and the random-direction "
       "p-value is below 0.05 after Holm over 12 pairs; FAIL otherwise. A LEAD is *robust* if the random-entry "
       "p-value also passes Holm. H2 (filter value, from run U) is supported only if its OOS 95% interval is "
       "entirely above zero."),
    code("t = pd.DataFrame(verdict['rows']).set_index('pair')\n"
         "cols = ['n_oos', 'mean_r', 'p_dir', 'p_dir_holm', 'p_entry', 'p_entry_holm', 'verdict', 'h2_oos_diff',\n"
         "        'h2_oos_lo', 'h2_oos_hi', 'h2_supported', 'run_r_entry_count_ok']\n"
         "t[cols].round(4)"),
    md("## 2. Diagnostics (spec Section 10)\n\nOne table per diagnostic: rows are pair x run x window."),
    code("rows = []\nfor run in ('F', 'U'):\n    for p in t.index:\n"
         "        d = json.loads((OUT / 'runs' / run / p / 'diagnostics.json').read_text())\n"
         "        for w, dd in d.items():\n            for name, v in dd.items():\n"
         "                rows.append({'pair': p, 'run': run, 'window': w, 'diagnostic': name, **({} if 'empty' in v\n"
         "                             else (v['value'] if isinstance(v['value'], dict) else {'value': v['value']})),\n"
         "                             'empty_reason': v.get('empty')})\n"
         "diag = pd.DataFrame(rows)\nprint(len(diag), 'rows;', diag.empty_reason.notna().sum(), 'marked empty with a reason')"),
    code("def show(name):\n    x = diag[diag.diagnostic == name].dropna(axis=1, how='all').set_index(['pair', 'run', 'window'])\n"
         "    return x.drop(columns=['diagnostic'], errors='ignore').round(4)\n\n"
         "for name in ['exit_binding', 'filter_binding', 'skip_rule', 'pyramiding', 'r_distribution']:\n"
         "    print(name); display(show(name))"),
    code("for name in ['costs', 'time_in_market', 'sizing', 'intrabar_data', 'buy_and_hold', 'cost_to_volatility',\n"
         "             'cross_pair_overlap', 'controls']:\n    print(name); display(show(name))"),
    md("## 3. Controls\n\nRandom-direction flips (seed 20261019) and the random-entry run R (10,000 replays, seed "
       "20261020, p_w calibrated on pilots with seed 20261022)."),
    code("ctl = {p: json.loads((OUT / 'controls' / f'{p}.json').read_text()) for p in t.index}\n"
         "pd.DataFrame({p: {'flip_p': c['flips']['p_value'], 'run_r_p': c['run_r']['p_value'],\n"
         "                  'replay_oos_entries_mean': c['run_r']['replay_oos_entries_mean'], 'f_oos_entries': c['n_oos'],\n"
         "                  'p_OOS_calibrated': c['run_r']['p_enter']['OOS'].get('p_calibrated'),\n"
         "                  'p_OOS_spec': c['run_r']['p_enter']['OOS']['p']} for p, c in ctl.items()}).T.round(4)"),
    md("## 4. JForex validation\n\nSee `outputs/validation/report.md` for the four criteria per pair and the "
       "deviations note."),
    code("print((OUT / 'validation' / 'report.md').read_text())"),
    md("## 5. Size of the D6 approximation\n\nFlipped stop and add fills use the spread at the start of their "
       "5-minute bar. The mean of that spread, in pips, over run F's OOS stop and add fills:"),
    code("rows = []\nfor p in t.index:\n    u = pd.read_csv(OUT / 'runs' / 'F' / p / 'units.csv')\n"
         "    pos = pd.read_csv(OUT / 'runs' / 'F' / p / 'positions.csv')\n"
         "    pip = 0.01 if p.endswith('JPY') else 0.0001\n"
         "    oos = pos.index[pos.window == 'OOS']\n    adds = u[u.pos.isin(oos) & (u.idx > 1)]\n"
         "    stops = pos.loc[oos][pos.loc[oos].reason == 'STOP']\n"
         "    rows.append({'pair': p, 'add_fills': len(adds), 'mean_add_spread_pips': adds.spread.mean() / pip,\n"
         "                 'stop_exits': len(stops), 'mean_stop_spread_pips': stops.exit_spread.mean() / pip})\n"
         "pd.DataFrame(rows).set_index('pair').round(3)"),
    md("## 6. The idea's own performance table (for comparison only)\n\nThe source idea claims a filtered win rate "
       "of 50-63% and a reward-to-risk of about 2:1. It is not an acceptance criterion."),
    code("cmp = show('r_distribution').xs(('F', 'OOS'), level=('run', 'window'))\n"
         "cmp['payoff'] = cmp['avg_win'] / cmp['avg_loss'].abs()\ncmp[['win_rate', 'avg_win', 'avg_loss', 'payoff']].round(3)"),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, HERE / "report.ipynb")
print("wrote", HERE / "report.ipynb")
