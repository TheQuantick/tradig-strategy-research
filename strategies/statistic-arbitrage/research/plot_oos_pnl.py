"""Cumulative P&L charts of the 2004-2014 out-of-sample test (docs/oos-2004-2014-outcome.md), one panel per timeframe.

Reads outputs/oos-2004-2014/trades_{tf}.parquet and writes outputs/oos-2004-2014/pnl_by_timeframe.png.
Run from strategies/statistic-arbitrage/:  uv run python -m research.plot_oos_pnl
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "outputs" / "oos-2004-2014"
TFS = ("15m", "1h", "4h")
NET, GROSS = "#2a78d6", "#eb6834"                   # validated pair (dataviz reference palette, slots 1-2)
INK, MUTED, GRID, AXIS, SURFACE = "#0b0b0b", "#898781", "#e1e0d9", "#c3c2b7", "#fcfcfb"


def main() -> None:
    fig, axes = plt.subplots(len(TFS), 1, figsize=(11, 9.5), sharex=True, facecolor=SURFACE)
    for ax, tf in zip(axes, TFS):
        tr = pd.read_parquet(OUT / f"trades_{tf}.parquet")
        t = pd.to_datetime(tr["exit_t"], unit="ms")
        net, gross = 1e4 * tr["net"].cumsum(), 1e4 * tr["gross"].cumsum()
        ax.set_facecolor(SURFACE)
        ax.axhline(0, color=AXIS, lw=1)
        ax.plot(t, gross, color=GROSS, lw=2, label="Before costs (mid prices)")
        ax.plot(t, net, color=NET, lw=2, label="After all costs")
        for y, name in ((gross.iat[-1], "before costs"), (net.iat[-1], "after costs")):
            ax.annotate(f"{y:+,.0f} bp {name}", (t.iat[-1], y), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=8.5, color=INK)
        ax.set_title(f"{tf}: {len(tr)} trades, mean {1e4 * tr['net'].mean():+.1f} bp per trade after all costs",
                     loc="left", fontsize=10.5, color=INK)
        ax.set_ylabel("cumulative bp of\nAUDUSD notional", fontsize=9, color=MUTED)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.tick_params(colors=MUTED, labelsize=8.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(AXIS)
    axes[0].legend(frameon=False, fontsize=9, loc="lower left", labelcolor=INK)
    fig.suptitle("AUDUSD/USDCAD Kalman spread, out-of-sample 2004–2014: cumulative P&L per timeframe",
                 x=0.01, ha="left", fontsize=12, color=INK)
    fig.text(0.01, 0.005, "Trades are not compounded; each adds its P&L in bp of leg A's notional. "
             "Costs: bid/ask fills, commission 0.0035% per leg per fill, rebuilt swaps.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.02, 0.88, 0.97))
    fig.savefig(OUT / "pnl_by_timeframe.png", dpi=130, facecolor=SURFACE)


if __name__ == "__main__":
    main()
