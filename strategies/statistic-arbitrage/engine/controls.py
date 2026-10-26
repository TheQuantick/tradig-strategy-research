"""The H1 bootstrap, the random-entry control (run R), the direction control (run D) and the H2 month bootstrap
(spec study-decision, design D9).

Every function takes its seed as an argument and records it in its output, so a re-run with the same seed gives
the same numbers. Every generator is numpy.random.Generator(PCG64(seed)).

| Use | Seed | Draws |
| --- | --- | --- |
| H1 bootstrap | 20261022 | 10,000 |
| Run R scored replays | 20261023 | 10,000 |
| Run R pilots | 20261024 | 1,000 per step |
| H2 month bootstrap | 20261025 | 10,000 |
| Run D | 20261026 | 10,000 |

H1. Run F's net P&L per trade is resampled with replacement 10,000 times; the one-sided p-value is the share of
resampled means at or below 0.

Run R asks whether entering at an extreme of the z-score is worth more than a bet toward the mean at a random
moment. At each FLAT close t >= M with z_t finite and 0 < |z_t| < 3.5, a replay enters with probability p, toward
the mean, and is then managed exactly as run F (core mode RANDOM: the same exits and the same `_book`). Each replay
owns one spawned child of the seed and draws one uniform per bar, made before the parallel loop, so a replay's
result does not depend on thread scheduling or on how the replays are chunked. p starts at run F's entries over
run F's eligible FLAT closes. 1,000 pilot replays then scale it by run F's entries over the pilots' mean entries
until they are within 1%, for at most 25 steps (spec rev. 3, design D13); the pilots reuse the same draws at every step. If they do not
converge, the cell stops with no p-value. The p-value is the share of the 10,000 scored replays whose net mean
P&L per trade is at or above run F's.

Run D asks whether the direction of the bet carries the result. It keeps run F's entry and exit fill bars and
frozen betas, draws each side as +1 or -1 with equal probability, and recomputes fills, commission and swaps for
the drawn side. It reports the share of replays at or above run F's mean, and gives no label.

H2. d = mean net of run F - mean net of run S, with a joint calendar-month bootstrap: draw as many UTC months as
there are, with replacement, take every trade of both runs in the drawn months (a month drawn twice counts twice),
and compute d on the resample. The one-sided p-value is the share of resampled d at or below 0. A resample with
no trade in one of the runs has no d; it is counted as at or below 0, which can only make H2 harder to support.

`bootstrap_p` was copied from tag bb-mr-freeze (BB mean-reversion engine); the rest is new.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from numba import njit, prange

from engine import core

SEED_H1 = 20261022
SEED_RUN_R = 20261023
SEED_PILOT = 20261024
SEED_H2 = 20261025
SEED_RUN_D = 20261026
SEEDS = {"h1_bootstrap": SEED_H1, "run_r": SEED_RUN_R, "run_r_pilots": SEED_PILOT, "h2_bootstrap": SEED_H2,
         "run_d": SEED_RUN_D}
DRAWS = 10_000
PILOT = 1_000
CALIBRATION_TOL = 0.01
CALIBRATION_STEPS = 25                # spec rev. 3 (design D13); was 10
DRAW_BYTES = 1_000_000_000         # memory budget for one chunk of replay draws


# --- H1 bootstrap -----------------------------------------------------------------------------------

@dataclass
class BootResult:
    mean_r: float
    p_value: float
    seed: int
    draws: int
    n_positions: int


def bootstrap_p(r: np.ndarray, seed: int = SEED_H1, draws: int = DRAWS) -> BootResult:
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


# --- Run R -------------------------------------------------------------------------------------------

@njit(parallel=True, cache=True)
def _replays(m, t_max, z, beta, alpha, sigma, la, lb, a_ob, a_oa, b_ob, b_oa, a_cl, a_cs, a_idx, b_cl, b_cs,
             b_idx, pip_a, pip_b, comm_on, swap_on, draws, p_enter):
    k = draws.shape[0]
    out = np.full((k, 2), np.nan)        # entries, net mean per trade
    for i in prange(k):
        res = core._run(core.RANDOM, m, t_max, 2.0, z, beta, alpha, sigma, la, lb, a_ob, a_oa, b_ob, b_oa,
                        a_cl, a_cs, a_idx, b_cl, b_cs, b_idx, pip_a, pip_b, comm_on, swap_on, draws[i], p_enter)
        flt = res[1]
        n = flt.shape[0]
        out[i, 0] = n
        if n:
            out[i, 1] = flt[:, 8].mean()
    return out


def replay_stats(inp: core.Inputs, p_enter: float, seed: int, replays: int, commission: bool = True,
                 swaps: bool = True, first: int = 0) -> np.ndarray:
    """Entries and net mean of replays first .. first + replays - 1 of the seed's spawned children."""
    n = len(inp.t)
    children = np.random.SeedSequence(seed).spawn(first + replays)[first:]
    stats = np.empty((replays, 2))
    args = core.arrays(inp, commission, swaps)
    chunk = max(1, min(replays, DRAW_BYTES // (8 * n)))
    for lo in range(0, replays, chunk):
        hi = min(replays, lo + chunk)
        draws = np.stack([np.random.Generator(np.random.PCG64(children[i])).random(n) for i in range(lo, hi)])
        stats[lo:hi] = _replays(inp.ind.w.m, inp.ind.w.t_max, *args, draws, p_enter)
    return stats


class CalibrationError(RuntimeError):
    pass


@dataclass
class RunRResult:
    stats: np.ndarray          # per scored replay: entries, net mean per trade
    p_value: float
    observed: float
    entries_f: int
    p_start: float
    p_calibrated: float
    steps: list = field(default_factory=list)
    seed: int = SEED_RUN_R
    pilot_seed: int = SEED_PILOT
    replays: int = DRAWS

    @property
    def mean_entries(self) -> float:
        return float(self.stats[:, 0].mean())


def calibrate(inp: core.Inputs, f: core.Result, seed: int = SEED_PILOT, pilot: int = PILOT,
              tol: float = CALIBRATION_TOL, steps: int = CALIBRATION_STEPS) -> tuple[float, float, list]:
    """(p_start, p_calibrated, history). Raises CalibrationError if the pilots are not within tol after `steps`."""
    target = len(f.trades)
    if target == 0 or f.eligible_flat_closes == 0:
        raise CalibrationError("run F has no entries or no eligible FLAT closes")
    p0 = p = target / f.eligible_flat_closes
    history = []
    for step in range(1, steps + 1):
        ratio = float(replay_stats(inp, p, seed, pilot)[:, 0].mean() / target)
        history.append({"step": step, "p": p, "pilot_entries_over_f": ratio})
        if abs(ratio - 1) <= tol:
            return p0, p, history
        p = min(1.0, p / ratio) if ratio > 0 else min(1.0, 2 * p)
    raise CalibrationError(f"run R calibration did not reach {tol:.0%} in {steps} steps: {history[-1]}")


def run_r(inp: core.Inputs, f: core.Result, replays: int = DRAWS, seed: int = SEED_RUN_R,
          pilot_seed: int = SEED_PILOT, pilot: int = PILOT) -> RunRResult:
    """Run R on one cell: calibrate p on the pilots, then the scored replays."""
    observed = float(f.trades["net"].mean())
    p0, p, history = calibrate(inp, f, pilot_seed, pilot)
    stats = replay_stats(inp, p, seed, replays)
    mean = stats[:, 1]
    p_value = float((mean >= observed).mean())        # a replay with no trade has no mean: not at or above
    return RunRResult(stats, p_value, observed, len(f.trades), p0, p, history, seed, pilot_seed, replays)


# --- Run D -------------------------------------------------------------------------------------------

@dataclass
class RunDResult:
    means: np.ndarray          # net mean per trade of each replay
    share_at_or_above: float
    observed: float
    seed: int
    replays: int


def run_d_sides(n_trades: int, seed: int = SEED_RUN_D, replays: int = DRAWS) -> np.ndarray:
    """The drawn sides, one row per replay, from one spawned child of the seed per replay."""
    children = np.random.SeedSequence(seed).spawn(replays)
    return np.stack([np.random.Generator(np.random.PCG64(c)).integers(0, 2, n_trades) * 2 - 1
                     for c in children]).astype(np.int64) if n_trades else np.zeros((replays, 0), np.int64)


def run_d(inp: core.Inputs, f: core.Result, replays: int = DRAWS, seed: int = SEED_RUN_D,
          commission: bool = True, swaps: bool = True) -> RunDResult:
    """Run D on one cell: run F's trades with random sides, costs recomputed for the drawn side."""
    tr = f.trades
    observed = float(tr["net"].mean())
    sides = run_d_sides(len(tr), seed, replays)
    b, e, x = tr["beta"].to_numpy(), tr["entry"].to_numpy(), tr["exit"].to_numpy()
    means = np.empty(replays)
    for i in range(replays):
        means[i] = core.fixed(inp, sides[i], b, e, x, commission, swaps)[:, 6].mean() if len(tr) else np.nan
    return RunDResult(means, float((means >= observed).mean()), observed, seed, replays)


# --- H2 month bootstrap ------------------------------------------------------------------------------

@dataclass
class H2Result:
    d: float
    p_value: float
    months: int
    seed: int
    draws: int


def month_index(signal_open_ms: np.ndarray, months: pd.PeriodIndex) -> np.ndarray:
    """The position of each trade's signal-bar month in `months`."""
    per = pd.to_datetime(np.asarray(signal_open_ms, np.int64), unit="ms", utc=True).tz_localize(None).to_period("M")
    k = months.get_indexer(per)
    if (k < 0).any():
        raise ValueError("a signal bar lies outside the month list")
    return k


def months_between(first_ms: int, last_ms: int) -> pd.PeriodIndex:
    """The UTC calendar months from the first legal signal bar to the last bar."""
    a = pd.Timestamp(first_ms, unit="ms").to_period("M")
    b = pd.Timestamp(last_ms, unit="ms").to_period("M")
    return pd.period_range(a, b, freq="M")


def h2_bootstrap(net_f: np.ndarray, month_f: np.ndarray, net_s: np.ndarray, month_s: np.ndarray, n_months: int,
                 seed: int = SEED_H2, draws: int = DRAWS) -> H2Result:
    """d = mean F - mean S and its one-sided joint month-bootstrap p-value (share of resampled d at or below 0)."""
    net_f, net_s = np.asarray(net_f, float), np.asarray(net_s, float)
    sf = np.bincount(month_f, net_f, n_months)
    nf = np.bincount(month_f, minlength=n_months).astype(float)
    ss = np.bincount(month_s, net_s, n_months)
    ns = np.bincount(month_s, minlength=n_months).astype(float)
    d = net_f.mean() - net_s.mean() if len(net_f) and len(net_s) else np.nan
    rng = np.random.Generator(np.random.PCG64(seed))
    le = 0
    for lo in range(0, draws, 1000):
        hi = min(draws, lo + 1000)
        idx = rng.integers(0, n_months, (hi - lo, n_months))
        with np.errstate(invalid="ignore", divide="ignore"):
            dd = sf[idx].sum(1) / nf[idx].sum(1) - ss[idx].sum(1) / ns[idx].sum(1)
        le += int((~(dd > 0)).sum())                 # at or below 0, or undefined
    return H2Result(float(d), le / draws, n_months, seed, draws)
