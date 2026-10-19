"""In-sample / out-of-sample split and the min_gap calibration (spec gap-calibration).

- Split: a trade is in-sample (IS) if its entry fill time is before 2021-08-25T00:00Z, else
  out-of-sample (OOS). Same date for every pair, timeframe and version.
- min_gap: the gap_percentile-th percentile (default 40) of the MA gap at the breakout bars of
  the IS trades of the gap-filter-off run, by linear interpolation between order statistics
  (Hyndman-Fan type 7): h = (n - 1) q + 1, min_gap = x_floor(h) + (h - floor(h)) (x_floor(h)+1 - x_floor(h)).
- n_min = ceil(1.96^2 q (1 - q) / 0.10^2) IS trades (93 for q = 0.40); below it min_gap is still
  used, with a warning.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

SPLIT_MS = pd.Timestamp("2021-08-25T00:00Z").value // 1_000_000
GAP_PERCENTILE = 40
Z95 = 1.96
TOLERANCE = 0.10


def is_in_sample(entry_t) -> np.ndarray:
    return np.asarray(entry_t, dtype="int64") < SPLIT_MS


def percentile_type7(values, q: float) -> float:
    """Type 7 percentile of values, q in [0, 1]."""
    x = np.sort(np.asarray(values, dtype=float))
    n = len(x)
    if n == 0:
        raise ValueError("no values")
    h = (n - 1) * q + 1
    lo = math.floor(h)
    if lo >= n:
        return float(x[-1])
    return float(x[lo - 1] + (h - lo) * (x[lo] - x[lo - 1]))


def n_min(gap_percentile: float = GAP_PERCENTILE) -> int:
    q = gap_percentile / 100
    return math.ceil(Z95 ** 2 * q * (1 - q) / TOLERANCE ** 2)


def calibrate(trades: list[dict], gap_percentile: float = GAP_PERCENTILE) -> dict:
    """min_gap from the IS trades of a gap-filter-off run (each trade carries entry_t and its breakout-bar gap)."""
    gaps = [tr["gap"] for tr in trades if tr["entry_t"] < SPLIT_MS]
    if any(not np.isfinite(g) for g in gaps):
        raise ValueError("an IS trade has an undefined MA gap")
    n = len(gaps)
    need = n_min(gap_percentile)
    return {"min_gap": percentile_type7(gaps, gap_percentile / 100) if n else None, "n": n, "n_min": need,
            "gap_percentile": gap_percentile, "warning": None if n >= need else f"small sample: {n} IS trades < {need}"}


def write_min_gap(rows: dict[tuple[str, str], dict], path: Path, commit: str, log=print) -> None:
    """Write min_gap.json ({pair: {timeframe: calibration}}) and report every small-sample warning."""
    out: dict = {"commit": commit, "split_utc": "2021-08-25T00:00:00Z", "values": {}}
    for (pair, tf), cal in sorted(rows.items()):
        out["values"].setdefault(pair, {})[tf] = cal
        if cal["warning"]:
            log(f"MIN_GAP_WARNING pair={pair} tf={tf} n={cal['n']} n_min={cal['n_min']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n")


def read_min_gap(path: Path, pair: str, timeframe: str) -> float:
    return float(json.loads(path.read_text())["values"][pair][timeframe]["min_gap"])
