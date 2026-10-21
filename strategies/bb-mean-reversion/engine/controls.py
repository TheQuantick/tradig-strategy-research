"""The controls: the bootstrap p-value, the random-entry run R, the forced-entry test and the H2 bootstrap.

Spec study-decision; seeds from design D5. Every function takes its seed as an argument and records it in
its output, so a re-run with the same seed gives the same numbers.

Bootstrap p-value (design D6). Run F's OOS positions are resampled with replacement 10,000 times; the
p-value is the share of resampled net mean R at or below 0.

Run R. At each close where a replay is FLAT and ADX[t] < 25, it enters with probability p_w, toward the
middle band (long if C[t] < MID[t], short if above, none if equal). Everything after the entry is the same
core as run F. Replays run in parallel with numba.prange; each owns its draws (one spawned child of the seed
per replay, one uniform per bar) and its equity, so the result does not depend on thread scheduling. Only
positions whose signal bar is in OOS are scored; the p-value is the share of replays whose OOS net mean R is
at or above run F's.

p_w is calibrated (user decision, 2026-10-20). It starts at run F's entries divided by run F's FLAT closes
with ADX[t] < 25, per window. Pilot replays with their own seed (the same draws at every step) then scale it,
per window, by run F's entries divided by the pilots' mean entries, until both windows are within 1%, for at
most 10 steps. The scored replays then use the calibrated p_w.

H2. In run U, the mean R of positions entered with ADX[t] < 25 minus those entered with ADX[t] >= 25, with a
percentile bootstrap 95% interval; H2 holds only if the OOS interval is entirely above zero.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit, prange

from engine import core
from engine.run import Prepared

SEED_BOOT = 20261023
SEED_RUN_R = 20261024
SEED_CALIBRATION = 20261025
SEED_H2 = 20261026
DRAWS = 10_000
PILOT = 1_000
CALIBRATION_TOL = 0.01
CALIBRATION_STEPS = 10
DRAW_BYTES = 1_000_000_000         # memory budget for one chunk of replay draws


# --- Bootstrap p-value ------------------------------------------------------------------------------

@dataclass
class BootResult:
    mean_r: float
    p_value: float
    seed: int
    draws: int
    n_positions: int


def bootstrap_p(r: np.ndarray, seed: int = SEED_BOOT, draws: int = DRAWS) -> BootResult:
    """One-sided: the share of resampled net mean R (positions with replacement) at or below 0."""
    r = np.asarray(r, float)
    if len(r) == 0:
        return BootResult(float("nan"), float("nan"), seed, draws, 0)
    rng = np.random.Generator(np.random.PCG64(seed))
    means = np.empty(draws)
    for lo in range(0, draws, 500):                 # in blocks, to bound memory on the 5-minute run
        hi = min(draws, lo + 500)
        means[lo:hi] = r[rng.integers(0, len(r), (hi - lo, len(r)))].mean(axis=1)
    return BootResult(float(r.mean()), float((means <= 0).mean()), seed, draws, len(r))


# --- Run R and the forced-entry test ----------------------------------------------------------------

def entry_probability(prep: Prepared, f: dict, start: int = 300) -> tuple[np.ndarray, dict]:
    """p_w per bar: run F's entries / run F's FLAT closes with ADX[t] < 25, in IS and in OOS."""
    n, n_is = len(prep.inputs.t0), prep.n_is
    b = f["bars"].set_index("bar")
    eligible = np.zeros(n, bool)
    eligible[b.index.to_numpy()] = (b["flat_close"].to_numpy() == 1) & (b["adx_ok"].to_numpy() == 1)
    sig = f["positions"]["sig"].to_numpy().astype(int)
    p = np.zeros(n)
    info = {}
    for w, lo, hi in (("IS", start, n_is), ("OOS", n_is, n)):
        closes = int(eligible[lo:hi].sum())
        entries = int(((sig >= lo) & (sig < hi)).sum())
        p[lo:hi] = entries / closes if closes else 0.0
        info[w] = {"entries": entries, "flat_closes_adx_ok": closes, "p": entries / closes if closes else 0.0}
    return p, info


def forced(prep: Prepared, f: dict, params: core.Params = core.Params()) -> core.Result:
    """The control's management with run F's entry bars and directions forced."""
    fd = np.zeros(len(prep.inputs.t0), dtype=np.int64)
    pos = f["positions"]
    fd[pos["sig"].to_numpy().astype(int)] = pos["dir"].to_numpy().astype(np.int64)
    return core.run(prep.inputs, params, core.FORCED, forced_dir=fd)


@njit(parallel=True, cache=True)
def _replays(t0, o, h, l, c, oa, ha, la, ca, mid, ub, lb, adx, atr, m5s, m5e, t5, o5, h5, l5, oa5, ha5, la5,
             v_close, v_open, sw_t, cum_long, cum_short, params, draws, p_enter, forced_dir, n_is):
    k = draws.shape[0]
    out = np.full((k, 5), np.nan)        # OOS positions, OOS mean R, IS positions, IS mean R, overflow
    for i in prange(k):
        res = core.simulate(t0, o, h, l, c, oa, ha, la, ca, mid, ub, lb, adx, atr, m5s, m5e, t5, o5, h5, l5, oa5,
                            ha5, la5, v_close, v_open, sw_t, cum_long, cum_short, params, core.RANDOM, draws[i],
                            p_enter, forced_dir)
        P = res[0]
        n_oos = 0
        s_oos = 0.0
        n_in = 0
        s_in = 0.0
        for j in range(P.shape[0]):
            if P[j, core.P_SIG] >= n_is:
                n_oos += 1
                s_oos += P[j, core.P_R]
            else:
                n_in += 1
                s_in += P[j, core.P_R]
        out[i, 0] = n_oos
        out[i, 1] = s_oos / n_oos if n_oos else np.nan
        out[i, 2] = n_in
        out[i, 3] = s_in / n_in if n_in else np.nan
        out[i, 4] = 1.0 if res[7] else 0.0
    return out


def _replay_stats(prep: Prepared, p_enter: np.ndarray, seed: int, replays: int, params: core.Params,
                  cap: int) -> np.ndarray:
    n = len(prep.inputs.t0)
    children = np.random.SeedSequence(seed).spawn(replays)
    stats = np.empty((replays, 5))
    vec = params.vector(prep.inputs.bar_ms, full=False, cap=cap)
    fd = np.zeros(1, dtype=np.int64)
    chunk = max(1, min(replays, DRAW_BYTES // (8 * n)))
    for lo in range(0, replays, chunk):
        hi = min(replays, lo + chunk)
        draws = np.stack([np.random.Generator(np.random.PCG64(children[i])).random(n) for i in range(lo, hi)])
        stats[lo:hi] = _replays(*prep.inputs.arrays(), vec, draws, p_enter, fd, prep.n_is)
    if (stats[:, 4] == 1).any():
        raise RuntimeError(f"run R: a replay had more than {cap} positions; raise the cap")
    return stats


def _cap(f: dict) -> int:
    return 3 * len(f["positions"]) + 1_000


def calibrate(prep: Prepared, f: dict, seed: int = SEED_CALIBRATION, pilot: int = PILOT,
              tol: float = CALIBRATION_TOL, steps: int = CALIBRATION_STEPS,
              params: core.Params = core.Params()) -> tuple[np.ndarray, dict]:
    """p_w per bar, scaled until the pilots' mean entries match run F's in IS and in OOS to within tol."""
    p_enter, info = entry_probability(prep, f, params.start_bar)
    n, n_is = len(prep.inputs.t0), prep.n_is
    target = {"IS": info["IS"]["entries"], "OOS": info["OOS"]["entries"]}
    cols = {"IS": 2, "OOS": 0}
    span = {"IS": slice(params.start_bar, n_is), "OOS": slice(n_is, n)}
    history = []
    for step in range(steps + 1):
        stats = _replay_stats(prep, p_enter, seed, pilot, params, _cap(f))
        ratio = {w: (stats[:, cols[w]].mean() / target[w]) if target[w] else 1.0 for w in target}
        history.append({"step": step, **{f"p_{w}": float(p_enter[span[w]][0]) if span[w].stop > span[w].start
                                         else 0.0 for w in target}, **{f"ratio_{w}": float(r) for w, r in ratio.items()}})
        if all(abs(r - 1) <= tol for r in ratio.values()):
            break
        for w in target:
            if target[w] and ratio[w] > 0:
                p_enter[span[w]] = np.minimum(1.0, p_enter[span[w]] / ratio[w])
    else:
        raise RuntimeError(f"run R calibration did not reach {tol:.0%} in {steps} steps: {history[-1]}")
    out = {**info, "calibration": {"seed": seed, "pilot_replays": pilot, "tolerance": tol, "steps": history}}
    for w in target:
        out[w] = {**info[w], "p_calibrated": history[-1][f"p_{w}"]}
    return p_enter, out


@dataclass
class RunRResult:
    stats: np.ndarray          # per replay: OOS positions, OOS mean R, IS positions, IS mean R, overflow
    p_value: float
    observed: float
    p_enter: dict
    seed: int
    replays: int


def run_r(prep: Prepared, f: dict, observed_oos_mean_r: float, replays: int = DRAWS, seed: int = SEED_RUN_R,
          params: core.Params = core.Params(), pilot: int = PILOT, calibrated: bool = True) -> RunRResult:
    """Run R for one pair and timeframe: calibrate p_w on pilots, then the scored replays, scored on OOS."""
    if calibrated:
        p_enter, info = calibrate(prep, f, pilot=pilot, params=params)
    else:
        p_enter, info = entry_probability(prep, f, params.start_bar)
    stats = _replay_stats(prep, p_enter, seed, replays, params, _cap(f))
    mean_r = stats[:, 1]
    ok = ~np.isnan(mean_r)
    p = (float((mean_r[ok] >= observed_oos_mean_r).mean()) if ok.any() and np.isfinite(observed_oos_mean_r)
         else float("nan"))
    return RunRResult(stats, p, observed_oos_mean_r, info, seed, replays)


# --- H2 bootstrap ------------------------------------------------------------------------------------

@dataclass
class H2Result:
    diff: float
    lo: float
    hi: float
    n_low_adx: int
    n_high_adx: int
    seed: int


def h2_bootstrap(r_low: np.ndarray, r_high: np.ndarray, seed: int = SEED_H2, draws: int = DRAWS) -> H2Result:
    """Mean R of run U positions entered with ADX < 25 minus those entered with ADX >= 25, with a percentile
    bootstrap 95% interval (each group resampled with replacement)."""
    a, b = np.asarray(r_low, float), np.asarray(r_high, float)
    if len(a) == 0 or len(b) == 0:
        return H2Result(float("nan"), float("nan"), float("nan"), len(a), len(b), seed)
    rng = np.random.Generator(np.random.PCG64(seed))
    d = np.empty(draws)
    for lo in range(0, draws, 500):
        hi = min(draws, lo + 500)
        d[lo:hi] = (a[rng.integers(0, len(a), (hi - lo, len(a)))].mean(axis=1)
                    - b[rng.integers(0, len(b), (hi - lo, len(b)))].mean(axis=1))
    q_lo, q_hi = np.percentile(d, [2.5, 97.5])
    return H2Result(float(a.mean() - b.mean()), float(q_lo), float(q_hi), len(a), len(b), seed)


def h2_split(pos: pd.DataFrame, adx_entry: float = 25.0) -> tuple[np.ndarray, np.ndarray]:
    """Run U positions' R, split by the ADX at their signal bar."""
    low = pos["adx"].to_numpy() < adx_entry
    r = pos["R"].to_numpy()
    return r[low], r[~low]


def h2_supported(lo: float) -> bool:
    """H2 holds only if the OOS interval is entirely above zero."""
    return bool(np.isfinite(lo) and lo > 0)
