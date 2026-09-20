"""Per-cell evaluation and the conditioned random-entry (Rademacher) control.

The null is NOT buy-and-hold.  It is the same rule, armed at exactly the same
instants, with the direction replaced by a fair coin.  Because the barriers are
symmetric and the long/short outcome of every candidate entry is pre-tabulated
(see barriers.py), the control resamples in closed form:

    mean_net(s) = base + mean(s * diff),
    base  = mean((gross_long + gross_short)/2) - round_trip_cost,
    diff  = (gross_long - gross_short)/2,

so `base` is the coin-flip expectation and every bit of the randomness lives in
the sign vector s.  The observed statistic is the same expression with s replaced
by the cell's actual direction.
"""

from __future__ import annotations

import numpy as np

from . import config as cfg

_TARGET, _STOP, _TIME = 1, 2, 3


def sequential_keep(entry_bar: np.ndarray, exit_bar: np.ndarray) -> np.ndarray:
    """Greedy one-position-at-a-time gate: an armed bar is traded only if the previous
    trade has already closed.  This is what makes the trade population tradeable AND
    the independent Rademacher control valid -- overlapping trades share a price path,
    so randomising their directions independently understates the null variance.

    Pass 1 could skip this: at a 1.75 h median hold against 4 h bars, coverage was
    0.14 positions and gating changed nothing.  At pass 2's holds it is decisive."""
    keep = np.zeros(entry_bar.size, dtype=bool)
    free = -1
    for i in range(entry_bar.size):
        if entry_bar[i] >= free:
            keep[i] = True
            free = exit_bar[i]
    return keep


def evaluate(pos: np.ndarray, bt, window_mask: np.ndarray, cost_rt: float,
             rng: np.random.Generator, n_subperiods: int = 4,
             block: int = 0, sequential: bool = False) -> dict:
    """`pos[t]` is the signed position formed on the close of bar t.  The barrier
    table is already indexed by that same signal bar (its fill is the open of t+1),
    so the two align without a shift -- the shift lives in barriers.build()."""
    armed = (pos != 0) & bt.valid & window_mask
    idx = np.flatnonzero(armed)
    n_armed = idx.size
    if n_armed == 0:
        return {"events": 0, "events_armed": 0}

    d = pos[idx]
    if sequential:
        ex = np.where(d > 0, bt.exit_bar_long[idx], bt.exit_bar_short[idx])
        keep = sequential_keep(idx + 1, ex)
        idx, d = idx[keep], d[keep]
    n = idx.size
    if n == 0:
        return {"events": 0, "events_armed": int(n_armed)}
    gl, gs = bt.gross_long[idx], bt.gross_short[idx]
    diff = 0.5 * (gl - gs)
    base = float(np.mean(0.5 * (gl + gs)) - cost_rt)

    gross = np.where(d > 0, gl, gs)
    net = gross - cost_rt
    obs = float(net.mean())

    reason = np.where(d > 0, bt.reason_long[idx], bt.reason_short[idx])
    hold = np.where(d > 0, bt.bars_long[idx], bt.bars_short[idx])

    # --- conditioned random-entry control ---------------------------------
    B = cfg.RADEMACHER_B
    if block and block > 1:
        nb = int(np.ceil(n / block))
        s = np.repeat(rng.integers(0, 2, size=(B, nb), dtype=np.int8), block, axis=1)[:, :n]
    else:
        s = rng.integers(0, 2, size=(B, n), dtype=np.int8)
    ctrl = base + (s.astype(np.float32) * 2 - 1) @ diff.astype(np.float32) / n
    ctrl_mean, ctrl_sd = float(ctrl.mean()), float(ctrl.std(ddof=1))
    p_val = float((np.count_nonzero(ctrl >= obs) + 1) / (B + 1))
    z = (obs - ctrl_mean) / ctrl_sd if ctrl_sd > 0 else np.nan

    # --- sign stability across equal sub-periods of the window ------------
    chunks = np.array_split(net, n_subperiods)
    stable = int(sum(1 for c in chunks if c.size and c.mean() > 0))

    sd = float(net.std(ddof=1)) if n > 1 else np.nan
    return {
        "events": int(n),
        "events_armed": int(n_armed),
        "gated_share": float(1.0 - n / n_armed),
        "gross_mean_pips": float(gross.mean()),
        "net_mean_pips": obs,
        "net_sd_pips": sd,
        "t_stat": float(obs / (sd / np.sqrt(n))) if sd and sd > 0 else np.nan,
        "skew_net": float(((net - net.mean()) ** 3).mean() / sd ** 3) if sd else np.nan,
        "kurt_net": float(((net - net.mean()) ** 4).mean() / sd ** 4) if sd else np.nan,
        "hit_rate": float((reason == _TARGET).mean()),
        "stop_rate": float((reason == _STOP).mean()),
        "time_stop_rate": float((reason == _TIME).mean()),
        "hold_hours_median": float(np.median(hold)),
        "hold_hours_p90": float(np.quantile(hold, 0.90)),
        "hold_hours_max": float(np.max(hold)),
        "long_share": float((d > 0).mean()),
        "tp_pips_mean": float(np.mean(bt.tp_pips[idx])),
        "sl_pips_mean": float(np.mean(bt.sl_pips[idx])),
        "rw_hit_rate": float(np.mean(bt.sl_pips[idx] / (bt.tp_pips[idx] + bt.sl_pips[idx]))),
        "breakeven_hit_rate": float(np.mean((bt.sl_pips[idx] + cost_rt)
                                            / (bt.tp_pips[idx] + bt.sl_pips[idx]))),
        "gross_to_cost_ratio": float(gross.mean() / cost_rt),
        "control_mean_pips": ctrl_mean,
        "control_sd_pips": ctrl_sd,
        "control_p_value": p_val,
        "control_z": float(z),
        "edge_over_control_pips": obs - ctrl_mean,
        "sign_stable_subperiods": stable,
        "ambiguous_share": float(bt.ambiguous[idx].mean()),
    }


def pnl_vector(pos: np.ndarray, bt, window_mask: np.ndarray, cost_rt: float) -> np.ndarray:
    """Per-bar net pips, zero where not armed.  Used only for the Meff estimate."""
    armed = (pos != 0) & bt.valid & window_mask
    gross = np.where(pos > 0, bt.gross_long, bt.gross_short)
    return np.where(armed, np.nan_to_num(gross) - cost_rt, 0.0)


def effective_tests_li_ji(pnl: np.ndarray) -> float:
    """Li & Ji (2005) effective number of independent tests from the eigenvalues of
    the trial correlation matrix.  Meff = sum_i [ 1(l_i>=1) + (l_i - floor(l_i)) ]."""
    x = pnl - pnl.mean(axis=1, keepdims=True)
    sd = x.std(axis=1, ddof=0)
    keep = sd > 0
    x = x[keep] / sd[keep, None]
    c = (x @ x.T) / x.shape[1]
    lam = np.linalg.eigvalsh(c)
    lam = np.clip(lam, 0, None)
    return float(np.sum((lam >= 1).astype(float) + (lam - np.floor(lam))))


def deflated_sharpe(sr: float, n_trials: int, n_obs: int, skew: float, kurt: float,
                    sr_trials_sd: float) -> float:
    """Bailey & Lopez de Prado (2014) deflated Sharpe ratio, per-trade units."""
    from math import log, sqrt, pi, exp
    from scipy.stats import norm
    if n_trials < 2 or not np.isfinite(sr_trials_sd) or sr_trials_sd <= 0:
        return np.nan
    e = 0.5772156649
    z1 = norm.ppf(1 - 1.0 / n_trials)
    z2 = norm.ppf(1 - 1.0 / (n_trials * exp(1)))
    sr0 = sr_trials_sd * ((1 - e) * z1 + e * z2)
    denom = sqrt(max(1e-12, 1 - skew * sr + 0.25 * (kurt - 1) * sr ** 2))
    return float(norm.cdf((sr - sr0) * sqrt(n_obs - 1) / denom))
