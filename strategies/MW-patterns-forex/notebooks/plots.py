"""Figures and tables for `confirmatory_analysis.ipynb`. Every figure function returns a Figure.

Reads only the outputs of the confirmatory run (outputs/confirmatory, outputs/usdjpy); nothing here
re-runs the engine or a test. It lives in notebooks/ rather than analysis/ so the frozen analysis
code stays exactly as tagged (mw-s1-freeze).

Returns are net log returns per trade, as the engine writes them: `gross` is the log return on the
fills (spread inside, since fills are at each side's own price), `swap` the rollover adjustments and
the commission is `gross + swap - ret` (18 USD per million per side, 0.0036% per trade).

Palette: the same light-mode reference palette as the Turtles plots.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

TIMEFRAMES = ("15m", "1h", "4h", "1d")
NOTE_EDGE_PCT = 1.50  # the reference note's daily USDJPY net mean per trade

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
BASELINE = "#c3c2b7"
SLOT = ["#2a78d6", "#eb6834", "#1baf7a"]
LOSS = "#e34948"
S1_COLOR, S3_COLOR = SLOT[0], SLOT[1]
TF_COLOR = dict(zip(TIMEFRAMES, [MUTED, SLOT[0], SLOT[1], SLOT[2]]))
DEV_PAIR = "USDJPY"  # the development pair: shown beside the pooled ten, never part of the test
PNL_CMAP = LinearSegmentedColormap.from_list("pnl", [LOSS, "#f0efec", SLOT[0]])

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": BASELINE, "axes.labelcolor": INK_2, "text.color": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlecolor": INK,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "grid.linestyle": "-",
    "axes.spines.top": False, "axes.spines.right": False,
    "font.family": "sans-serif", "font.size": 9, "axes.titlesize": 10, "lines.linewidth": 2,
    "legend.frameon": False,
})


# ---------------------------------------------------------------- loading

def load_tests(out: Path, tf: str) -> dict:
    return json.loads((out / tf / "tests.json").read_text())


def load_trades(out: Path, tf: str, strategy: str = "s1") -> pd.DataFrame:
    """One timeframe's trades, with entry/exit times, holding bars, year and the cost split."""
    df = pd.read_csv(out / tf / f"{strategy}_trades.csv")
    df["entry_time"] = pd.to_datetime(df["entry_t"], unit="ms", utc=True)
    df["exit_time"] = pd.to_datetime(df["exit_t"], unit="ms", utc=True)
    df["year"] = df["entry_time"].dt.year
    df["bars_held"] = df["exit_bar"] - df["entry_bar"]
    df["side"] = np.where(df["dir"] > 0, "long", "short")
    df["commission"] = df["gross"] + df["swap"] - df["ret"]
    df["tf"] = tf
    return df


def load_daily(out: Path, tf: str) -> pd.DataFrame:
    df = pd.read_csv(out / tf / "daily.csv", index_col="session", parse_dates=True)
    return df.drop(columns="freeze", errors="ignore")


# ---------------------------------------------------------------- tables

def mean_ci(x: pd.Series) -> dict:
    """Mean per trade with a normal 95% interval. Descriptive: it ignores cross-pair correlation."""
    x = x.dropna()
    n, m = len(x), x.mean()
    se = x.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    return {"n": n, "mean": m, "se": se, "lo": m - 1.96 * se, "hi": m + 1.96 * se}


def summary(trades: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """n, mean net % per trade, its 95% interval, win rate and mean bars held, grouped."""
    rows = []
    for key, g in trades.groupby(by, sort=False):
        c = mean_ci(g["ret"])
        rows.append(dict(zip(by, key if isinstance(key, tuple) else (key,))) | {
            "trades": c["n"], "mean %": 100 * c["mean"], "ci95 lo %": 100 * c["lo"], "ci95 hi %": 100 * c["hi"],
            "win rate": (g["ret"] > 0).mean(), "bars held": g["bars_held"].mean(), "sum %": 100 * g["ret"].sum()})
    return pd.DataFrame(rows).set_index(by)


def cost_split(trades: pd.DataFrame) -> pd.Series:
    """Mean per trade, in %, of each component: net = gross + swap - commission."""
    return 100 * pd.Series({"gross (spread inside)": trades["gross"].mean(), "swap": trades["swap"].mean(),
                            "commission": -trades["commission"].mean(), "net": trades["ret"].mean()})


# ---------------------------------------------------------------- figures

def _caption(fig, cfg: str, note: str = "") -> None:
    fig.text(0.01, 0.005, f"freeze {cfg[:12]}" + (f" · {note}" if note else ""), color=MUTED, fontsize=7)


def decision_overview(s1: dict[str, pd.DataFrame], s3: dict[str, pd.DataFrame], decision: dict, cfg: str) -> plt.Figure:
    """Left: net mean per trade with a 95% interval, S1 and S3, per timeframe.
    Right: p_TF against each timeframe's Holm threshold (log scale); GO needs the dot below its bar."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 3.8), gridspec_kw={"width_ratios": [1.3, 1]})
    y = np.arange(len(TIMEFRAMES))
    for off, name, frames, color in ((-0.15, "S1-modified", s1, S1_COLOR), (0.15, "S3 swing-following", s3, S3_COLOR)):
        c = [mean_ci(frames[tf]["ret"]) for tf in TIMEFRAMES]
        m = np.array([100 * v["mean"] for v in c])
        lo, hi = np.array([100 * v["lo"] for v in c]), np.array([100 * v["hi"] for v in c])
        a.errorbar(m, y + off, xerr=[m - lo, hi - m], fmt="o", color=color, capsize=3, label=name, lw=1.5)
    a.axvline(0, color=INK_2, lw=1)
    a.set_yticks(y, TIMEFRAMES)
    a.invert_yaxis()
    a.set_xlabel("net mean per trade, % (95% interval, descriptive)")
    a.set_title("Net mean per trade, ten pooled pairs")
    a.legend(loc="upper left")

    d = decision["decision"]
    p = np.array([d[tf]["p"] for tf in TIMEFRAMES])
    thr = np.array([d[tf]["threshold"] for tf in TIMEFRAMES])
    b.barh(y, thr, color=GRID, height=0.5, label="Holm threshold")
    b.scatter(p, y, color=[SLOT[2] if d[tf]["go"] else LOSS for tf in TIMEFRAMES], zorder=3, s=40, label="p_TF")
    for yi, tf in zip(y, TIMEFRAMES):
        b.text(1.15, yi, f"rank {d[tf]['rank']} · {'GO' if d[tf]['go'] else 'NO-GO'}", va="center", fontsize=8, color=INK_2)
    b.set_xscale("log")
    b.set_xlim(0.005, 3)
    b.set_yticks(y, TIMEFRAMES)
    b.invert_yaxis()
    b.set_xlabel("p (log scale)")
    b.set_title("p_TF = max(p_rd, p_S3mean, p_S3sharpe) vs Holm threshold")
    b.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2)
    _caption(fig, cfg, "entries 2014-01-01 → 2026-09-30, net of spread, commission and swaps")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def power_chart(decision: dict, observed: dict[str, float], cfg: str) -> plt.Figure:
    """Minimum detectable mean at 80% power per timeframe, against the note's +1.50% and the observed mean."""
    fig, ax = plt.subplots(figsize=(8, 3.4))
    y = np.arange(len(TIMEFRAMES))
    pw = decision["power"]
    ax.barh(y, [100 * pw[tf]["mde_at_threshold"] for tf in TIMEFRAMES], color=S1_COLOR, height=0.5,
            label="MDE at the timeframe's Holm threshold")
    ax.scatter([100 * pw[tf]["mde_at_strictest"] for tf in TIMEFRAMES], y, marker="|", s=300, color=INK, zorder=3,
               label="MDE at 0.0125 (strictest)")
    ax.axvline(NOTE_EDGE_PCT, color=SLOT[2], lw=1.5, ls="--", label="note's +1.50% per trade")
    for yi, tf in zip(y, TIMEFRAMES):
        ax.text(100 * max(pw[tf]["mde_at_threshold"], pw[tf]["mde_at_strictest"]) * 1.15, yi,
                f"n={pw[tf]['n']:,} · observed {100 * observed[tf]:+.4f}%", va="center", fontsize=8, color=INK_2)
    ax.set_xscale("log")
    ax.set_xlim(0.003, 5)
    ax.set_yticks(y, TIMEFRAMES)
    ax.invert_yaxis()
    ax.set_xlabel("net mean per trade, % (log scale)")
    ax.set_title("Power: smallest net mean per trade detectable with 80% power")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, fontsize=8)
    _caption(fig, cfg, "MDE = (z(1-α_k) + z(0.80)) · SD / √n")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def cumulative(daily: dict[str, pd.DataFrame], cfg: str) -> plt.Figure:
    """Pooled cumulative net log return (sum over the ten pairs of each session's return), S1 vs S3."""
    fig, axes = plt.subplots(2, 2, figsize=(13, 6.4), sharex=True)
    for ax, tf in zip(axes.flat, TIMEFRAMES):
        d = daily[tf]
        for strat, color, name in (("s1", S1_COLOR, "S1-modified"), ("s3", S3_COLOR, "S3 swing-following")):
            cols = [c for c in d.columns if c.endswith(f"_{strat}")]
            curve = 100 * d[cols].sum(axis=1).cumsum()
            ax.plot(curve.index, curve, color=color, lw=1.4, label=name)
            ax.annotate(f"{curve.iloc[-1]:+.1f}%", (curve.index[-1], curve.iloc[-1]), xytext=(4, 0),
                        textcoords="offset points", color=color, fontsize=8, va="center")
        ax.axhline(0, color=INK_2, lw=1)
        ax.set_title(tf)
        ax.set_ylabel("cumulative net, % (sum of log returns)")
    axes.flat[0].legend(loc="lower left")
    fig.suptitle("Pooled cumulative net return, ten pairs, one unit per trade", x=0.01, ha="left")
    _caption(fig, cfg, "not a portfolio: each pair's trades add with equal weight, no compounding")
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    return fig


def pair_heatmap(trades: pd.DataFrame, cfg: str) -> plt.Figure:
    """Mean net % per trade per pair × timeframe, annotated with the trade count."""
    g = trades.groupby(["pair", "tf"])["ret"]
    mean = (100 * g.mean()).unstack()[list(TIMEFRAMES)]
    n = g.size().unstack()[list(TIMEFRAMES)]
    lim = np.nanmax(np.abs(mean.to_numpy()))
    fig, ax = plt.subplots(figsize=(7.5, 5))
    im = ax.imshow(mean.to_numpy(), cmap=PNL_CMAP, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    for i in range(mean.shape[0]):
        for j in range(mean.shape[1]):
            ax.text(j, i, f"{mean.iat[i, j]:+.3f}\nn={n.iat[i, j]}", ha="center", va="center", fontsize=7, color=INK)
    ax.set_xticks(range(mean.shape[1]), mean.columns)
    ax.set_yticks(range(mean.shape[0]), mean.index)
    ax.grid(False)
    fig.colorbar(im, ax=ax, label="net mean per trade, %")
    ax.set_title("S1-modified net mean per trade by pair and timeframe")
    _caption(fig, cfg)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def by_year(trades: pd.DataFrame, cfg: str) -> plt.Figure:
    """Sum of net returns per entry year, one panel per timeframe (bars), with the trade count."""
    fig, axes = plt.subplots(2, 2, figsize=(13, 6), sharex=True)
    for ax, tf in zip(axes.flat, TIMEFRAMES):
        t = trades[trades.tf == tf].groupby("year")["ret"]
        s, n = 100 * t.sum(), t.size()
        ax.bar(s.index, s, color=[S1_COLOR if v >= 0 else LOSS for v in s], width=0.7)
        for x, v, k in zip(s.index, s, n):
            ax.text(x, v, f"{k}", ha="center", va="bottom" if v >= 0 else "top", fontsize=7, color=MUTED)
        ax.axhline(0, color=INK_2, lw=1)
        ax.set_title(f"{tf}: positive in {(s > 0).sum()} of {len(s)} years")
        ax.set_ylabel("sum of net returns, %")
    fig.suptitle("S1-modified by entry year (labels: trades)", x=0.01, ha="left")
    _caption(fig, cfg)
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    return fig


def exits(trades: pd.DataFrame, cfg: str) -> plt.Figure:
    """Per timeframe: share of trades by exit reason (left) and mean net % per trade by exit reason (right)."""
    reasons = ["opposite_tp", "time", "stop", "end_of_data"]
    colors = dict(zip(reasons, [S1_COLOR, SLOT[2], LOSS, MUTED]))
    share = pd.crosstab(trades.tf, trades.exit_reason, normalize="index").reindex(index=list(TIMEFRAMES), columns=reasons, fill_value=0)
    mean = (100 * trades.groupby(["tf", "exit_reason"])["ret"].mean()).unstack().reindex(index=list(TIMEFRAMES), columns=reasons)
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 3.6))
    left = np.zeros(len(TIMEFRAMES))
    for r in reasons:
        a.barh(TIMEFRAMES, share[r], left=left, color=colors[r], label=r, height=0.55)
        left += share[r].to_numpy()
    a.invert_yaxis()
    a.set_xlabel("share of trades")
    a.set_title("Exit reason")
    a.legend(loc="lower center", bbox_to_anchor=(0.5, -0.42), ncol=4, fontsize=8)
    y = np.arange(len(TIMEFRAMES))
    w = 0.27
    for k, r in enumerate(reasons[:3]):
        b.barh(y + (k - 1) * w, mean[r], height=w, color=colors[r], label=r)
    b.axvline(0, color=INK_2, lw=1)
    b.set_yticks(y, TIMEFRAMES)
    b.invert_yaxis()
    b.set_xlabel("net mean per trade, %")
    b.set_title("Net mean per trade by exit reason")
    _caption(fig, cfg, "opposite_tp: first opposite turning point confirmed after entry; time: 60-bar stop")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    return fig


def costs(s1: dict[str, pd.DataFrame], s3: dict[str, pd.DataFrame], cfg: str) -> plt.Figure:
    """Gross, swap, commission and net mean per trade, S1 vs S3, per timeframe."""
    comp = ["gross (spread inside)", "swap", "commission", "net"]
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.4), sharey=False)
    for ax, tf in zip(axes, TIMEFRAMES):
        a, b = cost_split(s1[tf]), cost_split(s3[tf])
        x = np.arange(len(comp))
        ax.bar(x - 0.2, a[comp], width=0.4, color=S1_COLOR, label="S1-modified")
        ax.bar(x + 0.2, b[comp], width=0.4, color=S3_COLOR, label="S3")
        ax.axhline(0, color=INK_2, lw=1)
        ax.set_xticks(x, ["gross", "swap", "comm.", "net"])
        ax.set_title(tf)
    axes[0].set_ylabel("mean per trade, %")
    axes[0].legend(loc="lower left", fontsize=8)
    fig.suptitle("Where the return goes: net = gross + swap − commission", x=0.01, ha="left")
    _caption(fig, cfg, "gross is on the fills, so the spread is already inside it")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    return fig


def distribution(trades: pd.DataFrame, cfg: str) -> plt.Figure:
    """Histogram of net return per trade per timeframe, clipped at the 0.5/99.5 percentiles for display."""
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.2))
    for ax, tf in zip(axes, TIMEFRAMES):
        r = 100 * trades.loc[trades.tf == tf, "ret"]
        lo, hi = r.quantile([0.005, 0.995])
        ax.hist(r.clip(lo, hi), bins=60, color=S1_COLOR, alpha=0.85)
        ax.axvline(0, color=INK_2, lw=1)
        ax.axvline(r.mean(), color=LOSS, lw=1.5, ls="--")
        ax.set_title(f"{tf}: mean {r.mean():+.3f}%, median {r.median():+.3f}%", fontsize=9)
        ax.set_xlabel("net return per trade, %")
    _caption(fig, cfg, "dashed: mean; tails clipped at the 0.5/99.5 percentiles for display only")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return fig


# ---------------------------------------------------------------- per instrument

def pair_order(trades: pd.DataFrame) -> list[str]:
    """The pooled pairs alphabetically, then the development pair last."""
    pairs = sorted(p for p in trades["pair"].unique() if p != DEV_PAIR)
    return pairs + ([DEV_PAIR] if DEV_PAIR in set(trades["pair"]) else [])


def pair_table(s1: pd.DataFrame, s3: pd.DataFrame, per_pair_p: dict[str, dict[str, dict]]) -> pd.DataFrame:
    """Per pair and timeframe: trades, mean and interval, win rate, bars held, S3 mean, S1 - S3,
    the random-direction p and its Holm result (pooled pairs) or the dev run's p_rd (USDJPY)."""
    t = summary(s1, ["pair", "tf"])
    s3m = 100 * s3.groupby(["pair", "tf"])["ret"].mean()
    t["S3 mean %"] = s3m.reindex(t.index)
    t["S1 - S3 %"] = t["mean %"] - t["S3 mean %"]
    t["long mean %"] = 100 * s1[s1.dir > 0].groupby(["pair", "tf"])["ret"].mean().reindex(t.index)
    t["short mean %"] = 100 * s1[s1.dir < 0].groupby(["pair", "tf"])["ret"].mean().reindex(t.index)
    t["years positive"] = (s1.groupby(["pair", "tf", "year"])["ret"].sum() > 0).groupby(["pair", "tf"]).mean().reindex(t.index)
    for col in ("p_rd", "holm_threshold", "holm_passed"):
        t[col] = [per_pair_p.get(tf, {}).get(pair, {}).get(col) for pair, tf in t.index]
    order = pair_order(s1)
    t = t.reset_index()
    t["pair"] = pd.Categorical(t["pair"], order, ordered=True)
    t["tf"] = pd.Categorical(t["tf"], TIMEFRAMES, ordered=True)
    return t.sort_values(["pair", "tf"]).set_index(["pair", "tf"])


def pair_forest(s1: pd.DataFrame, s3: pd.DataFrame, cfg: str) -> plt.Figure:
    """Mean net % per trade with a 95% interval per pair, S1 and S3, one panel per timeframe."""
    order = pair_order(s1)
    fig, axes = plt.subplots(1, 4, figsize=(14, 5.2), sharey=True)
    y = np.arange(len(order))
    for ax, tf in zip(axes, TIMEFRAMES):
        for off, frame, color, name in ((-0.17, s1, S1_COLOR, "S1-modified"), (0.17, s3, S3_COLOR, "S3")):
            c = [mean_ci(frame[(frame.tf == tf) & (frame.pair == p)]["ret"]) for p in order]
            m = np.array([100 * v["mean"] for v in c])
            lo, hi = np.array([100 * v["lo"] for v in c]), np.array([100 * v["hi"] for v in c])
            ax.errorbar(m, y + off, xerr=[m - lo, hi - m], fmt="o", ms=4, color=color, capsize=2, lw=1.2, label=name)
        ax.axvline(0, color=INK_2, lw=1)
        if DEV_PAIR in order:
            ax.axhspan(len(order) - 1.5, len(order) - 0.5, color=GRID, alpha=0.6, zorder=0)
        npos = sum(s1[(s1.tf == tf) & (s1.pair == p)]["ret"].mean() > 0 for p in order if p != DEV_PAIR)
        ax.set_title(f"{tf}: {npos} of {len([p for p in order if p != DEV_PAIR])} pooled pairs > 0")
        ax.set_xlabel("net mean per trade, %")
    axes[0].set_yticks(y, [p + (" (dev)" if p == DEV_PAIR else "") for p in order])
    axes[0].invert_yaxis()
    axes[0].legend(loc="lower left", fontsize=8)
    fig.suptitle("Per pair: net mean per trade, 95% interval (descriptive)", x=0.01, ha="left")
    _caption(fig, cfg, "grey band: USDJPY, the development pair, not in the pooled test")
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    return fig


def pair_curves(s1: pd.DataFrame, cfg: str) -> plt.Figure:
    """Cumulative net return per pair (sum of trade log returns by exit time), one line per timeframe."""
    order = pair_order(s1)
    cols = 4
    rows = int(np.ceil(len(order) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(14, 2.7 * rows), sharex=True, squeeze=False)
    for ax, pair in zip(axes.flat, order):
        for tf in TIMEFRAMES:
            t = s1[(s1.pair == pair) & (s1.tf == tf)].sort_values("exit_time")
            if t.empty:
                continue
            ax.plot(t["exit_time"], 100 * t["ret"].cumsum(), color=TF_COLOR[tf], lw=1.2, label=tf)
        ax.axhline(0, color=INK_2, lw=0.8)
        ax.set_title(pair + (" (development pair)" if pair == DEV_PAIR else ""))
    for ax in list(axes.flat)[len(order):]:
        ax.axis("off")
    axes.flat[0].legend(loc="lower left", fontsize=7, ncol=2)
    for ax in axes[:, 0]:
        ax.set_ylabel("cumulative net, %")
    fig.suptitle("S1-modified per pair: cumulative net return by timeframe (sum of log returns)", x=0.01, ha="left")
    _caption(fig, cfg, "each panel has its own scale")
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    return fig


def pair_year_heatmap(s1: pd.DataFrame, cfg: str) -> plt.Figure:
    """Sum of net returns per pair and entry year, one panel per timeframe, on a shared colour scale per panel."""
    order = pair_order(s1)
    fig, axes = plt.subplots(2, 2, figsize=(14, 8.5))
    for ax, tf in zip(axes.flat, TIMEFRAMES):
        m = (100 * s1[s1.tf == tf].groupby(["pair", "year"])["ret"].sum()).unstack().reindex(order)
        lim = np.nanmax(np.abs(m.to_numpy()))
        im = ax.imshow(m.to_numpy(), cmap=PNL_CMAP, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
        for i in range(m.shape[0]):
            for j in range(m.shape[1]):
                v = m.iat[i, j]
                if not np.isnan(v):
                    ax.text(j, i, f"{v:+.0f}" if abs(v) >= 1 else f"{v:+.1f}", ha="center", va="center", fontsize=6.5)
        ax.set_xticks(range(m.shape[1]), [str(c)[2:] for c in m.columns])
        ax.set_yticks(range(m.shape[0]), [p + ("*" if p == DEV_PAIR else "") for p in m.index])
        ax.grid(False)
        pos = (m.drop(index=DEV_PAIR, errors="ignore") > 0).to_numpy().sum()
        tot = m.drop(index=DEV_PAIR, errors="ignore").notna().to_numpy().sum()
        ax.set_title(f"{tf}: {pos} of {tot} pooled pair-years positive")
        fig.colorbar(im, ax=ax, fraction=0.03, pad=0.01)
    fig.suptitle("S1-modified: sum of net returns per pair and entry year, %", x=0.01, ha="left")
    _caption(fig, cfg, "* development pair; years are 20xx")
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    return fig


def pair_costs(s1: pd.DataFrame) -> pd.DataFrame:
    """Mean gross, swap, commission and net per trade, % , per pair and timeframe; swap split by side."""
    g = s1.groupby(["pair", "tf"])
    t = 100 * pd.DataFrame({"gross": g["gross"].mean(), "swap": g["swap"].mean(),
                            "commission": -g["commission"].mean(), "net": g["ret"].mean()})
    for side, sign in (("long", 1), ("short", -1)):
        t[f"swap {side}"] = 100 * s1[s1.dir == sign].groupby(["pair", "tf"])["swap"].mean().reindex(t.index)
    t["bars held"] = g["bars_held"].mean()
    t = t.reset_index()
    t["pair"] = pd.Categorical(t["pair"], pair_order(s1), ordered=True)
    t["tf"] = pd.Categorical(t["tf"], TIMEFRAMES, ordered=True)
    return t.sort_values(["pair", "tf"]).set_index(["pair", "tf"])


def pair_gross_net(costs: pd.DataFrame, cfg: str) -> plt.Figure:
    """Gross (spread inside) and net mean per trade per pair, one panel per timeframe."""
    order = list(costs.index.get_level_values("pair").categories)
    fig, axes = plt.subplots(1, 4, figsize=(14, 4.8), sharey=True)
    y = np.arange(len(order))
    for ax, tf in zip(axes, TIMEFRAMES):
        c = costs.xs(tf, level="tf").reindex(order)
        ax.barh(y - 0.2, c["gross"], height=0.4, color=S1_COLOR, label="gross (spread inside)")
        ax.barh(y + 0.2, c["net"], height=0.4, color=[LOSS if v < 0 else SLOT[2] for v in c["net"]], label="net")
        ax.axvline(0, color=INK_2, lw=1)
        ax.set_title(tf)
        ax.set_xlabel("mean per trade, %")
    axes[0].set_yticks(y, [p + (" (dev)" if p == DEV_PAIR else "") for p in order])
    axes[0].invert_yaxis()
    axes[0].legend(loc="lower left", fontsize=7)
    fig.suptitle("Per pair: gross vs net mean per trade (net = gross + swap − commission)", x=0.01, ha="left")
    _caption(fig, cfg)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    return fig
