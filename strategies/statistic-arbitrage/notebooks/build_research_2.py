"""Builds notebooks/research-2-kalman-horizons.ipynb, the follow-up to directive 1 (TMR-12).

It tests two changes to directive 1's setup: a Kalman-filter hedge ratio next to the rolling
regression, and windows sized in calendar time (a day, a week, a month) instead of fixed bar counts.
Everything is computed from data/raw with research/statarb.py. Build and execute:

    python notebooks/build_research_2.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/research-2-kalman-horizons.ipynb
"""

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

cells = [
    md("# Statistical arbitrage, follow-up: Kalman hedge ratio and calendar-time windows\n\n"
       "Directive 1 (`research.ipynb`) found two problems:\n\n"
       "- the regression hedge ratio is unstable and can even flip sign;\n"
       "- with windows of 50-500 bars, the spread has little room to revert, and the bid/ask spread eats "
       "what it does.\n\n"
       "This notebook tests both fixes, on the two pairs selected in directive 1 (AUDUSD/USDCAD and "
       "EURUSD/USDCHF):\n\n"
       "1. **Kalman-filter hedge ratio.** A Kalman filter updates the hedge ratio a little at every bar, "
       "instead of refitting it on a window that drops old bars all at once. It is compared with the "
       "rolling regression of the same length.\n"
       "2. **Windows in calendar time.** Every window is one *horizon* H long: a day, a week or a month of "
       "trading. So the same horizon covers the same time on every timeframe.\n\n"
       "This is still exploratory and in-sample. It searches 48 combinations (2 pairs x 12 timeframe and "
       "horizon cells x 2 hedge methods) on data already used in directive 1. Anything that looks good here "
       "is a hypothesis for a pre-registered test, not a result.\n\n"
       "**Rule change, also applied to directive 1.** A trade now opens only when 2 <= |z| < 3.5. Before, "
       "a jump straight past 3.5 opened a trade already beyond its own stop. With long windows this caused a "
       "loop: the trade stopped out at once and re-opened on the next bar. In directive 1, 10-23% of trades "
       "were like this. Directive 1's notebook and findings were re-run with the fix, and its conclusions did "
       "not change."),
    code("import sys\nfrom pathlib import Path\n\n"
         "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n"
         "sys.path.insert(0, str(ROOT))\n\n"
         "import matplotlib.pyplot as plt\nimport numpy as np\nimport pandas as pd\n"
         "from matplotlib.colors import TwoSlopeNorm\n\n"
         "from research import statarb as s, plots as p\n\n"
         "pd.set_option('display.width', 200)\nplt.rcParams['figure.dpi'] = 90\n"
         "OUT = ROOT / 'outputs'\nOUT.mkdir(exist_ok=True)\n"
         "PAIRS = [('AUDUSD', 'USDCAD'), ('EURUSD', 'USDCHF')]\n"
         "HEDGES = ['ols', 'kalman']\nCOL = {'ols': '#1f5fa8', 'kalman': '#d07a1f'}   # validated pair, fixed order"),
    md("## Windows\n\n"
       "One horizon H, in bars, is the number of trading days times the bars per day: 288 on 5m, 96 on 15m, "
       "24 on 1h, 6 on 4h and 1 on daily. FX trades about 24 hours a day, 5 days a week; a week is 5 "
       "trading days and a month is 21. From H:\n\n"
       "- correlation window and spread z-score window: H bars;\n"
       "- hedge ratio: 8 H bars (regression length, or the Kalman filter's memory);\n"
       "- maximum holding time: 4 H bars;\n"
       "- an episode needs correlated phases of at least H bars, and a decorrelated phase of at least H / 5 "
       "bars.\n\n"
       "Combinations where H is under 20 bars are skipped, because a 6-bar correlation means little. That "
       "skips one day on 4h, and one day and one week on daily. Everything else follows directive 1: "
       "correlated at 0.7 or more, decorrelated at 0.3 or less, and the trade rules, fills and costs.\n\n"
       "**The Kalman filter.** It models log A = a + b x log B, where the intercept a and the slope b "
       "drift slowly as random walks. How fast they may drift is set so that the filter forgets old bars "
       "over about 8 H bars, the same span as the regression. At bar t it gives the slope estimated from "
       "bars up to t-1. The first 8 H bars only start the filter from a regression fit and give no "
       "estimate. Only the hedge ratio changes between the two methods: the z-score is built the same way "
       "in both."),
    code("grid = pd.DataFrame([dict(tf=tf, horizon=hz, H_bars=pp.z_window, hedge_bars=pp.beta_window,\n"
         "                          max_hold_bars=pp.max_hold)\n"
         "                     for tf in s.TIMEFRAMES for hz in s.HORIZON_DAYS\n"
         "                     if (pp := s.params_for(tf, hz)) is not None])\ngrid.set_index(['tf', 'horizon'])"),
    code("runs, rows = {}, []\nfor a, b in PAIRS:\n    for tf in s.TIMEFRAMES:\n        d = s.load_pair(a, b, tf)\n"
         "        for hz in s.HORIZON_DAYS:\n            for hedge in HEDGES:\n"
         "                pp = s.params_for(tf, hz, hedge)\n                if pp is None:\n                    continue\n"
         "                ind, eps, trades, m = s.evaluate(d, pp)\n"
         "                runs[(a, b, tf, hz, hedge)] = dict(d=d, ind=ind, eps=eps, trades=trades, p=pp)\n"
         "                rows.append(dict(pair=f'{a}/{b}', tf=tf, horizon=hz, hedge=hedge, **m))\n"
         "res = pd.DataFrame(rows)\nres.to_csv(OUT / 'kalman_horizons.csv', index=False)\nlen(res)"),
    md("## 1. Is the Kalman hedge ratio more stable?\n\n"
       "Two measures per run:\n\n"
       "- `wrong_sign_share`: the share of bars where the hedge ratio has the opposite sign to the pair's "
       "correlation. Both pairs are negatively correlated, so a positive hedge ratio puts both legs on the "
       "same side of the USD: the trade adds risk instead of offsetting it.\n"
       "- `beta_step`: the median absolute change of the hedge ratio over one horizon. Smaller means "
       "smoother.\n\n"
       "The hedge ratio only depends on the calendar span, not on the bar size. So the 5m, 15m and 1h "
       "values at the same horizon are almost identical, and the table shows 1h only."),
    code("t = res[res['tf'] == '1h'].pivot_table(index=['pair', 'horizon'], columns='hedge',\n"
         "                                     values=['wrong_sign_share', 'beta_step'])\n"
         "t.reindex(['1d', '1w', '1M'], level=1).round(3)"),
    md("The chart shows the hedge ratio on 1h bars over the full sample, for the 1-week and 1-month horizons. "
       "The dashed line at 0 is where the hedge flips to the wrong side."),
    code("fig, axes = plt.subplots(2, 2, figsize=(14, 6.5), sharex=True)\n"
         "for r, (a, b) in enumerate(PAIRS):\n    for c, hz in enumerate(['1w', '1M']):\n        ax = axes[r, c]\n"
         "        for hedge in HEDGES:\n            ind = runs[(a, b, '1h', hz, hedge)]['ind']\n"
         "            ax.plot(ind.index, ind['beta'], lw=0.8, color=COL[hedge], label=hedge)\n"
         "        ax.axhline(0, color='#888', lw=0.8, ls='--')\n        ax.grid(alpha=0.25)\n"
         "        ax.set_title(f'{a}/{b}, 1h bars, horizon {hz}: hedge ratio', fontsize=10)\n"
         "        ax.set_ylim(-3, 1)\naxes[0, 0].legend(frameon=False, fontsize=9)\n"
         "for ax in axes[:, 0]:\n    ax.set_ylabel('hedge ratio')\nfig.tight_layout()\nplt.show()"),
    md("## 2. Episodes and the price gap at longer horizons\n\n"
       "The same question as directive 1, now with calendar-time windows: after correlation returns, does "
       "the price gap close? `shrunk_1h` and `shrunk_3h` are the share of episodes whose gap is smaller 1 "
       "and 3 horizons later; about 0.5 means no pull back together. Episodes do not depend on the hedge "
       "method, so only the regression rows are shown."),
    code("e = res[res['hedge'] == 'ols'].set_index(['pair', 'tf', 'horizon'])[['episodes', 'shrunk_1h', 'shrunk_3h']]\n"
         "e.round(3)"),
    md("## 3. Trades\n\n"
       "Per run: the number of trades and trades per year, win rate, gross and net P&L per trade in bp of "
       "A's notional, the share stopped out, the median holding time in bars, and `t_net`. `t_net` is the "
       "mean net P&L divided by its standard error. Trades never overlap, so it is a fair rough guide, but "
       "with 48 runs about 2 or 3 would pass |t| > 2 by chance alone.\n\n"
       "The heatmap shows the net bp per trade. Red is a loss, blue a gain, white zero; each cell is "
       "labelled with its value and `t_net`."),
    code("cols = ['trades', 'trades_per_year', 'win_rate', 'gross_bp', 'net_bp', 't_net', 'stop_share', 'median_hold']\n"
         "res.set_index(['pair', 'tf', 'horizon', 'hedge'])[cols].round(3)"),
    code("res['cell'] = res['tf'] + ' ' + res['horizon']\norder = list(dict.fromkeys(res['cell']))\n"
         "hm = res.pivot_table(index=['pair', 'hedge'], columns='cell', values='net_bp')[order]\n"
         "tt = res.pivot_table(index=['pair', 'hedge'], columns='cell', values='t_net')[order]\n"
         "lim = np.nanmax(np.abs(hm.to_numpy()))\n"
         "fig, ax = plt.subplots(figsize=(14, 3.6))\n"
         "im = ax.imshow(hm.to_numpy(), cmap='RdBu', norm=TwoSlopeNorm(0, -lim, lim), aspect='auto')\n"
         "for i in range(hm.shape[0]):\n    for j in range(hm.shape[1]):\n        v = hm.iat[i, j]\n"
         "        ax.text(j, i, f'{v:+.1f}\\nt {tt.iat[i, j]:+.1f}', ha='center', va='center', fontsize=7,\n"
         "                color='white' if abs(v) > 0.6 * lim else '#222')\n"
         "ax.set_xticks(range(len(order)), order, rotation=45, ha='right', fontsize=8)\n"
         "ax.set_yticks(range(hm.shape[0]), [f'{p_} {h}' for p_, h in hm.index], fontsize=8)\n"
         "fig.colorbar(im, ax=ax, label='net bp per trade')\nax.set_title('Net P&L per trade (bp), by timeframe and horizon', fontsize=10)\n"
         "fig.tight_layout()\nplt.show()"),
    md("## 4. The one lead: AUDUSD/USDCAD, one-month horizon, Kalman hedge\n\n"
       "This combination is positive on all five timeframes (+6.5 to +17 bp net per trade, t of 1.5 to 2.3). "
       "With the regression hedge, the same windows are around zero or negative. The five timeframes are "
       "not five independent results: they cover the same calendar windows on the same price history. "
       "Below are some quick checks that it is not driven by one period or by a few trades:\n\n"
       "- the mean net P&L in the first and second half of the trades;\n"
       "- the mean without the 5 best trades;\n"
       "- the number of calendar years with a positive total.\n\n"
       "The same checks are shown for EURUSD/USDCHF, for comparison."),
    code("rows = []\nfor (a, b, tf, hz, hedge), r in runs.items():\n"
         "    if hz != '1M' or tf not in ('1h', '4h', '1d'):\n        continue\n"
         "    tr = r['trades']\n    half = np.arange(len(tr)) < len(tr) // 2\n"
         "    yearly = tr.groupby(tr['entry_time'].dt.year)['net'].sum()\n"
         "    rows.append(dict(pair=f'{a}/{b}', tf=tf, hedge=hedge, trades=len(tr), net_bp=1e4 * tr['net'].mean(),\n"
         "                     first_half_bp=1e4 * tr['net'][half].mean(), second_half_bp=1e4 * tr['net'][~half].mean(),\n"
         "                     without_top5_bp=1e4 * np.sort(tr['net'].to_numpy())[::-1][5:].mean(),\n"
         "                     positive_years=f'{(yearly > 0).sum()} of {len(yearly)}'))\n"
         "pd.DataFrame(rows).set_index(['pair', 'tf', 'hedge']).round(1)"),
    md("Cumulative net P&L of the one-month runs on 4h bars, in bp of A's notional (trades are not "
       "compounded). The direct labels give each line's final total."),
    code("fig, axes = plt.subplots(1, 2, figsize=(14, 4), sharey=True)\n"
         "for ax, (a, b) in zip(axes, PAIRS):\n    for hedge in HEDGES:\n"
         "        tr = runs[(a, b, '4h', '1M', hedge)]['trades']\n        cum = 1e4 * tr['net'].cumsum()\n"
         "        ax.plot(tr['exit_time'], cum, lw=1.4, color=COL[hedge], label=hedge)\n"
         "        ax.annotate(f'{hedge} {cum.iat[-1]:+.0f}', (tr['exit_time'].iat[-1], cum.iat[-1]), fontsize=8,\n"
         "                    color='#222', xytext=(4, 0), textcoords='offset points', va='center')\n"
         "    ax.axhline(0, color='#888', lw=0.8)\n    ax.grid(alpha=0.25)\n"
         "    ax.set_title(f'{a}/{b}, 4h bars, one-month horizon', fontsize=10)\n"
         "axes[0].set_ylabel('cumulative net bp')\naxes[0].legend(frameon=False, fontsize=9)\nfig.tight_layout()\nplt.show()"),
    md("## 5. Episode charts at the one-week horizon (4h bars, Kalman hedge)\n\n"
       "The same three-panel charts as directive 1 (prices, spread z-score, correlation), now with one-week "
       "windows. This is the longest horizon that still has enough episodes to show: 35 for AUDUSD/USDCAD "
       "and 23 for EURUSD/USDCHF. Each chart shows 3 horizons (90 bars) of context on each side."),
]

for a, b in (("AUDUSD", "USDCAD"), ("EURUSD", "USDCHF")):
    cells.append(code(f"r = runs[('{a}', '{b}', '4h', '1w', 'kalman')]\n"
                      f"fig = p.episode_figure(r['d'], r['ind'], r['trades'], r['eps'], '{a}', '{b}', '4h',\n"
                      "                       context=3 * r['p'].z_window, scale_window=r['p'].beta_window,\n"
                      "                       label=', 1w Kalman')\nplt.show()"))

cells += [
    md("## Findings\n\n"
       "Numbers are from this run. This is exploratory and in-sample, on data already used in directive 1, "
       "after searching 48 combinations.\n\n"
       "**1. The Kalman hedge ratio is smoother, but not always better signed.** Over one horizon it moves "
       "about 3 to 12 times less than the rolling regression. On AUDUSD/USDCAD it never has the wrong sign; "
       "the regression has the wrong sign 2.5-5% of the time. On EURUSD/USDCHF it is mixed: better at one "
       "month (1.0% vs 4.6% wrong sign), worse at one week (6.9% vs 3.4%).\n\n"
       "**2. Longer windows remove the episodes this study is about.** Correlation measured over a week or a "
       "month rarely falls to 0.3. There are 0-10 episodes at those horizons, except 4h at one week (35 and "
       "23). In the runs with 20 or more episodes, the gap still closes in only about half of them (0.35 to "
       "0.60 after one horizon). So the main conclusion of directive 1 stands: regaining correlation does not "
       "bring the prices back together.\n\n"
       "**3. One-day windows lose on every timeframe, with either hedge.** Net -0.7 to -1.7 bp per trade, "
       "t of -1.3 to -5.8. The bid/ask spread is larger than the moves the strategy captures.\n\n"
       "**4. One lead: AUDUSD/USDCAD, one-month windows, Kalman hedge.** It is positive on all five "
       "timeframes (+6.5 to +17 bp net per trade, about 15-50 trades a year). On 1h and 4h it is positive in "
       "both halves of the sample, stays positive (about +6 bp) without its 5 best trades, and has 8-9 "
       "positive years out of 12. The regression hedge on the same windows is around zero or negative, so the "
       "smoother hedge is what makes the difference. EURUSD/USDCHF at one month is mildly positive with "
       "either hedge (+0.1 to +9.6 bp), but that depends on a few large trades: without its 5 best trades it "
       "goes to about zero or below.\n\n"
       "**5. Note what the lead is.** At a one-month horizon, the correlation regimes hardly ever change. So "
       "this is no longer the correlated -> decorrelated -> correlated trade that directive 1 asked about. "
       "It is a slow spread mean-reversion trade on a smoothly hedged pair.\n\n"
       "**Limits.** In-sample, with 48 combinations searched (about 2 or 3 would pass |t| > 2 by chance), "
       "and the five 'positive' timeframes share the same history. Swaps are not included, and they matter "
       "more for trades held for weeks. Costs are the bid/ask spread only.\n\n"
       "**Suggested next step.** A pre-registered test of the lead, fixed before looking at new data: "
       "AUDUSD/USDCAD with a one-month horizon and the Kalman hedge, with the rules above and swaps added. "
       "Two possible confirmation sets: pairs not used here (for example NZDUSD/USDCAD and EURUSD/GBPUSD), "
       "or data after September 2026 as it arrives."),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3",
                                                                "language": "python"}})
nbf.write(nb, HERE / "research-2-kalman-horizons.ipynb")
print("wrote", HERE / "research-2-kalman-horizons.ipynb")
