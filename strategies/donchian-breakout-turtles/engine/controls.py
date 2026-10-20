"""The controls: random-direction flips, the random-entry run R, the forced-entry test and the H2 bootstrap.

Spec study-decision; seeds from design D5. Every function takes its seed as an argument and
records it in its output, so a re-run with the same seed gives the same numbers.

Random-direction flip (design D6). For each OOS position of run F, every fill is redone at the
same instant on the opposite side of the bid/ask: a long's entry at the ask becomes a short
sale at the bid (the price minus the spread logged at that instant), and its exit at the bid
becomes a buy at the ask (the price plus the exit spread). Unit sizes, commission and initial
risk are kept; swaps take the other side's column for the same rollovers. Exact for market
fills; for stop and add fills the spread is the one at the start of that 5-minute bar.

Run R. At each 4h close where a replay is FLAT, it enters with probability p_w, with a fair
coin for the direction. Everything after the entry is the same core as run F. Replays run in
parallel with numba.prange; each owns its draws (one spawned child of the seed per replay) and
its equity, so the result does not depend on thread scheduling. Only positions whose signal
bar is in OOS are scored.

p_w is calibrated (user decision, 2026-10-20). It starts at run F's entries divided by run F's
FLAT closes in window w. Random entries are not at a breakout, so they reach the opposite
10-bar channel sooner and are held for less time; replays then have more FLAT closes and
about 11-16% more entries than run F. So p_w is scaled, per window, on pilot replays with
their own seed (20261022, the same draws at every step) by run F's entries divided by the
pilots' mean entries, until both windows are within 1%. The scored replays then use seed
20261020.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit, prange

from engine import core
from engine.run import Prepared

SEED_FLIPS = 20261019
SEED_RUN_R = 20261020
SEED_BOOT = 20261021
SEED_CALIBRATION = 20261022
DRAWS = 10_000
PILOT = 1_000
CALIBRATION_TOL = 0.01
CALIBRATION_STEPS = 10


# --- Random-direction flips -----------------------------------------------------------------------

def flipped_r(prep: Prepared, pos: pd.DataFrame, un: pd.DataFrame) -> np.ndarray:
    """R of each position with its direction flipped and every fill redone on the other side (design D6)."""
    sw = prep.swaps
    out = np.empty(len(pos))
    for i, (k, p) in enumerate(pos.iterrows()):
        u = un[un["pos"] == k]
        d = int(p["dir"])
        p_in = u["px"].to_numpy() - d * u["spread"].to_numpy()
        p_out = p["exit_px"] + d * p["exit_spread"]
        gross = -d * p["U"] * (p_out - p_in).sum() * p["v_exit"]
        credit = sw.credit(-d, u["t"].to_numpy().astype(np.int64), np.full(len(u), int(p["exit_t"]), np.int64))
        swap = -p["U"] * credit.sum()
        out[i] = (gross - p["comm"] - swap) / p["risk"]
    return out


@dataclass
class FlipResult:
    observed: float
    p_value: float
    draws_mean_r: np.ndarray
    seed: int
    n_positions: int


def random_direction(r: np.ndarray, r_flip: np.ndarray, seed: int = SEED_FLIPS, draws: int = DRAWS) -> FlipResult:
    """Share of draws (each position flipped by a fair coin) whose net mean R is at or above the observed one."""
    r, r_flip = np.asarray(r, float), np.asarray(r_flip, float)
    if len(r) == 0:
        return FlipResult(float("nan"), float("nan"), np.array([]), seed, 0)
    rng = np.random.Generator(np.random.PCG64(seed))
    flip = rng.random((draws, len(r))) < 0.5
    means = np.where(flip, r_flip, r).mean(axis=1)
    obs = float(r.mean())
    return FlipResult(obs, float((means >= obs).mean()), means, seed, len(r))


# --- Run R and the forced-entry test ----------------------------------------------------------------

def entry_probability(prep: Prepared, f: dict) -> tuple[np.ndarray, dict]:
    """p_w per 4h bar: run F's entries / run F's FLAT closes, in IS and in OOS (bars from 300 on)."""
    n, n_is = len(prep.inputs.t4), prep.n_is
    flat = f["bars"]["flat_close"].to_numpy() == 1
    sig = f["positions"]["sig"].to_numpy().astype(int)
    p = np.zeros(n)
    info = {}
    for w, lo, hi in (("IS", 300, n_is), ("OOS", n_is, n)):
        closes = int(flat[lo:hi].sum())
        entries = int(((sig >= lo) & (sig < hi)).sum())
        p[lo:hi] = entries / closes if closes else 0.0
        info[w] = {"entries": entries, "flat_closes": closes, "p": entries / closes if closes else 0.0}
    return p, info


def forced(prep: Prepared, f: dict, params: core.Params = core.Params()) -> core.Result:
    """The control's management with run F's entry bars and directions forced."""
    fd = np.zeros(len(prep.inputs.t4), dtype=np.int64)
    pos = f["positions"]
    fd[pos["sig"].to_numpy().astype(int)] = pos["dir"].to_numpy().astype(np.int64)
    return core.run(prep.inputs, params, core.FORCED, forced_dir=fd)


@njit(parallel=True, cache=True)
def _replays(t4, o, h, l, c, oa, ha, la, ca, hh10, ll10, hh20, ll20, hh55, ll55, mid55, adx1, didx, n_daily,
             chan_end, adx_end, m5s, m5e, t5, o5, h5, l5, oa5, ha5, la5, v_close, v_open, sw_t, cum_long, cum_short,
             year_first, params, draws, p_enter, forced_dir, n_is):
    k = draws.shape[0]
    out = np.full((k, 4), np.nan)        # OOS positions, OOS mean R, IS positions, IS mean R
    for i in prange(k):
        res = core.simulate(t4, o, h, l, c, oa, ha, la, ca, hh10, ll10, hh20, ll20, hh55, ll55, mid55, adx1, didx,
                            n_daily, chan_end, adx_end, m5s, m5e, t5, o5, h5, l5, oa5, ha5, la5, v_close, v_open,
                            sw_t, cum_long, cum_short, year_first, params, core.RANDOM, draws[i], p_enter, forced_dir)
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
    return out


def _replay_stats(prep: Prepared, p_enter: np.ndarray, seed: int, replays: int, params: core.Params,
                  chunk: int) -> np.ndarray:
    n = len(prep.inputs.t4)
    children = np.random.SeedSequence(seed).spawn(replays)
    stats = np.empty((replays, 4))
    vec = params.vector()
    fd = np.zeros(1, dtype=np.int64)
    for lo in range(0, replays, chunk):
        hi = min(replays, lo + chunk)
        draws = np.stack([np.random.Generator(np.random.PCG64(children[i])).random((n, 2)) for i in range(lo, hi)])
        stats[lo:hi] = _replays(*prep.inputs.arrays(), vec, draws, p_enter, fd, prep.n_is)
    return stats


def calibrate(prep: Prepared, f: dict, seed: int = SEED_CALIBRATION, pilot: int = PILOT,
              tol: float = CALIBRATION_TOL, steps: int = CALIBRATION_STEPS,
              params: core.Params = core.Params(filters_on=False), chunk: int = 256) -> tuple[np.ndarray, dict]:
    """p_w per 4h bar, scaled until the pilots' mean entries match run F's in IS and in OOS to within tol."""
    p_enter, info = entry_probability(prep, f)
    n, n_is = len(prep.inputs.t4), prep.n_is
    target = {"IS": info["IS"]["entries"], "OOS": info["OOS"]["entries"]}
    cols = {"IS": 2, "OOS": 0}
    span = {"IS": slice(300, n_is), "OOS": slice(n_is, n)}
    history = []
    for step in range(steps + 1):
        stats = _replay_stats(prep, p_enter, seed, pilot, params, chunk)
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
    stats: np.ndarray          # per replay: OOS positions, OOS mean R, IS positions, IS mean R
    p_value: float
    observed: float
    p_enter: dict
    seed: int
    replays: int


def run_r(prep: Prepared, f: dict, observed_oos_mean_r: float, replays: int = DRAWS, seed: int = SEED_RUN_R,
          params: core.Params = core.Params(filters_on=False), chunk: int = 256, pilot: int = PILOT,
          calibrated: bool = True) -> RunRResult:
    """Run R for one pair: calibrate p_w on pilots, then the scored replays with spawned seeds, scored on OOS."""
    if calibrated:
        p_enter, info = calibrate(prep, f, pilot=pilot, params=params, chunk=chunk)
    else:
        p_enter, info = entry_probability(prep, f)
    stats = _replay_stats(prep, p_enter, seed, replays, params, chunk)
    mean_r = stats[:, 1]
    ok = ~np.isnan(mean_r)
    p = float((mean_r[ok] >= observed_oos_mean_r).mean()) if ok.any() and np.isfinite(observed_oos_mean_r) else float("nan")
    return RunRResult(stats, p, observed_oos_mean_r, info, seed, replays)


# --- H2 bootstrap ------------------------------------------------------------------------------------

@dataclass
class H2Result:
    diff: float
    lo: float
    hi: float
    n_pass: int
    n_fail: int
    seed: int


def h2_bootstrap(r_pass: np.ndarray, r_fail: np.ndarray, seed: int = SEED_BOOT, draws: int = DRAWS) -> H2Result:
    """Mean R of positions that passed both filters minus those that failed at least one, with a percentile
    bootstrap 95% interval (each group resampled with replacement)."""
    a, b = np.asarray(r_pass, float), np.asarray(r_fail, float)
    if len(a) == 0 or len(b) == 0:
        return H2Result(float("nan"), float("nan"), float("nan"), len(a), len(b), seed)
    rng = np.random.Generator(np.random.PCG64(seed))
    ma = a[rng.integers(0, len(a), (draws, len(a)))].mean(axis=1)
    mb = b[rng.integers(0, len(b), (draws, len(b)))].mean(axis=1)
    lo, hi = np.percentile(ma - mb, [2.5, 97.5])
    return H2Result(float(a.mean() - b.mean()), float(lo), float(hi), len(a), len(b), seed)


def h2_supported(lo: float) -> bool:
    """H2 holds for a pair only if the OOS interval is entirely above zero."""
    return bool(np.isfinite(lo) and lo > 0)
