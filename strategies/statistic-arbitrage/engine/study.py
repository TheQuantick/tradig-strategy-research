"""The full-study driver: the frozen run on the 12 confirmation cells (spec study-decision, tasks 8.3 and 9).

It refuses to start unless HEAD is the commit tagged `statarb-freeze` and the study folder has no uncommitted
changes, and it records that commit and every seed in each output manifest. The frozen run is executed once.

In order, for each confirmation pair and timeframe (a cell):

1. The pair frame, after the data-quality coverage check, with its row count and first signal bar.
2. Runs F and S, full costs, with trades and manifests under outputs/runs/<A><B>/<tf>/<F|S>/. Run F is also
   replayed in TRACE mode for the lookahead assertion and the state-legality check.
3. The H1 bootstrap of run F's net P&L, run R (calibrated; a cell that does not converge is reported with no p),
   run D, and the H2 month bootstrap of run F against run S. One JSON per cell under outputs/controls/.
4. The USD account and every Section 10 diagnostic, for runs F and S.

Then the verdict table (Holm over 12 for H1, run R and H2), the study verdict with the positive-cell count, the
pooled per-timeframe means and the cross-cell diagnostics, under outputs/report/. The development pair is run the
same way and shown alongside, labelled, and never enters a verdict.

Run: python -m engine.study      (only from a clean checkout of the tag)
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine import account, bars, controls, core, decision, diagnostics, indicators, quality, run

OUT = run.STUDY_DIR / "outputs"
BAR_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000}
DEV = "AUDUSD/USDCAD"


def _json(x):
    if isinstance(x, (np.floating, np.integer, np.bool_)):
        return x.item()
    if isinstance(x, np.ndarray):
        return x.tolist()
    return str(x)


def _dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=_json) + "\n")


def run_one(a: str, b: str, tf: str, commit: str, out: Path, raw_dir: Path, git, replays: int, pilot: int) -> dict:
    """Everything for one cell. Returns its verdict inputs, trades and diagnostics."""
    cell = f"{a}/{b} {tf}"
    pf = run.pair_frame(a, b, tf, raw_dir, git)
    prep_f = run.prepare(a, b, tf, indicators.BASE, "kalman", raw_dir, git, pf=pf)
    prep_s = run.prepare(a, b, tf, indicators.BASE, "ols", raw_dir, git, pf=pf)
    runs_dir = out / "runs" / f"{a}{b}" / tf
    f, man_f = run.run_cell(a, b, tf, "F", out_dir=runs_dir / "F", raw_dir=raw_dir, git=git, prepared=prep_f,
                            seeds=controls.SEEDS)
    s, _ = run.run_cell(a, b, tf, "S", out_dir=runs_dir / "S", raw_dir=raw_dir, git=git, prepared=prep_s,
                        seeds=controls.SEEDS)
    inp_f, inp_s = prep_f[1], prep_s[1]
    trace = core.simulate(inp_f, mode=core.TRACE)
    pd.testing.assert_frame_equal(trace.trades, f.trades, check_exact=True)
    core.check_transitions(trace.transitions)
    indicators.check_lookahead(trace.lookahead)

    tr_f, tr_s = f.trades, s.trades
    h1 = controls.bootstrap_p(tr_f["net"].to_numpy())
    r_res, r_err = None, None
    try:
        r_res = controls.run_r(inp_f, f, replays=replays, pilot=pilot)
    except controls.CalibrationError as e:
        r_err = f"calibration did not converge: {e}"
    d_res = controls.run_d(inp_f, f, replays=replays)
    m = inp_f.ind.w.m
    months = controls.months_between(int(pf.t[m]), int(pf.t[-1]))
    kf = controls.month_index(pf.t[tr_f["signal"].to_numpy()], months)
    ks = controls.month_index(pf.t[tr_s["signal"].to_numpy()], months)
    h2 = controls.h2_bootstrap(tr_f["net"].to_numpy(), kf, tr_s["net"].to_numpy(), ks, len(months))

    va, vb = run.conversions(pf, raw_dir, git)
    acc_f, acc_s = account.build(tr_f, pf, va, vb), account.build(tr_s, pf, va, vb)
    diag = {"F": diagnostics.cell(pf, inp_f.ind, inp_s.ind, tr_f, "F", acc_f, trace.lookahead, r_res, d_res, r_err),
            "S": diagnostics.cell(pf, inp_f.ind, inp_s.ind, tr_s, "S", acc_s)}
    ctrl = {"cell": cell, "commit": commit, "seeds": controls.SEEDS,
            "rows": man_f["rows"], "first_signal_utc": str(pd.Timestamp(int(pf.t[m]), unit="ms", tz="UTC")),
            "h1": vars(h1),
            "run_r": None if r_res is None else {k: v for k, v in vars(r_res).items() if k != "stats"},
            "run_r_error": r_err,
            "run_d": {k: v for k, v in vars(d_res).items() if k != "means"},
            "h2": vars(h2)}
    _dump(out / "controls" / f"{a}{b}_{tf}.json", ctrl)
    return {"cell": cell, "trades_f": tr_f, "diagnostics": diag, "controls": ctrl,
            "verdict_inputs": {"trades": len(tr_f), "mean": float(tr_f["net"].mean()) if len(tr_f) else np.nan,
                               "p_h1": h1.p_value, "p_r": None if r_res is None else r_res.p_value,
                               "d": h2.d, "p_h2": h2.p_value}}


def run_study(pairs=decision.CONFIRMATION_PAIRS, tfs=decision.TIMEFRAMES, out: Path = OUT, raw_dir: Path = bars.RAW,
              git=run._git, replays: int = controls.DRAWS, pilot: int = controls.PILOT, dev: bool = True) -> dict:
    commit = run.freeze_commit(git)               # refuses a dirty tree or a HEAD that is not the tag
    if out == OUT:
        quality.require_coverage()
    results = {}
    for a, b in pairs:
        for tf in tfs:
            results[f"{a}/{b} {tf}"] = run_one(a, b, tf, commit, out, raw_dir, git, replays, pilot)
    dev_results = {}
    if dev:
        for tf in tfs:
            dev_results[tf] = run_one(*run.DEV_PAIR, tf, commit, out / "development", raw_dir, git, replays, pilot)

    trial_cells = {k: v for k, v in results.items() if not k.startswith(DEV)}
    tab = decision.table({k: v["verdict_inputs"] for k, v in trial_cells.items()}) if trial_cells else pd.DataFrame()
    verdict = decision.study_verdict(tab) if trial_cells else {}
    trades = {k: v["trades_f"] for k, v in results.items()}
    cross = diagnostics.cross_cell(trades, {tf: r["trades_f"] for tf, r in dev_results.items()}, BAR_MS)
    report = out / "report"
    report.mkdir(parents=True, exist_ok=True)
    if len(tab):
        tab.to_csv(report / "verdict.csv", index=False, float_format="%.8g")
    _dump(report / "study.json", {"commit": commit, "seeds": controls.SEEDS, "verdict": verdict,
                                  "pooled_per_timeframe": decision.pooled({k: v for k, v in trades.items()
                                                                           if not k.startswith(DEV)})})
    _dump(report / "diagnostics.json", {
        "cells": {k: {**v["diagnostics"], "cross": cross.get(k, {})} for k, v in results.items()},
        "development_pair": {f"{DEV} {tf}": r["diagnostics"] for tf, r in dev_results.items()}})
    return {"commit": commit, "table": tab, "verdict": verdict, "results": results, "dev": dev_results}


def main() -> int:
    res = run_study()
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(res["table"].to_string(index=False))
    print(json.dumps(res["verdict"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
