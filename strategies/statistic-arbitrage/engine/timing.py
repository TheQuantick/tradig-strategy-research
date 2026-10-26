"""Task 6.4: time runs R and D on the development pair and project the frozen run's cost (design, Risks).

Per timeframe, on AUDUSD/USDCAD: time 100 replays of run R (draws included) and of run D, after one warm-up call
so numba compilation is not counted, and count the calibration steps run R needs there. The projection for the
frozen run is, per timeframe, 4 confirmation cells x (10,000 scored run R replays + 1,000 pilots per calibration
step + 10,000 run D replays). The confirmation frames have the same number of bars as the development frame
(spec market-data), so the per-replay times carry over. It is reported with the development pair's step count and
with the worst case of 25 steps (spec rev. 3). Above 2 hours, the study stops and asks the user.

Run: python -m engine.timing      (writes outputs/controls/timing.json)
"""

from __future__ import annotations

import json
import time

from engine import controls, core, run

CELLS_PER_TF = 4
LIMIT_S = 2 * 3600
OUT = run.STUDY_DIR / "outputs" / "controls" / "timing.json"


def measure(tf: str, n: int = 100) -> dict:
    _, inp = run.prepare(*run.DEV_PAIR, tf)
    f = core.simulate(inp)
    p = len(f.trades) / f.eligible_flat_closes
    controls.replay_stats(inp, p, controls.SEED_PILOT, 2)                  # compile
    controls.run_d(inp, f, replays=2)
    t0 = time.perf_counter()
    controls.replay_stats(inp, p, controls.SEED_PILOT, n)
    r_s = (time.perf_counter() - t0) / n
    t0 = time.perf_counter()
    controls.run_d(inp, f, replays=n)
    d_s = (time.perf_counter() - t0) / n
    _, _, steps = controls.calibrate(inp, f)
    return {"bars": len(inp.t), "run_f_trades": len(f.trades), "run_r_s_per_replay": r_s,
            "run_d_s_per_replay": d_s, "calibration_steps_dev": len(steps)}


def project(m: dict, steps: int) -> float:
    per_cell = (controls.DRAWS + controls.PILOT * steps) * m["run_r_s_per_replay"] + controls.DRAWS * m["run_d_s_per_replay"]
    return CELLS_PER_TF * per_cell


def main() -> int:
    per_tf = {tf: measure(tf) for tf in ("15m", "1h", "4h")}
    dev = sum(project(m, m["calibration_steps_dev"]) for m in per_tf.values())
    worst = sum(project(m, controls.CALIBRATION_STEPS) for m in per_tf.values())
    out = {"per_timeframe": per_tf, "projected_s_dev_steps": dev, "projected_s_worst_case": worst,
           "limit_s": LIMIT_S, "under_limit": worst < LIMIT_S, "git": run.git_state()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))
    return 0 if worst < LIMIT_S else 1


if __name__ == "__main__":
    raise SystemExit(main())
