"""The frozen study: runs F and U on 12 pairs x 4 timeframes, the controls and the verdict table (tasks 9.3, 9.4).

It refuses to start unless the working tree is clean and HEAD is the commit tagged bb-mr-freeze, so the engine
cannot change after OOS results are seen. Every output records that commit and the seeds.

1. Per pair and timeframe: run F and run U on the data/raw grid over the whole history (logs in
   outputs/runs/<TF>/), the bootstrap p-value of run F's OOS mean R (seed 20261023), run R with p_w calibrated
   on pilots (seed 20261025) and 10,000 scored replays (seed 20261024), and the H2 bootstrap on run U per window
   (seed 20261026). Saved to outputs/controls/<TF>/<PAIR>.json; a saved result from the same commit is reused,
   so an interrupted study resumes.
2. Holm over the 48 trials, the verdict and label per pair and timeframe: outputs/report/verdict.csv/.json.
3. Every Section 10 diagnostic for runs F and U in both windows, with the controls and the cross-pair and
   cross-timeframe overlaps: outputs/runs/<TF>/<RUN>/<PAIR>/diagnostics.json. Runs F and U are recomputed
   here (deterministic, seconds) rather than kept in memory.

Run: python -m engine.study [--tf 5m 15m ...] [--pairs ...]
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from engine import bars, controls, decision, diagnostics, run
from engine.bars import REPO

HERE = Path(__file__).resolve().parents[1]
TAG = "bb-mr-freeze"
OUT_CONTROLS = HERE / "outputs" / "controls"
OUT_REPORT = HERE / "outputs" / "report"
SEEDS = {"bootstrap": controls.SEED_BOOT, "run_r": controls.SEED_RUN_R, "run_r_calibration": controls.SEED_CALIBRATION,
         "h2_bootstrap": controls.SEED_H2}


class NotFrozen(RuntimeError):
    pass


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False).stdout.strip()


def freeze_commit(git=_git) -> str:
    """The commit to run from: HEAD, which must carry the freeze tag, in a clean working tree."""
    if git("status", "--porcelain", "--untracked-files=no"):
        raise NotFrozen(f"the working tree has uncommitted changes; commit them and tag {TAG} first")
    head = git("rev-parse", "HEAD")
    tagged = git("rev-list", "-n", "1", TAG)
    if not tagged:
        raise NotFrozen(f"tag {TAG} does not exist")
    if tagged != head:
        raise NotFrozen(f"HEAD {head[:10]} is not the {TAG} commit {tagged[:10]}")
    return head


def _jsonable(x):
    if isinstance(x, (np.floating, np.integer, np.bool_)):
        return x.item()
    if isinstance(x, np.ndarray):
        return x.tolist()
    return str(x)


def _oos(prep, pos: pd.DataFrame) -> pd.DataFrame:
    return pos[prep.inputs.t0[pos["sig"].astype(int)] >= run.OOS_START] if len(pos) else pos


def trial_controls(pair: str, tf: str, replays: int, commit: str) -> dict:
    """Runs F and U (logs written), bootstrap, run R and H2 for one pair and timeframe."""
    prep, f = run.run_pair(pair, tf, "F")
    _, u = run.run_pair(pair, tf, "U", prep=prep)
    oos = _oos(prep, f["positions"])
    r_obs = oos["R"].to_numpy()
    mean_r = float(r_obs.mean()) if len(r_obs) else float("nan")
    boot = controls.bootstrap_p(r_obs)
    rr = controls.run_r(prep, f, mean_r, replays=replays)
    upos = u["positions"]
    t0 = prep.inputs.t0
    h2 = {}
    for w in ("IS", "OOS"):
        uw = upos[(t0[upos["sig"].astype(int)] >= run.OOS_START) == (w == "OOS")]
        res = controls.h2_bootstrap(*controls.h2_split(uw))
        h2[w] = {"diff": res.diff, "lo": res.lo, "hi": res.hi, "n_adx_below_25": res.n_low_adx,
                 "n_adx_at_or_above_25": res.n_high_adx, "seed": res.seed,
                 "supported": controls.h2_supported(res.lo) if w == "OOS" else None}
    e = rr.stats[:, 0]
    return {
        "pair": pair, "tf": tf, "commit": commit, "tag": TAG, "seeds": SEEDS,
        "n_oos": len(oos), "mean_r": mean_r,
        "bootstrap": {"p_value": boot.p_value, "draws": boot.draws, "seed": boot.seed},
        "run_r": {"p_value": rr.p_value, "observed_oos_mean_r": rr.observed, "replays": rr.replays, "seed": rr.seed,
                  "p_enter": rr.p_enter,
                  "replay_oos_mean_r_quantiles": np.nanpercentile(rr.stats[:, 1], [5, 50, 95]).tolist(),
                  "replay_oos_entries_mean": float(e.mean()),
                  "replay_oos_entries_quantiles": np.percentile(e, [5, 50, 95]).tolist(),
                  "entry_count_within_5pct": bool(len(oos) and abs(e.mean() / len(oos) - 1) <= 0.05)},
        "h2": h2,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The frozen study: runs F, U, controls and the verdict table.")
    ap.add_argument("--tf", nargs="*", default=list(bars.TIMEFRAMES))
    ap.add_argument("--pairs", nargs="*", default=list(bars.PAIRS))
    ap.add_argument("--replays", type=int, default=controls.DRAWS)
    a = ap.parse_args(argv)
    commit = freeze_commit()
    OUT_REPORT.mkdir(parents=True, exist_ok=True)

    # 1. Runs and controls per trial (resumable).
    results = {}
    for tf in a.tf:
        (OUT_CONTROLS / tf).mkdir(parents=True, exist_ok=True)
        for pair in a.pairs:
            path = OUT_CONTROLS / tf / f"{pair}.json"
            if path.exists():
                saved = json.loads(path.read_text())
                if saved.get("commit") == commit and saved["run_r"]["replays"] == a.replays:
                    results[(pair, tf)] = saved
                    print(f"{tf} {pair}: reused {path.name}", flush=True)
                    continue
            print(f"{tf} {pair}: runs F and U, bootstrap, run R ({a.replays} replays), H2", flush=True)
            r = trial_controls(pair, tf, a.replays, commit)
            path.write_text(json.dumps(r, indent=2, sort_keys=True, default=_jsonable) + "\n")
            results[(pair, tf)] = json.loads(path.read_text())

    # 2. Holm over the 48 trials and the verdict.
    rows = [{"pair": p, "tf": tf, "n_oos": r["n_oos"], "mean_r": r["mean_r"], "p_boot": r["bootstrap"]["p_value"],
             "p_entry": r["run_r"]["p_value"], "h2_oos_diff": r["h2"]["OOS"]["diff"], "h2_oos_lo": r["h2"]["OOS"]["lo"],
             "h2_oos_hi": r["h2"]["OOS"]["hi"], "h2_supported": r["h2"]["OOS"]["supported"],
             "run_r_entry_count_ok": r["run_r"]["entry_count_within_5pct"]} for (p, tf), r in results.items()]
    table = decision.table(rows)
    table.to_csv(OUT_REPORT / "verdict.csv", index=False, float_format="%.6g", lineterminator="\n")
    (OUT_REPORT / "verdict.json").write_text(json.dumps(
        {"commit": commit, "tag": TAG, "seeds": SEEDS, "trials": decision.TRIALS, "alpha": decision.ALPHA,
         "min_positions": decision.MIN_POSITIONS, "rows": table.to_dict(orient="records")},
        indent=2, default=_jsonable) + "\n")
    tb = table.set_index(["pair", "tf"])

    # 3. Diagnostics, with the overlaps and the controls.
    oos_f: dict = {}
    frames: dict = {}
    for tf in a.tf:
        for pair in a.pairs:
            prep, f = run.run_pair(pair, tf, "F", out=None)
            o = _oos(prep, f["positions"])
            oos_f[(pair, tf)] = pd.DataFrame({"entry_t": o["entry_t"].to_numpy(np.int64),
                                              "exit_t": o["exit_t"].to_numpy(np.int64), "dir": o["dir"].to_numpy()})
    cross_pair = {tf: decision.cross_pair_overlap({p: oos_f[(p, tf)] for p in a.pairs}, bars.bar_ms(tf))
                  for tf in a.tf}
    cross_tf = {p: decision.cross_timeframe_overlap({tf: oos_f[(p, tf)] for tf in a.tf}) for p in a.pairs}
    for tf in a.tf:
        for pair in a.pairs:
            prep, f = run.run_pair(pair, tf, "F", out=None)
            _, u = run.run_pair(pair, tf, "U", out=None, prep=prep)
            r, row = results[(pair, tf)], tb.loc[(pair, tf)]
            ctl = {"IS": None, "OOS": {"bootstrap_p": r["bootstrap"]["p_value"], "bootstrap_p_holm": row["p_boot_holm"],
                                       "random_entry_p": r["run_r"]["p_value"], "random_entry_p_holm": row["p_entry_holm"],
                                       "replay_mean_r_quantiles": r["run_r"]["replay_oos_mean_r_quantiles"],
                                       "replay_entries_quantiles": r["run_r"]["replay_oos_entries_quantiles"]}}
            overlap = {"cross_pair_overlap": cross_pair[tf][pair]}
            if tf in cross_tf[pair]:
                overlap["cross_timeframe_overlap"] = cross_tf[pair][tf]
            for name, fr in (("F", f), ("U", u)):
                d = diagnostics.diagnose(prep, fr, controls=ctl if name == "F" else None,
                                         overlap=overlap if name == "F" else None)
                if name == "U":
                    for w in d:
                        d[w]["controls"] = {"empty": "the controls apply to run F only"}
                        if w == "OOS":
                            for k in ("cross_pair_overlap", "cross_timeframe_overlap"):
                                d[w][k] = {"empty": "reported for run F, the run that gives the verdict"}
                elif "cross_timeframe_overlap" not in overlap:
                    d["OOS"]["cross_timeframe_overlap"] = {"empty": f"defined for 1h and 4h positions only, not {tf}"}
                d["commit"] = commit
                diagnostics.write(run.run_dir(run.OUT, tf, name, pair) / "diagnostics.json", d)
    print(table[["pair", "tf", "n_oos", "mean_r", "p_boot_holm", "p_entry_holm", "verdict"]].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
