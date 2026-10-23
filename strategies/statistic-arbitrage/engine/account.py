"""The reporting-only USD account of one pair and timeframe (spec trade-accounting, spec Section 5, design D6).

It never feeds the test statistic, which stays in bp with the exact beta. It is built after the run from the
trade list, the pair frame and the USD conversion, so replays never compute it.

Per trade, at the signal bar t, with N = 100,000 USD (no compounding):

- the 20x cap: gross notional (1 + |beta|) N may not exceed 20 x the account's equity at the signal, so N is
  scaled down to 20 x equity / (1 + |beta|) when it would;
- u_A = 1000 floor(N / (1000 A_t V^A_t)) and u_B = 1000 floor(|beta| N / (1000 B_t V^B_t)), with A_t, B_t the mid
  closes and V the USD value of a 1.0 price move per unit of base, at the signal bar's mid close. If u_B = 0 the
  account trades leg A alone, and the case is counted.

The trade's USD result, with buys at the ask and sells at the bid, on the same fill bars as the bp statistic:

- P&L and swaps are quote-currency amounts, converted with V at the exit fill bar's mid open (spec Section 5);
- commission is 0.0035% of each fill's USD notional, at that fill bar's V (mid open);
- the spread cost is the same P&L on mid opens minus the P&L on fills.

The hedge-ratio error is the realised ratio u_B B_t V^B_t / (u_A A_t V^A_t) minus |beta|, over trades with u_B > 0.
Turnover is the USD notional of every fill per year over the mean equity.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from engine import bars, core

START_EQUITY = 100_000.0
N_REF = 100_000.0
LOT = 1000
LEVERAGE_CAP = 20.0
YEAR_MS = 365.25 * 86_400_000


def units(n: float, mid: float, v: float) -> int:
    """1000 floor(n / (1000 mid V)): the leg's units, floored to 1,000."""
    return LOT * int(np.floor(n / (LOT * mid * v)))


@dataclass
class Account:
    trades: pd.DataFrame       # per trade: n_usd, capped, u_a, u_b, pnl_usd, commission_usd, swap_usd, net_usd, equity
    summary: dict


def build(tr: pd.DataFrame, pf, conv_a: bars.Conversion, conv_b: bars.Conversion, swap_pips: pd.DataFrame | None = None,
          start: float = START_EQUITY, n_ref: float = N_REF) -> Account:
    """The account of one run. swap_pips, if given, holds per trade the leg's swap pips for its own side
    (columns pips_a, pips_b); without it, the swap is taken from the trade's bp swap columns."""
    a, b = pf.a, pf.b
    pip_a, pip_b = bars.pip_size(a.pair), bars.pip_size(b.pair)
    eq = start
    rows = []
    for k, r in enumerate(tr.itertuples(index=False)):
        t, e, x, s, beta = r.signal, r.entry, r.exit, r.side, r.beta
        cap_n = LEVERAGE_CAP * eq / (1 + abs(beta))
        n = min(n_ref, cap_n)
        ua = units(n, a.mid_close[t], conv_a.v_close[t])
        ub = units(abs(beta) * n, b.mid_close[t], conv_b.v_close[t]) if beta != 0 else 0
        buy_a, buy_b = s > 0, s * beta < 0
        da, db = (1 if buy_a else -1), (1 if buy_b else -1)
        fa_e, fa_x = (a.oa[e], a.ob[x]) if buy_a else (a.ob[e], a.oa[x])
        fb_e, fb_x = (b.oa[e], b.ob[x]) if buy_b else (b.ob[e], b.oa[x])
        va_x, vb_x = conv_a.v_open[x], conv_b.v_open[x]
        pnl = da * ua * (fa_x - fa_e) * va_x + db * ub * (fb_x - fb_e) * vb_x
        pnl_mid = da * ua * (a.mid_open[x] - a.mid_open[e]) * va_x + db * ub * (b.mid_open[x] - b.mid_open[e]) * vb_x
        notional = (ua * (fa_e * conv_a.v_open[e] + fa_x * va_x) + ub * (fb_e * conv_b.v_open[e] + fb_x * vb_x))
        comm = core.COMMISSION * notional
        if swap_pips is not None:
            pa, pb = swap_pips["pips_a"].iat[k], swap_pips["pips_b"].iat[k]
        else:                                              # bp swap back to pips: swap_a = p_A pips / A_mid_e
            pa = r.swap_a * a.mid_open[e] / pip_a
            pb = (r.swap_b * b.mid_open[e] / (abs(beta) * pip_b)) if beta != 0 else 0.0
        swap = ua * pip_a * pa * va_x + ub * pip_b * pb * vb_x
        net = pnl - comm + swap
        eq += net
        planned = abs(beta)
        realised = ub * b.mid_close[t] * conv_b.v_close[t] / (ua * a.mid_close[t] * conv_a.v_close[t]) if ua else np.nan
        rows.append({"n_usd": n, "capped": n < n_ref, "u_a": ua, "u_b": ub, "pnl_usd": pnl, "spread_usd": pnl_mid - pnl, "commission_usd": comm,
                     "swap_usd": swap, "net_usd": net, "notional_usd": notional, "equity": eq,
                     "hedge_error": realised - planned if ub else np.nan, "exit_t": int(pf.t[x])})
    df = pd.DataFrame(rows)
    return Account(df, summarise(df, pf, start))


def summarise(df: pd.DataFrame, pf, start: float = START_EQUITY) -> dict:
    if df.empty:
        return {"trades": 0, "final_equity": start, "max_drawdown_usd": 0.0, "max_drawdown_pct": 0.0}
    curve = np.r_[start, df["equity"].to_numpy()]
    peak = np.maximum.accumulate(curve)
    dd = curve - peak
    years = (pf.t[-1] - pf.t[0]) / YEAR_MS
    err = df["hedge_error"].dropna().abs()
    return {"trades": len(df), "final_equity": float(curve[-1]), "net_usd": float(df["net_usd"].sum()),
            "max_drawdown_usd": float(-dd.min()), "max_drawdown_pct": float((-dd / peak).max() * 100),
            "turnover_per_year": float(df["notional_usd"].sum() / years / curve.mean()),
            "hedge_error_mean": float(err.mean()) if len(err) else None,
            "hedge_error_max": float(err.max()) if len(err) else None,
            "u_b_zero": int((df["u_b"] == 0).sum()), "capped": int(df["capped"].sum()),
            "spread_usd": float(df["spread_usd"].sum()), "commission_usd": float(df["commission_usd"].sum()),
            "swap_usd": float(df["swap_usd"].sum())}
