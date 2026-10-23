"""Charts for the statistical arbitrage research notebook.

An episode chart has three panels sharing the time axis:

1. Prices: A and B as % change from the first bar shown. For display only, B is multiplied by
   k = sign * (std of A returns) / (std of B returns), measured on the BETA_WINDOW bars before the
   chart starts: a negatively correlated B is flipped and both lines get the same volatility, so
   when the pair is correlated they move together. (The trades use the regression hedge ratio.)
   Trade entries and exits are marked on A's line.
2. Spread z-score, with the entry (+-2), exit (0) and stop (+-3.5) levels; trades are shaded.
3. Rolling return correlation (sign-adjusted), with the correlated and decorrelated thresholds.

The decorrelated phase is shaded red in every panel.
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import statarb as s

CONTEXT_BARS = 150
C_A, C_B, C_LOW = "#1f5fa8", "#d07a1f", "#e8b4b4"
C_WIN, C_LOSS = "#2e8b57", "#c0392b"


def episode_window(ep: s.Episode, n: int, context: int = CONTEXT_BARS) -> tuple[int, int]:
    lo = max(ep.high1_start, ep.low_start - context)
    hi = min(ep.high2_end, ep.low_end + context, n - 1)
    return lo, hi


def pick_episodes(eps: list[s.Episode], trades: pd.DataFrame, n: int,
                  context: int = CONTEXT_BARS) -> list[tuple[str, s.Episode]]:
    """Two episodes to draw, each with at least one trade entry in view when possible.

    - 'deepest': the lowest correlation during the decorrelated phase (the most extreme break).
    - 'typical': the decorrelated phase whose length is closest to the median length.
    Both are chosen before looking at any trade outcome, so the pick does not favour winners.
    """
    entries = trades["entry"].to_numpy() if len(trades) else np.array([], dtype=int)

    def has_trade(e):
        lo, hi = episode_window(e, n, context)
        return bool(((entries >= lo) & (entries <= hi)).any())

    pool = [e for e in eps if has_trade(e)] or list(eps)
    if not pool:
        return []
    deepest = min(pool, key=lambda e: e.rho_min)
    med = np.median([e.low_end - e.low_start + 1 for e in eps])
    rest = [e for e in pool if e is not deepest]
    if not rest:
        return [("deepest", deepest)]
    typical = min(rest, key=lambda e: abs(e.low_end - e.low_start + 1 - med))
    return [("deepest", deepest), ("typical", typical)]


def plot_episode(axes, d: pd.DataFrame, ind: pd.DataFrame, trades: pd.DataFrame,
                 ep: s.Episode, a: str, b: str, context: int = CONTEXT_BARS,
                 scale_window: int = s.BETA_WINDOW):
    """Draws one episode against bar number, so weekends and data gaps take no space."""
    lo, hi = episode_window(ep, len(ind), context)
    w = ind.iloc[lo:hi + 1]
    x = np.arange(lo, hi + 1)
    k = s.vol_scale(ind, lo, scale_window)
    pa = 100 * (np.exp(w["la"] - w["la"].iat[0]) - 1)
    pb = 100 * k * (np.exp(w["lb"] - w["lb"].iat[0]) - 1)
    ax_p, ax_z, ax_r = axes
    for ax in axes:
        ax.axvspan(ep.low_start, ep.low_end, color=C_LOW, alpha=0.45, lw=0)
        ax.grid(alpha=0.25)

    ax_p.plot(x, pa.to_numpy(), color=C_A, lw=1.1, label=a)
    ax_p.plot(x, pb.to_numpy(), color=C_B, lw=1.1, label=f"{b} x {k:+.2f} (display scale)")
    ax_p.set_ylabel("% change")
    ax_p.legend(loc="best", fontsize=8, frameon=False)

    ax_z.plot(x, w["z"].to_numpy(), color="#444", lw=0.9)
    for lvl, ls in ((s.Z_ENTRY, "--"), (-s.Z_ENTRY, "--"), (s.Z_STOP, ":"), (-s.Z_STOP, ":")):
        ax_z.axhline(lvl, color="#888", lw=0.8, ls=ls)
    ax_z.axhline(0, color="#888", lw=0.8)
    ax_z.set_ylabel("spread z")
    ax_z.set_ylim(-6, 6)

    ax_r.plot(x, w["rho_adj"].to_numpy(), color="#5a3d8a", lw=1.0)
    ax_r.axhline(s.RHO_HIGH, color=C_WIN, lw=0.8, ls="--")
    ax_r.axhline(s.RHO_LOW, color=C_LOSS, lw=0.8, ls="--")
    ax_r.set_ylabel("correlation")
    ax_r.set_ylim(-1.05, 1.05)

    if len(trades):
        inview = trades[(trades["entry"] >= lo) & (trades["entry"] <= hi)]
        label = len(inview) <= 6
        for tr in inview.itertuples():
            col = C_WIN if tr.net > 0 else C_LOSS
            ax_z.axvspan(tr.entry, min(tr.exit, hi), color=col, alpha=0.18, lw=0)
            i0 = tr.entry - lo
            ax_p.scatter(tr.entry, pa.iat[i0], marker="^" if tr.side > 0 else "v", color=col, s=45, zorder=5)
            if tr.exit <= hi:
                i1 = tr.exit - lo
                ax_p.scatter(tr.exit, pa.iat[i1], marker="x", color=col, s=40, zorder=5)
                if label:
                    ax_p.annotate(f"{tr.net * 1e4:+.0f} bp", (tr.exit, pa.iat[i1]), fontsize=7,
                                  color=col, xytext=(3, 3), textcoords="offset points")

    ticks = np.linspace(lo, hi, 6).astype(int)
    fmt = "%Y-%m-%d" if (ind.index[hi] - ind.index[lo]).days > 20 else "%m-%d %H:%M"
    ax_r.set_xticks(ticks, [f"{ind.index[i]:{fmt}}" for i in ticks], rotation=30, fontsize=8)
    ax_r.set_xlim(lo, hi)


def episode_figure(d, ind, trades, eps, a, b, tf, context=CONTEXT_BARS, scale_window=s.BETA_WINDOW,
                   label=""):
    picked = pick_episodes(eps, trades, len(ind), context)
    if not picked:
        print(f"{a}/{b} {tf}: no correlated -> decorrelated -> correlated episode")
        return None
    fig, axes = plt.subplots(3, len(picked), figsize=(7.5 * len(picked), 7.5), sharex="col",
                             squeeze=False, gridspec_kw={"height_ratios": [2.2, 1.3, 1]})
    for c, (kind, ep) in enumerate(picked):
        plot_episode(axes[:, c], d, ind, trades, ep, a, b, context, scale_window)
        start, end = ind.index[ep.low_start], ind.index[ep.low_end]
        axes[0, c].set_title(f"{a} / {b}  {tf}{label}  {kind} episode\ndecorrelated {start:%Y-%m-%d %H:%M} -> "
                             f"{end:%Y-%m-%d %H:%M}  ({ep.low_end - ep.low_start + 1} bars, "
                             f"min corr {ep.rho_min:+.2f}, hedge beta {ind['beta'].iat[ep.low_start]:+.2f})", fontsize=9)
    fig.text(0.01, 0.005, "markers: up = long spread (buy A), down = short spread (sell A), x = exit\n"
             "green = net win, red = net loss; red band = decorrelated phase\n"
             "x axis = bars (weekends take no space)", fontsize=8, color="#555")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    return fig


def event_study(ind: pd.DataFrame, eps: list[s.Episode], anchor: str, span: int = 150) -> pd.DataFrame:
    """Median |z| and median correlation around each episode's start or end of decorrelation.

    anchor is 'low_start' (correlation breaks) or 'low_end' (correlation returns); column k of
    the result is the bar offset from that anchor.
    """
    z, r = ind["z"].abs().to_numpy(), ind["rho_adj"].to_numpy()
    zs, rs = [], []
    for e in eps:
        c = getattr(e, anchor)
        if c - span < 0 or c + span >= len(z):
            continue
        zs.append(z[c - span:c + span + 1])
        rs.append(r[c - span:c + span + 1])
    off = np.arange(-span, span + 1)
    if not zs:
        return pd.DataFrame(index=off, columns=["abs_z", "rho_adj", "n"])
    return pd.DataFrame({"abs_z": np.nanmedian(zs, axis=0), "rho_adj": np.nanmedian(rs, axis=0),
                         "n": len(zs)}, index=off)
