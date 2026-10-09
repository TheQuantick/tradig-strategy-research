"""Builds `s2_report.ipynb` via nbformat: the S2 GO/NO-GO report (task 9.1; design D10).

It reads only outputs written from the freeze: the confirmatory run (`outputs/s2/confirmatory`), the USDJPY
development run (`outputs/s2/usdjpy`), the validation evidence (`outputs/s2/validation`) and the deviations log.
Nothing is re-estimated, except that each GO/NO-GO is recomputed from the stored p-values and means with the
frozen `analysis/s2_decision.py` and checked against `decision.json`.

Regenerate and execute (from the strategy root, `strategies/MW-patterns-forex`):

    uv run python notebooks/build_notebook_s2.py
    uv run python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=600 notebooks/s2_report.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("s2_report.ipynb")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# M/W patterns, S2: does a trend strategy do better when it listens to the patterns?

**Strategy:** "S2, trend with pattern filter (directive-s2 v1)" (`docs/directive-s2.md`; OpenSpec change
`s2-trend-pattern-filter-go-nogo`; Jira TSR-26..34 under TSR-11).

**The three versions** share one trend strategy: a 20/50 moving-average crossover on bid closes, entry at the next
open, a fixed stop at 3 × ATR(14) (Wilder's average true range, how much price normally moves per bar), exit at
the opposite crossover or the stop.
* **S2-0** takes every crossover. It is the yardstick, never judged.
* **S2-A, "confirm"**, takes a crossover only if an S1-modified pattern breakout pointed the same way in the
  crossover bar or the 19 bars before it.
* **S2-B, "veto"**, skips a crossover if the latest breakout in that window pointed the other way.

**The test** (spec `s2-go-decision`, fixed before the freeze). Only S2-A, on 15m, 1h and 4h, ten pairs pooled
(all eleven except USDJPY), trades from 2014-01-01 to 2026-09-30. A timeframe is GO only if all three hold:
1. S2-A's net mean per trade, after spread, commission and swaps, is above 0.
2. S2-A beats S2-0 on Sharpe: **p_sharpe**, a paired stationary bootstrap of the pooled daily returns
   (10,000 resamples).
3. S2-A beats random filters that take the same number of long and short crossovers on each pair: **p_rf**
   (10,000 draws). This rules out a gain that comes only from trading less.

**p = max(p_sharpe, p_rf)**, with a Holm step-down over the three timeframes at α = 0.05 (thresholds 0.0167,
0.025, 0.05). S2-B and 1d are extra results.
""")

code("""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path.cwd() if (Path.cwd() / "outputs").exists() else Path.cwd().parent
sys.path.insert(0, str(ROOT))
from analysis.s2_decision import VERDICT_TIMEFRAMES, go_decision

CONF, DEV, VAL = ROOT / "outputs/s2/confirmatory", ROOT / "outputs/s2/usdjpy", ROOT / "outputs/s2/validation"
TFS = ("15m", "1h", "4h", "1d")
decision_file = json.loads((CONF / "decision.json").read_text())
tests = {tf: json.loads((CONF / tf / "tests.json").read_text()) for tf in TFS}
dev = {tf: json.loads((DEV / tf / "tests.json").read_text()) for tf in TFS}
pct = lambda x: None if x is None else round(100 * x, 5)
# Categorical slots 1-3 of the reference palette, validated on the light surface (S2-B's aqua is below 3:1,
# so it is also dashed, and every figure has a legend and a table of final values).
VERS = ("S2-0", "S2-A", "S2-B")
STYLE = {"S2-0": {"color": "#2a78d6", "lw": 1.3, "ls": "-"}, "S2-A": {"color": "#eb6834", "lw": 1.3, "ls": "-"},
         "S2-B": {"color": "#1baf7a", "lw": 1.3, "ls": (0, (4, 2))}}
INK, INK_2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
FIG = ROOT / "outputs/figures/s2"
FIG.mkdir(parents=True, exist_ok=True)
pd.set_option("display.width", 200)
""")

md("## Provenance")
code("""
print("freeze tag :", decision_file["freeze_tag"])
print("freeze hash:", decision_file["freeze_hash"])
print("run from   :", decision_file["head"], "(HEAD = tag)" if decision_file["head"] == decision_file["freeze_hash"] else "(after the freeze)")
print("pairs      :", ", ".join(decision_file["pairs"]))
print("window     :", decision_file["study_start_ny"], "->", decision_file["end_ny"], "New York")
assert all(t["freeze_hash"] == decision_file["freeze_hash"] for t in tests.values())
""")

md("""
## The decision

Each GO/NO-GO below is recomputed from the stored p-values and means with `analysis/s2_decision.py`, and checked
against `decision.json`.
""")
code("""
p = {tf: tests[tf]["S2-A"]["p"] for tf in VERDICT_TIMEFRAMES}
mean = {tf: tests[tf]["versions"]["S2-A"]["mean"] for tf in VERDICT_TIMEFRAMES}
recomputed = go_decision(p, mean)
for tf in VERDICT_TIMEFRAMES:
    assert recomputed[tf]["go"] == decision_file["decision"][tf]["go"]
    assert recomputed[tf]["threshold"] == decision_file["decision"][tf]["threshold"]
go_table = pd.DataFrame([{
    "timeframe": tf, "S2-A trades": tests[tf]["versions"]["S2-A"]["n"],
    "S2-A net mean/trade %": pct(mean[tf]), "S2-0 net mean/trade %": pct(tests[tf]["versions"]["S2-0"]["mean"]),
    "p_sharpe": round(tests[tf]["S2-A"]["p_sharpe"], 4), "p_rf": round(tests[tf]["S2-A"]["p_rf"], 4),
    "p": round(p[tf], 4), "Holm rank": recomputed[tf]["rank"], "Holm threshold": round(recomputed[tf]["threshold"], 4),
    "check 1 (mean > 0)": mean[tf] > 0, "result": "GO" if recomputed[tf]["go"] else "NO-GO"} for tf in VERDICT_TIMEFRAMES])
go_table
""")

md("""
## Sharpe against S2-0, and against random filters

`Sharpe diff` is S2-A's Sharpe minus S2-0's on the pooled daily series (annualised). The random-filter columns
give the mean and spread of the Sharpe of 10,000 random filters with S2-A's long and short counts. S2-B and 1d are
shown for completeness and are not part of the decision.
""")
code("""
rows = []
for tf in TFS:
    for v in ("S2-A", "S2-B"):
        t = tests[tf][v]
        rows.append({"timeframe": tf, "version": v, "in decision": v == "S2-A" and tf in VERDICT_TIMEFRAMES,
                     "Sharpe": round(tests[tf]["versions"][v]["sharpe"], 3), "S2-0 Sharpe": round(tests[tf]["versions"]["S2-0"]["sharpe"], 3),
                     "Sharpe diff": round(t["observed_sharpe_diff"], 3), "bootstrap SE": round(t["se"], 3),
                     "p_sharpe": round(t["p_sharpe"], 4), "random filters: mean Sharpe": round(t["rf_null_mean"], 3),
                     "random filters: SD": round(t["rf_null_sd"], 3), "p_rf": round(t["p_rf"], 4), "p": round(t["p"], 4)})
pd.DataFrame(rows)
""")

md("""
## Could we have seen an effect? (power)

The smallest Sharpe improvement over S2-0 that the test would detect 80% of the time:
(z(1 − α) + z(0.80)) × the bootstrap standard error of the Sharpe difference. It is given at the strictest
threshold, 0.0167, fixed before the run, and at the Holm threshold each timeframe was actually compared with.
""")
code("""
pd.DataFrame([{"timeframe": tf, "observed Sharpe diff": round(tests[tf]["S2-A"]["observed_sharpe_diff"], 3),
               "SE": round(decision_file["decision"][tf]["power"]["se"], 3),
               "min detectable at 0.0167": round(decision_file["decision"][tf]["power"]["mde_at_strictest"], 3),
               "min detectable at own threshold": round(decision_file["decision"][tf]["power"]["mde_at_threshold"], 3)}
              for tf in VERDICT_TIMEFRAMES])
""")

md("""
## Is it the pattern, or just momentum? (matched momentum control)

A filter that ignores patterns keeps, on each pair, the crossovers that came after the strongest move in their
direction over the same 20-bar window, in S2-A's long and short numbers. If S2-A does not beat it, its result
cannot be told apart from momentum.
""")
code("""
pd.DataFrame([{"timeframe": tf, "S2-A Sharpe": round(m["version_sharpe"], 3), "control Sharpe": round(m["sharpe"], 3),
               "S2-A mean %": pct(m["version_mean"]), "control mean %": pct(m["mean"]), "trades": m["n"],
               "in common": m["common"], "share in common": round(m["common_share"], 3), "S2-A beats control": m["s2a_beats_control"]}
              for tf in TFS for m in [tests[tf]["momentum_control"]]])
""")

md("## Extra results")
md("### Each version on its own")
code("""
rows = []
for tf in TFS:
    for v in ("S2-0", "S2-A", "S2-B"):
        x = tests[tf]["versions"][v]
        rows.append({"timeframe": tf, "version": v, "trades": x["n"], "net mean/trade %": pct(x["mean"]), "Sharpe": round(x["sharpe"], 3),
                     "share of crossovers taken": round(x["share_accepted"], 3), "rejected: n": x["n_rejected"],
                     "rejected: mean %": pct(x["mean_rejected"]), "time in market": round(x["time_in_market"], 3),
                     "closed at end of data": tests[tf]["closed_at_end"][v]})
pd.DataFrame(rows)
""")
md("""
*Time in market* is the share of (pair, trading day) cells with an open position. *Rejected* means the S2-0 trades
the version did not take.
""")

md("### Longs and shorts")
code("""
pd.DataFrame([{"timeframe": tf, "version": v, "long n": x["long"]["n"], "long mean %": pct(x["long"]["mean"]),
               "short n": x["short"]["n"], "short mean %": pct(x["short"]["mean"])}
              for tf in TFS for v in ("S2-0", "S2-A", "S2-B") for x in [tests[tf]["versions"][v]]])
""")

md("### Each pair on its own (S2-A, Holm across the ten pairs; the best pair must be below 0.005)")
code("""
rows = [{"timeframe": tf, "pair": k, "S2-A trades": v["n"], "mean %": pct(v["mean"]), "p_sharpe": round(v["p_sharpe"], 4),
         "p_rf": round(v["p_rf"], 4), "p": round(v["p"], 4), "Holm threshold": round(v["holm_threshold"], 4), "passed": v["holm_passed"]}
        for tf in TFS for k, v in sorted(tests[tf]["per_pair"].items(), key=lambda kv: kv[1]["p"])]
per_pair = pd.DataFrame(rows)
print("pairs passing Holm:", int(per_pair["passed"].sum()))
per_pair
""")

md("### Cumulative pooled daily return (sum over the ten pairs, % of the 100,000 USD notional)")
code("""
fig, axes = plt.subplots(2, 2, figsize=(12, 7), sharex=True)
for ax, tf in zip(axes.ravel(), TFS):
    d = pd.read_csv(CONF / tf / "daily.csv", index_col=0, parse_dates=True)
    for v in VERS:
        ax.plot(d.index, 100 * d[v].cumsum(), label=v, **STYLE[v])
    ax.axhline(0, color="#52514e", lw=0.6)
    ax.set_title(tf); ax.set_ylabel("cumulative %")
axes[0, 0].legend(frameon=False)
fig.tight_layout()
""")

md("""
### Cumulative net P&L per instrument and timeframe

Each panel is one instrument: the ten pooled pairs, then USDJPY, the development pair (from its own run, never in
the decision). The lines are the running sum of the daily marked-to-market net returns, in % of the 100,000 USD
notional, after spread, commission and swaps. Each panel has its own vertical scale, so compare shapes within a
panel, and use the table below for levels across panels. Figures are saved to `outputs/figures/s2/`.
""")
code("""
def instrument_daily(tf):
    conf = pd.read_csv(CONF / tf / "daily.csv", index_col=0, parse_dates=True)
    dev_d = pd.read_csv(DEV / tf / "daily.csv", index_col=0, parse_dates=True)
    pairs = decision_file["pairs"]
    out = {p: conf[[f"{p}_{v}" for v in VERS]].set_axis(VERS, axis=1) for p in pairs}
    out["USDJPY"] = dev_d[[f"USDJPY_{v}" for v in VERS]].set_axis(VERS, axis=1)
    return out

final_rows = []
for tf in TFS:
    data = instrument_daily(tf)
    fig, axes = plt.subplots(3, 4, figsize=(15, 9.5), sharex=True)
    for ax, (pair, d) in zip(axes.ravel(), data.items()):
        cum = 100 * d.cumsum()
        for v in VERS:
            ax.plot(cum.index, cum[v], label=v, **STYLE[v])
        ax.axhline(0, color=INK_2, lw=0.6)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.set_title(pair + (" (development pair)" if pair == "USDJPY" else ""), fontsize=10, color=INK, loc="left")
        ax.tick_params(labelsize=8, colors=INK_2)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        final_rows.append({"timeframe": tf, "instrument": pair, **{f"{v} %": round(cum[v].iloc[-1], 2) for v in VERS}})
    axes[1, 3].tick_params(labelbottom=True)  # the panel below it holds the legend
    legend_ax = axes.ravel()[-1]
    legend_ax.axis("off")
    legend_ax.legend(*axes.ravel()[0].get_legend_handles_labels(), loc="center", frameon=False, fontsize=11,
                     title=f"{tf} bars, cumulative net P&L, % of notional")
    for ax in axes[:, 0]:
        ax.set_ylabel("%", fontsize=9, color=INK_2)
    fig.suptitle(f"S2 cumulative net P&L per instrument, {tf}, 2014-01 to 2026-09", fontsize=13, color=INK, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(FIG / f"cum_pnl_per_instrument_{tf}.png", dpi=130)
    plt.show()
""")
md("**Final cumulative net P&L (% of notional) per instrument and timeframe**, the values each panel ends at:")
code("""
final = pd.DataFrame(final_rows)
final.to_csv(FIG / "cum_pnl_final_per_instrument.csv", index=False)
final.pivot(index="instrument", columns="timeframe", values=[f"{v} %" for v in VERS]).reindex(columns=TFS, level=1)
""")

md("## USDJPY, the development pair (never in the decision)")
code("""
pd.DataFrame([{"timeframe": tf, "S2-0 trades": d["versions"]["S2-0"]["n"], "S2-A trades": d["versions"]["S2-A"]["n"],
               "S2-A mean %": pct(d["versions"]["S2-A"]["mean"]), "S2-0 mean %": pct(d["versions"]["S2-0"]["mean"]),
               "p_sharpe": round(d["S2-A"]["p_sharpe"], 4), "p_rf": round(d["S2-A"]["p_rf"], 4), "p": round(d["S2-A"]["p"], 4)}
              for tf, d in dev.items()])
""")

md("""
## Validation

The Python engine and the Java reference agree on every breakout, crossover, filter decision and trade of all
three versions on USDJPY 15m, 1h and 4h, 2015-2020 (`outputs/s2/validation/README.md`). The table below is the
TICKS-mode check: the tester replays the BARS trades with real orders. The gap is the per-trade return in TICKS
mode minus BARS mode, without swaps. It is reported only.
""")
code("""
rows = []
for f in sorted(VAL.glob("ticks_USDJPY_*_2015_2020.jsonl")):
    tk = [json.loads(line) for line in f.read_text().splitlines()]
    gap = np.array([e["ret_without_swap"] - (e["bars_ret"] - e["bars_swap"]) for e in tk])
    _, _, tf, v, *_ = f.stem.split("_")
    rows.append({"timeframe": tf, "version": v, "orders": len(tk), "zero gap": int((np.abs(gap) < 1e-12).sum()),
                 "mean gap": gap.mean(), "SD gap": gap.std(ddof=1), "largest |gap|": np.abs(gap).max(),
                 "BARS stops": sum(e["bars_exit_reason"] == "stop" for e in tk),
                 "tester stops among them": sum(e["bars_exit_reason"] == "stop" and e["closed_by"] == "stop" for e in tk)})
pd.DataFrame(rows)
""")

md("## Deviations from the directive")
code("""
print((ROOT / "docs/deviations-s2.md").read_text())
""")

md("""
## Reading the result

* **Data honesty.** The ten pairs and dates were already used to judge S1, so the pattern signals on them are not
  fresh. The trend strategy and how the filter interacts with it are.
* **Scope.** The result is about this exact rule set: S1-modified breakouts as the filter, a 20/50 crossover, a
  20-bar window and a fixed 3 × ATR(14) stop. It says nothing about other filters, windows or stops.
* The findings are summarised in `docs/findings-s2.md`.
""")

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
