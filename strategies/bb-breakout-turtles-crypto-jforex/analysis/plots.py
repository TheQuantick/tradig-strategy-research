"""Figures for the PASS-run analysis. Every function returns a Figure.

Palette: the dataviz reference instance (light mode), validated all-pairs for
the three categorical slots used here. Profit/loss heatmaps use its blue<->red
diverging pair with a gray zero midpoint.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.ticker import FuncFormatter

from . import tester_logs as tl

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
SLOT = ["#2a78d6", "#eb6834", "#1baf7a"]
RUN_COLOR = {"R0": SLOT[0], "R1": SLOT[1], "R2": SLOT[2]}
RUN_STYLE = {"R0": ":", "R1": "--", "R2": "-"}
RUN_NAME = {"R0": "R0 FIXED", "R1": "R1 UNITS_ONLY", "R2": "R2 FULL"}
PNL_CMAP = LinearSegmentedColormap.from_list("pnl", ["#e34948", "#f0efec", "#2a78d6"])
USD = FuncFormatter(lambda v, _: f"{v:,.0f}")

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": BASELINE, "axes.labelcolor": INK_2, "text.color": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlecolor": INK,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-",
    "axes.spines.top": False, "axes.spines.right": False,
    "font.family": "sans-serif", "font.size": 9, "axes.titlesize": 10, "lines.linewidth": 2,
    "legend.frameon": False,
})


def _caption(fig, cfg: str, note: str = "") -> None:
    fig.text(0.01, 0.005, f"config {cfg}" + (f" · {note}" if note else ""), color=MUTED, fontsize=7)


def _cum(r: tl.Run, col: str, study: tl.Study) -> pd.Series:
    p = r.positions
    start = pd.Series([0.0], index=[pd.Timestamp(study.start)])
    return pd.concat([start, pd.Series(p[col].cumsum().to_numpy(), index=p["exit_time"])])


def pnl_curves(runs: list[tl.Run], cfg: str, study: tl.Study) -> plt.Figure:
    """Cumulative realised P&L per profitable run: net (after commission) and
    gross (before commission; spread inside both). One panel per run."""
    n = len(runs)
    cols = 3
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(13, 3.1 * rows), sharex=True, squeeze=False)
    for ax, r in zip(axes.flat, runs):
        net, gross = _cum(r, "net", study), _cum(r, "pnl", study)
        ax.step(gross.index, gross.values, where="post", color=SLOT[1], lw=1.5, ls="--",
                label="gross (before commission)")
        ax.step(net.index, net.values, where="post", color=SLOT[0], lw=2, label="net")
        ax.axhline(0, color=BASELINE, lw=1)
        flag = f" · <{study.min_positions} positions" if len(r.positions) < study.min_positions else ""
        ax.set_title(f"{r.label} ({r.mode}) · row {r.row}\n"
                     f"net {net.iloc[-1]:+,.0f} USD · {len(r.positions)} positions{flag}",
                     loc="left", fontsize=9)
        ax.yaxis.set_major_formatter(USD)
        ax.set_ylabel("USD")
    for ax in axes.flat[n:]:
        ax.set_visible(False)
    axes.flat[0].legend(loc="upper left", fontsize=8)
    fig.autofmt_xdate()
    fig.suptitle("Cumulative realised P&L, runs with net P&L > 0", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    _caption(fig, cfg, f"steps at position closes; {study.window}")
    return fig


def combo_curves(runs: list[tl.Run], combos: list[tuple[str, str]], cfg: str, study: tl.Study) -> plt.Figure:
    """Net cumulative P&L of every PASS run (R0/R1/R2) in the given combinations,
    so a profitable run can be read against its siblings."""
    fig, axes = plt.subplots(1, len(combos), figsize=(4.4 * len(combos), 3.4), squeeze=False, sharey=True)
    for ax, (inst, tf) in zip(axes.flat, combos):
        for r in [x for x in runs if x.instrument == inst and x.tf == tf]:
            c = _cum(r, "net", study)
            ax.step(c.index, c.values, where="post", color=RUN_COLOR[r.run], ls=RUN_STYLE[r.run],
                    label=f"{RUN_NAME[r.run]} {c.iloc[-1]:+,.0f}")
        ax.axhline(0, color=BASELINE, lw=1)
        ax.set_title(f"{inst} {tf}", loc="left")
        ax.yaxis.set_major_formatter(USD)
        ax.legend(loc="upper left", fontsize=8)
        ax.tick_params(axis="x", labelrotation=30)
    axes.flat[0].set_ylabel("net P&L, USD")
    fig.suptitle("Net cumulative P&L of all PASS runs in each combination that has a profitable run",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    _caption(fig, cfg)
    return fig


def drawdown_curves(runs: list[tl.Run], cfg: str, study: tl.Study) -> plt.Figure:
    """Realised drawdown from the running peak, USD, one panel per run, shared scale."""
    cols = 3
    rows = int(np.ceil(len(runs) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(13, 2.4 * rows), sharex=True, sharey=True, squeeze=False)
    for ax, r in zip(axes.flat, runs):
        eq = study.starting_equity + _cum(r, "net", study)
        dd = eq - eq.cummax()
        ax.fill_between(dd.index, dd.values, 0, step="post", color=SLOT[0], alpha=0.25, lw=0)
        ax.step(dd.index, dd.values, where="post", color=SLOT[0], lw=1.5)
        ax.axhline(0, color=BASELINE, lw=1)
        ax.set_title(f"{r.label} · max {dd.min():,.0f} USD", loc="left", fontsize=9)
        ax.yaxis.set_major_formatter(USD)
    for ax in axes.flat[len(runs):]:
        ax.set_visible(False)
    for ax in axes[:, 0]:
        ax.set_ylabel("USD")
    fig.autofmt_xdate()
    fig.suptitle("Realised drawdown from running peak, profitable runs", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    _caption(fig, cfg)
    return fig


def pnl_heatmaps(metrics: pd.DataFrame, cfg: str, study: tl.Study) -> plt.Figure:
    """Net P&L by instrument x timeframe, one panel per run type. Blank = no PASS run."""
    lim = metrics["net_pnl"].abs().max()
    norm = TwoSlopeNorm(vmin=-lim, vcenter=0, vmax=lim)
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.4), sharey=True)
    for ax, run in zip(axes, tl.RUN_ORDER):
        m = metrics[metrics["run"] == run].pivot(index="instrument", columns="tf", values="net_pnl")
        m = m.reindex(index=list(study.instruments), columns=list(study.timeframes))
        im = ax.imshow(m.to_numpy(dtype=float), cmap=PNL_CMAP, norm=norm, aspect="auto")
        for (i, j), v in np.ndenumerate(m.to_numpy(dtype=float)):
            ax.text(j, i, "no PASS" if np.isnan(v) else f"{v:+,.0f}", ha="center", va="center",
                    fontsize=8, color=MUTED if np.isnan(v) else INK)
        ax.set_xticks(range(len(study.timeframes)), study.timeframes)
        ax.set_yticks(range(len(study.instruments)), study.instruments)
        ax.grid(False)
        ax.set_title(RUN_NAME[run], loc="left")
    fig.colorbar(im, ax=axes, shrink=0.85, format=USD, label="net P&L, USD")
    fig.suptitle("Net realised P&L by instrument × timeframe (blue profit, red loss)", x=0.01, ha="left", fontsize=11)
    _caption(fig, cfg)
    return fig


def cost_bars(metrics: pd.DataFrame, cfg: str, study: tl.Study) -> plt.Figure:
    """Gross (before commission), commission and estimated spread per timeframe,
    summed over PASS runs. The spread is inside gross; its bar is the strategy's estimate."""
    g = metrics.groupby("tf")[["gross_pnl_before_commission", "commission", "spread_cost_est"]].sum().reindex(list(study.timeframes))
    x = np.arange(len(g))
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.bar(x - 0.27, g["gross_pnl_before_commission"], 0.26, color=SLOT[0], label="gross P&L before commission (spread inside)")
    ax.bar(x, -g["commission"], 0.26, color=SLOT[1], label="commission (negative)")
    ax.bar(x + 0.27, -g["spread_cost_est"], 0.26, color=SLOT[2], label="estimated spread (negative, already inside gross)")
    ax.axhline(0, color=BASELINE, lw=1)
    ax.set_xticks(x, g.index)
    ax.yaxis.set_major_formatter(USD)
    ax.set_ylabel("USD, summed over PASS runs")
    ax.set_title("Where the losses come from, by timeframe", loc="left")
    ax.legend(fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    _caption(fig, cfg, "spread is the strategy's spreadCostEst, an estimate; it is already paid inside gross")
    return fig


def pnl_by_units_bars(table: pd.DataFrame, cfg: str) -> plt.Figure:
    """R2 net P&L by Units at exit (1-4), per combination."""
    combos = table["combo"].unique()
    fig, ax = plt.subplots(figsize=(12, 3.6))
    w = 0.2
    colors = ["#9ec5f4", "#5598e7", "#256abf", "#0d366b"]
    x = np.arange(len(combos))
    for k in range(1, 5):
        v = table[table["units"] == k].set_index("combo").reindex(combos)["total"]
        ax.bar(x + (k - 2.5) * w, v, w * 0.92, color=colors[k - 1], label=f"{k} Unit{'s' if k > 1 else ''} at exit")
    ax.axhline(0, color=BASELINE, lw=1)
    ax.set_xticks(x, combos, rotation=30, ha="right")
    ax.yaxis.set_major_formatter(USD)
    ax.set_ylabel("net P&L, USD")
    ax.set_title("R2 FULL: net P&L by Units at exit (test of B)", loc="left")
    ax.legend(ncol=4, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    _caption(fig, cfg)
    return fig


def exit_composition(metrics: pd.DataFrame, cfg: str, study: tl.Study) -> plt.Figure:
    """Share of exits by stop vs host EXIT, per PASS run."""
    order = metrics["tf"].map(study.timeframes.index) * 100 + metrics["instrument"].map(study.instruments.index) * 10 \
        + metrics["run"].map(tl.RUN_ORDER.index)
    m = metrics.loc[order.sort_values().index]
    labels = m["instrument"] + " " + m["tf"] + " " + m["run"]
    fig, ax = plt.subplots(figsize=(13, 3.6))
    x = np.arange(len(m))
    ax.bar(x, m["exit_stop_pct"], 0.8, color=SLOT[1], label="stop")
    ax.bar(x, m["exit_host_pct"], 0.8, bottom=m["exit_stop_pct"], color=SLOT[0], label="host EXIT",
           edgecolor=SURFACE, linewidth=1)
    ax.set_xticks(x, labels, rotation=90, fontsize=7)
    ax.set_ylim(0, 100)
    ax.set_ylabel("% of positions")
    ax.set_title("Exit reason by run", loc="left")
    ax.legend(ncol=2, fontsize=8, loc="upper right")
    ax.grid(axis="x", visible=False)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    _caption(fig, cfg)
    return fig


def holding_hist(runs: list[tl.Run], cfg: str, study: tl.Study) -> plt.Figure:
    """Holding period per timeframe, one trade list per combination (R1, else R0,
    else R2): the host signals are the same in every mode, so pooling modes would
    count each trade two or three times."""
    fig, axes = plt.subplots(1, len(study.timeframes), figsize=(14, 2.8), squeeze=False)
    axes = axes[0]
    for ax, tf in zip(axes, study.timeframes):
        pick = {}
        for r in sorted((r for r in runs if r.tf == tf), key=lambda r: ["R1", "R0", "R2"].index(r.run)):
            pick.setdefault(r.instrument, r)
        h = pd.concat([r.positions["hold_hours"] for r in pick.values()])
        ax.hist(h.dropna(), bins=30, color=SLOT[0], edgecolor=SURFACE, linewidth=0.8)
        ax.axvline(h.median(), color=INK_2, lw=1)
        ax.set_title(f"{tf}: median {h.median():.1f} h", loc="left", fontsize=9)
        ax.set_xlabel("hours held")
    axes[0].set_ylabel("positions")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    _caption(fig, cfg, "one run per combination (R1, else R0, else R2), instruments pooled")
    return fig


# --------------------------------------------------------------------------- exit comparison

EXIT_COLOR = {"middle": SLOT[0], "inside": SLOT[1]}
EXIT_NAME = {"middle": "middle band (TSR-7)", "inside": "first close inside"}


def exit_pair_curves(cells: dict[tuple[str, str], pd.DataFrame], cfg: str, study: tl.Study) -> plt.Figure:
    """Cumulative P&L in N over the matched positions, both exits, one panel per cell."""
    fig, axes = plt.subplots(len(study.instruments), len(study.timeframes),
                             figsize=(13, 3.1 * len(study.instruments)), squeeze=False)
    for i, inst in enumerate(study.instruments):
        for j, tf in enumerate(study.timeframes):
            ax = axes[i, j]
            df = cells.get((inst, tf))
            if df is None:
                ax.set_visible(False)
                continue
            df = df.sort_values("entry_time")
            for side in ("middle", "inside"):
                ax.step(df["entry_time"], df[f"pnl_n_{side}"].cumsum(), where="post",
                        color=EXIT_COLOR[side], label=EXIT_NAME[side])
            ax.axhline(0, color=BASELINE, lw=1)
            ax.set_title(f"{inst} {tf} · {len(df)} matched · Δ {df['d'].sum():+.1f} N", loc="left", fontsize=9)
            ax.set_ylabel("cumulative P&L, N")
    axes[0, 0].legend(loc="upper left", fontsize=8)
    fig.autofmt_xdate()
    fig.suptitle("Cumulative net P&L in N on matched entries, by exit rule", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    _caption(fig, cfg, f"R1 UNITS_ONLY; entries matched on Unit 1 fill time; {study.window}")
    return fig


def delta_forest(table: pd.DataFrame, pooled: dict, cfg: str) -> plt.Figure:
    """Δ = Σ d (first close inside minus middle band, in N) per cell with its bootstrap 95% CI."""
    t = table.reset_index()
    labels = [f"{a} {b}" for a, b in zip(t["instrument"], t["tf"])]
    y = np.arange(len(t))[::-1]
    fig, ax = plt.subplots(figsize=(8, 0.42 * len(t) + 1.4))
    ax.axvline(0, color=BASELINE, lw=1)
    colors = [SLOT[0] if v > 0 else "#e34948" for v in t["delta_n"]]
    ax.hlines(y, t["ci_low"], t["ci_high"], color=colors, lw=2)
    ax.scatter(t["delta_n"], y, color=colors, zorder=3)
    for yi, (_, r) in zip(y, t.iterrows()):
        ax.text(ax.get_xlim()[1], yi, f"  n={r['n']:.0f} · p={r['p']:.3f} · Holm {r['p_holm']:.3f}",
                va="center", fontsize=8, color=INK_2)
    ax.set_yticks(y, labels)
    ax.set_xlabel("Δ = Σ (P&L inside − P&L middle), N")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Pooled Δ {pooled['delta_n']:+.1f} N over {pooled['n']} matched entries · "
                 f"one-sided p = {pooled['p']:.4f} · H0 {'rejected' if pooled['reject_h0'] else 'not rejected'}"
                 f" at α = {pooled['alpha']}", loc="left", fontsize=9)
    fig.tight_layout(rect=(0, 0.04, 0.78, 1))
    _caption(fig, cfg, f"paired bootstrap, {pooled['n_boot']:,} resamples, seed {pooled['seed']}")
    return fig


# --------------------------------------------------------------------------- TSR-9 in-sample check (design D7)

FILTER_COLOR = {"off": SLOT[0], "on": SLOT[1]}
FILTER_NAME = {"off": "TSR-7 R1 (filter off)", "on": "filter on"}


def insample_curves(pairs: dict[tuple[str, str], tuple[pd.DataFrame, pd.DataFrame]], cfg: str,
                    title: str = "In-sample 2020-09 → 2026-09: cumulative P&L in N, filter off vs on",
                    note: str = "R1 UNITS_ONLY, middle-band exit; end labels: total N · positions; "
                                "descriptive, the window the filter was found on",
                    off_name: str = FILTER_NAME["off"], on_name: str = FILTER_NAME["on"],
                    end_labels: tuple[str, str] = ("off", "on"), equity: bool = False,
                    starting_equity: float = tl.STARTING_EQUITY) -> plt.Figure:
    """Cumulative net P&L in N per cell, filter off against filter on, one panel per cell.
    `off_name`/`on_name` and `end_labels` rename the two series (legend and end labels).
    With `equity`, each series is instead its run's realised account equity in USD:
    the starting equity plus cumulative net P&L, as `tester_logs.daily_equity`."""
    names = {"off": off_name, "on": on_name}
    short = dict(zip(("off", "on"), end_labels))
    instruments = sorted({k[0] for k in pairs})
    timeframes = sorted({k[1] for k in pairs}, key=lambda tf: tf != "4h")
    fig, axes = plt.subplots(len(instruments), len(timeframes),
                             figsize=(6.6 * len(timeframes), 3.3 * len(instruments)), squeeze=False)
    for (i, j), ax in np.ndenumerate(axes):
        key = (instruments[i], timeframes[j])
        if key not in pairs:
            ax.set_visible(False)
            continue
        for side, df in zip(("off", "on"), pairs[key]):
            df = df.sort_values("exit_time")
            if equity:
                # Start the curve at the starting equity on the first entry, before any close.
                t = pd.concat([pd.Series([df["entry_time"].min()]), df["exit_time"]], ignore_index=True)
                y = pd.Series(np.r_[starting_equity, starting_equity + df["net"].cumsum().to_numpy()])
                label = f"{short[side]}: {y.iloc[-1]:,.0f} USD ({y.iloc[-1] - starting_equity:+,.0f}) · {len(df)}"
            else:
                t, y = df["exit_time"], df["pnl_n"].cumsum()
                label = f"{short[side]}: {y.iloc[-1]:+.1f} N · {len(df)}"
            ax.step(t, y, where="post", color=FILTER_COLOR[side], label=names[side])
            ax.annotate(label, (t.iloc[-1], y.iloc[-1]), xytext=(4, 0), textcoords="offset points",
                        fontsize=8, color=INK_2, va="center")
        ax.axhline(starting_equity if equity else 0, color=BASELINE, lw=1)
        ax.set_title(f"{key[0]} {key[1]}", loc="left")
        ax.set_ylabel("account equity, USD" if equity else "cumulative net P&L, N")
        if equity:
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=2, fontsize=9)
    fig.autofmt_xdate()
    fig.suptitle(title, x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0.03, 0.97, 0.96), w_pad=7)
    _caption(fig, cfg, note)
    return fig


def insample_split(table: pd.DataFrame, cfg: str) -> plt.Figure:
    """Mean P&L in N of TSR-7 R1 positions the filter accepts vs rejects, ±2 standard errors."""
    t = table.reset_index()
    cells = list(dict.fromkeys(t["cell"]))
    y = np.arange(len(cells))[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 0.75 * len(cells) + 1.5))
    ax.axvline(0, color=BASELINE, lw=1)
    for side, dy, color in (("accepted", 0.14, SLOT[1]), ("rejected", -0.14, SLOT[0])):
        s = t[t["filter"] == side].set_index("cell").loc[cells]
        ax.hlines(y + dy, s["mean_pnl_n"] - 2 * s["se"], s["mean_pnl_n"] + 2 * s["se"], color=color, lw=2)
        ax.scatter(s["mean_pnl_n"], y + dy, color=color, s=40, zorder=3, edgecolor=SURFACE, linewidth=1.5,
                   label=f"filter {side}")
        for yi, (_, r) in zip(y, s.iterrows()):
            ax.annotate(f"{r['mean_pnl_n']:+.3f} (n={r['n']:.0f})", (r["mean_pnl_n"] + 2 * r["se"], yi + dy),
                        xytext=(4, 0), textcoords="offset points", fontsize=8, color=INK_2, va="center")
    ax.set_yticks(y, cells)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("mean net P&L per position, N (bars: ±2 standard errors)")
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title("TSR-7 R1 positions split by the filter's decision on their signal bar", loc="left")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    _caption(fig, cfg, "in-sample 2020-09 → 2026-09; descriptive, no test")
    return fig


# --------------------------------------------------------------------------- TSR-9 holdout test (design D5)


def holdout_bootstrap(boot: np.ndarray, res: dict, cfg: str) -> plt.Figure:
    """Resampled pooled means of the filter-on positions, with zero and the observed mean marked."""
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    ax.hist(boot, bins=60, color=SLOT[1], alpha=0.85, edgecolor=SURFACE, linewidth=0.5)
    ax.axvline(0, color=INK, lw=1.2)
    ax.axvline(res["mean_pnl_n"], color=INK_2, lw=1.2, ls="--")
    ax.annotate(f"observed mean {res['mean_pnl_n']:+.4f} N", (res["mean_pnl_n"], ax.get_ylim()[1] * 0.92),
                xytext=(6, 0), textcoords="offset points", fontsize=8, color=INK_2)
    ax.text(0.01, 0.95, f"p = share of resampled means ≤ 0 = {res['p']:.4f}\n"
                        f"95% of resampled means in [{res['ci95_low']:+.3f}, {res['ci95_high']:+.3f}] N",
            transform=ax.transAxes, fontsize=8, color=INK_2, va="top")
    ax.set_xlabel("pooled mean net P&L per position, N")
    ax.set_ylabel("resamples")
    ax.grid(axis="x", visible=False)
    ax.set_title(f"Holdout 2014-09 → 2020-08, filter on: {res['n']} positions in {res['cells']} cells · "
                 f"H0 {'rejected' if res['reject_h0'] else 'not rejected'} at α = {res['alpha']}", loc="left")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    _caption(fig, cfg, f"one-sided bootstrap stratified by cell, {res['n_boot']:,} resamples, seed {res['seed']}")
    return fig


def holdout_cells(table: pd.DataFrame, cfg: str) -> plt.Figure:
    """Mean P&L in N per cell with ±2 standard errors, filter off and on. `table` has a
    (cell, side) index with columns mean_pnl_n, se, positions; side is 'off' or 'on'."""
    t = table.reset_index()
    cells = list(dict.fromkeys(t["cell"]))
    y = np.arange(len(cells))[::-1]
    fig, ax = plt.subplots(figsize=(8.5, 0.75 * len(cells) + 1.5))
    ax.axvline(0, color=BASELINE, lw=1)
    for side, dy in (("on", 0.14), ("off", -0.14)):
        s = t[t["side"] == side].set_index("cell").loc[cells]
        ax.hlines(y + dy, s["mean_pnl_n"] - 2 * s["se"], s["mean_pnl_n"] + 2 * s["se"], color=FILTER_COLOR[side], lw=2)
        ax.scatter(s["mean_pnl_n"], y + dy, color=FILTER_COLOR[side], s=40, zorder=3, edgecolor=SURFACE,
                   linewidth=1.5, label=f"filter {side}")
        for yi, (_, r) in zip(y, s.iterrows()):
            ax.annotate(f"{r['mean_pnl_n']:+.3f} (n={r['positions']:.0f})", (r["mean_pnl_n"] + 2 * r["se"], yi + dy),
                        xytext=(4, 0), textcoords="offset points", fontsize=8, color=INK_2, va="center")
    ax.set_yticks(y, cells)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("mean net P&L per position, N (bars: ±2 standard errors)")
    ax.legend(loc="lower right", fontsize=8)
    ax.set_title("Holdout 2014-09 → 2020-08: mean P&L per position, filter off vs on", loc="left")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    _caption(fig, cfg, "descriptive per cell; the pooled filter-on line is the D5 test")
    return fig


VERDICT_COLOR = {"edge": SLOT[2], "loses": "#e34948", "no detectable edge": MUTED}


def edge_forest(table: pd.DataFrame) -> plt.Figure:
    """Mean P&L in N per instrument with its 95% bootstrap interval, one panel per (mode, filter),
    coloured by verdict. `table` is `edge_by_instrument.by_instrument`; not-run rows are left out."""
    variants = [("R1", "off"), ("R1", "on"), ("FULL", "off"), ("FULL", "on")]
    order = ["EUR/USD", "USD/JPY", "GBP/USD", "AUD/USD", "NZD/USD", "USD/CAD", "BTC/USD", "ETH/USD"]
    fig, axes = plt.subplots(1, 4, figsize=(15, 4.6), sharey=True)
    y = np.arange(len(order))[::-1]
    for ax, (mode, flt) in zip(axes, variants):
        ax.axvline(0, color=BASELINE, lw=1)
        for yi, inst in zip(y, order):
            if (inst, mode, flt) not in table.index or table.loc[(inst, mode, flt), "verdict"] == "not run":
                ax.text(0, yi, "not run", fontsize=8, color=MUTED, ha="center", va="center", backgroundcolor=SURFACE)
                continue
            r = table.loc[(inst, mode, flt)]
            c = VERDICT_COLOR[r["verdict"]]
            ax.hlines(yi, r["ci95_low"], r["ci95_high"], color=c, lw=2)
            ax.scatter(r["mean_pnl_n"], yi, color=c, s=36, zorder=3, edgecolor=SURFACE, linewidth=1.5)
        ax.axhline(1.5, color=GRID, lw=1)
        ax.set_title(f"{mode}, filter {flt}", loc="left")
        ax.set_xlabel("mean net P&L per position, N")
        ax.grid(axis="y", visible=False)
    axes[0].set_yticks(y, order)
    for v, c in VERDICT_COLOR.items():
        axes[-1].scatter([], [], color=c, s=36, label=v)
    fig.legend(*axes[-1].get_legend_handles_labels(), loc="upper right", ncol=3, fontsize=8, frameon=False)
    fig.suptitle("Which instruments have an edge? Exploratory, 95% bootstrap intervals, 4h and 1h pooled", x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.text(0.01, 0.005, "FX 2014-09 → 2020-08 · crypto 2019-07 → 2026-09 · verdicts Holm-adjusted over the 29 rows, "
             "one-sided, α = 0.05 · not pre-registered", fontsize=8, color=MUTED)
    return fig
