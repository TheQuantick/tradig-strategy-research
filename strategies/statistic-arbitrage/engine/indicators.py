"""Window lengths, the hedge ratios, the spread statistics and the z-score (spec spread-indicators).

Everything is computed from the log mid closes y = ln A and x = ln B of a pair frame:

- beta: the Kalman hedge ratio of run F (`kalman_beta`, a copy of the discovery code). beta_t is the filter's
  prior slope before it sees bar t, so it uses bars up to t-1. NaN for t < M.
- beta_o: the rolling-regression hedge of run S, cov(y, x) / var(x) over bars t-M..t-1, population. NaN for t < M.
- alpha, sigma: the spread's mean and standard deviation over bars t-H..t-1, with the same b (beta or beta_o):
  alpha = m_y - b m_x, sigma = sqrt(max(v_y + b^2 v_x - 2 b c_xy, 0)).
- z = (y_t - b x_t - alpha_t) / sigma_t: the only value that reads bar t's close. A non-finite z means no entry.
- rho: the diagnostic correlation of capped log returns over H bars. It never gates a signal.

The expressions are the ones of `research/statarb.py: indicators`, operation for operation (design D3): the
pandas rolling variance uses an online algorithm, and a different but equal formula would differ around 1e-12,
enough to move a z-score across 2.0 or 3.5 on a rare bar.

The lookahead assertion (`check_lookahead`) checks, after a run, the input indices the core logs for every
signal: the last bar read by beta, by alpha and sigma, and by z, and the fill bar.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from numba import njit

BARS_PER_DAY = {"15m": 96, "1h": 24, "4h": 6}
RET_CAP = 4.0           # returns are capped at this many rolling standard deviations (diagnostic correlation)


class LookaheadError(AssertionError):
    """A decision read data it could not have had."""


# --- Parameters and windows ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Params:
    """The frozen setting (21, 8, 2.0) and the Phase 0 neighbours, which change one field each."""

    h_days: int = 21        # H in trading days
    m_mult: int = 8         # M = m_mult x H
    z_entry: float = 2.0

    def windows(self, tf: str) -> "Windows":
        h = self.h_days * BARS_PER_DAY[tf]
        return Windows(h=h, m=self.m_mult * h, t_max=4 * h)


@dataclass(frozen=True)
class Windows:
    """Window lengths in bars of the pair frame. T_max always follows H."""

    h: int
    m: int
    t_max: int


BASE = Params()


# --- Kalman hedge ratio (copied from research/statarb.py) ---------------------------------------------

def kalman_beta(y: np.ndarray, x: np.ndarray, memory: int) -> np.ndarray:
    """Hedge ratio from a Kalman filter on y_t = a_t + b_t * x_t + noise. Value at t uses bars up to t-1.

    The intercept a and slope b follow random walks. Their step variances are set so that the filter
    forgets old bars over about `memory` bars: q_a = 1 / memory^2 and q_b = q_a / var(x), relative
    to an observation noise of 1. (For small q the filter's steady gain is about sqrt(q), so its
    memory is about 1 / sqrt(q) bars.) Only that ratio matters for the hedge ratio, so the noise
    level itself does not need to be estimated.
    The first `memory` bars are a burn-in: they start the filter from a least-squares fit and the
    output is NaN there. x is centred on its burn-in mean, so a and b are not tangled together.
    """
    n = len(y)
    out = np.full(n, np.nan)
    if n <= memory + 1:
        return out
    xc = x - x[:memory].mean()
    X = np.column_stack([np.ones(memory), xc[:memory]])
    (a0, b0), *_ = np.linalg.lstsq(X, y[:memory], rcond=None)
    q_a = 1.0 / memory ** 2
    q_b = q_a / max(xc[:memory].var(), 1e-12)
    return _kalman_loop(y, xc, a0, b0, q_a, q_b, memory, out)


@njit(cache=True)
def _kalman_loop(y, x, a, b, q_a, q_b, start, out):
    p00, p01, p11 = q_a * start, 0.0, q_b * start
    for t in range(start, len(y)):
        p00 += q_a                      # predict: the state takes a random-walk step
        p11 += q_b
        out[t] = b                      # prior slope, before seeing bar t
        xt = x[t]
        e = y[t] - a - b * xt           # update with bar t
        s = p00 + 2.0 * p01 * xt + p11 * xt * xt + 1.0
        k0 = (p00 + p01 * xt) / s
        k1 = (p01 + p11 * xt) / s
        a += k0 * e
        b += k1 * e
        h0 = p00 + xt * p01
        h1 = p01 + xt * p11
        p00, p01, p11 = p00 - k0 * h0, p01 - k0 * h1, p11 - k1 * h1
    return out


# --- Indicators ---------------------------------------------------------------------------------------

def capped_returns(r: pd.Series, window: int, cap: float = RET_CAP) -> pd.Series:
    """Returns capped at +-cap times the standard deviation of the window returns before each bar."""
    lim = cap * r.rolling(window).std().shift()
    return r.clip(lower=-lim, upper=lim)


@dataclass(frozen=True)
class Indicators:
    """One run's indicator arrays on the pair frame's rows. `hedge` is 'kalman' (run F) or 'ols' (run S)."""

    hedge: str
    w: Windows
    la: np.ndarray
    lb: np.ndarray
    beta: np.ndarray
    alpha: np.ndarray
    sigma: np.ndarray
    z: np.ndarray
    rho: np.ndarray


def log_mids(mid_a: np.ndarray, mid_b: np.ndarray) -> tuple[pd.Series, pd.Series]:
    return np.log(pd.Series(mid_a)), np.log(pd.Series(mid_b))


def hedge_ratio(la: pd.Series, lb: pd.Series, m: int, hedge: str) -> pd.Series:
    """beta (Kalman) or beta_o (rolling regression), both from bars up to t-1 and defined from t = M."""
    if hedge == "ols":
        return (la.rolling(m).cov(lb, ddof=0) / lb.rolling(m).var(ddof=0)).shift()
    if hedge == "kalman":
        return pd.Series(kalman_beta(la.to_numpy(), lb.to_numpy(), m), index=la.index)
    raise ValueError(f"unknown hedge method {hedge!r}")


def compute(mid_a: np.ndarray, mid_b: np.ndarray, tf: str, p: Params = BASE, hedge: str = "kalman") -> Indicators:
    """The indicators of one run from the two legs' mid closes."""
    return compute_windows(mid_a, mid_b, p.windows(tf), hedge)


def compute_windows(mid_a: np.ndarray, mid_b: np.ndarray, w: Windows, hedge: str = "kalman") -> Indicators:
    """The same on explicit windows (toy frames with windows no timeframe has)."""
    la, lb = log_mids(mid_a, mid_b)
    ra, rb = la.diff(), lb.diff()
    rho = capped_returns(ra, w.h).rolling(w.h).corr(capped_returns(rb, w.h))
    beta = hedge_ratio(la, lb, w.m, hedge)
    # Spread mean and variance over the H bars up to t-1, with that same beta:
    # mean = m_a - beta * m_b, var = v_a + beta^2 * v_b - 2 * beta * c_ab.
    h = w.h
    m_a, m_b = la.rolling(h).mean().shift(), lb.rolling(h).mean().shift()
    v_a, v_b = la.rolling(h).var(ddof=0).shift(), lb.rolling(h).var(ddof=0).shift()
    c_ab = la.rolling(h).cov(lb, ddof=0).shift()
    alpha = m_a - beta * m_b
    sigma = np.sqrt((v_a + beta ** 2 * v_b - 2 * beta * c_ab).clip(lower=0))
    z = (la - beta * lb - alpha) / sigma
    f = lambda s: s.to_numpy(dtype=float)  # noqa: E731
    return Indicators(hedge, w, f(la), f(lb), f(beta), f(alpha), f(sigma), f(z), f(rho))


def of_frame(pf, p: Params = BASE, hedge: str = "kalman") -> Indicators:
    """The indicators of a pair frame (engine.run.PairFrame)."""
    return compute(pf.a.mid_close, pf.b.mid_close, pf.tf, p, hedge)


# --- Lookahead assertion ------------------------------------------------------------------------------

LOG_COLUMNS = ("t", "beta_end", "stats_end", "z_end", "fill")


def check_lookahead(log: pd.DataFrame) -> None:
    """Assert that every logged decision read only bars it could have had.

    log: one row per signal (entry or exit), with t (the signal bar), beta_end, stats_end and z_end (the last bar
    index read by beta, by alpha and sigma, and by z) and fill (the bar whose open fills it). The rules are
    beta_end <= t - 1, stats_end <= t - 1, z_end <= t and fill >= t + 1.
    """
    missing = set(LOG_COLUMNS) - set(log.columns)
    if missing:
        raise ValueError(f"lookahead log lacks {sorted(missing)}")
    t = log["t"].to_numpy(dtype="int64")
    rules = (("beta_end", t - 1, "beta"), ("stats_end", t - 1, "alpha/sigma"), ("z_end", t, "z"))
    bad = []
    for col, limit, what in rules:
        for i in np.where(log[col].to_numpy(dtype="int64") > limit)[0]:
            bad.append(f"signal at bar {t[i]}: {what} read bar {int(log[col].iat[i])}")
    for i in np.where(log["fill"].to_numpy(dtype="int64") < t + 1)[0]:
        bad.append(f"signal at bar {t[i]}: filled at bar {int(log['fill'].iat[i])}, before bar {t[i] + 1}")
    if bad:
        raise LookaheadError(f"{len(bad)} lookahead violations, first: {bad[0]}")
