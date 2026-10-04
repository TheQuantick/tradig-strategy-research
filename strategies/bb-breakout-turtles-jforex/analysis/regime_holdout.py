"""The pre-registered regime-filter holdout test (TSR-9, change `add-regime-filter-holdout`, design D5).

Runs are study `HOLDOUT` (`docs/run-sheet-holdout.md`): EUR/USD, USD/JPY and GBP/USD x 4h
and 1h x `regimeFilter` OFF/ON, R1 `UNITS_ONLY`, middle-band exit, 2014-09-01 -> 2020-08-31.

* **Unit:** `pnl_n` per closed position, net of commission (positions still open at the end
  of a run are not closed, so they are not in the sample).
* **Primary, the only confirmatory test:** pooled mean `pnl_n` over all positions of the 6
  filter-on runs. H0: mu <= 0, H1: mu > 0. One-sided bootstrap of the mean, resampling each
  cell's positions with replacement at its own size, 10,000 resamples, seed 20261002;
  p = share of resampled pooled means <= 0. alpha = 0.05. No multiplicity correction.
* **Secondaries a-d:** descriptive tables only; no p-values.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.tester_logs import HOLDOUT, Run, load_pass_runs

N_BOOT = 10_000
SEED = 20261002
ALPHA = 0.05
POWER_Z = 2.49  # z_(1-alpha) + z_(power) = 1.645 + 0.842, as in design D5


def load_runs() -> tuple[list[Run], list[Run]]:
    """(filter-off runs, filter-on runs) from the validated run sheet, in sheet order."""
    runs = load_pass_runs(HOLDOUT)
    return [r for r in runs if r.run == "OFF"], [r for r in runs if r.run == "ON"]


def _cell(r: Run) -> str:
    return f"{r.instrument} {r.tf}"


# --------------------------------------------------------------------------- primary (D5)


def primary_test(on_runs: list[Run], n_boot: int = N_BOOT, seed: int = SEED) -> tuple[dict, np.ndarray]:
    """The D5 decision. Returns the result and the resampled pooled means (for the figure)."""
    rng = np.random.default_rng(seed)
    cells = [r.positions["pnl_n"].to_numpy(dtype=float) for r in on_runs]
    x = np.concatenate(cells)
    boot_sum = np.zeros(n_boot)
    for c in cells:
        idx = rng.integers(0, len(c), size=(n_boot, len(c)))
        boot_sum += c[idx].sum(axis=1)
    boot = boot_sum / len(x)
    p = float((boot <= 0).mean())
    sd = float(x.std(ddof=1))
    lo95, hi95 = np.percentile(boot, [2.5, 97.5])
    result = dict(
        n=len(x), cells=len(cells), mean_pnl_n=float(x.mean()), sd=sd, se=sd / np.sqrt(len(x)),
        p=p, alpha=ALPHA, reject_h0=p < ALPHA, n_boot=n_boot, seed=seed,
        ci95_low=float(lo95), ci95_high=float(hi95), one_sided_lower95=float(np.percentile(boot, 5)),
        mde_80pct=POWER_Z * sd / np.sqrt(len(x)),
    )
    return result, boot


# --------------------------------------------------------------------------- secondaries (descriptive)


def _summary(x: pd.Series) -> dict:
    return dict(positions=len(x), mean_pnl_n=x.mean(), sum_pnl_n=x.sum(),
                se=x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan)


def secondary_a(off_runs: list[Run], on_runs: list[Run]) -> pd.DataFrame:
    """a. Filter on minus filter off, per cell and pooled: positions, mean P&L in N, net USD."""
    rows = []
    off = {_cell(r): r for r in off_runs}
    pooled = {"off": [], "on": []}
    for r_on in on_runs:
        r_off = off[_cell(r_on)]
        row = dict(cell=_cell(r_on))
        for side, r in (("off", r_off), ("on", r_on)):
            p = r.positions
            pooled[side].append(p)
            row.update({f"{side}_positions": len(p), f"{side}_mean_pnl_n": p["pnl_n"].mean(),
                        f"{side}_net_usd": p["net"].sum()})
        rows.append(row)
    row = dict(cell="pooled")
    for side in ("off", "on"):
        p = pd.concat(pooled[side])
        row.update({f"{side}_positions": len(p), f"{side}_mean_pnl_n": p["pnl_n"].mean(),
                    f"{side}_net_usd": p["net"].sum()})
    rows.append(row)
    t = pd.DataFrame(rows).set_index("cell")
    t["diff_mean_pnl_n"] = t["on_mean_pnl_n"] - t["off_mean_pnl_n"]
    t["diff_net_usd"] = t["on_net_usd"] - t["off_net_usd"]
    return t


def secondary_b(off_runs: list[Run]) -> pd.DataFrame:
    """b. Replication from the filter-off runs: mean P&L in N by `volPass`, by `trendPass` and by
    the combined `pass`, pooled and by timeframe. Each position carries the REGIME tag of the
    signal it was opened from."""
    p = pd.concat([r.positions.assign(tf=r.tf) for r in off_runs])
    rows = []
    for scope, df in [("pooled", p)] + [(tf, g) for tf, g in p.groupby("tf", sort=False)]:
        for feature in ("volPass", "trendPass", "pass"):
            for value in (True, False):
                rows.append(dict(scope=scope, feature=feature, value=value, **_summary(df.loc[df[feature] == value, "pnl_n"])))
    return pd.DataFrame(rows).set_index(["scope", "feature", "value"])


def secondary_c(on_runs: list[Run]) -> pd.DataFrame:
    """c. Filter-on runs per cell and year (of exit): positions, mean P&L in N, and the cell's
    mean after removing its 5 best positions."""
    rows = []
    for r in on_runs:
        p = r.positions
        for year, g in p.groupby(p["exit_time"].dt.year):
            rows.append(dict(cell=_cell(r), year=int(year), positions=len(g), mean_pnl_n=g["pnl_n"].mean(),
                             sum_pnl_n=g["pnl_n"].sum()))
        x = p["pnl_n"].sort_values()
        rows.append(dict(cell=_cell(r), year="all", positions=len(x), mean_pnl_n=x.mean(), sum_pnl_n=x.sum(),
                         mean_without_top5=x.iloc[:-5].mean() if len(x) > 5 else np.nan))
    return pd.DataFrame(rows).set_index(["cell", "year"])


def secondary_d(off_runs: list[Run], on_runs: list[Run]) -> pd.DataFrame:
    """d. P&L before and after commission, per run: gross USD, commission, net USD, and the
    commission as a share of gross absolute P&L."""
    rows = []
    for r in off_runs + on_runs:
        p = r.positions
        rows.append(dict(cell=_cell(r), regimeFilter=r.run, positions=len(p), gross_usd=p["pnl"].sum(),
                         commission_usd=p["commission"].sum(), net_usd=p["net"].sum(),
                         commission_share_of_abs_gross=p["commission"].sum() / p["pnl"].abs().sum()))
    return pd.DataFrame(rows).set_index(["cell", "regimeFilter"])
