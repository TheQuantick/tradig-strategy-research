"""Builds `holdout_analysis.ipynb` via nbformat (change `add-regime-filter-holdout`, design D5).

The pre-registered test of the regime filter on the 2014-09-01 → 2020-08-31 holdout:
12 headless runs (study `HOLDOUT`, `docs/run-sheet-holdout.md`), EUR/USD, USD/JPY and
GBP/USD × 4h and 1h × `regimeFilter` OFF/ON, all R1 `UNITS_ONLY` with the middle-band
exit. Every computation lives in `analysis/regime_holdout.py`, `analysis/tester_logs.py`
and `analysis/regime_crosscheck.py`, every figure in `analysis/plots.py`. Figures go to
`outputs/figures/holdout/`, tables to `outputs/metrics/holdout/`.

Regenerate and execute (from the strategy root, `strategies/bb-breakout-turtles-jforex`):

    PYTHONPATH=. python notebooks/build_notebook_holdout.py
    python -m jupyter nbconvert --to notebook --execute --inplace \
        --ExecutePreprocessor.timeout=1200 notebooks/holdout_analysis.ipynb
"""

from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).with_name("holdout_analysis.ipynb")
FINDINGS = Path(__file__).with_name("findings_holdout.md")

cells = []
md = lambda t: cells.append(nbf.v4.new_markdown_cell(t.strip() + "\n"))
code = lambda t: cells.append(nbf.v4.new_code_cell(t.strip() + "\n"))

md("""
# Regime filter: the pre-registered holdout test, 2014-09 → 2020-08

**Hypothesis** (OpenSpec change `add-regime-filter-holdout`, TSR-9). An exploratory split of
the 22,659 TSR-3 benchmark trades over 2020–2026 found that squeeze-breakout entries did better
when relative volatility was high and the trade followed the daily trend. Frozen as a filter,
an entry is taken only when both hold at the close of the signal bar:
* `ATR14 / close` ranks above 2/3 of its trailing 500 host bars, **and**
* the trade direction matches the sign of the last completed daily close minus its SMA50.

**Test** (design D5, fixed before the first holdout run):
* **Unit:** net P&L in N per closed position.
* **H0:** μ ≤ 0, where μ is the mean over all positions of the 6 filter-on runs pooled. **H1:** μ > 0.
* One-sided bootstrap of the mean, resampling within each cell at its own size, 10,000
  resamples, seed 20261002; p = share of resampled means ≤ 0; α = 0.05. This is the only
  confirmatory test. Everything else is descriptive.
* **Decision:** reject H0 → the filter has a positive mean on the holdout (regime-dependent, not
  yet a stable edge). Do not reject → close regime filtering for the BB squeeze-breakout signal.

**Setup.** R1 `UNITS_ONLY` (one Unit, 2N stop, middle-band exit), 50,000 USD, headless JForex
tester, every tick, 2014-09-01 → 2020-08-31, a window no Turtles run had used.

**Accept results only from _Restart Kernel and Run All_.**
""")

md("## 0. Provenance")
code("""
import sys, pathlib, datetime, platform
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display, Image

ROOT = pathlib.Path.cwd().parent
sys.path.insert(0, str(ROOT))
from analysis import tester_logs as tl, regime_holdout as rh, regime_crosscheck as rc, plots as pl

FIG = ROOT / "outputs" / "figures" / "holdout"; FIG.mkdir(parents=True, exist_ok=True)
MET = ROOT / "outputs" / "metrics" / "holdout"; MET.mkdir(parents=True, exist_ok=True)
pd.set_option("display.max_columns", 60); pd.set_option("display.width", 220)

def save_fig(fig, name):
    path = FIG / f"{name}.png"
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    display(Image(filename=str(path)))

def save_table(df, name):
    df.to_csv(MET / f"{name}.csv")
    return df

sheet = tl.load_run_sheet(tl.HOLDOUT)
off_runs, on_runs = rh.load_runs()
runs = off_runs + on_runs
CFG = tl.config_hash(runs)
print(f"run at      {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
print(f"study       {tl.HOLDOUT.name} · {tl.HOLDOUT.window} · {len(runs)} PASS of {len(sheet)} rows")
print(f"config hash {CFG}  (sha256 over the {len(runs)} log files)")
print(f"python {platform.python_version()} · pandas {pd.__version__} · numpy {np.__version__}")
save_table(tl.provenance(runs), "provenance")
""")

md("""
## 1. Validation

Each log against its run-sheet row (task 5.3). Rows 1, 3 and 7 each end with one position open
on 2020-08-31; open positions are not closed, so they are not in the sample (design D5). Rows 1
and 3 were restarted after a lost data connection; the sheet notes record it.
""")
code("""
validation = save_table(tl.validation_table(runs, tl.HOLDOUT), "validation")
print("every header regimeFilter matches its row:", all(r.regime_filter == (r.run == "ON") for r in runs))
print("positions == positionsClosed on every run:", all(len(r.positions) == int(r.summary["positionsClosed"]) for r in runs))
print("sum(net) reconciles with netPnl on every run:", bool((validation["sum_net"] - validation["netPnl_log"]).abs().max() < 0.05))
validation[["run", "mode", "positions", "rangeStart", "rangeEnd", "assertions", "issues"]]
""")

md("""
## 2. The test (design D5)
""")
code("""
res, boot = rh.primary_test(on_runs)
pd.Series(res).to_frame("primary").to_csv(MET / "primary_test.csv")
print(f"positions {res['n']} in {res['cells']} filter-on runs")
print(f"mean net P&L per position {res['mean_pnl_n']:+.4f} N  (SD {res['sd']:.3f}, SE {res['se']:.4f})")
print(f"one-sided bootstrap p = {res['p']:.4f}  (alpha = {res['alpha']}) -> H0 {'REJECTED' if res['reject_h0'] else 'not rejected'}")
print(f"95% interval of the resampled mean [{res['ci95_low']:+.4f}, {res['ci95_high']:+.4f}] N; one-sided 95% lower bound {res['one_sided_lower95']:+.4f} N")
save_fig(pl.holdout_bootstrap(boot, res, CFG), "bootstrap")
""")

md("""
## 3. Power, pre-stated vs realised

Design D5 expected about 330 filter-on positions with SD 0.63 N (the TSR-7 R1 4h/1h pooled SD),
so a minimum detectable mean of about +0.09 N at 80% power. The realised figures:
""")
code("""
print(f"positions: expected ~330, realised {res['n']}")
print(f"SD per position: assumed 0.63 N, realised {res['sd']:.3f} N")
print(f"minimum detectable mean at 80% power (2.49 x SD / sqrt(n)): pre-stated ~0.09 N, realised {res['mde_80pct']:.3f} N")
""")

md("""
## 4. Secondaries (descriptive, no p-values)

### a. Filter on minus filter off
""")
code("""
a = save_table(rh.secondary_a(off_runs, on_runs), "secondary_a")
rows = []
for r in runs:
    x = r.positions["pnl_n"]
    rows.append(dict(cell=f"{r.instrument} {r.tf}", side=r.run.lower(), positions=len(x),
                     mean_pnl_n=x.mean(), se=x.std(ddof=1) / np.sqrt(len(x))))
by_cell = pd.DataFrame(rows).set_index(["cell", "side"])
save_fig(pl.holdout_cells(by_cell, CFG), "cells")
pairs = {(r_on.instrument, r_on.tf): (r_off.positions, r_on.positions) for r_off, r_on in zip(off_runs, on_runs)}
save_fig(pl.insample_curves(pairs, CFG, title="Holdout 2014-09 → 2020-08: cumulative P&L in N, filter off vs on",
                            note="R1 UNITS_ONLY, middle-band exit; end labels: total N · positions",
                            off_name="filter off"), "curves")
a.style.format(precision=3)
""")

md("""
### b. Does each 2020–2026 ranking recur? (filter-off runs)

Every filter-off position carries the `REGIME` tag of the signal it was opened from, so the
filter-off runs show each measure on its own, on all trades.
""")
code("""
b = save_table(rh.secondary_b(off_runs), "secondary_b")
b.style.format(precision=3)
""")

md("""
### c. By cell and year (filter-on runs), and without each cell's 5 best positions
""")
code("""
c = save_table(rh.secondary_c(on_runs), "secondary_c")
display(c.xs("all", level="year").style.format(precision=3))
c.drop("all", level="year")["sum_pnl_n"].unstack().round(2)
""")

md("""
### d. P&L before commission
""")
code("""
d = save_table(rh.secondary_d(off_runs, on_runs), "secondary_d")
d.style.format(precision=3)
""")

md("""
## 5. The JForex filter vs the exploration's definition, on the holdout

As in the in-sample check (design D1). Signals before the exploration's own 250-bar warm-up have
no exploration value and are left out.
""")
code("""
rows = []
for r in on_runs:
    df = rc.crosscheck(r.log, r.instrument.replace("/", ""), r.tf)
    df = df[df["vol_pct_expl"].notna()]
    o, e = df.volPct > 2 / 3, df.vol_pct_expl > 2 / 3
    cb, ce = o & (df.trend == df.dir), e & (df.trend_expl == df.dir)
    rows.append(dict(cell=f"{r.instrument} {r.tf}", signals=len(df), trend_agrees=int(df.trend_agree.sum()),
                     volPct_median_diff=df.vol_diff.median(), volPass_agrees=int((o == e).sum()),
                     combined_agrees=int((cb == ce).sum()), combined_agreement=(cb == ce).mean()))
save_table(pd.DataFrame(rows).set_index("cell"), "crosscheck").style.format(precision=3)
""")

md("## 6. Findings")
md(FINDINGS.read_text() if FINDINGS.exists() else "*`findings_holdout.md` not written yet.*")

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
nbf.write(nb, OUT)
print(f"wrote {OUT}")
