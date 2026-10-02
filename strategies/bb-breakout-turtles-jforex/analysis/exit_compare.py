"""Compare the first-close-inside exit with the middle-band exit (change `add-configurable-exit-mode`).

Each cell (instrument x timeframe) pairs one R1 run of study `EXIT_INSIDE` with the
TSR-7 R1 run of study `REDUCED`. The test follows design.md D5:

* Positions are matched on `entry_time` (Unit 1 fill). Positions without a partner
  are reported per side and left out of the test.
* `d_i = pnl_n(inside) - pnl_n(middle)`: P&L in N, net of commission, so equity-path
  differences in Unit size do not leak into the comparison.
* `delta = sum(d_i)`: the difference in cumulative P&L over the matched positions.
* H0: E[d] <= 0, H1: E[d] > 0. The primary test is a one-sided paired bootstrap,
  pooled over cells and stratified by cell; per-cell p-values are Holm-adjusted and
  are descriptive only.
"""

from __future__ import annotations

from math import comb
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.tester_logs import Run, parse_log

N_BOOT = 10_000
SEED = 20261001
ALPHA = 0.05


# --------------------------------------------------------------------------- regression


def regression_check(log: Path, baseline_log: Path) -> pd.DataFrame:
    """Does a `MIDDLE_BAND` run of the new build reproduce a TSR-7 log?

    Compares every `POSITION_CLOSED` line (side, cause, net, z, exit time) and the
    `RUN_SUMMARY` fields shared by both logs. An empty frame means identical.
    """
    new, old = parse_log(log), parse_log(baseline_log)
    keys = ["side", "cause", "net", "z", "exit_time"]
    rows = []
    for i in range(max(len(new["closes"]), len(old["closes"]))):
        a = new["closes"][i] if i < len(new["closes"]) else {}
        b = old["closes"][i] if i < len(old["closes"]) else {}
        for k in keys:
            if a.get(k) != b.get(k):
                rows.append(dict(where=f"POSITION_CLOSED #{i + 1}", field=k, new=a.get(k), baseline=b.get(k)))
    for k in sorted(set(new["summary"]) & set(old["summary"])):
        if new["summary"][k] != old["summary"][k]:
            rows.append(dict(where="RUN_SUMMARY", field=k, new=new["summary"][k], baseline=old["summary"][k]))
    return pd.DataFrame(rows, columns=["where", "field", "new", "baseline"])


# --------------------------------------------------------------------------- pairing


def pair_cell(middle: Run, inside: Run) -> tuple[pd.DataFrame, dict]:
    """Matched positions of one cell, and a summary of the unmatched ones."""
    cols = ["entry_time", "side", "cause", "pnl_n", "net", "hold_hours"]
    m = middle.positions[cols].set_index("entry_time")
    x = inside.positions[cols].set_index("entry_time")
    both = m.join(x, how="inner", lsuffix="_middle", rsuffix="_inside")
    both["d"] = both["pnl_n_inside"] - both["pnl_n_middle"]
    only_m, only_x = m.index.difference(x.index), x.index.difference(m.index)
    unmatched = dict(matched=len(both),
                     only_middle=len(only_m), only_middle_net=float(m.loc[only_m, "net"].sum()),
                     only_inside=len(only_x), only_inside_net=float(x.loc[only_x, "net"].sum()))
    return both.reset_index(), unmatched


def pair_runs(middle_runs: list[Run], inside_runs: list[Run]) -> dict[tuple[str, str], pd.DataFrame]:
    """Matched positions per (instrument, tf), for the R1 runs present in both studies."""
    base = {(r.instrument, r.tf): r for r in middle_runs if r.run == "R1"}
    cells = {}
    for r in inside_runs:
        key = (r.instrument, r.tf)
        if r.run == "R1" and key in base:
            cells[key], _ = pair_cell(base[key], r)
    return cells


def unmatched_table(middle_runs: list[Run], inside_runs: list[Run]) -> pd.DataFrame:
    base = {(r.instrument, r.tf): r for r in middle_runs if r.run == "R1"}
    rows = [dict(instrument=r.instrument, tf=r.tf, **pair_cell(base[(r.instrument, r.tf)], r)[1])
            for r in inside_runs if r.run == "R1" and (r.instrument, r.tf) in base]
    return pd.DataFrame(rows).set_index(["instrument", "tf"])


# --------------------------------------------------------------------------- test


def _boot_sums(d: np.ndarray, rng: np.random.Generator, n_boot: int) -> np.ndarray:
    """Bootstrap distribution of sum(d): n_boot resamples of d with replacement."""
    if len(d) == 0:
        return np.zeros(n_boot)
    return d[rng.integers(0, len(d), size=(n_boot, len(d)))].sum(axis=1)


def holm(p: pd.Series) -> pd.Series:
    """Holm step-down adjusted p-values (Holm 1979)."""
    order = p.sort_values()
    m = len(order)
    adj = np.minimum(1.0, np.maximum.accumulate((m - np.arange(m)) * order.to_numpy()))
    return pd.Series(adj, index=order.index).reindex(p.index)


def sign_test(deltas: pd.Series) -> float:
    """One-sided sign test over cells: P(at least k of n deltas > 0 | p = 1/2). Zero deltas are dropped."""
    nz = deltas[deltas != 0]
    n, k = len(nz), int((nz > 0).sum())
    return sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n if n else 1.0


def paired_test(cells: dict[tuple[str, str], pd.DataFrame], n_boot: int = N_BOOT,
                seed: int = SEED) -> tuple[pd.DataFrame, dict]:
    """Per-cell and pooled one-sided paired bootstrap of delta = sum(d).

    The null distribution re-centres each cell's d on zero before resampling, so it
    imposes E[d] = 0 in every stratum. The confidence interval resamples d as observed.
    """
    rng = np.random.default_rng(seed)
    rows = []
    pooled_null = np.zeros(n_boot)
    pooled_obs = 0.0
    for key, df in cells.items():
        d = df["d"].to_numpy(dtype=float)
        delta = float(d.sum())
        null = _boot_sums(d - (d.mean() if len(d) else 0.0), rng, n_boot)
        boot = _boot_sums(d, rng, n_boot)
        pooled_null += null
        pooled_obs += delta
        lo, hi = np.percentile(boot, [2.5, 97.5])
        rows.append(dict(instrument=key[0], tf=key[1], n=len(d), delta_n=delta,
                         mean_d=float(d.mean()) if len(d) else np.nan,
                         ci_low=lo, ci_high=hi, p=float((null >= delta).mean())))
    table = pd.DataFrame(rows).set_index(["instrument", "tf"])
    table["p_holm"] = holm(table["p"])
    pooled = dict(n=int(table["n"].sum()), delta_n=pooled_obs,
                  p=float((pooled_null >= pooled_obs).mean()), alpha=ALPHA,
                  reject_h0=bool((pooled_null >= pooled_obs).mean() < ALPHA),
                  sign_test_p=sign_test(table["delta_n"]), n_boot=n_boot, seed=seed)
    return table, pooled


# --------------------------------------------------------------------------- dispersion


def dispersion_table(cells: dict[tuple[str, str], pd.DataFrame]) -> pd.DataFrame:
    """Per-trade P&L (in N) dispersion, tails, win rate and hold of each exit on the matched positions."""
    rows = []
    for (inst, tf), df in cells.items():
        for side in ("middle", "inside"):
            x = df[f"pnl_n_{side}"]
            eq = np.concatenate([[0.0], x.cumsum().to_numpy()])  # from flat, so a first loss counts
            rows.append(dict(instrument=inst, tf=tf, exit=side, n=len(x), mean=x.mean(), sd=x.std(ddof=1),
                             p5=x.quantile(0.05), p95=x.quantile(0.95), win_rate=(x > 0).mean(),
                             max_dd_n=float((np.maximum.accumulate(eq) - eq).max()),
                             mean_hold_hours=df[f"hold_hours_{side}"].mean()))
    return pd.DataFrame(rows).set_index(["instrument", "tf", "exit"])
