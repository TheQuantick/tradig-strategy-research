"""Builds notebooks/report.ipynb, the report of the stat-arb Kalman confirmation study (TMR-12, task 10.1).

The notebook reads only the frozen outputs: outputs/phase0/, outputs/report/, outputs/controls/,
outputs/runs/ and outputs/development/. It recomputes no result. Build and execute:

    python notebooks/build_report.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/report.ipynb
"""

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

cells = [
    md("# Stat-arb Kalman spread: confirmation test report\n\n"
       "Jira TMR-12 (story TMR-52). OpenSpec change `statarb-kalman-study`. Spec `docs/statarb-kalman-spec.md`, "
       "rev. 3. Frozen run from tag `statarb-freeze`.\n\n"
       "**What was tested.** The follow-up to directive 1 found one lead: trade the spread between AUDUSD and "
       "USDCAD, with a Kalman-filter hedge ratio and one-month windows. It made +10 to +12 bp per trade after "
       "bid/ask, but it came from a search over 48 combinations. This study asked whether the same rules, frozen "
       "in advance, make money on four pairs the lead has never traded: NZDUSD/USDCAD, EURUSD/GBPUSD, "
       "AUDJPY/NZDJPY and EURJPY/GBPJPY, each on 15-minute, 1-hour and 4-hour bars. That is 12 *cells* "
       "(one pair on one timeframe), and each cell is one trial.\n\n"
       "**The rules, from entry to exit.**\n\n"
       "1. The spread is ln A − β ln B, where β (the hedge ratio) comes from a Kalman filter that updates a "
       "little at every bar.\n"
       "2. Its z-score is its distance from its one-month mean, in one-month standard deviations.\n"
       "3. Short the spread when 2 ≤ z < 3.5, long when −3.5 < z ≤ −2, at the next bar's open, on bid/ask.\n"
       "4. Exit when the spread is back at its entry-time mean (target), 3.5 entry-time standard deviations "
       "against the position (stop), or after four months (time).\n"
       "5. Costs: bid/ask fills, a commission of 0.0035% of each leg's notional per fill, and swaps.\n\n"
       "**The test.** For each cell, a one-sided bootstrap of the mean net P&L per trade, with a Holm correction "
       "over the 12 cells. A cell is CONFIRMED if its mean is above 0 and its adjusted p-value is below 0.05. "
       "The study is GO if any cell is CONFIRMED. Otherwise, 7 or more positive cells would open one replication "
       "study on older data, and 6 or fewer close TMR-12."),
    code("import json\nfrom pathlib import Path\n\n"
         "import matplotlib.pyplot as plt\nimport numpy as np\nimport pandas as pd\n\n"
         "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n"
         "OUT = ROOT / 'outputs'\n"
         "pd.set_option('display.width', 200)\npd.set_option('display.max_columns', 30)\n"
         "plt.rcParams.update({'figure.dpi': 90, 'axes.spines.top': False, 'axes.spines.right': False,\n"
         "                     'axes.edgecolor': '#b5b4ad', 'axes.labelcolor': '#52514e', 'xtick.color': '#52514e',\n"
         "                     'ytick.color': '#52514e', 'axes.grid': True, 'grid.color': '#e8e7e3',\n"
         "                     'grid.linewidth': 0.8, 'axes.axisbelow': True, 'font.size': 10,\n"
         "                     'figure.facecolor': '#fcfcfb', 'axes.facecolor': '#fcfcfb'})\n"
         "TF_COLOR = {'15m': '#2a78d6', '1h': '#eb6834', '4h': '#1baf7a'}   # fixed order, one colour per timeframe\n"
         "TEXT, MUTED = '#0b0b0b', '#52514e'\n"
         "PAIRS = ['NZDUSD/USDCAD', 'EURUSD/GBPUSD', 'AUDJPY/NZDJPY', 'EURJPY/GBPJPY']\n"
         "TFS = ['15m', '1h', '4h']\n\n"
         "study = json.loads((OUT / 'report' / 'study.json').read_text())\n"
         "verdict = pd.read_csv(OUT / 'report' / 'verdict.csv')\n"
         "diag = json.loads((OUT / 'report' / 'diagnostics.json').read_text())\n"
         "gate = json.loads((OUT / 'phase0' / 'gate.json').read_text())\n"
         "phase0 = pd.read_csv(OUT / 'phase0' / 'phase0_table.csv')\n"
         "controls = {f.stem: json.loads(f.read_text()) for f in sorted((OUT / 'controls').glob('*_*.json'))}\n"
         "dev_controls = {f.stem: json.loads(f.read_text()) for f in sorted((OUT / 'development' / 'controls').glob('*.json'))}\n\n"
         "def trades(pair, tf, run='F', dev=False):\n"
         "    base = OUT / 'development' if dev else OUT\n"
         "    return pd.read_parquet(base / 'runs' / pair.replace('/', '') / tf / run / 'trades.parquet')\n\n"
         "def value(d, *keys):\n"
         "    for k in keys:\n"
         "        d = d[k]\n"
         "    return d['value'] if 'value' in d else None\n\n"
         "print('freeze commit:', study['commit'])\n"
         "assert all(c['commit'] == study['commit'] for c in controls.values())"),

    md("## 1. Phase 0: the kill check on the development pair\n\n"
       "Before the confirmation run, the lead was checked on the data it was found on (AUDUSD/USDCAD). The check "
       "added the real costs one at a time and scored six neighbouring settings, each changing one thing. A "
       "setting is *positive* if its mean net P&L per trade, after all costs, is above 0 on at least 2 of the 3 "
       "timeframes. The gate needed the base positive (A), at least 4 of 6 neighbours positive (B), and a "
       "positive neighbour on every axis (C). It is a kill check only: it could rule the lead out, not confirm it."),
    code("layers = phase0[(phase0.setting == 'base')].pivot_table(index=['window', 'tf'], columns='layer', values='net_bp')\n"
         "display(layers[['bid/ask', '+commission', '+swaps']].round(2))\n"
         "nb = phase0[(phase0.layer == '+swaps') & (phase0.window == 'common')].pivot(index='setting', columns='tf', values='net_bp')\n"
         "nb['positive'] = pd.Series(gate['gate']['positive'])\n"
         "display(nb.loc[list(gate['gate']['positive'])].round(2))\n"
         "print({k: gate['gate'][k] for k in ('A_base', 'B_plateau', 'positive_neighbours', 'C_no_spike', 'verdict')})"),
    md("The gate passed: the base and all six neighbours were positive after costs (5.25 / 3.96 / 5.18 bp per "
       "trade for the base on the common window). Commission cost about 1.5 bp per trade and swaps 2.6 to 4.7 bp, "
       "together about half of the bid/ask result. The confirmation run went ahead with the base setting unchanged."),

    md("## 2. The verdict\n\n"
       "One row per cell, from the frozen run. Net P&L is in bp of leg A's notional per trade, after all costs. "
       "`p_h1_holm` is the H1 p-value after Holm over the 12 cells; a cell is CONFIRMED only if it is below 0.05 "
       "with a positive mean. The run R p-value would only label a CONFIRMED cell."),
    code("cols = ['cell', 'trades', 'net_bp', 'p_h1', 'p_h1_holm', 'p_run_r', 'p_run_r_holm', 'verdict', 'label', 'positive']\n"
         "display(verdict[cols].round(4))\n"
         "v = study['verdict']\n"
         "print(f\"Study verdict: {v['verdict']}. Confirmed cells: {v['confirmed_cells']} of {v['cells']}. \"\n"
         "      f\"Positive cells: {v['positive_cells']} (replication trigger: {v['replication_trigger']}). Next step: {v['next_step']}.\")"),
    md("**No cell is confirmed.** The smallest raw H1 p-value is about 0.22, far from the 0.05 / 12 ≈ 0.0042 "
       "the first Holm step needs, so every adjusted p-value is 1. Only 2 of the 12 cells have a positive mean "
       "(EURJPY/GBPJPY on 15m and 1h, about +3.5 bp per trade), well below the 7 that would have opened a "
       "replication study. By the pre-registered rule, **TMR-12 closes with a NO-GO.**\n\n"
       "Under the null, every cell's expected net mean is negative (the costs), and the spec expected about 1 or 2 "
       "positive cells by chance. Two is exactly that."),

    md("### The four pairs taken together, per timeframe (descriptive, no verdict)"),
    code("display(pd.DataFrame(study['pooled_per_timeframe']).T)"),

    md("## 3. Gross against net\n\n"
       "Gross P&L is measured on mid prices with no cost at all. If gross were clearly positive and net negative, "
       "the costs would explain the loss. That is not what happened: gross itself is small or negative on most "
       "cells, far from the development pair's +13 to +16 bp."),
    code("rows = []\n"
         "for pair in PAIRS:\n"
         "    for tf in TFS:\n"
         "        g = value(diag['cells'][f'{pair} {tf}']['F'], 'gross_vs_net')\n"
         "        rows.append({'cell': f'{pair} {tf}', 'pair': pair, 'tf': tf, 'gross_bp': g['gross_bp'], 'net_bp': g['net_bp']})\n"
         "for tf in TFS:\n"
         "    g = value(diag['development_pair'][f'AUDUSD/USDCAD {tf}']['F'], 'gross_vs_net')\n"
         "    rows.append({'cell': f'AUDUSD/USDCAD {tf} (development)', 'pair': 'AUDUSD/USDCAD (dev)', 'tf': tf,\n"
         "                 'gross_bp': g['gross_bp'], 'net_bp': g['net_bp']})\n"
         "gn = pd.DataFrame(rows)\n\n"
         "fig, ax = plt.subplots(figsize=(8.5, 6.2))\n"
         "y = np.arange(len(gn))[::-1]\n"
         "ax.axvline(0, color='#8a8983', lw=1)\n"
         "for yi, r in zip(y, gn.itertuples()):\n"
         "    ax.plot([r.net_bp, r.gross_bp], [yi, yi], color='#c9c8c1', lw=2, zorder=1)\n"
         "ax.scatter(gn.gross_bp, y, s=64, color='#2a78d6', edgecolor='#fcfcfb', linewidth=2, zorder=3, label='gross (mid, no costs)')\n"
         "ax.scatter(gn.net_bp, y, s=64, color='#eb6834', edgecolor='#fcfcfb', linewidth=2, zorder=3, label='net (all costs)')\n"
         "ax.set_yticks(y, gn.cell)\n"
         "ax.axhspan(-0.5, 2.5, color='#f1f0ec', zorder=0)\n"
         "ax.set_xlabel('mean P&L per trade, bp of leg A')\n"
         "ax.set_title('Gross and net P&L per trade, run F (development pair shaded)', loc='left', color=TEXT)\n"
         "ax.legend(loc='upper center', bbox_to_anchor=(0.4, -0.09), ncol=2, frameon=False)\n"
         "plt.tight_layout(); plt.show()\n"
         "display(gn.set_index('cell')[['gross_bp', 'net_bp']].round(2))"),

    md("## 4. Where the costs go\n\n"
       "Per trade, in bp of leg A's notional: the bid/ask spread paid on the four fills, the commission, and the "
       "swaps (a negative swap is a cost). AUDJPY/NZDJPY and NZDUSD/USDCAD pay the widest spreads (3.2 to 5.3 bp); "
       "on every pair swaps are a cost of about 1.3 to 4.3 bp per trade."),
    code("rows = []\n"
         "for pair in PAIRS:\n"
         "    for tf in TFS:\n"
         "        c = value(diag['cells'][f'{pair} {tf}']['F'], 'cost_split')['per_trade']\n"
         "        rows.append({'cell': f'{pair} {tf}', 'spread': c['spread_bp'], 'commission': c['commission_bp'],\n"
         "                     'swap cost': -c['swap_bp']})\n"
         "cs = pd.DataFrame(rows).set_index('cell')\n"
         "fig, ax = plt.subplots(figsize=(8.5, 5.2))\n"
         "left = np.zeros(len(cs))\n"
         "y = np.arange(len(cs))[::-1]\n"
         "for col, colour in zip(cs.columns, ['#2a78d6', '#eb6834', '#1baf7a']):\n"
         "    w = cs[col].clip(lower=0).to_numpy()\n"
         "    ax.barh(y, w, left=left, height=0.62, color=colour, edgecolor='#fcfcfb', linewidth=2, label=col)\n"
         "    left += w\n"
         "for yi, total in zip(y, left):\n"
         "    ax.text(total + 0.1, yi, f'{total:.1f}', va='center', color=MUTED, fontsize=9)\n"
         "ax.set_yticks(y, cs.index)\n"
         "ax.set_xlabel('cost per trade, bp of leg A')\n"
         "ax.set_title('Cost per trade by component, run F', loc='left', color=TEXT)\n"
         "ax.legend(loc='upper center', bbox_to_anchor=(0.4, -0.11), ncol=3, frameon=False)\n"
         "plt.tight_layout(); plt.show()\n"
         "display(cs.round(2))"),

    md("## 5. Cumulative net P&L over time\n\n"
       "Each panel is one pair; each line is one timeframe; the y-axis is the running sum of net P&L per trade in "
       "bp, by exit date. The development pair is the last panel, for comparison only. The three timeframes of one "
       "pair trade the same prices, so their lines move together."),
    code("fig, axes = plt.subplots(1, 5, figsize=(15, 3.6), sharey=True)\n"
         "for ax, pair in zip(axes, PAIRS + ['AUDUSD/USDCAD']):\n"
         "    dev = pair == 'AUDUSD/USDCAD'\n"
         "    ax.axhline(0, color='#8a8983', lw=1)\n"
         "    for tf in TFS:\n"
         "        t = trades(pair, tf, dev=dev).sort_values('exit_t')\n"
         "        x = pd.to_datetime(t.exit_t, unit='ms')\n"
         "        cum = 1e4 * t.net.cumsum()\n"
         "        ax.plot(x, cum, color=TF_COLOR[tf], lw=2)\n"
         "        ax.text(x.iloc[-1], cum.iloc[-1], f' {tf}', color=MUTED, fontsize=8, va='center')\n"
         "    ax.set_title(pair + (' (development)' if dev else ''), loc='left', color=TEXT, fontsize=10)\n"
         "    ax.tick_params(axis='x', labelrotation=45)\n"
         "axes[0].set_ylabel('cumulative net, bp')\n"
         "fig.legend([plt.Line2D([], [], color=TF_COLOR[tf], lw=2) for tf in TFS], TFS, loc='lower center', ncol=3, frameon=False)\n"
         "plt.tight_layout(rect=[0, 0.07, 1, 1]); plt.show()"),

    md("## 6. H2: does the Kalman hedge beat the rolling regression?\n\n"
       "Run S is the same system with a rolling-regression hedge ratio. d̄ is run F's mean net minus run S's, "
       "with a joint calendar-month bootstrap and its own Holm over 12. H2 never decides GO or NO-GO."),
    code("display(verdict[['cell', 'h2_d_bp', 'p_h2', 'p_h2_holm', 'h2_supported']].round(4))"),
    md("H2 is supported on no cell. The Kalman system did better than the regression system on NZDUSD/USDCAD "
       "(d̄ of +3.7 to +5.7 bp), and worse on the other three pairs, most of all on EURUSD/GBPUSD."),

    md("## 7. Controls: runs R and D\n\n"
       "- **Run R** enters at random moments, toward the mean, with an entry probability calibrated so it makes "
       "about as many trades as run F. Its p-value is the share of 10,000 replays at or above run F's mean. It "
       "only labels a CONFIRMED cell.\n"
       "- **Run D** keeps run F's trades and draws each direction at random. Its share is the fraction of 10,000 "
       "replays at or above run F's mean. It is reported only.\n\n"
       "The calibration needed 9 to 13 steps on these cells, more than the 10 the spec first allowed; the rev. 3 "
       "limit of 25 let every cell converge."),
    code("rows = []\n"
         "for k, c in controls.items():\n"
         "    r = c['run_r']\n"
         "    rows.append({'cell': c['cell'], 'run_f_bp': 1e4 * r['observed'], 'run_r_p': r['p_value'],\n"
         "                 'calibration_steps': len(r['steps']), 'p_start': r['p_start'], 'p_calibrated': r['p_calibrated'],\n"
         "                 'run_d_share_at_or_above': c['run_d']['share_at_or_above'],\n"
         "                 'run_d_replay_mean_bp': value(diag['cells'][c['cell']]['F'], 'run_d')['replay_mean_bp']})\n"
         "display(pd.DataFrame(rows).set_index('cell').loc[verdict.cell].round(4))"),
    md("Run F does not beat random entries on any cell. On EURJPY/GBPJPY 15m, run F beat about 94% of the "
       "random-direction replays (run D share 0.057), which hints that the direction of the bet mattered there; "
       "it is one of 12 cells, with no correction, and it is not a test."),

    md("## 8. Diagnostics\n\n"
       "Every Section 10 diagnostic is in `outputs/report/diagnostics.json`, for runs F and S, with the development "
       "pair alongside. The main ones for run F:"),
    code("rows = []\n"
         "def add(name, d, dev=False):\n"
         "    F = d['F']\n"
         "    ex, ho, pdst = value(F, 'exit_binding_rates'), value(F, 'holding'), value(F, 'pnl_distribution')\n"
         "    so, hr, co, acc = value(F, 'stop_overshoot'), value(F, 'hedge_ratio'), value(F, 'correlation'), value(F, 'usd_account')\n"
         "    rows.append({'cell': name, 'stop': ex['stop'], 'target': ex['target'], 'time': ex['time'], 'end': ex['end'],\n"
         "                 'hold_median_days': ho['hold_days']['median'], 'hold_max_days': ho['hold_days']['max'],\n"
         "                 'time_in_market': ho['time_in_market'], 'win_rate': pdst['win_rate'],\n"
         "                 'mean_wo_5_best_bp': pdst['mean_without_5_best_bp'], 'pos_years': f\"{pdst['positive_years']}/{pdst['years']}\",\n"
         "                 'stop_overshoot_median_sigma': so['median_sigma'], 'beta_wrong_sign': hr['beta']['wrong_sign_share_window'],\n"
         "                 'corr_median': co['window_median'], 'final_equity_usd': acc['final_equity'],\n"
         "                 'max_dd_pct': acc['max_drawdown_pct']})\n"
         "for pair in PAIRS:\n"
         "    for tf in TFS:\n"
         "        add(f'{pair} {tf}', diag['cells'][f'{pair} {tf}'])\n"
         "for tf in TFS:\n"
         "    add(f'AUDUSD/USDCAD {tf} (development)', diag['development_pair'][f'AUDUSD/USDCAD {tf}'])\n"
         "display(pd.DataFrame(rows).set_index('cell').round(3))"),
    code("ov = {k: v['cross'] for k, v in diag['cells'].items() if 'cross' in v}\n"
         "rows = []\n"
         "for k, v in ov.items():\n"
         "    get = lambda name, key: (v[name]['value'] or {}).get(key) if 'value' in v[name] else None\n"
         "    rows.append({'cell': k, 'overlap_with_discovery': get('overlap_with_discovery', 'share_overlapping'),\n"
         "                 'cross_pair_overlap': get('cross_pair_overlap', 'share_overlapping'),\n"
         "                 'cross_timeframe_overlap': get('cross_timeframe_overlap', 'share_overlapping_faster')})\n"
         "display(pd.DataFrame(rows).set_index('cell').round(3))"),
    md("What the diagnostics show:\n\n"
       "- **The stop decides most trades.** 69% to 82% of trades end on the stop, and the four-month time stop "
       "almost never binds.\n"
       "- **NZDUSD/USDCAD repeats the discovery pair**, as expected: on 1h, 70% of its trades overlap a "
       "same-direction AUDUSD/USDCAD trade. It still loses on every timeframe, which is the most direct sign that "
       "the lead does not carry beyond the data it was found on.\n"
       "- **A few trades carry the development pair.** On AUDUSD/USDCAD 1h, the 5 best trades of 353 make most of "
       "the total, and only 6 of 12 years are positive."),

    md("## 9. Limitations\n\n"
       "- **Low power.** The design could falsify the lead but was unlikely to confirm it even if real: after "
       "costs, a cell had roughly a 4% to 23% chance of passing at the discovery effect size. A NO-GO means \"not "
       "confirmed\". Here, though, the means are also at or below zero on 10 of 12 cells, so the result points "
       "away from an effect, not just to a lack of power.\n"
       "- **Both legs fill at the same bar open.** That is optimistic for a real two-order execution, so the true "
       "results would be slightly worse.\n"
       "- **NZDUSD/USDCAD overlaps the discovery pair** (USDCAD is a leg of both). It was kept on purpose and its "
       "overlap is measured above.\n"
       "- **Swaps come from reconstructed tables**, not broker statements.\n"
       "- **The 12 cells are strongly dependent.** The three timeframes of one pair trade the same prices, and the "
       "four pairs share currencies. Holm stays valid under dependence; it is only conservative."),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3",
                                                              "language": "python"}})
nbf.write(nb, HERE / "report.ipynb")
print("wrote", HERE / "report.ipynb")
