"""Statistical arbitrage research between two FX pairs (directive-1-research.md).

What this module computes, per pair of instruments and timeframe:

- Aligned bid, ask and mid (bid + ask) / 2 bars for the two instruments, joined on exact timestamps.
- Screening statistics: the correlation of bar log returns, and the Engle-Granger cointegration test
  (a check that some mix of the two log prices keeps returning to a fixed mean) on the full sample
  and on rolling windows.
- Causal indicators: at bar t they use bars up to t only, so a chart never shows information a
  trader could not have had at that bar.
  - rho: rolling correlation of log returns over CORR_WINDOW bars. Each return is first capped at
    RET_CAP times the standard deviation of the CORR_WINDOW returns before it, so one spike bar
    cannot set the correlation of a whole window.
  - beta: hedge ratio, the slope of the regression log A = c + beta * log B over the BETA_WINDOW
    bars before t (the reference document's 'hedge ratio from linear regression').
  - z: spread z-score. The spread is log A - beta * log B; its mean (alpha) and standard deviation
    (sigma) come from the Z_WINDOW bars before t, using the same beta. Then
    z_t = (log A_t - beta * log B_t - alpha) / sigma, so bar t is out of sample.
- Correlation regimes (correlated / decorrelated, with hysteresis) and the episodes where the
  sequence correlated -> decorrelated -> correlated happens.
- Spread trades from the reference document's rules (entry at |z| >= 2, exit at z = 0, stop at
  |z| >= 3.5), filled at the next bar open on bid/ask prices.

Timestamps are bar open times in UTC.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
RAW = REPO / "data" / "raw"

PAIRS = ("AUDUSD", "NZDUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "GBPUSD")
TIMEFRAMES = ("5m", "15m", "1h", "4h", "1d")
FILE_LABEL = {"5m": "5 Mins", "15m": "15 Mins", "1h": "Hourly", "4h": "4 Hours", "1d": "Daily"}

# Indicator and regime parameters, the same on every timeframe.
CORR_WINDOW = 50        # bars in the rolling return correlation
RET_CAP = 4.0           # returns are capped at this many rolling standard deviations
BETA_WINDOW = 500       # bars in the rolling hedge-ratio regression (same as COINT_WINDOW)
Z_WINDOW = 60           # bars in the spread mean and standard deviation
RHO_HIGH = 0.7          # sign-adjusted correlation at or above this: correlated
RHO_LOW = 0.3           # sign-adjusted correlation at or below this: decorrelated
MIN_HIGH_BARS = 50      # a correlated phase must last at least this many bars
MIN_LOW_BARS = 10       # a decorrelated phase must last at least this many bars

# Trade rules from the reference document.
Z_ENTRY = 2.0
Z_EXIT = 0.0
Z_STOP = 3.5
MAX_HOLD_BARS = 200

# Cointegration screening.
COINT_WINDOW = 500      # bars per rolling Engle-Granger window
COINT_STEP = 250        # bars between window ends
ADF_LAGS = 1            # lagged differences in the residual ADF regression

# MacKinnon (2010) response-surface coefficients for the Engle-Granger test, two variables, with a
# constant in the cointegrating regression: critical value = b0 + b1 / T + b2 / T^2.
_EG_CRIT = {0.01: (-3.89644, -10.9519, -22.527),
            0.05: (-3.33613, -6.1101, -6.823),
            0.10: (-3.04445, -4.2412, -2.720)}


# ---------------------------------------------------------------- data

def load_bars(pair: str, tf: str) -> pd.DataFrame:
    """Bid and ask OHLC of one instrument, indexed by bar open time, with the mid close."""
    sides = {}
    for side in ("Bid", "Ask"):
        files = sorted(RAW.glob(f"{pair}_{FILE_LABEL[tf]}_{side}_*.parquet"))
        if len(files) != 1:
            raise FileNotFoundError(f"expected one {side} file for {pair} {tf}, found {len(files)}")
        df = pd.read_parquet(files[0], columns=["timestamp", "open", "close"]).set_index("timestamp")
        sides[side.lower()] = df
    out = sides["bid"].join(sides["ask"], lsuffix="_bid", rsuffix="_ask", how="inner")
    out["mid"] = (out["close_bid"] + out["close_ask"]) / 2
    return out[~out.index.duplicated()].sort_index()


def load_pair(a: str, b: str, tf: str) -> pd.DataFrame:
    """Both instruments on their common timestamps; columns are prefixed with 'a_' and 'b_'."""
    da, db = load_bars(a, tf).add_prefix("a_"), load_bars(b, tf).add_prefix("b_")
    return da.join(db, how="inner")


# ---------------------------------------------------------------- cointegration

def eg_critical(nobs: int, level: float = 0.05) -> float:
    b0, b1, b2 = _EG_CRIT[level]
    return b0 + b1 / nobs + b2 / nobs ** 2


def eg_test(y: np.ndarray, x: np.ndarray, lags: int = ADF_LAGS) -> tuple[float, float]:
    """Engle-Granger test of y on x. Returns (ADF t-statistic of the residual, hedge ratio beta).

    Step 1 fits y = alpha + beta * x by least squares. Step 2 runs the ADF regression
    d e_t = gamma * e_{t-1} + sum_k phi_k * d e_{t-k} + u_t on the residual e, without a constant,
    and returns the t-statistic of gamma. A value below eg_critical() rejects 'no cointegration'.
    This is what statsmodels' coint(y, x, trend='c', maxlag=lags, autolag=None) computes.
    """
    X = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ coef
    de = np.diff(e)
    n = len(de) - lags
    cols = [e[lags:-1]] + [de[lags - k:len(de) - k] for k in range(1, lags + 1)]
    Z = np.column_stack(cols)
    target = de[lags:]
    g, *_ = np.linalg.lstsq(Z, target, rcond=None)
    resid = target - Z @ g
    s2 = resid @ resid / (n - Z.shape[1])
    se = np.sqrt(s2 * np.linalg.inv(Z.T @ Z)[0, 0])
    return float(g[0] / se), float(coef[1])


def rolling_coint(la: pd.Series, lb: pd.Series, window: int = COINT_WINDOW,
                  step: int = COINT_STEP) -> pd.DataFrame:
    """Engle-Granger test on rolling windows of log prices, one row per window end."""
    ya, xb = la.to_numpy(), lb.to_numpy()
    crit = eg_critical(window - 1)
    rows = []
    for end in range(window, len(ya) + 1, step):
        t, beta = eg_test(ya[end - window:end], xb[end - window:end])
        rows.append((la.index[end - 1], t, beta, t < crit))
    return pd.DataFrame(rows, columns=["end", "tstat", "beta", "coint"]).set_index("end")


def screen(tf: str, pairs=PAIRS) -> pd.DataFrame:
    """Step 1 statistics for every combination of two instruments on one timeframe."""
    rows = []
    for a, b in combinations(pairs, 2):
        d = load_pair(a, b, tf)
        la, lb = np.log(d["a_mid"]), np.log(d["b_mid"])
        ra, rb = la.diff(), lb.diff()
        rho = capped_returns(ra).rolling(CORR_WINDOW).corr(capped_returns(rb))
        sign = np.sign(ra.corr(rb))
        t_full, beta_full = eg_test(la.to_numpy(), lb.to_numpy())
        rc = rolling_coint(la, lb)
        rows.append(dict(tf=tf, a=a, b=b, bars=len(d), corr=ra.corr(rb),
                         rho_median=float((sign * rho).median()),
                         share_correlated=float((sign * rho >= RHO_HIGH).mean()),
                         eg_full_t=t_full, eg_full_coint=t_full < eg_critical(len(d) - 1),
                         coint_windows=len(rc), coint_share=float(rc["coint"].mean())))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- indicators

def capped_returns(r: pd.Series, window: int = CORR_WINDOW, cap: float = RET_CAP) -> pd.Series:
    """Returns capped at +-cap times the standard deviation of the window returns before each bar."""
    lim = cap * r.rolling(window).std().shift()
    return r.clip(lower=-lim, upper=lim)


def indicators(d: pd.DataFrame, sign: float | None = None) -> pd.DataFrame:
    """Causal indicators on an aligned pair frame (see the module docstring).

    sign is +1 for positively and -1 for negatively correlated instruments; rho_adj = sign * rho is
    the correlation measured in the pair's usual direction. If not given, it is the sign of the
    full-sample return correlation.
    """
    la, lb = np.log(d["a_mid"]), np.log(d["b_mid"])
    ra, rb = la.diff(), lb.diff()
    if sign is None:
        sign = float(np.sign(ra.corr(rb)))
    out = pd.DataFrame(index=d.index)
    out["la"], out["lb"] = la, lb
    out["rho"] = capped_returns(ra).rolling(CORR_WINDOW).corr(capped_returns(rb))
    out["rho_adj"] = sign * out["rho"]

    # Hedge ratio from the BETA_WINDOW bars up to t-1.
    beta = (la.rolling(BETA_WINDOW).cov(lb, ddof=0) / lb.rolling(BETA_WINDOW).var(ddof=0)).shift()
    # Spread mean and variance over the Z_WINDOW bars up to t-1, with that same beta:
    # mean = m_a - beta * m_b, var = v_a + beta^2 * v_b - 2 * beta * c_ab.
    w = Z_WINDOW
    m_a, m_b = la.rolling(w).mean().shift(), lb.rolling(w).mean().shift()
    v_a, v_b = la.rolling(w).var(ddof=0).shift(), lb.rolling(w).var(ddof=0).shift()
    c_ab = la.rolling(w).cov(lb, ddof=0).shift()
    out["beta"] = beta
    out["alpha"] = m_a - beta * m_b
    out["sigma"] = np.sqrt((v_a + beta ** 2 * v_b - 2 * beta * c_ab).clip(lower=0))
    out["z"] = (la - beta * lb - out["alpha"]) / out["sigma"]
    return out


# ---------------------------------------------------------------- regimes and episodes

def regimes(rho_adj: pd.Series, high: float = RHO_HIGH, low: float = RHO_LOW) -> pd.Series:
    """1 = correlated, 0 = decorrelated, NaN before the first threshold touch.

    Hysteresis: the state switches to correlated when rho_adj >= high and to decorrelated when
    rho_adj <= low; in between, the previous state carries on.
    """
    state = pd.Series(np.nan, index=rho_adj.index)
    state[rho_adj >= high] = 1.0
    state[rho_adj <= low] = 0.0
    return state.ffill()


@dataclass
class Episode:
    """One correlated -> decorrelated -> correlated sequence, as positions in the bar index."""
    high1_start: int
    low_start: int
    low_end: int        # last decorrelated bar
    high2_end: int      # last bar of the second correlated phase
    rho_min: float      # lowest rho_adj during the decorrelated phase


def find_episodes(rho_adj: pd.Series, min_high: int = MIN_HIGH_BARS,
                  min_low: int = MIN_LOW_BARS) -> list[Episode]:
    st = regimes(rho_adj).to_numpy()
    runs = []                                   # (state, start, end) with end inclusive
    start = 0
    for i in range(1, len(st) + 1):
        if i == len(st) or st[i] != st[start] and not (np.isnan(st[i]) and np.isnan(st[start])):
            runs.append((st[start], start, i - 1))
            start = i
    rv = rho_adj.to_numpy()
    eps = []
    for (s1, a1, b1), (s2, a2, b2), (s3, a3, b3) in zip(runs, runs[1:], runs[2:]):
        if (s1 == 1 and s2 == 0 and s3 == 1 and b1 - a1 + 1 >= min_high
                and b2 - a2 + 1 >= min_low and b3 - a3 + 1 >= min_high):
            eps.append(Episode(a1, a2, b2, b3, float(np.nanmin(rv[a2:b2 + 1]))))
    return eps


# ---------------------------------------------------------------- trades

@dataclass
class Trade:
    side: int           # +1 long the spread (buy A, sell beta of B), -1 short the spread
    signal: int         # bar position of the entry signal (close of the bar)
    entry: int          # bar position of the entry fill (open of the next bar)
    exit_signal: int
    exit: int
    reason: str         # 'target', 'stop', 'time' or 'end'
    beta: float
    z_entry: float
    gross: float        # log-return P&L on mid opens, as a fraction of A's notional
    net: float          # same, filled on bid/ask opens


def _open(d: pd.DataFrame, leg: str, i: int, buy: bool) -> tuple[float, float]:
    """(mid open, fill open) of one leg at bar i; buys fill at the ask, sells at the bid."""
    bid, ask = d[f"{leg}_open_bid"].iat[i], d[f"{leg}_open_ask"].iat[i]
    return (bid + ask) / 2, ask if buy else bid


def simulate(d: pd.DataFrame, ind: pd.DataFrame) -> list[Trade]:
    """One position at a time. Signals at bar closes, fills at the next bar's open.

    At entry the hedge ratio, intercept and sigma are frozen; the position's own z-score is
    (log A - alpha - beta * log B) / sigma with those frozen values. Short the spread when z >= 2,
    long when z <= -2. Exit when the frozen z crosses 0 (target), reaches 3.5 against the
    position (stop), after MAX_HOLD_BARS bars (time), or at the last bar (end).
    Leg sizes: 1 unit of notional in A and beta units in B, opposite sides (a negative beta means
    both legs on the same side, as for EURUSD against USDCHF).
    """
    z = ind["z"].to_numpy()
    la, lb = ind["la"].to_numpy(), ind["lb"].to_numpy()
    n = len(z)
    trades = []
    i = 0
    while i < n - 1:
        if np.isnan(z[i]) or abs(z[i]) < Z_ENTRY:
            i += 1
            continue
        side = -1 if z[i] > 0 else 1
        al, be, sg = ind["alpha"].iat[i], ind["beta"].iat[i], ind["sigma"].iat[i]
        entry = i + 1
        j, reason = entry, "end"
        while j < n - 1:
            zf = (la[j] - al - be * lb[j]) / sg
            if side * zf >= -Z_EXIT:
                reason = "target"
            elif side * zf <= -Z_STOP:
                reason = "stop"
            elif j - entry >= MAX_HOLD_BARS:
                reason = "time"
            if reason != "end":
                break
            j += 1
        exit_ = min(j + 1, n - 1)
        buy_a, buy_b = side > 0, side * be < 0
        a_mid0, a_fill0 = _open(d, "a", entry, buy_a)
        a_mid1, a_fill1 = _open(d, "a", exit_, not buy_a)
        b_mid0, b_fill0 = _open(d, "b", entry, buy_b)
        b_mid1, b_fill1 = _open(d, "b", exit_, not buy_b)
        gross = side * (np.log(a_mid1 / a_mid0) - be * np.log(b_mid1 / b_mid0))
        net = side * (np.log(a_fill1 / a_fill0) - be * np.log(b_fill1 / b_fill0))
        trades.append(Trade(side, i, entry, j, exit_, reason, float(be), float(z[i]),
                            float(gross), float(net)))
        i = exit_
    return trades


def trades_frame(trades: list[Trade], index: pd.Index) -> pd.DataFrame:
    df = pd.DataFrame([t.__dict__ for t in trades])
    if df.empty:
        return df
    df["entry_time"], df["exit_time"] = index[df["entry"]], index[df["exit"]]
    df["bars"] = df["exit"] - df["entry"]
    return df


# ---------------------------------------------------------------- divergence after an episode

def vol_scale(ind: pd.DataFrame, i: int, window: int = BETA_WINDOW) -> float:
    """k = sign * std(A returns) / std(B returns) over the window bars up to bar i.

    The sign is that of rho_adj / rho (the pair's usual correlation sign). A - k * B then has
    the two legs at equal volatility, moving together when the pair is correlated.
    """
    w = ind.iloc[max(0, i - window):i + 1]
    ra, rb = w["la"].diff(), w["lb"].diff()
    return float(np.sign(ind["rho_adj"].iat[i] * ind["rho"].iat[i]) * ra.std() / rb.std())


def divergence_reversal(ind: pd.DataFrame, eps: list[Episode], horizons=(50, 150)) -> pd.DataFrame:
    """How much of the price gap opened while decorrelated closes once correlation returns.

    Per episode, with k = vol_scale at the start of the decorrelated phase, the gap is
    D_t = (log A_t - log A_s) - k * (log B_t - log B_s), s = start of the decorrelated phase.
    gap = D at its last bar (e). For each horizon h (bars after e, within the data):
    reversal_h = (gap - D_{e+h}) / gap: 1 means the gap fully closed, 0 means it stayed,
    negative means it widened. Only data up to e+h is used, but k uses bars before s only.
    """
    la, lb = ind["la"].to_numpy(), ind["lb"].to_numpy()
    rows = []
    for e in eps:
        s_, end = e.low_start, e.low_end
        k = vol_scale(ind, s_)
        D = lambda t: (la[t] - la[s_]) - k * (lb[t] - lb[s_])
        gap = D(end)
        row = dict(low_start=ind.index[s_], low_bars=end - s_ + 1, gap_pct=100 * gap)
        for h in horizons:
            row[f"reversal_{h}"] = (gap - D(end + h)) / gap if end + h < len(la) and gap != 0 else np.nan
        rows.append(row)
    return pd.DataFrame(rows)
