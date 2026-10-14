"""Builds `study3_report.ipynb` via nbformat: the study 3 report (task 9.1; design D10).

It reads only outputs: the study run (`outputs/study3/run`), the tick-by-tick run (`outputs/study3/ticks`), the
validation evidence (`outputs/study3/validation`) and the deviations log. Nothing is re-estimated. The Holm steps
and each pass or fail are recomputed from the stored p-values and checks with the frozen `analysis.decision.holm`,
and checked against `results.json`.

Regenerate and execute (from the strategy root, `strategies/MW-patterns-forex`):

    uv run python notebooks/build_notebook_study3.py
    uv run python -m jupyter nbconvert --to notebook --execute --inplace \\
        --ExecutePreprocessor.timeout=600 notebooks/study3_report.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("study3_report.ipynb")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Study 3: S2-0 trend following on USDJPY, with a minimum-gap filter (directive-s3 v1)

**This study is exploratory, not confirmatory.** Both ideas it tests came from looking at USDJPY 2014-2026, the only
data it uses, and the 0.042 gap cut-off was chosen on part of that data (2015-09 to 2021-03). No test on this data can
confirm an idea the data suggested. A pass is **not** evidence of an edge: it only means the idea survived exact tests
with fixed rules, and is worth a confirmatory study on new data (USDJPY before 2013-07, or a period after 2026-09-30)
under its own directive. A fail drops the idea, with no re-tuning on this data.

**The strategies** (`docs/directive-s3.md`; OpenSpec change `study3-usdjpy-trend-gap-filter`; Jira TSR-37):
* **S2-0**, frozen at `mw-s2-freeze`: a 20/50 moving-average crossover on bid closes. A crossover counts only if it
  points the other way from the last counted one. Entry at the next open, a fixed stop at 3 × ATR(14) (Wilder's average
  true range, how much price normally moves per bar), exit at the next counted crossover or the stop.
* **S2-0G**, 1h only: S2-0 minus the crossovers whose MA gap, |SMA20 − SMA50| ÷ ATR(14), is below 0.042. A skipped
  crossover still closes the open trade.

**The tests**, on all trades entered from 2014-01-01 to 2026-09-30, with spread, commission and historical swaps:
* **H1-15m, H1-1h (timing):** S2-0's net mean per trade is above 0, and its direction beats a coin flip: **p_rd**,
  10,000 replications choosing each crossover's long or short outcome at random.
* **H2 (the filter, 1h):** S2-0G's net mean per trade is above 0 and above S2-0's, and S2-0G's Sharpe beats random
  subsets of S2-0's trades with the same numbers of longs and shorts: **p_rf**, 10,000 draws.
* **Holm** over the three p-values at 5% overall (thresholds 0.0167, 0.025, 0.05). A test passes only if its own checks
  hold and its p-value passes its Holm step.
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
from analysis.decision import holm

RUN, TICKS, VAL = ROOT / "outputs/study3/run", ROOT / "outputs/study3/ticks", ROOT / "outputs/study3/validation"
res = json.loads((RUN / "results.json").read_text())
pct = lambda x: None if x is None else 100 * x
print("commit:", res["commit"], "| freeze tag:", res["freeze_tag"], "| replications:", res["n_rep"])
print("seeds:", res["seeds"])
""")

md("## The tests")

code("""
fam = res["family"]
rows = []
for k in ("H1-15m", "H1-1h", "H2"):
    f = fam[k]
    rows.append({"test": k, "p-value": f["p"], "Holm rank": f["rank"], "threshold": f["threshold"],
                 "passes Holm step": f["passed"], **{f"check: {c}": v for c, v in f["checks"].items()},
                 "PASS": f["passed_test"]})
tests = pd.DataFrame(rows).set_index("test")
# recompute the Holm steps and the verdicts from the stored p-values and checks
h = holm({k: fam[k]["p"] for k in fam})
for k in fam:
    assert h[k]["passed"] == fam[k]["passed"] and h[k]["threshold"] == fam[k]["threshold"]
    assert fam[k]["passed_test"] == (h[k]["passed"] and all(fam[k]["checks"].values()))
tests.T
""")

md("""
### Power: the smallest effect each test would detect 80% of the time

(2.128 + 0.842) × SE, where SE is the standard deviation of the test statistic across its 10,000 replications.
For p_rd the effect is in net return per trade above the coin-flip mean; for p_rf, in Sharpe above the random-subset
mean. For a failed test, "too little data to tell" means the observed effect was below this size.
""")

code("""
def scale(k):
    return 100.0 if k.startswith("H1") else 1.0   # H1 in % per trade, H2 in Sharpe

pw = pd.DataFrame({k: {"unit": "% per trade" if k.startswith("H1") else "Sharpe (daily MTM)",
                       "observed": scale(k) * fam[k]["test"]["observed"], "null mean": scale(k) * fam[k]["test"]["null_mean"],
                       "observed effect": scale(k) * fam[k]["power"]["observed_effect"], "SE": scale(k) * fam[k]["power"]["se"],
                       "smallest detectable effect": scale(k) * fam[k]["power"]["min_detectable_effect"],
                       "verdict if failed": fam[k]["power"].get("verdict", "(passed)")} for k in fam}).T
pw
""")

md("""
## Results by strategy and stability period

Net figures, in % of the USD 100,000 per trade. Sharpe and maximum drawdown come from the daily marked-to-market
series. Time in the market is the share of the period's 15-minute bars with a position open. A trade belongs to the
period in which it was entered: P1 2014-01-01 to 2018-03-31, P2 2018-04-01 to 2022-06-30, P3 2022-07-01 to 2026-09-30.
""")

code("""
rows = []
for s, per in res["reported"].items():
    for p, sides in per.items():
        for side, a in sides.items():
            rows.append({"strategy": s, "period": p, "side": side, "trades": a["n"], "mean %": pct(a["mean"]),
                         "total %": pct(a["total"]), "Sharpe": a["sharpe"], "max DD %": pct(a["max_drawdown"]),
                         "win rate": a["win_rate"], "time in market": a["time_in_market"],
                         "swap share of P&L": a["swap_share"]})
rep = pd.DataFrame(rows)
pd.options.display.float_format = "{:,.4f}".format
rep[rep.side == "all"].drop(columns="side").set_index(["strategy", "period"])
""")

code("""
rep[rep.side != "all"].set_index(["strategy", "period", "side"])[["trades", "mean %", "total %", "win rate"]]
""")

code("""
fig, ax = plt.subplots(figsize=(11, 4.5))
for tf, cols in (("15m", ["S2-0"]), ("1h", ["S2-0", "S2-0G"])):
    d = pd.read_csv(RUN / f"daily_{tf}.csv", index_col="session", parse_dates=True)
    for c in cols:
        ax.plot(d.index, 100 * d[c].cumsum(), label=f"{c} {tf}")
for p in ("2018-04-01", "2022-07-01"):
    ax.axvline(pd.Timestamp(p), color="grey", lw=0.8, ls=":")
ax.set_ylabel("cumulative net P&L, % of notional"); ax.legend(); ax.grid(alpha=0.3)
ax.set_title("Daily marked-to-market P&L (stability period boundaries dotted)")
plt.show()
""")

md("### P&L per calendar year (daily marked-to-market, % of notional)")

code("""
yr = pd.read_csv(RUN / "pnl_by_year.csv")
t = yr.pivot(index="year", columns="strategy", values="total") * 100
t
""")

md("""
## The gap filter

Crossovers S2-0G kept and skipped on 1h, the share of S2-0's P&L it kept, and the skipped trades on their own.
If the idea is right, the skipped trades should lose money on average.
""")

code("""
g = pd.DataFrame(res["gap_filter"]).T
g["skipped_mean %"] = 100 * g["skipped_mean"].astype(float)
g["skipped_total %"] = 100 * g["skipped_total"].astype(float)
g[["kept", "skipped", "share_of_s20_pnl_kept", "skipped_mean %", "skipped_total %"]]
""")

md("""
### Extra result: H2 on trades entered from 2021-03-01

The only part of the window the cut-off was not chosen on. Reported only: it is not in the family and has no Holm
correction.
""")

code("""
e = res["extra_h2_from_2021_03_01"]
pd.Series({"p_rf": e["test"]["p_rf"], "observed Sharpe": e["test"]["observed"], "null mean": e["test"]["null_mean"],
           "S2-0 trades": e["test"]["n_candidates"], "S2-0G kept": e["test"]["n_kept"],
           **{f"check: {k}": v for k, v in e["checks"].items()}, "p below 0.05": e["p_below_0.05"]})
""")

md("""
## Buy-and-hold (reported, not tested)

Long USD 100,000 of USDJPY over the period, with commission and historical swaps, and the same figure scaled by S2-0's
time in the market on each timeframe.
""")

code("""
bh = pd.DataFrame(res["buy_and_hold"]).T * 100
bh.columns = [c + " %" for c in bh.columns]
bh
""")

md("""
## Years where USDJPY fell

A falling year is a New York calendar year whose last 1h bid close is below its first (from the window's first bar in
2014, to its last bar in 2026). Making money in these years is the clearest sign of timing rather than drift.
""")

code("""
rows = []
for y, v in res["falling_years"].items():
    for s in ("S2-0 15m", "S2-0 1h"):
        x = v[s] or {}
        rows.append({"year": int(y), "first close": v["first_close"], "last close": v["last_close"], "strategy": s,
                     "total %": pct(x.get("total")), "longs %": pct(x.get("long")), "shorts %": pct(x.get("short"))})
fy = pd.DataFrame(rows)
display(fy.set_index(["year", "strategy"]))
print("total over the falling years, %:")
fy.groupby("strategy")[["total %", "longs %", "shorts %"]].sum()
""")

md("""
## Tick-by-tick check (JForex tester)

The Java strategy (`java/jforex/MwStudy3Strategy.java`) traded S2-0 and S2-0G on 1h in the JForex tester, with real
orders and tick-by-tick fills, over the whole window, on its own signals from JForex's candles. Each trade is
re-priced with the study's commission and the historical swap table. This check changes no pass or fail; a change of
sign of the net mean per trade is flagged.
""")

code("""
sp = TICKS / "summary.json"
if sp.exists():
    tk = json.loads(sp.read_text())
    rows = []
    for s, v in tk["strategies"].items():
        rows.append({"strategy": s, "Python trades": v["python"]["n"], "TICKS trades": v["ticks"]["n"],
                     "Python mean %": pct(v["python"]["mean"]), "TICKS mean %": pct(v["ticks"]["mean"]),
                     "TICKS - Python mean %": pct(v["ticks"]["mean"] - v["python"]["mean"]),
                     "Python total %": pct(v["python"]["total"]), "TICKS total %": pct(v["ticks"]["total"]),
                     "sign change": v["sign_change"]})
    display(pd.DataFrame(rows).set_index("strategy"))
else:
    print("The tick-by-tick run is missing (see the deviations).")
""")

md("## Validation (before the freeze)")

code("""
chk = json.loads((VAL / "check.json").read_text())
j = chk["java_1h"]
print("S2-0 equals the frozen S2 run:", chk["frozen_s2_15m"]["equal"], "(15m),", chk["frozen_s2_1h"]["equal"], "(1h)")
print("own-direction outcome equals the real trade:", chk["own_direction_15m"]["all_identical"],
      chk["own_direction_1h"]["all_identical"])
print("Python vs Java, same candles: passed =", j["logic"]["passed"], "| common counted crossovers",
      j["logic"]["crossovers_common"], "| max gap difference", f"{j['logic']['max_gap_diff']:.2g}",
      "| tie cases", len(j["logic"]["tie_rule_cases"]))
print("Python vs Java, exported bars: decisions agree =", j["decisions_agree_on_exported_bars"],
      "| untraced differences", len(j["untraced_data_mismatches"]), "| overall passed =", j["passed"])
print("crossovers within 1e-6 of 0.042:", len(j["logic"]["near_cutoff"]))
""")

md("## Deviations")

code("""
from IPython.display import Markdown
Markdown((ROOT / "docs/deviations-s3.md").read_text())
""")

nb = nbf.v4.new_notebook()
nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
