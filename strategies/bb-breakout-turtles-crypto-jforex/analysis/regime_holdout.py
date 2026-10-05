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

The follow-up change `add-regime-filter-holdout-full` reruns the primary on study
`HOLDOUT_FULL` (`mode=FULL`, filter-on runs only) at alpha = 0.025 (Bonferroni over the two
tests on this holdout), and pairs its positions with TSR-9's R1 filter-on positions (its
design D4, `pairing_vs_r1`). The defaults below are TSR-9's.
"""

from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from analysis.tester_logs import HOLDOUT, Run, Study, load_pass_runs, parse_kv

N_BOOT = 10_000
SEED = 20261002
ALPHA = 0.05
POWER = 0.80


def power_z(alpha: float) -> float:
    """z_(1-alpha) + z_(power), to 2 decimals: 2.49 at alpha 0.05 (TSR-9 D5), 2.80 at 0.025."""
    return round(NormalDist().inv_cdf(1 - alpha) + NormalDist().inv_cdf(POWER), 2)


def load_runs(study: Study = HOLDOUT, mode: str | None = None) -> tuple[list[Run], list[Run]]:
    """(filter-off runs, filter-on runs) from the validated run sheet, in sheet order. With
    `mode` (`UNITS_ONLY` or `FULL`), only the rows of that mode, for studies that mix modes."""
    runs = [r for r in load_pass_runs(study) if mode is None or r.sheet_mode == mode]
    return [r for r in runs if r.run == "OFF"], [r for r in runs if r.run == "ON"]


def _cell(r: Run) -> str:
    return f"{r.instrument} {r.tf}"


# --------------------------------------------------------------------------- primary (D5)


def primary_test(on_runs: list[Run], alpha: float = ALPHA, n_boot: int = N_BOOT,
                 seed: int = SEED) -> tuple[dict, np.ndarray]:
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
        p=p, alpha=alpha, reject_h0=p < alpha, n_boot=n_boot, seed=seed,
        ci95_low=float(lo95), ci95_high=float(hi95), one_sided_lower95=float(np.percentile(boot, 5)),
        mde_80pct=power_z(alpha) * sd / np.sqrt(len(x)),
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


# --------------------------------------------------------------------------- FULL vs R1 (follow-up D4)


def pairing_vs_r1(full_on: list[Run], r1_on: list[Run]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Each FULL filter-on position matched to the R1 filter-on position of the same cell with
    the same entry (Unit 1 fill) time. `d = pnl_n(FULL) - pnl_n(R1)` is what the added Units
    contributed. Returns (per cell and pooled summary, matched positions)."""
    r1 = {_cell(r): r for r in r1_on}
    matched, rows = [], []
    for r in full_on:
        f, o = r.positions, r1[_cell(r)].positions
        m = f.merge(o, on="entry_time", suffixes=("_full", "_r1"))
        m.insert(0, "cell", _cell(r))
        matched.append(m)
        rows.append(dict(cell=_cell(r), full_positions=len(f), r1_positions=len(o), matched=len(m),
                         unmatched_full=len(f) - len(m), unmatched_r1=len(o) - len(m)))
    m = pd.concat(matched, ignore_index=True)
    m["d"] = m["pnl_n_full"] - m["pnl_n_r1"]
    t = pd.DataFrame(rows).set_index("cell")
    t.loc["pooled"] = t.sum()
    for cell, g in [(c, m[m["cell"] == c]) for c in t.index[:-1]] + [("pooled", m)]:
        t.loc[cell, "mean_pnl_n_full"] = g["pnl_n_full"].mean()
        t.loc[cell, "mean_pnl_n_r1"] = g["pnl_n_r1"].mean()
        t.loc[cell, "mean_d"] = g["d"].mean()
        t.loc[cell, "share_with_add"] = (g["units_full"] > 1).mean()
        t.loc[cell, "exit_time_differs"] = int((g["exit_time_full"] != g["exit_time_r1"]).sum())
    return t, m


def adds_table(runs: list[Run]) -> pd.DataFrame:
    """Pyramiding per run: adds submitted and filled, full 4-Unit pyramids, stop moves, positions
    with at least one add, and adds skipped by the leverage cap (`skipLeverage` on the ASSERTIONS line)."""
    rows = []
    for r in runs:
        s, p = r.summary, r.positions
        line = next(l for l in r.log.read_text(errors="replace").splitlines()[::-1] if "ASSERTIONS " in l)
        skip = int(parse_kv(line.split("ASSERTIONS ", 1)[1].split(" ", 1)[1]).get("skipLeverage", 0))
        rows.append(dict(cell=_cell(r), positions=len(p), with_add=int((p["units"] > 1).sum()),
                         share_with_add=(p["units"] > 1).mean(), four_units=int((p["units"] == 4).sum()),
                         addsSubmitted=int(s["addsSubmitted"]), addsFilled=int(s["addsFilled"]),
                         fullPyramids=int(s["fullPyramids"]), stopMoves=int(s["stopMoves"]), skipLeverage=skip))
    return pd.DataFrame(rows).set_index("cell")
