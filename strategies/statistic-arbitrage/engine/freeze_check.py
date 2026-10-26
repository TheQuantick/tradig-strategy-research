"""Task 8.2: the spec's frozen-parameter table against the engine's constants.

It reads the "Frozen parameters" table of `docs/statarb-kalman-spec.md` (Section 9), takes the numbers each row
states, and prints them next to the values the engine uses: the pairs, the timeframes, the windows H, M and
T_max per timeframe, the entry and stop thresholds, the exit target, the commission and the five seeds with their
draw counts. Run R's calibration (1% tolerance, at most 25 steps, spec Section 10) is checked from its own sentence.
Any difference is listed and the exit code is 1.

Run: python -m engine.freeze_check
"""

from __future__ import annotations

import re
import sys

from engine import controls, core, decision, indicators, run

SPEC = run.STUDY_DIR / "docs" / "statarb-kalman-spec.md"


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def spec_table(text: str) -> dict[str, str]:
    i = text.index("**Frozen parameters (single values, no search):**")
    rows = {}
    for line in text[i:].splitlines()[3:]:
        if not line.startswith("|"):
            break
        k, v = line.strip().strip("|").split(" | ", 1)          # "|z|" inside a cell has no spaces around it
        rows[k.strip()] = v.strip()
    return rows


def spec_values(text: str) -> dict:
    t = spec_table(text)
    nums = lambda s: [_num(x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s)]  # noqa: E731
    h, m, tmax = nums(t["H (z-score and correlation window)"]), nums(t["Kalman memory M"]), nums(t["Time stop"])
    found = re.findall(r"(H1 bootstrap|run R scored replays|run R pilots|H2 bootstrap|run D) (\d+) \(([\d,]+)",
                       t["Seeds"])
    seeds = {k: (int(seed), int(_num(draws))) for k, seed, draws in found}
    cal = re.search(r"until they are within (\d+)%, for at most (\d+) steps", text)
    return {
        "pairs": tuple(tuple(p.strip().split("/")) for p in t["Pairs (A/B)"].split(",")),
        "h_days": int(h[0]), "H": tuple(int(x) for x in h[1:4]),
        "m_mult": int(nums(t["Kalman memory M"])[0]), "M": tuple(int(x) for x in m[1:4]),
        "T_max": tuple(int(x) for x in tmax[-3:]),
        "z_entry": nums(t["Entry"])[0], "z_stop": nums(t["Entry"])[1], "stop": nums(t["Stop"])[0],
        "target": nums(t["Exit target"])[0],
        "commission_pct": nums(t["Commission"])[0],
        "seeds": seeds,
        "calibration": (int(cal.group(1)) / 100, int(cal.group(2))),
    }


def engine_values() -> dict:
    w = {tf: indicators.BASE.windows(tf) for tf in ("15m", "1h", "4h")}
    return {
        "pairs": decision.CONFIRMATION_PAIRS,
        "h_days": indicators.BASE.h_days, "H": tuple(w[tf].h for tf in w),
        "m_mult": indicators.BASE.m_mult, "M": tuple(w[tf].m for tf in w),
        "T_max": tuple(w[tf].t_max for tf in w),
        "z_entry": indicators.BASE.z_entry, "z_stop": core.Z_STOP, "stop": core.Z_STOP, "target": 0.0,
        "commission_pct": core.COMMISSION * 100,
        "seeds": {"H1 bootstrap": (controls.SEED_H1, controls.DRAWS),
                  "run R scored replays": (controls.SEED_RUN_R, controls.DRAWS),
                  "run R pilots": (controls.SEED_PILOT, controls.PILOT),
                  "H2 bootstrap": (controls.SEED_H2, controls.DRAWS),
                  "run D": (controls.SEED_RUN_D, controls.DRAWS)},
        "calibration": (controls.CALIBRATION_TOL, controls.CALIBRATION_STEPS),
    }


def compare(spec: dict, eng: dict) -> list[str]:
    diffs = []
    for k in spec:
        a, b = spec[k], eng[k]
        same = abs(a - b) < 1e-12 if isinstance(a, float) else a == b
        print(f"{'OK  ' if same else 'DIFF'} {k:15} spec={a}  engine={b}")
        if not same:
            diffs.append(k)
    return diffs


def main() -> int:
    diffs = compare(spec_values(SPEC.read_text()), engine_values())
    print("no difference" if not diffs else f"{len(diffs)} differences: {diffs}")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
