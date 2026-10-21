"""Builds notebooks/report.ipynb, the study's results notebook (task 10.1).

The notebook only reads the frozen outputs (outputs/report, outputs/controls, outputs/runs, outputs/validation);
it never reruns the engine, so it shows exactly what the frozen run produced. Build and execute:

    python notebooks/build_report.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/report.ipynb
"""

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

cells = [
    md("# Bollinger Band mean reversion with an ADX filter: results\n\n"
       "Pre-registered study of `docs/bb-mean-reversion-adx-spec.md` rev. 3 on 12 FX pairs and 4 timeframes "
       "(48 trials). The verdict uses run F's out-of-sample (OOS) positions only, from 2022-08-01. Every number "
       "below is read from the frozen outputs; nothing is recomputed here."),
    code("import json\nfrom pathlib import Path\n\nimport pandas as pd\n\n"
         "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n"
         "OUT = ROOT / 'outputs'\nTFS = ['5m', '15m', '1h', '4h']\n"
         "verdict = json.loads((OUT / 'report' / 'verdict.json').read_text())\n"
         "print('commit', verdict['commit'], 'tag', verdict['tag'])\nprint('seeds', verdict['seeds'])"),
    md("## 1. Verdict per pair and timeframe (run F, OOS)\n\n"
       "INSUFFICIENT if fewer than 100 OOS positions; LEAD if the net mean R is above 0 and the one-sided bootstrap "
       "p-value is below 0.05 after Holm over 48 trials; FAIL otherwise. A LEAD is *robust* if the random-entry "
       "p-value also passes Holm. H2 (filter value, from run U) is supported only if its OOS 95% interval is "
       "entirely above zero."),
    code("t = pd.DataFrame(verdict['rows']).set_index(['tf', 'pair']).sort_index()\n"
         "cols = ['n_oos', 'mean_r', 'p_boot', 'p_boot_holm', 'p_entry', 'p_entry_holm', 'verdict', 'h2_oos_diff',\n"
         "        'h2_oos_lo', 'h2_oos_hi', 'h2_supported', 'run_r_entry_count_ok']\n"
         "display(t[cols].round(4))\nt.groupby('tf')['verdict'].value_counts().unstack(fill_value=0)"),
    md("## 2. Diagnostics (spec Section 10)\n\nOne table per diagnostic: rows are timeframe x pair x run x window."),
    code("rows = []\nfor tf in TFS:\n    for run in ('F', 'U'):\n        for p in t.loc[tf].index:\n"
         "            d = json.loads((OUT / 'runs' / tf / run / p / 'diagnostics.json').read_text())\n"
         "            for w in ('IS', 'OOS'):\n                for name, v in d[w].items():\n"
         "                    val = {} if 'empty' in v else (v['value'] if isinstance(v['value'], dict) else {'value': v['value']})\n"
         "                    rows.append({'tf': tf, 'pair': p, 'run': run, 'window': w, 'diagnostic': name,\n"
         "                                 **{k: x for k, x in val.items() if not isinstance(x, dict)},\n"
         "                                 'empty_reason': v.get('empty')})\n"
         "diag = pd.DataFrame(rows)\nprint(len(diag), 'rows;', diag.empty_reason.notna().sum(), 'marked empty with a reason')"),
    code("def show(name):\n    x = diag[diag.diagnostic == name].dropna(axis=1, how='all').set_index(['tf', 'pair', 'run', 'window'])\n"
         "    return x.drop(columns=['diagnostic'], errors='ignore').round(4)\n\n"
         "def nested(name):\n    rows = []\n    for tf in TFS:\n        for run in ('F', 'U'):\n            for p in t.loc[tf].index:\n"
         "                d = json.loads((OUT / 'runs' / tf / run / p / 'diagnostics.json').read_text())\n"
         "                for w in ('IS', 'OOS'):\n                    v = d[w][name]\n                    if 'value' in v:\n"
         "                        for k, x in v['value'].items():\n"
         "                            rows.append({'tf': tf, 'pair': p, 'run': run, 'window': w, 'key': k,\n"
         "                                         **(x if isinstance(x, dict) else {'value': x})})\n"
         "    return pd.DataFrame(rows)"),
    md("### Exit binding and the outcome of each exit reason\n\nThe exit-outcome table (user decision, 2026-10-20) "
       "shows the mean R and the share of halves with R < 0 per exit reason: a moving target can close a half at a "
       "loss, so a target exit is not always a win."),
    code("eo = nested('exit_outcome')\n"
         "eo[eo.halves > 0].groupby(['tf', 'run', 'window', 'key'])[['halves', 'mean_R', 'share_R_below_0']]"
         ".agg({'halves': 'sum', 'mean_R': 'mean', 'share_R_below_0': 'mean'}).round(3)"),
    code("eb = nested('exit_binding')\neb[eb.key.isin(['A', 'B'])].groupby(['tf', 'run', 'window', 'key']).mean(numeric_only=True).round(3)"),
    md("### Zero-cost counterfactual, R distribution, costs and same-bar events"),
    code("for name in ['zero_cost', 'r_distribution', 'filter_binding', 'same_bar_events']:\n    print(name); display(show(name))"),
    code("for name in ['costs', 'sizing', 'cost_ratios', 'buy_and_hold']:\n    print(name); display(show(name))"),
    code("summary = show('zero_cost').reset_index()\n"
         "summary.groupby(['tf', 'run', 'window'])[['mean_R_net', 'mean_R_gross', 'mean_R_zero_cost']].mean().round(3)"),
    md("## 3. Controls\n\nBootstrap of run F's OOS mean R (seed 20261023) and the random-entry run R (10,000 replays, "
       "seed 20261024, p_w calibrated on 1,000 pilots with seed 20261025)."),
    code("ctl = {(tf, p): json.loads((OUT / 'controls' / tf / f'{p}.json').read_text()) for tf, p in t.index}\n"
         "pd.DataFrame({k: {'bootstrap_p': c['bootstrap']['p_value'], 'run_r_p': c['run_r']['p_value'],\n"
         "                  'replay_oos_entries_mean': c['run_r']['replay_oos_entries_mean'], 'f_oos_entries': c['n_oos'],\n"
         "                  'entries_within_5pct': c['run_r']['entry_count_within_5pct'],\n"
         "                  'p_OOS_calibrated': c['run_r']['p_enter']['OOS'].get('p_calibrated'),\n"
         "                  'p_OOS_spec': c['run_r']['p_enter']['OOS']['p']} for k, c in ctl.items()}).T.round(4)"),
    md("## 4. JForex validation\n\nThe four criteria per pair and timeframe, the 5-minute stop-first bias and the "
       "deviations note, from `outputs/validation/report.md`."),
    code("print((OUT / 'validation' / 'report.md').read_text())"),
    md("## 5. Method notes: deviations from spec rev. 3\n\n"
       "1. **Run R calibration** (user decision, 2026-10-20): p_w is calibrated on pilot replays until the replays "
       "enter as often as run F, instead of the raw ratio of entries to FLAT closes.\n"
       "2. **Seeded-k ADX and ATR parity** (user decisions, 2026-10-20): JForex's feed ADX and ATR equal TA-Lib's "
       "seeded k candles back (ADX k 125-155, ATR k 100-150) to 1e-9, instead of matching the full-history values.\n"
       "3. **Sizing from the starting equity** (user decision, 2026-10-20): positions risk 1% of 50,000 USD and "
       "do not compound; compounding ruined every 5m and 15m account within IS.\n"
       "4. **Validation deposit** of 1,000,000 USD (sizes unchanged), so fixed-size positions never run out of "
       "margin in the tester."),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
nbf.write(nb, HERE / "report.ipynb")
