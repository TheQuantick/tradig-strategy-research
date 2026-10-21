"""Builds notebooks/research.ipynb, the results notebook of directive-1-research.md.

The notebook computes everything from data/raw with research/statarb.py. Build and execute:

    python notebooks/build_research.py
    jupyter nbconvert --to notebook --execute --inplace notebooks/research.ipynb
"""

from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

cells = [
    md("# Statistical arbitrage between FX pairs: correlated, decorrelated, correlated again\n\n"
       "**Goal** (`directive-1-research.md`): show on charts how prices behave when two currency pairs are "
       "correlated, lose that correlation, and then regain it, and what a spread trade looks like through that "
       "sequence. The reference is `docs/FOREX Statistical Arbitrage Trading.md`.\n\n"
       "**Steps**\n\n"
       "1. Find the pairs that meet both the correlation and the cointegration conditions.\n"
       "2. For each selected pair and timeframe, draw cases of the correlated -> decorrelated -> correlated "
       "sequence side by side: a price chart, with the correlation indicator below it.\n"
       "3. Draw on the same charts the trades the reference rules would have taken.\n\n"
       "This is an exploratory, illustrative study. Nothing here is a pre-registered test, and the trade "
       "statistics are descriptive, not a verdict on the strategy.\n\n"
       "**Data**: `data/raw`, Dukascopy bid and ask bars, Sept 2014 to Sept 2026 (daily from Jan 2014). "
       "Seven instruments: AUDUSD, NZDUSD, EURUSD, USDJPY, USDCAD, USDCHF, GBPUSD. Five timeframes: 5m, 15m, "
       "1h, 4h, 1d. Prices are the mid, (bid + ask) / 2, except trade fills, which use bid and ask."),
    code("import sys\nfrom pathlib import Path\n\n"
         "ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()\n"
         "sys.path.insert(0, str(ROOT))\n\n"
         "import matplotlib.pyplot as plt\nimport numpy as np\nimport pandas as pd\n\n"
         "from research import statarb as s, plots as p\n\n"
         "pd.set_option('display.width', 200)\nplt.rcParams['figure.dpi'] = 90\n"
         "OUT = ROOT / 'outputs'\nOUT.mkdir(exist_ok=True)"),
    md("## Definitions and parameters\n\n"
       "The same parameters are used on every timeframe, so a window of 50 bars is about 4 hours on 5m and "
       "about 10 weeks on daily bars.\n\n"
       "- **Correlation** (the indicator below each price chart): the rolling correlation of bar log returns "
       "over 50 bars. Before correlating, each return is capped at 4 times the standard deviation of the 50 "
       "returns before it, so one spike bar cannot drive the indicator on its own. For negatively correlated "
       "pairs (for example EURUSD and USDCHF) the sign is flipped, so +1 always means \"moving together the "
       "usual way\".\n"
       "- **Regimes**: *correlated* once the correlation reaches 0.7 or more; *decorrelated* once it falls to "
       "0.3 or less. Between the two thresholds the previous regime carries on (hysteresis), so the regime "
       "does not flicker around one level.\n"
       "- **Episode**: a correlated phase of at least 50 bars, then a decorrelated phase of at least 10 bars, "
       "then a correlated phase of at least 50 bars.\n"
       "- **Cointegration** (Engle-Granger test): regress log A on log B, then test whether the residual "
       "keeps returning to its mean (an ADF test, with 1 lagged difference). The test passes at the 5% level "
       "when the t-statistic is below the MacKinnon (2010) critical value (about -3.34). The numpy code here "
       "matches `statsmodels.coint` to 1e-9 (see `tests/`).\n"
       "- **Hedge ratio (beta)**: slope of log A on log B over the previous 500 bars.\n"
       "- **Spread z-score**: spread = log A - beta x log B. Its mean and standard deviation come from the "
       "previous 60 bars. z = (spread - mean) / standard deviation. All indicators at bar t use bars up to t "
       "only. The z-score uses beta, mean and standard deviation fitted on the bars before t.\n\n"
       "**Trade rules** (from the reference document), in order of a trade's life:\n\n"
       "1. Signal at a bar close: 2 <= z < 3.5 means sell the spread (sell A, buy beta units of B); "
       "-3.5 < z <= -2 means buy the spread. No trade opens at |z| >= 3.5, since it would start past its "
       "own stop. A negative beta means both legs are on the same side.\n"
       "2. Fill at the next bar's open, buys at the ask, sells at the bid. Beta, mean and standard deviation "
       "are frozen at the signal bar.\n"
       "3. Exit when the frozen z-score crosses 0 (target), reaches 3.5 against the position (stop), or "
       "after 200 bars (time). The exit fills at the next bar's open.\n"
       "4. P&L is the log return of the two legs, in basis points (bp, 0.01%) of A's notional. *Gross* uses "
       "mid opens; *net* uses the bid/ask fills. Swaps and commissions are not included."),
    code("params = {k: getattr(s, k) for k in ['CORR_WINDOW', 'RET_CAP', 'RHO_HIGH', 'RHO_LOW', 'MIN_HIGH_BARS',\n"
         "          'MIN_LOW_BARS', 'BETA_WINDOW', 'Z_WINDOW', 'Z_ENTRY', 'Z_EXIT', 'Z_STOP', 'MAX_HOLD_BARS',\n"
         "          'COINT_WINDOW', 'COINT_STEP', 'ADF_LAGS']}\npd.Series(params, name='value').to_frame()"),
    md("## Step 1. Which pairs are correlated and cointegrated?\n\n"
       "All 21 combinations of the seven instruments, on each timeframe:\n\n"
       "- `corr`: correlation of bar log returns over the full sample. It is sensitive to a few huge bars. "
       "For example, the Swiss franc shock of 15 Jan 2015 pulls EURUSD/USDCHF down to about -0.6.\n"
       "- `rho_median`: the median of the sign-adjusted 50-bar rolling correlation. It is robust to those "
       "bars and is what the regimes use.\n"
       "- `share_correlated`: the share of bars where the rolling correlation is 0.7 or more.\n"
       "- `eg_full_t`, `eg_full_coint`: Engle-Granger on the full 12-year sample.\n"
       "- `coint_share`: the share of rolling 500-bar windows (one every 250 bars) where Engle-Granger passes "
       "at 5%. If there were no cointegration at all, about 5% of windows would still pass by chance."),
    code("screen = pd.concat([s.screen(tf) for tf in s.TIMEFRAMES], ignore_index=True)\n"
         "screen['pair'] = screen['a'] + '/' + screen['b']\n"
         "screen.to_csv(OUT / 'screen.csv', index=False)\n"
         "def grid(col):\n"
         "    return screen.pivot(index='pair', columns='tf', values=col)[list(s.TIMEFRAMES)]\n"
         "print('Median rolling correlation (sign-adjusted)')\n"
         "display(grid('rho_median').round(2).sort_values('1h', ascending=False))\n"
         "print('Full-sample Engle-Granger t-statistic (passes at 5% below about -3.34)')\n"
         "display(grid('eg_full_t').round(2))\n"
         "print('Share of rolling 500-bar windows that pass Engle-Granger at 5% (chance level is 5%)')\n"
         "display(grid('coint_share').round(3))"),
    md("### Selection rule\n\n"
       "A pair is selected when both conditions hold:\n\n"
       "- **Correlation**: the median rolling correlation is 0.6 or more on all five timeframes.\n"
       "- **Cointegration**: the full-sample Engle-Granger test passes at 5% on at least 3 of the 5 "
       "timeframes.\n\n"
       "The rolling-window share is reported, but it is not used to select. It stays close to the 5% chance "
       "level for almost every pair, so it cannot tell pairs apart. The thresholds 0.6 and 3 of 5 are "
       "judgement calls for an illustrative study, fixed before the results were seen. With 21 x 5 tests, some "
       "passes are expected by chance."),
    code("agg = screen.groupby('pair').agg(rho_median_min=('rho_median', 'min'),\n"
         "                                  eg_pass_tfs=('eg_full_coint', 'sum'),\n"
         "                                  coint_share_mean=('coint_share', 'mean'))\n"
         "agg['correlated'] = agg['rho_median_min'] >= 0.6\n"
         "agg['cointegrated'] = agg['eg_pass_tfs'] >= 3\n"
         "agg['selected'] = agg['correlated'] & agg['cointegrated']\n"
         "display(agg.sort_values(['selected', 'rho_median_min'], ascending=False).round(3))\n"
         "SELECTED = [tuple(x.split('/')) for x in agg.index[agg['selected']]]\n"
         "# The chart cells below are built for this selection; rebuild them if it changes.\n"
         "assert sorted(SELECTED) == [('AUDUSD', 'USDCAD'), ('EURUSD', 'USDCHF')], SELECTED\n"
         "SELECTED"),
    md("**Selected: AUDUSD/USDCAD and EURUSD/USDCHF.** Two near misses are worth naming:\n\n"
       "- NZDUSD/USDCAD passes the full-sample cointegration test on all 5 timeframes, but its median "
       "correlation on 5m is 0.593, just under 0.6.\n"
       "- AUDUSD/NZDUSD is the most correlated pair (median about 0.80 to 0.84), but cointegration passes on "
       "only 1 timeframe. Moving together bar by bar does not mean the price levels are anchored to each "
       "other."),
    md("## Step 2 and 3. Correlated -> decorrelated -> correlated, with the trades\n\n"
       "For each selected pair and timeframe, two episodes are shown side by side:\n\n"
       "- **deepest**: the episode whose correlation fell lowest;\n"
       "- **typical**: the episode whose decorrelated phase length is closest to the median length.\n\n"
       "Both must have at least one trade entry in view, when such an episode exists. They are picked before "
       "looking at any trade result, so the choice does not favour winners. Daily bars have only one or two "
       "episodes in 12 years.\n\n"
       "**How to read a chart** (top to bottom):\n\n"
       "1. *Prices*: A and B as % change from the first bar shown. For display only, B is flipped when the "
       "pair is negatively correlated, and scaled to A's volatility, so the two lines overlap while the pair "
       "is correlated. The title gives the hedge ratio the trades actually used. Triangles are entries (up = "
       "buy the spread, down = sell it), crosses are exits, green = net win, red = net loss. When at most six "
       "trades are in view, each exit shows its net P&L in bp.\n"
       "2. *Spread z-score* with the entry (+-2, dashed), exit (0) and stop (+-3.5, dotted) levels; the "
       "time each trade was open is shaded green or red.\n"
       "3. *Correlation*, sign-adjusted, with the 0.7 (green) and 0.3 (red) thresholds.\n\n"
       "The red band in every panel is the decorrelated phase. The x axis counts bars, so weekends take no "
       "space."),
    code("results = {}\nfor a, b in SELECTED:\n    for tf in s.TIMEFRAMES:\n"
         "        d = s.load_pair(a, b, tf)\n        ind = s.indicators(d)\n"
         "        eps = s.find_episodes(ind['rho_adj'])\n"
         "        trades = s.trades_frame(s.simulate(d, ind), d.index)\n"
         "        results[(a, b, tf)] = dict(d=d, ind=ind, eps=eps, trades=trades)\n"
         "pd.DataFrame([dict(pair=f'{a}/{b}', tf=tf, bars=len(r['d']), episodes=len(r['eps']),\n"
         "                   median_low_bars=np.median([e.low_end - e.low_start + 1 for e in r['eps']]) if r['eps'] else np.nan,\n"
         "                   trades=len(r['trades']))\n"
         "              for (a, b, tf), r in results.items()]).set_index(['pair', 'tf'])"),
]

PAIR_NOTES = {
    ("EURUSD", "USDCHF"): "Before 15 Jan 2015 the Swiss National Bank held EURCHF at a 1.20 floor, so EURUSD and "
                          "USDCHF were near-perfect mirrors (correlation about 1). When the floor was removed, "
                          "USDCHF fell by more than 10% in minutes and the correlation collapsed. On some "
                          "timeframes this is the deepest episode.",
}


def pair_section(a, b):
    out = [md(f"### {a} / {b}" + (f"\n\n{PAIR_NOTES[(a, b)]}" if (a, b) in PAIR_NOTES else ""))]
    for tf in ("5m", "15m", "1h", "4h", "1d"):
        out.append(code(f"r = results[('{a}', '{b}', '{tf}')]\n"
                        f"fig = p.episode_figure(r['d'], r['ind'], r['trades'], r['eps'], '{a}', '{b}', '{tf}')\n"
                        "plt.show()"))
    return out


# The selected pairs are only known once step 1 runs; the cells below are built for the pairs the
# selection rule picks on this data (checked when the notebook was first executed).
for pair in (("AUDUSD", "USDCAD"), ("EURUSD", "USDCHF")):
    cells += pair_section(*pair)

cells += [
    md("## What happens on average around a break and a recovery\n\n"
       "The charts above are single cases. This section lines up every episode and takes the median at each "
       "bar offset:\n\n"
       "- Left: around the bar where the correlation breaks (start of the decorrelated phase).\n"
       "- Right: around the bar where the correlation comes back (end of the decorrelated phase).\n\n"
       "The top row is the median |z| of the spread: how far the pair is stretched from its recent mean. The "
       "bottom row is the median sign-adjusted correlation. One line per timeframe; `n` is the number of "
       "episodes. Daily bars have too few episodes to read and are left out."),
    code("SPAN = 150\nfor a, b in SELECTED:\n"
         "    fig, axes = plt.subplots(2, 2, figsize=(13, 5.5), sharex=True)\n"
         "    for c, anchor in enumerate(['low_start', 'low_end']):\n"
         "        for tf in ['5m', '15m', '1h', '4h']:\n"
         "            r = results[(a, b, tf)]\n"
         "            es = p.event_study(r['ind'], r['eps'], anchor, SPAN)\n"
         "            if es['n'].isna().all():\n                continue\n"
         "            n = int(es['n'].iat[0])\n"
         "            axes[0, c].plot(es.index, es['abs_z'], lw=1, label=f'{tf} (n={n})')\n"
         "            axes[1, c].plot(es.index, es['rho_adj'], lw=1, label=tf)\n"
         "        for ax in axes[:, c]:\n            ax.axvline(0, color='#888', lw=0.8)\n            ax.grid(alpha=0.25)\n"
         "        axes[0, c].set_title(f\"{a}/{b}: aligned at correlation {'break' if anchor == 'low_start' else 'recovery'}\")\n"
         "        axes[1, c].set_xlabel('bars from anchor')\n"
         "    axes[0, 0].set_ylabel('median |z|')\n    axes[1, 0].set_ylabel('median correlation')\n"
         "    axes[0, 0].legend(fontsize=8, frameon=False)\n    fig.tight_layout()\n    plt.show()"),
    md("## Do prices come back together when correlation returns?\n\n"
       "Correlation measures whether the bar-to-bar moves line up, not whether the price levels come back "
       "together. This table measures the price levels directly. For each episode:\n\n"
       "1. Scale B to A's volatility, as in the price panels, using bars before the break only.\n"
       "2. The *gap* is how far A moved relative to scaled B during the decorrelated phase, in %.\n"
       "3. *reversal_h* is the share of that gap that has closed h bars after the correlation returned: "
       "1 = fully closed, 0 = unchanged, negative = wider.\n\n"
       "`shrunk_h` is the share of episodes where the gap got smaller at all. If prices had no tendency to "
       "come back together, it would be about 50%. With 1,000+ episodes on 5m, the 95% band around 50% "
       "is roughly +-3 percentage points."),
    code("rows = []\nfor (a, b, tf), r in results.items():\n"
         "    dv = s.divergence_reversal(r['ind'], r['eps'])\n"
         "    rows.append(dict(pair=f'{a}/{b}', tf=tf, episodes=len(dv), median_abs_gap_pct=dv['gap_pct'].abs().median(),\n"
         "                     median_reversal_50=dv['reversal_50'].median(), shrunk_50=(dv['reversal_50'] > 0).mean(),\n"
         "                     median_reversal_150=dv['reversal_150'].median(), shrunk_150=(dv['reversal_150'] > 0).mean()))\n"
         "reversal = pd.DataFrame(rows).set_index(['pair', 'tf'])\n"
         "reversal.to_csv(OUT / 'divergence_reversal.csv')\nreversal.round(3)"),
    md("## Trades by regime at the signal bar\n\n"
       "Every trade on the full sample, split by the correlation regime at the signal bar. This shows "
       "whether a spread stretch that happens while the pair is decorrelated behaves differently from one "
       "that happens while it is correlated. `win_rate`, `gross_bp` and `net_bp` are per trade; "
       "`stop_share` is the share of trades closed by the 3.5 stop. A 'none' regime means the correlation "
       "had not yet touched either threshold."),
    code("rows = []\nfor (a, b, tf), r in results.items():\n"
         "    t = r['trades']\n    if t.empty:\n        continue\n"
         "    reg = s.regimes(r['ind']['rho_adj']).to_numpy()[t['signal']]\n"
         "    t = t.assign(regime=np.where(np.isnan(reg), 'none', np.where(reg == 1, 'correlated', 'decorrelated')))\n"
         "    for g, x in t.groupby('regime'):\n"
         "        rows.append(dict(pair=f'{a}/{b}', tf=tf, regime=g, trades=len(x), win_rate=(x['net'] > 0).mean(),\n"
         "                         gross_bp=1e4 * x['gross'].mean(), net_bp=1e4 * x['net'].mean(),\n"
         "                         stop_share=(x['reason'] == 'stop').mean(), median_bars=x['bars'].median()))\n"
         "by_regime = pd.DataFrame(rows).set_index(['pair', 'tf', 'regime'])\n"
         "by_regime.to_csv(OUT / 'trades_by_regime.csv')\n"
         "tf_order = {tf: i for i, tf in enumerate(s.TIMEFRAMES)}\n"
         "by_regime.sort_index(level=[0, 1], key=lambda i: i.map(tf_order) if i.name == 'tf' else i).round(3)"),
    code("tot = pd.concat([r['trades'].assign(pair=f'{a}/{b}', tf=tf) for (a, b, tf), r in results.items()])\n"
         "summary = tot.groupby(['pair', 'tf'], sort=False).agg(trades=('net', 'size'),\n"
         "    win_rate=('net', lambda x: (x > 0).mean()), gross_bp=('gross', lambda x: 1e4 * x.mean()),\n"
         "    net_bp=('net', lambda x: 1e4 * x.mean()), stop_share=('reason', lambda x: (x == 'stop').mean()))\n"
         "summary.round(3)"),
    md("## Findings\n\n"
       "Numbers are from this run, on the full 2014-2026 sample. This is exploratory and in-sample, with "
       "fixed parameters that were not tuned.\n\n"
       "**1. Few pairs meet both conditions, and cointegration is weak.** Only AUDUSD/USDCAD and "
       "EURUSD/USDCHF pass the selection rule. On rolling 500-bar windows, cointegration passes in "
       "about 7-11% of windows for AUDUSD/USDCAD and 8-18% for EURUSD/USDCHF. Chance alone gives 5%. "
       "So the long-run anchor these pairs are traded on is rarely visible over a few hundred bars.\n\n"
       "**2. Correlated -> decorrelated -> correlated is common intraday and rare on daily bars.** There "
       "are about 1,000-1,400 episodes on 5m, 190-270 on 15m, 33-67 on 1h, 11-12 on 4h and only 1-2 on daily. "
       "A typical decorrelated phase lasts 55-100 bars, about one correlation window. The average picture "
       "is a V: correlation falls over about 50 bars and recovers over about 50 bars. Part of that shape is "
       "the window itself: a burst of unrelated moves pulls the 50-bar correlation down until those bars "
       "roll out of the window.\n\n"
       "**3. When correlation breaks, the prices drift apart. When it comes back, the gap usually stays.** "
       "The two lines move together again, but from a new relative level. The gap closes in about half "
       "the episodes (48-54% on 5m and 15m, with hundreds to thousands of episodes), and the median share "
       "closed is close to 0. That is what you would expect if there were no pull back to the old level. "
       "The Swiss franc shock of January 2015 is the extreme case: the gap never closed. The 4h and daily "
       "rows have too few episodes to say anything either way.\n\n"
       "**4. The spread z-score does not flag the break.** The median |z| stays around 1 to 1.3 before, "
       "during and after the break. The z-score's 60-bar standard deviation widens along with the moves, "
       "so the spread does not look unusually stretched.\n\n"
       "**5. What the trades look like.** Across both pairs and all timeframes, about two thirds of trades "
       "(65-70%) end at the 3.5 stop and the win rate is about 30-35%. Gross P&L per trade is close to zero "
       "on 5m, 15m and 1h (0.0 to +2.0 bp). After paying bid/ask it is negative (-0.7 to -2.5 bp). On 4h and "
       "daily the averages are mixed (-1.2 to +11.0 bp net), from 79-523 trades, and no significance test "
       "was run. Trades signalled while the pair is decorrelated are not better than those signalled while "
       "it is correlated. On 4h they are worse (-7.0 and -11.6 bp net), but from only 61 and 17 trades.\n\n"
       "**6. The hedge ratio is unstable.** Even over 500 bars, the regression hedge ratio can change sign "
       "in a decorrelated phase. Examples: +0.67 on AUDUSD/USDCAD 4h, and +0.04 on EURUSD/USDCHF 1h after "
       "the franc shock. A trade on that spread is then no longer hedged. It holds both legs in the same "
       "direction of USD risk instead of offsetting it.\n\n"
       "**Limits.** Swaps and commissions are not included; only the bid/ask spread is. Every timeframe uses "
       "the same windows in bars, so they cover very different spans of time. The selection thresholds are "
       "judgement calls, and 105 cointegration tests were run without a multiple-testing correction."),
]

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3",
                                                                "language": "python"}})
nbf.write(nb, HERE / "research.ipynb")
print("wrote", HERE / "research.ipynb")
