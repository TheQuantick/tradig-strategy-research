"""Builds `insample_analysis.ipynb` via nbformat (change `add-regime-filter-holdout`, design D7).

In-sample check of the regime filter on 2020-09-01 → 2026-09-22: every complete
`regimeFilter=true` headless log in `outputs/messages-insample/` against the TSR-7 R1
run of the same cell. Descriptive only: the filter was found on this window (with
benchmark trades), so nothing here is a test; the confirmatory test is the 2014–2020
holdout (design D5). Every computation lives in `analysis/insample_compare.py` and
`analysis/regime_crosscheck.py`, every figure in `analysis/plots.py`. Figures go to
`outputs/figures/insample/`, tables to `outputs/metrics/insample/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_insample.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=900 notebooks/insample_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("insample_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_insample.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Regime filter, in-sample check on 2020–2026 (descriptive)

**Question** (OpenSpec change `add-regime-filter-holdout`, design D7): on the window the
filter was found on, using TSR-3 benchmark trades, does it also sort the Turtles strategy's
R1 positions?

**Filter** (frozen, design D1–D2): take an entry only when
* `ATR14 / close` at the signal bar ranks above 2/3 of its trailing 500 host bars, **and**
* the trade direction matches the sign of the last completed daily close minus its SMA50
  (Sunday merged into Monday).

**Setup.** R1 `UNITS_ONLY`, middle-band exit, 2020-09-01 → 2026-09-22, the same settings as
TSR-7. Filter-on runs are headless; the filter-off side is the TSR-7 R1 run of the same cell,
which the headless regression reproduced (design D3). P&L is in N, net of commission.

**Status.** In-sample and descriptive: no p-value, and nothing here can change the frozen filter,
the holdout grid or the D5 decision rule. USD/JPY was run first because it was the best TSR-7/TSR-8
cell, which is a selection; the other pairs follow (task 4A.3).

**Accept results only from _Restart Kernel and Run All_.**
""")

md("## 0. Provenance")
code("""
import sys, pathlib, datetime, platform, hashlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display, Image

ROOT = pathlib.Path.cwd().parent
sys.path.insert(0, str(ROOT))
from analysis import insample_compare as ic, regime_crosscheck as rc, plots as pl, tester_logs as tl

FIG = ROOT / "outputs" / "figures" / "insample"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "insample"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

CELLS = ic.find_cells()
logs = sorted({p for pair in CELLS.values() for p in pair})
sha = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in logs}
CFG = hashlib.sha256("".join(sha[p] for p in logs).encode()).hexdigest()[:12]
print(f"run at      {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"cells       {', '.join(f'{i} {t}' for i, t in CELLS)}")
print(f"config hash {CFG}  (sha256 over the {len(logs)} log files)")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
save_table(pd.DataFrame([dict(cell=f"{k[0]} {k[1]}", side=side, log=str(p.relative_to(ROOT)), sha256=sha[p][:16])
                         for k, pair in CELLS.items() for side, p in zip(("filter on", "TSR-7 R1"), pair)])
           .set_index("cell"), "provenance")
""")

md("""
## 1. Validation

Each filter-on log must have `regimeFilter=true` in its header, `ASSERTIONS PASS` (including
`REGIME_AVAILABLE`), the full window, and no position left open.
""")
code("""
rows = []
for (inst, tf), (on, off) in CELLS.items():
    p = tl.parse_log(on); h, s = p["header"], p["summary"]
    rows.append(dict(cell=f"{inst} {tf}", mode=h.get("mode"), exitMode=h.get("exitMode"),
                     regimeFilter=h.get("regimeFilter"), assertions=p["assertions"],
                     rangeStart=s.get("rangeStart"), rangeEnd=s.get("rangeEnd"), openAtEnd=s.get("openAtEnd"),
                     regimeEvaluated=s.get("regimeEvaluated"), regimeRejected=s.get("regimeRejected"),
                     regimeUnavailable=s.get("regimeUnavailable")))
validation = save_table(pd.DataFrame(rows).set_index("cell"), "validation")
validation
""")

md("""
## 2. Filter on vs filter off, per cell
""")
code("""
cell_tables = [ic.cell_table(on, off, f"{i} {t}") for (i, t), (on, off) in CELLS.items()]
cells = save_table(pd.concat(cell_tables), "cells")
cells.style.format(precision=3)
""")
code("""
pairs = {k: (ic._load(off)[1], ic._load(on)[1]) for k, (on, off) in CELLS.items()}
save_fig(pl.insample_curves(pairs, CFG), "curves")
""")

md("""
## 3. Which TSR-7 positions does the filter keep?

Each TSR-7 R1 position is labelled with the filter's decision on its own signal bar, read from
the filter-on run's `REGIME` lines. This compares like with like: the same trades, split by the
filter. `mean_without_top5` drops each group's 5 best positions, to show how much a mean rests on
a few trades.
""")
code("""
split = {k: ic.split_positions(*v) for k, v in CELLS.items()}
print("positions not evaluated by the filter-on run:", sum((df["filter"] == "not evaluated").sum() for df in split.values()))
robust = save_table(ic.robustness_table(split), "split")
save_fig(pl.insample_split(robust, CFG), "split")
robust.style.format(precision=3)
""")
code("""
by_year = []
for (inst, tf), (on, off) in CELLS.items():
    for side, path in (("filter on", on), ("TSR-7 R1", off)):
        pos = ic._load(path)[1]
        y = pos.groupby(pos["exit_time"].dt.year)["pnl_n"].agg(["size", "sum"])
        by_year.append(y.assign(cell=f"{inst} {tf}", side=side).reset_index())
by_year = pd.concat(by_year).pivot_table(index=["cell", "side"], columns="exit_time", values="sum").round(2)
save_table(by_year, "by_year")
by_year
""")
code("""
top = []
for (inst, tf), (on, _) in CELLS.items():
    pos = ic._load(on)[1]
    t = pos.nlargest(5, "pnl_n")[["entry_time", "exit_time", "side", "pnl_n", "net"]].assign(cell=f"{inst} {tf}")
    top.append(t)
    print(f"{inst} {tf}: filter-on total {pos['pnl_n'].sum():+.2f} N; its 5 best {t['pnl_n'].sum():+.2f} N; "
          f"the rest {pos['pnl_n'].sum() - t['pnl_n'].sum():+.2f} N over {len(pos) - len(t)} positions")
save_table(pd.concat(top).set_index("cell"), "top5")
""")

md("""
## 4. Does the JForex filter match the exploration's definition?

`analysis/regime_crosscheck.py` recomputes both measures from the Dukascopy parquet data the
exploration used. On 4h the exploration's bars start one hour later than JForex's, so `volPct`
values differ bar by bar (design D1); the decision that matters is the combined pass/fail.
""")
code("""
rows = []
for (inst, tf), (on, _) in CELLS.items():
    df = rc.crosscheck(on, inst.replace("/", ""), tf)
    o, e = df.volPct > 2 / 3, df.vol_pct_expl > 2 / 3
    cb, ce = o & (df.trend == df.dir), e & (df.trend_expl == df.dir)
    rows.append(dict(cell=f"{inst} {tf}", signals=len(df), trend_agrees=int(df.trend_agree.sum()),
                     volPct_within_002=int((df.vol_diff <= 0.02).sum()), volPct_median_diff=df.vol_diff.median(),
                     volPass_agrees=int((o == e).sum()), combined_agrees=int((cb == ce).sum()),
                     combined_agreement=(cb == ce).mean()))
save_table(pd.DataFrame(rows).set_index("cell"), "crosscheck").style.format(precision=3)
""")

md("## 5. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_insample.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
