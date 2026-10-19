"""Cumulative OOS P&L curves for every pair and timeframe, gap off and on.

Reads outputs/performance/trades_{tf}_gap_{off,on}.csv and the labels in
outputs/decision.json; writes outputs/performance/pnl_curves_by_pair_timeframe.png.
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PERF = ROOT / "outputs" / "performance"
TIMEFRAMES = ["15m", "1h", "4h"]
GAPS = {"off": "#2a6fdb", "on": "#e8833a"}


def load_trades():
    trades = {}
    for tf in TIMEFRAMES:
        for gap in GAPS:
            df = pd.read_csv(PERF / f"trades_{tf}_gap_{gap}.csv")
            df["exit_time"] = pd.to_datetime(df["exit_time"], utc=True)
            trades[tf, gap] = df.sort_values("exit_time")
    return trades


def main():
    trades = load_trades()
    decision = json.loads((ROOT / "outputs" / "decision.json").read_text())["pairs"]
    pairs = sorted(decision)

    fig, axes = plt.subplots(len(pairs), len(TIMEFRAMES), figsize=(15, 2.6 * len(pairs)),
                             sharex=True, sharey=True)
    fig.patch.set_facecolor("#fcfcfa")
    for i, pair in enumerate(pairs):
        for j, tf in enumerate(TIMEFRAMES):
            ax = axes[i, j]
            ax.set_facecolor("#fcfcfa")
            ax.axhline(0, color="#bbbbbb", lw=1)
            notes = []
            for gap, color in GAPS.items():
                df = trades[tf, gap]
                df = df[df["pair"] == pair]
                stats = decision[pair][f"{tf}_{gap}"]
                if df.empty:
                    notes.append(f"gap {gap}: no trades")
                    continue
                cum = df["net_usd"].cumsum()
                ax.step(df["exit_time"], cum, where="post", color=color, lw=1.6,
                        label=f"gap {gap}")
                notes.append(f"gap {gap}: {len(df)} tr · {cum.iloc[-1]:+,.0f} USD · "
                             f"p {stats['p']:.3f} · {stats['label']}")
            ax.set_title(f"{pair} · {tf}", loc="left", fontsize=10, fontweight="bold")
            ax.text(0.01, 0.03, "\n".join(notes), transform=ax.transAxes, fontsize=7,
                    color="#444444", va="bottom")
            ax.grid(axis="y", color="#e4e4e4", lw=0.8)
            for side in ("top", "right"):
                ax.spines[side].set_visible(False)
            ax.yaxis.set_major_formatter(lambda v, _: f"${v / 1000:.0f}k")
            ax.xaxis.set_major_locator(mdates.YearLocator())
            ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
            if j == 0:
                ax.set_ylabel("Cum. P&L (USD)", fontsize=8)

    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=2, frameon=False, fontsize=10)
    fig.suptitle("Breakout with trend filter: cumulative OOS P&L by pair and timeframe",
                 x=0.01, y=0.998, ha="left", fontsize=14, fontweight="bold")
    fig.text(0.01, 0.9855, "Out-of-sample 2021-08-25 to 2026-09-30, by exit date, $100,000 "
             "notional per trade, after spread, commission and swaps. Same scale in every panel.",
             fontsize=9, color="#444444")
    fig.tight_layout(rect=(0, 0, 1, 0.982))
    out = PERF / "pnl_curves_by_pair_timeframe.png"
    fig.savefig(out, dpi=110, facecolor=fig.get_facecolor())
    print(out)


if __name__ == "__main__":
    main()
