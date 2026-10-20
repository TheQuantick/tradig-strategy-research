"""The frozen study: runs F and U on the 12 pairs, the controls, the verdict table (tasks 9.3, 9.4).

It refuses to start unless the working tree is clean and HEAD is the commit tagged
donchian-freeze, so the engine cannot change after OOS results are seen. Every output records
that commit and the seeds. Per pair:

1. run F and run U on the data/raw grid over the whole history (logs in outputs/runs/);
2. the random-direction flips on run F's OOS positions (seed 20261019);
3. run R, with p_w calibrated on pilots (seed 20261022) and 10,000 scored replays (seed 20261020);
4. the H2 bootstrap on run U, per window (seed 20261021).

Then Holm over the 12 pairs, the verdict and label per pair, the cross-pair overlap, and every
Section 10 diagnostic for run F and run U in both windows. Outputs: outputs/controls/<PAIR>.json,
outputs/runs/<RUN>/<PAIR>/diagnostics.json, outputs/report/verdict.csv and verdict.json.

Run: python -m engine.study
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
TAG = "donchian-freeze"
OUT_CONTROLS = HERE / "outputs" / "controls"
OUT_REPORT = HERE / "outputs" / "report"
SEEDS = {"flips": controls.SEED_FLIPS, "run_r": controls.SEED_RUN_R, "run_r_calibration": controls.SEED_CALIBRATION,
         "h2_bootstrap": controls.SEED_BOOT}


class NotFrozen(RuntimeError):
    pass


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False).stdout.strip()


def freeze_commit(git=_git) -> str:
    """The commit to run from: HEAD, which must carry the freeze tag, in a clean working tree."""
    if git("status", "--porcelain", "--untracked-files=no"):
        raise NotFrozen("the working tree has uncommitted changes; commit them and tag donchian-freeze first")
    head = git("rev-parse", "HEAD")
    tagged = git("rev-list", "-n", "1", TAG)
    if not tagged:
        raise NotFrozen(f"tag {TAG} does not exist")
    if tagged != head:
        raise NotFrozen(f"HEAD {head[:10]} is not the {TAG} commit {tagged[:10]}")
    return head


def _jsonable(x):
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, np.ndarray):
        return x.tolist()
    return str(x)


def pair_controls(pair: str, replays: int) -> dict:
    prep_f, f = run.run_pair(pair, "F")
    prep_u, u = run.run_pair(pair, "U", prep=prep_f)
    t4 = prep_f.inputs.t4
    pos, un = f["positions"], f["units"]
    oos = pos[t4[pos["sig"].astype(int)] >= run.OOS_START]
    r_obs = oos["R"].to_numpy()
    flip = controls.random_direction(r_obs, controls.flipped_r(prep_f, oos, un))
    mean_r = float(r_obs.mean()) if len(r_obs) else float("nan")
    rr = controls.run_r(prep_f, f, mean_r, replays=replays)
    h2 = {}
    upos = u["positions"]
    for w in ("IS", "OOS"):
        uw = upos[(t4[upos["sig"].astype(int)] >= run.OOS_START) == (w == "OOS")]
        passed = (uw["adx_pass"] == 1) & (uw["mid_pass"] == 1)
        res = controls.h2_bootstrap(uw.loc[passed, "R"].to_numpy(), uw.loc[~passed, "R"].to_numpy())
        h2[w] = {"diff": res.diff, "lo": res.lo, "hi": res.hi, "n_pass": res.n_pass, "n_fail": res.n_fail,
                 "seed": res.seed, "supported": controls.h2_supported(res.lo) if w == "OOS" else None}
    r_oos_entries = rr.stats[:, 0]
    return {
        "pair": pair, "prep": prep_f, "f": f, "u": u,
        "n_oos": len(oos), "mean_r": mean_r,
        "flips": {"observed_mean_r": flip.observed, "p_value": flip.p_value, "draws": len(flip.draws_mean_r),
                  "seed": flip.seed, "draws_mean_r_quantiles": np.nanpercentile(flip.draws_mean_r, [5, 50, 95]).tolist()
                  if len(flip.draws_mean_r) else None},
        "run_r": {"p_value": rr.p_value, "observed_oos_mean_r": rr.observed, "replays": rr.replays, "seed": rr.seed,
                  "p_enter": rr.p_enter, "replay_oos_mean_r_quantiles": np.nanpercentile(rr.stats[:, 1], [5, 50, 95]).tolist(),
                  "replay_oos_entries_mean": float(r_oos_entries.mean()),
                  "replay_oos_entries_quantiles": np.percentile(r_oos_entries, [5, 50, 95]).tolist(),
                  "entry_count_within_5pct": bool(len(oos) and abs(r_oos_entries.mean() / len(oos) - 1) <= 0.05)},
        "h2": h2,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The frozen study: runs F, U, controls and the verdict table.")
    ap.add_argument("--pairs", nargs="*", default=list(bars.PAIRS))
    ap.add_argument("--replays", type=int, default=controls.DRAWS)
    a = ap.parse_args(argv)
    commit = freeze_commit()
    OUT_CONTROLS.mkdir(parents=True, exist_ok=True)
    OUT_REPORT.mkdir(parents=True, exist_ok=True)
    results = {}
    for pair in a.pairs:
        print(f"{pair}: runs F and U, flips, run R ({a.replays} replays), H2", flush=True)
        results[pair] = pair_controls(pair, a.replays)
    rows = [{"pair": p, "n_oos": r["n_oos"], "mean_r": r["mean_r"], "p_dir": r["flips"]["p_value"],
             "p_entry": r["run_r"]["p_value"], "h2_oos_diff": r["h2"]["OOS"]["diff"], "h2_oos_lo": r["h2"]["OOS"]["lo"],
             "h2_oos_hi": r["h2"]["OOS"]["hi"], "h2_supported": r["h2"]["OOS"]["supported"],
             "run_r_entry_count_ok": r["run_r"]["entry_count_within_5pct"]} for p, r in results.items()]
    table = decision.table(rows)
    oos_entries = {}
    for p, r in results.items():
        pos, t4 = r["f"]["positions"], r["prep"].inputs.t4
        o = pos[t4[pos["sig"].astype(int)] >= run.OOS_START]
        oos_entries[p] = pd.DataFrame({"entry_t": o["entry_t"].to_numpy(), "dir": o["dir"].to_numpy()})
    overlap = decision.cross_pair_overlap(oos_entries)
    for p, r in results.items():
        ctl = {w: None for w in ("IS", "OOS")}
        ctl["OOS"] = {"random_direction_p": r["flips"]["p_value"], "random_direction_p_holm": table.loc[p, "p_dir_holm"],
                      "random_entry_p": r["run_r"]["p_value"], "random_entry_p_holm": table.loc[p, "p_entry_holm"],
                      "replay_mean_r_quantiles": r["run_r"]["replay_oos_mean_r_quantiles"],
                      "replay_entries_quantiles": r["run_r"]["replay_oos_entries_quantiles"]}
        for name, frames in (("F", r["f"]), ("U", r["u"])):
            d = diagnostics.diagnose(r["prep"], frames, controls=ctl if name == "F" else None, overlap=overlap[p]
                                     if name == "F" else None)
            if name == "U":
                for w in d:
                    d[w]["controls"] = {"empty": "the controls apply to run F only"}
                    if w == "OOS":
                        d[w]["cross_pair_overlap"] = {"empty": "reported for run F, the run that gives the verdict"}
            diagnostics.write(run.OUT / name / p / "diagnostics.json", d)
        out = {k: v for k, v in r.items() if k not in ("prep", "f", "u")}
        out.update({"commit": commit, "tag": TAG, "seeds": SEEDS, "verdict": table.loc[p, "verdict"]})
        (OUT_CONTROLS / f"{p}.json").write_text(json.dumps(out, indent=2, sort_keys=True, default=_jsonable) + "\n")
    table.to_csv(OUT_REPORT / "verdict.csv", float_format="%.6g", lineterminator="\n")
    (OUT_REPORT / "verdict.json").write_text(json.dumps(
        {"commit": commit, "tag": TAG, "seeds": SEEDS, "trials": decision.TRIALS, "alpha": decision.ALPHA,
         "min_positions": decision.MIN_POSITIONS, "rows": table.reset_index().to_dict(orient="records")},
        indent=2, default=_jsonable) + "\n")
    print(table[["n_oos", "mean_r", "p_dir_holm", "p_entry_holm", "verdict"]].to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
