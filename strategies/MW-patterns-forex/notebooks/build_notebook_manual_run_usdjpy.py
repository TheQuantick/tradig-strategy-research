"""Builds `manual_run_usdjpy.ipynb` via nbformat: performance of the manual JForex runs on USDJPY.

It reads the tables written by `analysis/manual_run_usdjpy.py` (outputs/manual-run/analysis-usdjpy), building them
first if they are missing, and the 15-minute USDJPY bars in data/bars for the time-of-day analysis.

Regenerate and execute (from the strategy root, `strategies/MW-patterns-forex`):

    uv run python -m analysis.manual_run_usdjpy
    uv run python notebooks/build_notebook_manual_run_usdjpy.py
    uv run python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=1200 notebooks/manual_run_usdjpy.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("manual_run_usdjpy.ipynb")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# USDJPY: performance of the manual JForex runs

**What this is.** A post-freeze look at thirteen JForex tester runs on USDJPY, 2015-09-01 to 2026-09-22. It is not
part of the S1 or S2 verdicts, and nothing here changes the S2 NO-GO. The written summary is
`docs/findings-manual-run-usdjpy.md`.

**The models.** All of them share one trend rule: a 20/50 moving-average crossover on bid closes, entry at the next
bar's open, a fixed stop at 3 × ATR(14) (ATR, the average true range, is how much price normally moves per bar),
and an exit at the opposite crossover or the stop.
* **S2-0** takes every crossover.
* **S2-A, "confirm"**, takes a crossover only if an M/W pattern breakout pointed the same way in the last 20 bars.
* **S2-B, "veto"**, skips a crossover if the latest breakout in that window pointed the other way.
* **Native S2-0** is S2-0 rebuilt from JForex's own candles and indicators only. It checks that the S2 code does
  not use future prices.

**Timeframes.** 15m, 1h and 4h for all of them, plus a 5m native run, which blew up (section 2).

**How the money is counted.**
* Each trade is 100,000 USD. Returns are in % of that notional, summed over trades. The test account was 50,000 USD.
* Net P&L is the tester's own profit per order (price move and swaps) minus commission. It reconciles with the
  HTML reports to within 0.48 USD per trade.
* The tester charges *today's* swap rates in every year. Columns marked "hist." re-price swaps with the project's
  historical swap table instead.
* Sharpe and drawdown use a daily series: each trade is marked to market at the 17:00 New York close.
* **Buy-and-hold** is long 100,000 USD of USDJPY over the same window, with commission and historical swaps.
""")

code("""
import os
import sys
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import TwoSlopeNorm
from statistics import NormalDist

ROOT = Path.cwd() if (Path.cwd() / "outputs").exists() else Path.cwd().parent
os.chdir(ROOT)
sys.path[:0] = [str(ROOT), str(ROOT / "notebooks")]

from plots import BASELINE, GRID, INK, INK_2, LOSS, MUTED, PNL_CMAP, SLOT, SURFACE
from engine.bars import filter_15m, load_15m
from engine.costs import SwapTable
from engine.swaps import pip_size
from analysis.manual_run_usdjpy import OUT, bar_pnl, main as build_tables

if not (OUT / "summary.csv").exists():
    build_tables()

summary = pd.read_csv(OUT / "summary.csv")
summary["name"] = summary["version"] + " " + summary["tf"]
daily = pd.read_csv(OUT / "daily.csv", index_col=0, parse_dates=True)
trades = {f"{v} {tf}": pd.read_csv(OUT / f"trades_{v}_{tf}.csv") for v, tf in zip(summary["version"], summary["tf"])}

TFS = ["15m", "1h", "4h"]
MODELS = ["S2-0", "S2-A", "S2-B", "S0-native"]
LABEL = {"S2-0": "S2-0", "S2-A": "S2-A (confirm)", "S2-B": "S2-B (veto)", "S0-native": "Native S2-0"}
COLOR = {"S2-0": SLOT[0], "S2-A": SLOT[1], "S2-B": SLOT[2], "S0-native": INK_2}
STYLE = {"S2-0": "-", "S2-A": "-", "S2-B": "-", "S0-native": ":"}
BH = daily["buy_and_hold"]
SPLIT = pd.Timestamp("2021-03-01")  # the two halves used for stability checks
pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 40)
print(f"{len(summary)} runs, daily series {daily.index[0].date()} to {daily.index[-1].date()}")
""")

# ---------------------------------------------------------------- 1. metrics
md("""
## 1. Metrics

One row per run. The 5m run is listed but is not a valid result (section 2).
* **Net** and **Net hist.**: total net P&L with the tester's swaps, and with historical swaps.
* **Mean/trade** and **t**: the average net trade and its t-statistic (mean ÷ standard error).
* **Sharpe**: from the daily series, annualised.
* **Max DD**: the largest fall of cumulative P&L from a peak, in % of notional.
* **Exposure**: the share of trading days with an open position.
* **B&H same exp.**: buy-and-hold scaled to that exposure, the fair benchmark for the run.
* **p dir.**: shuffles which trades are long and which short (keeping the counts) and asks how often that makes at
  least as much from the price moves. Low means the rule picked directions better than chance.
""")

code("""
order = {f"{m} {tf}": i for i, (tf, m) in enumerate([(tf, m) for tf in TFS + ["5m"] for m in MODELS])}
t = summary.assign(o=summary["name"].map(order)).sort_values("o")
metrics = pd.DataFrame({
    "Trades": t["trades"], "Net %": t["net_pct"], "Net hist. %": t["net_hist_pct"],
    "Mean/trade %": t["mean_trade_pct"], "t": t["t_stat"], "Win rate": t["win_rate"],
    "Profit factor": t["profit_factor"], "Sharpe": t["sharpe"], "Max DD %": t["max_dd_pct"],
    "Exposure": t["time_in_market"], "B&H same exp. %": t["bh_same_exposure_pct"],
    "Longs net %": t["long_net_hist_pct"], "Shorts net %": t["short_net_hist_pct"],
    "Avg hold (days)": t["avg_hold_days"], "Stop exits": t["stop_share"], "p dir.": t["p_dir_shuffle"],
}).set_index(t["name"].to_numpy())
bh_row = pd.DataFrame({"Net %": [100 * BH.sum()], "Net hist. %": [100 * BH.sum()],
                       "Sharpe": [BH.mean() / BH.std() * np.sqrt(len(BH) / ((BH.index[-1] - BH.index[0]).days / 365.25))],
                       "Max DD %": [100 * (BH.cumsum() - BH.cumsum().cummax()).min()], "Exposure": [1.0]},
                      index=["Buy-and-hold"])
metrics = pd.concat([metrics, bh_row])
fmt = {c: "{:.1f}" for c in ["Net %", "Net hist. %", "Max DD %", "B&H same exp. %", "Longs net %", "Shorts net %",
                             "Avg hold (days)"]}
fmt.update({"Mean/trade %": "{:.3f}", "t": "{:.2f}", "Sharpe": "{:.2f}", "Profit factor": "{:.2f}",
            "Win rate": "{:.0%}", "Exposure": "{:.0%}", "Stop exits": "{:.0%}", "p dir.": "{:.3f}", "Trades": "{:.0f}"})
(metrics.style.format(fmt, na_rep="")
 .background_gradient(cmap=PNL_CMAP, subset=["Net %", "Sharpe"], vmin=-0.6, vmax=0.6, gmap=metrics["Sharpe"].clip(-0.6, 0.6))
 .set_properties(**{"font-size": "9pt"}))
""")

md("""
**Reading the table.**
* **Only 1h and 15m make money.** S2-0 and S2-B on 1h make +36% to +40%; on 15m +24% to +31%. Every 4h run loses
  except S2-A, which makes about +1%.
* **No run beats buy-and-hold** (+45.3%, Sharpe 0.44) on net P&L. S2-0 1h comes closest: +37.4%, Sharpe 0.41, with a
  smaller drawdown (−17.9% against −21.4%).
* **S2-A 1h has the best Sharpe** (0.55), with 154 trades and only 16% exposure. Section 4 shows why that number is
  fragile.
* **All the profit is on the long side.** Shorts lose on every timeframe for S2-0 and S2-B.
* **On 15m, commission is the problem.** About 550 trades a year at 3.6 USD each cost −22% of notional, 40% of the
  price gain.
""")

# ---------------------------------------------------------------- 2. curves
md("""
## 2. P&L curves

Cumulative net P&L in % of notional, marked to market daily, one panel per timeframe. The dashed grey line is
buy-and-hold USDJPY, the benchmark every model has to beat.
""")

code("""
fig, axes = plt.subplots(3, 1, figsize=(11, 11), sharex=True)
for ax, tf in zip(axes, TFS):
    ax.plot(BH.index, 100 * BH.cumsum(), color=MUTED, lw=1.6, ls="--", label=f"Buy-and-hold ({100 * BH.sum():+.1f}%)")
    for m in MODELS:
        s = daily[f"{m}_{tf}"]
        ax.plot(s.index, 100 * s.cumsum(), color=COLOR[m], ls=STYLE[m], lw=1.8 if m != "S0-native" else 1.4,
                label=f"{LABEL[m]} ({100 * s.sum():+.1f}%)")
    ax.axhline(0, color=BASELINE, lw=1)
    ax.axvline(SPLIT, color=GRID, lw=1)
    ax.set_title(f"{tf}", loc="left", fontweight="bold")
    ax.set_ylabel("cumulative net, % of notional")
    ax.legend(loc="upper left", fontsize=8, ncol=3)
axes[-1].xaxis.set_major_locator(mdates.YearLocator())
axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
fig.suptitle("USDJPY, cumulative net P&L per model and timeframe (JForex tester, 2015-09 to 2026-09)", x=0.01, ha="left")
fig.tight_layout()
""")

md("""
* **1h:** S2-0, S2-B and the native S2-0 move almost together. They were flat from 2015 to early 2021, while
  buy-and-hold lost, and then rode the 2021-2024 yen sell-off.
* **S2-A 1h** made most of its money by 2021 and has been mostly flat since.
* **15m** depends heavily on 2016.
* **4h** drifts down for most of the decade.
* **Native S2-0 against S2-0 on 4h.** They differ because the bars are cut differently: JForex 4h candles start at
  00:00 GMT, the study's at 17:00 New York. The same rule gives −21.8% and −11.7%, so the 4h result depends on
  where the bars start.
""")

code("""
fig, axes = plt.subplots(3, 1, figsize=(11, 7.5), sharex=True)
for ax, tf in zip(axes, TFS):
    c = BH.cumsum()
    ax.fill_between(c.index, 100 * (c - c.cummax()), 0, color=GRID, label="Buy-and-hold")
    for m in ["S2-0", "S2-A"]:
        c = daily[f"{m}_{tf}"].cumsum()
        ax.plot(c.index, 100 * (c - c.cummax()), color=COLOR[m], lw=1.4, label=LABEL[m])
    ax.set_title(f"{tf}, drawdown from the previous peak", loc="left")
    ax.set_ylabel("% of notional")
    ax.legend(loc="lower left", fontsize=8, ncol=3)
axes[-1].xaxis.set_major_locator(mdates.YearLocator())
axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
fig.tight_layout()
""")

md("""
**The 5m native run is not a valid result.** It lost about 49,000 USD by October 2018, nearly the whole
50,000 USD account. After 2018-05-18 the tester rejected 13,884 orders with "No margin available", so the curve
below stops there. On 5m, commission alone (−25.6%) is larger than any edge the rule has.
""")

code("""
s = daily["S0-native_5m"]
s = s[s.index <= "2018-10-31"]
fig, ax = plt.subplots(figsize=(11, 2.6))
ax.plot(s.index, 100 * s.cumsum(), color=LOSS, lw=1.6, label=f"Native S2-0 5m ({100 * s.sum():+.1f}%)")
ax.axhline(-50, color=INK_2, lw=1, ls="--")
ax.text(s.index[5], -47, "account (50,000 USD) exhausted", fontsize=8, color=INK_2)
ax.set_ylabel("% of notional")
ax.legend(loc="lower left")
fig.tight_layout()
""")

# ---------------------------------------------------------------- 3. where the money comes from
md("""
## 3. Where the money comes from

**Costs.** Each bar splits a run's result into the price move, commission and swaps (historical); the dot is the
net. **Longs and shorts.** The second chart shows the net of each side.
""")

code("""
names = [f"{m} {tf}" for tf in TFS for m in MODELS]
s = summary.set_index("name").loc[names]
y = np.arange(len(names))[::-1]
fig, (a, b) = plt.subplots(1, 2, figsize=(12, 6.5), sharey=True)
pos_left = np.zeros(len(names)); neg_left = np.zeros(len(names))
for col, label, color in (("price_pct", "price move", SLOT[0]), ("commission_pct", "commission", MUTED),
                          ("swap_model_pct", "swaps (hist.)", SLOT[1])):
    v = s[col].to_numpy()
    left = np.where(v >= 0, pos_left, neg_left)
    a.barh(y, v, left=left, color=color, height=0.6, label=label)
    pos_left += np.where(v >= 0, v, 0); neg_left += np.where(v < 0, v, 0)
a.scatter(s["net_hist_pct"], y, color=INK, zorder=3, s=18, label="net")
a.axvline(0, color=INK_2, lw=1)
a.set_yticks(y, [n.replace("S0-native", "Native") for n in names])
a.set_xlabel("% of notional")
a.set_title("Price, costs and net", loc="left")
a.legend(fontsize=8, loc="lower right")
h = 0.38
b.barh(y + h / 2, s["long_net_hist_pct"], height=h, color=SLOT[0], label="longs")
b.barh(y - h / 2, s["short_net_hist_pct"], height=h, color=LOSS, label="shorts")
b.axvline(0, color=INK_2, lw=1)
b.set_xlabel("% of notional, net with historical swaps")
b.set_title("Longs and shorts", loc="left")
b.legend(fontsize=8, loc="lower right")
fig.tight_layout()
""")

md("""
* **Longs carry every profitable run.** On S2-0 1h, longs made +53.7% and shorts −16.7%.
* **The shorts' problem is mostly cost.** On price alone they roughly break even (−3.0% on 1h, +15.1% on 15m). The
  negative carry of a short USDJPY and the commission then sink them.
* **Swaps nearly cancel.** Longs earn about +9.7% and shorts pay about −11%.
* **Swap rates matter.** The tester's current-rate swaps flatter the longs by 3 to 4 points and hurt the shorts by
  as much. Net, the difference is at most 1.1 points.
""")

# ---------------------------------------------------------------- 4. stability
md("""
## 4. Stability: years and the two halves

A result that comes from one regime is not a result about the rule. The heatmap shows net P&L per calendar year
(marked to market). The table splits the sample at 2021-03-01. The first half (2015-09 to 2021-02) is a flat or
falling USDJPY; the second (2021-03 to 2026-09) is the yen sell-off.
""")

code("""
cols = [f"{m}_{tf}" for tf in TFS for m in MODELS] + ["buy_and_hold"]
yr = daily[cols].groupby(daily.index.year).sum().T * 100
yr.index = [c.replace("_", " ").replace("S0-native", "Native").replace("buy and hold", "Buy-and-hold") for c in yr.index]
fig, ax = plt.subplots(figsize=(11, 6))
lim = np.abs(yr.to_numpy()).max()
im = ax.imshow(yr.to_numpy(), cmap=PNL_CMAP, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
ax.set_xticks(range(yr.shape[1]), yr.columns)
ax.set_yticks(range(yr.shape[0]), yr.index)
ax.grid(False)
for i in range(yr.shape[0]):
    for j in range(yr.shape[1]):
        ax.text(j, i, f"{yr.iat[i, j]:+.1f}", ha="center", va="center", fontsize=7, color=INK)
ax.set_title("Net P&L per year, % of notional (2015 from September, 2026 to 22 September)", loc="left")
fig.colorbar(im, ax=ax, shrink=0.8)
fig.tight_layout()
""")

code("""
def sharpe(x):
    return x.mean() / x.std() * np.sqrt(len(x) / ((x.index[-1] - x.index[0]).days / 365.25))

first, second = daily[daily.index < SPLIT], daily[daily.index >= SPLIT]
halves = pd.DataFrame({
    "Net 1st half %": 100 * first[cols].sum(), "Sharpe 1st": first[cols].apply(sharpe),
    "Net 2nd half %": 100 * second[cols].sum(), "Sharpe 2nd": second[cols].apply(sharpe)})
halves.index = yr.index
halves.round(2)
""")

md("""
* **S2-0 1h in the first half: −0.4%,** while buy-and-hold lost −9.1%. In the second half it made +37.8%
  (Sharpe 0.80) against +54.4% (Sharpe 1.00) for buy-and-hold. That is the shape of a trend follower: it sidesteps
  part of a bad period and catches about 70% of a strong one. It still ends behind holding the pair.
* **S2-A 1h has decayed.** It made +18.1% (Sharpe 0.93) in the first half and +2.9% (Sharpe 0.16) in the second.
  * Against random subsets of the S2-0 trades with the same 88 longs and 66 shorts, its full-period p ≈ 0.029. That
    does not pass the study's Holm threshold of 0.0167.
  * S2-A 1h was NO-GO on the ten other pairs (pooled p_rf 0.537).
* **15m** made +20.3% of its +30.0% in 2016 alone.
* **4h** loses in the first half on every model and is near zero in the second.
""")

# ---------------------------------------------------------------- 5. cross-checks
md("""
## 5. Cross-checks

**JForex against the Python engine.** Same rules, same window. Over 99% of trades enter in the same minute, at the
same fill. The gap on 15m (about 7 points) comes from stop exits: the tester fills a stop tick by tick, with real
slippage around US data releases, while the Python engine fills it at the stop price. That costs about
−0.3 basis points (hundredths of a percent) per stop.

**Native S2-0 against S2-0.** The native strategy matches on 1h and 15m (over 99% same entries). On 4h no entry
matches, because the 4h bars start at different times (section 2).
""")

code("""
display(pd.read_csv(OUT / "jforex_vs_python.csv").round(2))
display(pd.read_csv(OUT / "native_vs_s2_0.csv").round(2))
""")

# ---------------------------------------------------------------- 6. time of day
md("""
## 6. Time of day: do some hours generate most of the losses?

**The hypothesis.** Some time ranges in the day generate most of the losses. If so, the strategy could avoid them.

**How it is measured.** Every trade's P&L is split over the 15-minute bars it was open in. The hours are New York
time, because the FX day ends at 17:00 New York, the rollover, whatever the season.
* **Execution** is what the trade makes or loses in its entry and exit bars. It covers the spread, slippage and that
  bar's move from the fill to the bar's mid price, plus commission and swaps.
* **Holding** is the mark-to-market move in every bar in between. Open positions are marked at the mid price, so a
  spread that widens and narrows again (as at the rollover) does not look like a loss followed by a gain.

**Sessions** (New York time, roughly): Tokyo 19:00-04:00, London 03:00-12:00, New York 08:00-17:00. US data releases
come at 08:30 and 10:00, the London 4 pm fix at 11:00, and the rollover at 17:00.

Runs analysed: S2-0 on 15m, 1h and 4h, and S2-A 1h. P&L uses historical swaps.
""")

code("""
NY = "America/New_York"
raw = filter_15m(load_15m("USDJPY", Path("data"))).reset_index(drop=True)
swaps = SwapTable.from_frame(pd.read_parquet("data/swaps/USDJPY_swaps.parquet"), pip_size("USDJPY"))
HOUR_RUNS = ["S2-0 15m", "S2-0 1h", "S2-0 4h", "S2-A 1h"]
bars = {}
for name in HOUR_RUNS:
    b = bar_pnl(trades[name], raw, swaps)
    b["hour"] = b["time"].dt.tz_convert(NY).dt.hour
    b["day"] = b["time"].dt.tz_convert(NY).dt.normalize()
    b["execution"] = b["fills"] + b["commission"] + b["swap"]
    b["half"] = np.where(b["time"] < SPLIT.tz_localize("UTC"), "1st half", "2nd half")
    bars[name] = b
    assert abs(b["net"].sum() - trades[name]["ret_hist"].sum()) < 1e-9

t_ms = pd.to_datetime(raw["time_ms"], unit="ms", utc=True)
w = (t_ms >= "2015-09-01") & (t_ms < "2026-09-23")
spread_bp = (1e4 * np.log(raw["ask_open"] / raw["bid_open"]))[w].groupby(t_ms[w].dt.tz_convert(NY).dt.hour).median()

def shade(ax):
    for lo, hi, name in ((-0.5, 3.5, "Tokyo"), (18.5, 23.5, "Tokyo"), (3.5, 7.5, "London"), (7.5, 11.5, "London + NY"),
                         (11.5, 16.5, "New York pm")):
        ax.axvspan(lo, hi, color=GRID, alpha=0.35 if "NY" in name or "New" in name else 0.15, lw=0)
    ax.axvline(17, color=MUTED, lw=1, ls=":")

fig, ax = plt.subplots(figsize=(11, 2.6))
ax.bar(spread_bp.index, spread_bp, color=[LOSS if h == 17 else MUTED for h in spread_bp.index])
ax.set_xticks(range(24))
ax.set_xlabel("hour, New York time")
ax.set_ylabel("basis points")
ax.set_title("Median USDJPY spread at the bar open, by hour", loc="left")
fig.tight_layout()
""")

md("""
The spread is flat at about 0.28 basis points from 02:00 to 15:00 New York. At the 17:00 rollover the median jumps
to 1.94, about seven times wider. Any order filled in that bar pays for it.
""")

code("""
fig, axes = plt.subplots(len(HOUR_RUNS), 1, figsize=(11, 12), sharex=True)
for ax, name in zip(axes, HOUR_RUNS):
    g = bars[name].groupby("hour")[["holding", "execution", "net"]].sum().reindex(range(24), fill_value=0) * 100
    shade(ax)
    x = np.arange(24)
    ax.bar(x - 0.2, g["holding"], width=0.4, color=SLOT[0], label="holding")
    ax.bar(x + 0.2, g["execution"], width=0.4, color=MUTED, label="execution (fills, commission, swaps)")
    ax.scatter(x, g["net"], color=INK, zorder=3, s=22, label="net")
    ax.axhline(0, color=INK_2, lw=1)
    ax.set_title(f"{name}: net P&L by hour of day (total {g['net'].sum():+.1f}%)", loc="left")
    ax.set_ylabel("% of notional")
    ax.legend(fontsize=8, ncol=3, loc="lower left")
axes[-1].set_xticks(range(24))
axes[-1].set_xlabel("hour, New York time (shaded: Tokyo, London, London + New York overlap, New York afternoon; dotted: rollover)")
fig.tight_layout()
""")

md("""
**What the bars show.**
* **Execution loses in every hour.** A crossover entry tends to come after a short-term move that partly reverses,
  and a stop exit comes at the worst point of the move.
* **Execution's two biggest losses are mechanical.**
  * 08:00 New York, around the 08:30 US data releases: −38.0% on 15m and −14.6% on 1h. Stops are hit on news
    spikes.
  * 17:00, the rollover: −19.8% on 15m, from the wide spread.
* **Holding earns most in the London morning and the London and New York overlap** (03:00 to 10:00).
* **Holding loses at 11:00 New York on 1h** (−19.7%). That is the hour of the London 4 pm fix, when the trend
  often pauses or reverses.
* **The New York afternoon (13:00 to 17:00) is negative on 15m.**
* **On 4h the pattern is irregular,** as expected with only 387 trades.
""")

md("""
### 6.1 Is the hourly pattern more than noise?

Two checks.
1. **A t-statistic per hour.** Each hour gets one P&L value per day, and the t-statistic is the mean over the
   standard error. With 24 hours tested, Bonferroni puts the 5% two-sided cut-off at |t| > 3.08.
2. **The same profile in both halves.** If an hour truly loses, it should lose in 2015-2021 and again in 2021-2026.
   The correlation between the two halves' hourly profiles measures that.
""")

code("""
crit = NormalDist().inv_cdf(1 - 0.05 / 48)
fig, axes = plt.subplots(len(HOUR_RUNS), 2, figsize=(12, 11), sharex=True, gridspec_kw={"width_ratios": [1, 1]})
rows = []
for (a, b), name in zip(axes, HOUR_RUNS):
    d = bars[name]
    dh = d.pivot_table(index="day", columns="hour", values="net", aggfunc="sum").reindex(columns=range(24)).fillna(0)
    tstat = dh.mean() / dh.std() * np.sqrt(len(dh))
    a.bar(range(24), tstat, color=[LOSS if v < -crit else SLOT[0] if v > crit else MUTED for v in tstat])
    for c in (crit, -crit):
        a.axhline(c, color=INK_2, lw=1, ls="--")
    a.set_title(f"{name}: t-statistic per hour", loc="left")
    hp = d.pivot_table(index="hour", columns="half", values="net", aggfunc="sum").reindex(range(24), fill_value=0) * 100
    r = np.corrcoef(hp["1st half"], hp["2nd half"])[0, 1]
    b.plot(hp.index, hp["1st half"], color=SLOT[0], marker="o", ms=3, label="2015-09 to 2021-02")
    b.plot(hp.index, hp["2nd half"], color=SLOT[1], marker="o", ms=3, label="2021-03 to 2026-09")
    b.axhline(0, color=INK_2, lw=1)
    b.set_title(f"{name}: hourly net in each half (correlation {r:.2f})", loc="left")
    b.legend(fontsize=8)
    both_neg = [h for h in range(24) if hp.at[h, "1st half"] < 0 and hp.at[h, "2nd half"] < 0]
    rows.append({"run": name, "hours past Bonferroni (losing)": [h for h in range(24) if tstat[h] < -crit],
                 "hours past Bonferroni (winning)": [h for h in range(24) if tstat[h] > crit],
                 "split-half correlation": round(r, 2), "hours losing in both halves": both_neg,
                 "their share of all losing-hour P&L": round(hp.loc[both_neg].sum().sum() / hp[hp < 0].sum().sum(), 2)})
for ax in axes[-1]:
    ax.set_xticks(range(24))
    ax.set_xlabel("hour, New York time")
fig.tight_layout()
pd.DataFrame(rows)
""")

md("""
* **On 15m,** 16:00 and 17:00 (the hour before the rollover, and the rollover) lose beyond the Bonferroni
  cut-off, and 19:00 (the Tokyo open) wins. The two halves' profiles correlate at 0.47, so part of the shape
  repeats.
  * Seven hours lose in both halves: 11:00, 13:00, 15:00, 16:00, 17:00, 21:00 and 22:00. Together they account for
    87% of the losing-hour P&L.
* **On 1h,** only 11:00, the London fix, is past the cut-off. It lost about 11.5 points in each half. The
  split-half correlation is 0.40.
* **On 4h,** 15:00 passes the cut-off, but the two halves do not agree (correlation −0.06). Its hourly shape is
  noise.
* **S2-A 1h** has too few trades for any hour to pass the cut-off. Still, 11:00 is its worst hour in both halves
  (t = −2.8), as it is for S2-0 1h. That points at the London fix, not at chance in one run.
""")

code("""
fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), sharey=True)
for ax, name in zip(axes, ["S2-0 15m", "S2-0 1h"]):
    d = bars[name]
    m = d.pivot_table(index=d["time"].dt.year, columns="hour", values="net", aggfunc="sum").reindex(columns=range(24)).fillna(0) * 100
    lim = np.abs(m.to_numpy()).max()
    ax.imshow(m.to_numpy(), cmap=PNL_CMAP, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    ax.set_xticks(range(24), range(24), fontsize=7)
    ax.set_yticks(range(len(m)), m.index)
    ax.grid(False)
    ax.set_xlabel("hour, New York time")
    ax.set_title(f"{name}: net P&L by year and hour (±{lim:.1f}%)", loc="left")
fig.tight_layout()
""")

md("""
The year-by-hour maps show how consistent each hour is. On 1h, the 11:00 column is red in most years. Elsewhere
the colour changes from year to year, which is what noise looks like.

### 6.2 Would avoiding the bad hours have helped, out of sample?

**Test 1: skip entries in losing hours.** Pick the entry hours that lost money in the first half. Then, in the
second half, drop the trades that enter in those hours. A real effect should make the second half better. The
same test is repeated with 2,000 random sets of the same number of hours, as a baseline.
""")

code("""
rng = np.random.default_rng(20261012)
rows = []
for name in HOUR_RUNS:
    tr = trades[name].copy()
    tr["entry"] = pd.to_datetime(tr["entry_t"], unit="ms", utc=True)
    tr["eh"] = tr["entry"].dt.tz_convert(NY).dt.hour
    a, b = tr[tr["entry"] < SPLIT.tz_localize("UTC")], tr[tr["entry"] >= SPLIT.tz_localize("UTC")]
    bad = sorted(h for h, v in a.groupby("eh")["ret_hist"].sum().items() if v < 0)
    kept = 100 * b.loc[~b["eh"].isin(bad), "ret_hist"].sum()
    hours = sorted(tr["eh"].unique())
    sims = np.array([100 * b.loc[~b["eh"].isin(rng.choice(hours, len(bad), replace=False)), "ret_hist"].sum()
                     for _ in range(2000)])
    rows.append({"run": name, "bad entry hours (1st half)": bad, "2nd half, all trades %": 100 * b["ret_hist"].sum(),
                 "2nd half, bad hours skipped %": kept, "random hour sets, mean %": sims.mean(),
                 "share of random sets doing at least as well": (sims >= kept).mean()})
pd.DataFrame(rows).round(3)
""")

md("""
**Skipping entries does not work.**
* **S2-0 1h:** the second half drops from +36.1% to +14.1%, and 59% of random hour sets do at least as well.
* **S2-0 15m:** it drops from +21.9% to +18.2%. That is better than the average random set (+11.9%), but still worse
  than trading every hour.
* **S2-0 4h:** no change.
* **S2-A 1h:** it improves from +3.0% to +6.2%, on only 71 trades, and 14% of random hour sets do at least as well.

The entry hour of a trend trade does not predict its result. The losses come from what happens while the trade is
held, not from when it starts.

**Test 2: step aside during one hour.** The one hour that loses consistently is 11:00 New York on 1h. What if the
strategy closed its position at 11:00 and reopened it at 12:00? It would save the holding loss of that hour, but pay
a round trip every day: one spread plus commission. The cell below compares the two, in-sample.
""")

code("""
b = bars["S2-0 1h"]
held_days = b.loc[b["hour"] == 11, "day"].nunique()
saved = -100 * b.loc[b["hour"] == 11, "holding"].sum()
round_trip_bp = spread_bp[11] + 1e4 * 2 * 18 / 1_000_000
cost = held_days * round_trip_bp / 100
pd.Series({"days in a position at 11:00": held_days, "holding P&L avoided, %": saved,
           "round trip per day, bp (spread + commission)": round_trip_bp, "cost of stepping aside, %": cost,
           "net benefit in-sample, %": saved - cost, "net benefit per year, %": (saved - cost) / 11.06}).round(2)
""")

md("""
**Stepping aside would have been worth very little.**
* **What it saves.** Closing at 11:00 and reopening at 12:00 avoids the hour's −19.7% holding loss.
* **What it costs.** A round trip every day: 0.63 basis points × 2,497 days ≈ 15.8%.
* **Net.** +4.0% over 11 years, about 0.36% a year. That is with perfect hindsight (the hour was picked from these
  same data), no slippage, and the assumption that the pattern continues.

### 6.3 Verdict on the hypothesis

**Partly true, but not usable.**
* **Losses do cluster in some hours.** On 15m: the 17:00 rollover, the New York afternoon and the 08:00 data
  releases. On 1h: the 11:00 London fix. A few of these clear a Bonferroni-corrected test and lose in both halves.
* **The losses have plain causes.** At the rollover, the spread is seven times wider. At the data releases, stops
  are filled with slippage. At the London fix, the trend tends to pause. These are costs and frictions, not
  something the rule can predict.
* **Filtering by entry hour fails out of sample.** It does worse than random hour sets.
* **Being flat during the worst hour saves only about 0.36% a year,** even in hindsight.
* **The one cheap fix is mechanical.** Don't send market orders (entries, crossover exits) in the rollover window,
  about 16:55 to 17:10 New York. Wait for the spread to come back. This is cost hygiene, not an edge. It must be
  written down before it is tested.
""")

# ---------------------------------------------------------------- 7. recommendation
md("""
## 7. Recommendation

### Which model and timeframe

| Candidate | For | Against | Verdict |
|---|---|---|---|
| **S2-0 1h** (or native S2-0 1h) | Highest net (+37.4%, native +40.0%). Two independent implementations agree. Flat in the first half while buy-and-hold lost 9%; +37.8% in the second. Shorts lose little on price. | Behind buy-and-hold (+45.3%). Sharpe 0.41 over 11 years is about 1.4 standard errors from zero. All the profit is long-side, during a USDJPY rally. In-sample on the development pair. | **The most defensible candidate.** Not proven. |
| S2-A 1h | Best Sharpe (0.55), smallest drawdown (−10.3%), only 16% exposure. | 154 trades. p ≈ 0.029 fails the Holm cut-off. NO-GO on the ten other pairs. Decayed: Sharpe 0.93 in the first half, 0.16 in the second. Nothing on 4h or 15m. | Likely luck. Test only if pre-registered. |
| S2-0 / S2-B 15m | +30.0% / +24.5% net. Direction test p ≈ 0.02. | Commission takes 40% of the gain. Two thirds of the result is 2016. Stop fills cost 7 points more than the Python engine assumed. | Too sensitive to costs. |
| Any 4h | — | Loses on S2-0, S2-B and native. Depends on where the bars start. | Drop. |
| 5m | — | Blew the account. | Drop. |
| S2-B (any) | — | Vetoes about 1% of crossovers. Never better than S2-0. | Drop. |

**If one model and timeframe must be chosen, it is S2-0 on 1h.** That is a ranking, not a green light. None of
these runs shows an edge over simply holding USDJPY, and all of them were run on data that has already been seen.
Live money is not justified yet.

### What to do next

1. **Pre-register an out-of-sample test** (`docs/idea-usdjpy-trend-following.md`):
   * the rule is frozen S2-0 on 1h, with 15m as a secondary;
   * the main benchmark is buy-and-hold with historical swaps, scaled to the same exposure;
   * the direction-shuffle test is the timing control;
   * decide in advance whether a long-only version is also tested. Do not choose it after seeing these results.
2. **Get new data.** Two options, preferably both:
   * USDJPY 2004-2013 from a JForex export. It includes the 2007-2011 yen rally, the real test of the short side.
   * A forward paper-trading run of S2-0 1h (and S2-A 1h, if pre-registered) on the JForex demo for 12 months.
3. **Use the JForex tester, or a stop model with slippage, for the verdict.** The Python engine flatters tight stops,
   by about 0.6 points a year on 15m.
4. **Time of day:** don't build an hour filter. At most, pre-register the rollover rule (no market orders from
   16:55 to 17:10 New York) and measure it on the new data.
5. **Size for the drawdowns.** A 100,000 USD position on a 50,000 USD account came close to its limit on 4h and blew
   up on 5m. For any forward test, size so that a −20% (1h) to −30% drawdown of notional is survivable.
""")

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"] = {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                  "language_info": {"name": "python"}}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
