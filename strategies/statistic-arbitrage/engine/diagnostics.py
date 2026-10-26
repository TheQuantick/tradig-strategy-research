"""Every diagnostic of spec Section 10, per pair, timeframe and run (F, and S where it applies).

Each diagnostic is either {"value": ...} or {"empty": "<reason>"}, so a report can show that nothing was skipped
silently. All P&L is in bp of leg A's notional unless the name says USD. The test window is bars M .. n-1.

Definitions that the spec leaves to the developer:

- Swaps by side and by leg: each leg's swap, split by the side that leg held (long or short its base currency).
- Stop overshoot: for X-stop trades, -gross / sigma_hat, the spread's adverse move in units of the frozen sigma
  (the planned maximum is 1.5; the fill at the next open and weekend gaps add to it).
- Hedge-ratio sign: the share of test-window bars, and of entry signal bars, where sign(beta_t) differs from the
  sign of the pair's full-window return correlation; drift is the median |beta_t - beta_(t-H)|.
- Time in market: bars between an entry fill and its exit fill, over the test window's bars.
- Per year: over the calendar span of the test window (first legal signal bar to the last bar).

Four diagnostics need more than one run, so they come from `cross_cell`: the overlap of NZDUSD/USDCAD with the
discovery pair, the cross-pair and the cross-timeframe overlap, all from run F. The run R and run D results and
the USD account are passed in.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from engine import account as account_mod
from engine import core, decision
from engine import indicators as ind_mod

YEAR_MS = 365.25 * 86_400_000
DAY_MS = 86_400_000
BP = 1e4


def _v(x):
    if isinstance(x, (np.floating, np.integer, np.bool_)):
        x = x.item()
    if isinstance(x, float) and not np.isfinite(x):
        return None
    if isinstance(x, dict):
        return {k: _v(v) for k, v in x.items()}
    return x


def val(x) -> dict:
    return {"value": _v(x)}


def empty(reason: str) -> dict:
    return {"empty": reason}


def _dist(x) -> dict:
    x = np.asarray(x, float)
    return {"median": float(np.median(x)), "p90": float(np.percentile(x, 90)), "max": float(x.max())}


def exit_binding(tr: pd.DataFrame) -> dict:
    if tr.empty:
        return empty("no trades")
    return val({r: float((tr["reason"] == r).mean()) for r in core.REASONS})


def pnl_by_reason(tr: pd.DataFrame) -> dict:
    if tr.empty:
        return empty("no trades")
    out = {}
    for r in core.REASONS:
        g = tr[tr["reason"] == r]
        out[r] = {"count": len(g), "gross_bp": BP * g["gross"].mean() if len(g) else None,
                  "net_bp": BP * g["net"].mean() if len(g) else None,
                  "swap_bp": BP * (g["swap_a"] + g["swap_b"]).mean() if len(g) else None}
    return val(out)


def cost_split(tr: pd.DataFrame, years: float, acc: account_mod.Account | None) -> dict:
    if tr.empty:
        return empty("no trades")
    buy_a = tr["side"] > 0
    buy_b = tr["side"] * tr["beta"] < 0
    per_trade = {"spread_bp": BP * tr["spread"].mean(), "commission_bp": BP * tr["commission"].mean(),
                 "swap_bp": BP * (tr["swap_a"] + tr["swap_b"]).mean(),
                 "swap_a_long_bp": BP * tr.loc[buy_a, "swap_a"].sum() / len(tr),
                 "swap_a_short_bp": BP * tr.loc[~buy_a, "swap_a"].sum() / len(tr),
                 "swap_b_long_bp": BP * tr.loc[buy_b, "swap_b"].sum() / len(tr),
                 "swap_b_short_bp": BP * tr.loc[~buy_b, "swap_b"].sum() / len(tr)}
    per_year = {k: v * len(tr) / years for k, v in per_trade.items()}
    out = {"per_trade": per_trade, "per_year": per_year}
    if acc is not None and not acc.trades.empty:
        s, eq0 = acc.summary, account_mod.START_EQUITY
        out["pct_of_account_per_year"] = {k: 100 * s[k] / eq0 / years for k in ("spread_usd", "commission_usd", "swap_usd")}
    return val(out)


def gross_vs_net(tr: pd.DataFrame) -> dict:
    if tr.empty:
        return empty("no trades")
    return val({"gross_bp": BP * tr["gross"].mean(), "net_bp": BP * tr["net"].mean(),
                "cost_bp": BP * (tr["gross"] - tr["net"]).mean()})


def holding(tr: pd.DataFrame, pf, m: int, years: float) -> dict:
    n_window = len(pf) - m
    if tr.empty:
        return val({"time_in_market": 0.0, "trades": 0, "trades_per_year": 0.0})
    bars_held = (tr["exit"] - tr["entry"]).to_numpy()
    days = (tr["exit_t"] - tr["entry_t"]).to_numpy() / DAY_MS
    return val({"time_in_market": float(bars_held.sum() / n_window), "trades": len(tr),
                "trades_per_year": len(tr) / years, "hold_bars": _dist(bars_held), "hold_days": _dist(days)})


def pnl_distribution(tr: pd.DataFrame) -> dict:
    if len(tr) < 6:
        return empty("fewer than 6 trades")
    x = BP * tr["net"].to_numpy()
    best = np.sort(x)[-5:]
    years = pd.to_datetime(tr["entry_t"], unit="ms", utc=True).dt.year
    by_year = pd.Series(x).groupby(years.to_numpy()).sum()
    h = len(x) // 2
    return val({"mean_bp": x.mean(), "median_bp": float(np.median(x)), "std_bp": x.std(ddof=1),
                "win_rate": float((x > 0).mean()), "avg_win_bp": x[x > 0].mean() if (x > 0).any() else None,
                "avg_loss_bp": x[x <= 0].mean() if (x <= 0).any() else None,
                "mean_without_5_best_bp": float(np.sort(x)[:-5].mean()),
                "share_of_total_from_5_best": float(best.sum() / x.sum()) if x.sum() != 0 else None,
                "positive_years": int((by_year > 0).sum()), "years": int(len(by_year)),
                "mean_first_half_bp": x[:h].mean(), "mean_second_half_bp": x[h:].mean()})


def stop_overshoot(tr: pd.DataFrame, sigma: np.ndarray) -> dict:
    st = tr[tr["reason"] == "stop"]
    if st.empty:
        return empty("no X-stop trades")
    over = -st["gross"].to_numpy() / sigma[st["signal"].to_numpy()]
    return val({"count": len(st), "median_sigma": float(np.median(over)), "p90_sigma": float(np.percentile(over, 90)),
                "planned_max_sigma": 1.5})


def hedge_ratio(x_f: ind_mod.Indicators, x_s: ind_mod.Indicators, tr: pd.DataFrame) -> dict:
    m, h = x_f.w.m, x_f.w.h
    sign = np.sign(pd.Series(x_f.la).diff().corr(pd.Series(x_f.lb).diff()))
    out = {"return_correlation_sign": float(sign)}
    for name, x in (("beta", x_f), ("beta_o", x_s)):
        b = x.beta[m:]
        out[name] = {"wrong_sign_share_window": float((np.sign(b) != sign).mean()),
                     "wrong_sign_share_signals": float((np.sign(x.beta[tr["signal"].to_numpy()]) != sign).mean())
                     if len(tr) else None,
                     "median_abs_change_over_H": float(np.nanmedian(np.abs(b[h:] - b[:-h]))) if len(b) > h else None}
    return val(out)


def correlation(x: ind_mod.Indicators, tr: pd.DataFrame) -> dict:
    m = x.w.m
    rho = x.rho[m:]
    held = np.zeros(len(x.rho), bool)
    for e, xb in zip(tr["entry"], tr["exit"]):
        held[e:xb] = True
    r_held = x.rho[held]
    r_held = r_held[np.isfinite(r_held)]
    out = {"window_median": float(np.nanmedian(rho)), "window_p10": float(np.nanpercentile(rho, 10))}
    if len(r_held):
        out.update(held_median=float(np.median(r_held)), held_p10=float(np.percentile(r_held, 10)))
    return val(out)


def cell(pf, x_f: ind_mod.Indicators, x_s: ind_mod.Indicators, tr: pd.DataFrame, run: str,
         acc: account_mod.Account | None = None, lookahead: pd.DataFrame | None = None,
         run_r=None, run_d=None, run_r_error: str | None = None) -> dict:
    """Every per-cell diagnostic of one run. x_f and x_s are the Kalman and the rolling-regression indicators;
    the run's own indicators are x_f for run F and x_s for run S."""
    x = x_f if run == "F" else x_s
    m = x.w.m
    years = (pf.t[-1] - pf.t[m]) / YEAR_MS
    d = {"exit_binding_rates": exit_binding(tr), "pnl_by_exit_reason": pnl_by_reason(tr),
         "cost_split": cost_split(tr, years, acc), "gross_vs_net": gross_vs_net(tr),
         "holding": holding(tr, pf, m, years), "pnl_distribution": pnl_distribution(tr),
         "stop_overshoot": stop_overshoot(tr, x.sigma), "hedge_ratio": hedge_ratio(x_f, x_s, tr),
         "correlation": correlation(x, tr)}
    if lookahead is None:
        d["lookahead"] = empty("no TRACE log passed")
    else:
        ind_mod.check_lookahead(lookahead)
        d["lookahead"] = val({"signals_checked": len(lookahead), "passed": True})
    if acc is None:
        d["usd_account"] = empty("no account passed")
        d["turnover"] = empty("no account passed")
    else:
        d["usd_account"] = val(acc.summary)
        d["turnover"] = val({"usd_notional_per_year_over_mean_equity": acc.summary.get("turnover_per_year")})
    if run != "F":
        d["run_r"] = empty("the controls run on run F only")
        d["run_d"] = empty("the controls run on run F only")
    else:
        if run_r is not None:
            d["run_r"] = val({"p_value": run_r.p_value, "observed_bp": BP * run_r.observed,
                              "mean_entries": run_r.mean_entries, "run_f_entries": run_r.entries_f,
                              "p_start": run_r.p_start, "p_calibrated": run_r.p_calibrated,
                              "calibration_steps": len(run_r.steps), "replay_mean_bp": BP * np.nanmean(run_r.stats[:, 1]),
                              "seed": run_r.seed, "pilot_seed": run_r.pilot_seed, "replays": run_r.replays})
        else:
            d["run_r"] = empty(run_r_error or "run R not run")
        if run_d is not None:
            d["run_d"] = val({"share_at_or_above": run_d.share_at_or_above, "observed_bp": BP * run_d.observed,
                              "replay_mean_bp": BP * float(np.nanmean(run_d.means)), "seed": run_d.seed,
                              "replays": run_d.replays})
        else:
            d["run_d"] = empty("run D not run")
    return d


# --- Diagnostics across cells (run F) ---------------------------------------------------------------------

def overlap_share(tr: pd.DataFrame, ref: pd.DataFrame) -> float:
    """The share of tr's trades whose holding window overlaps a same-direction trade of ref."""
    if tr.empty:
        return float("nan")
    hit = np.zeros(len(tr), bool)
    for s in (1, -1):
        g = ref[ref["side"] == s]
        if g.empty:
            continue
        gi, ge = g["entry_t"].to_numpy(np.int64), g["exit_t"].to_numpy(np.int64)
        run_max = np.maximum.accumulate(ge)
        a, b = tr["entry_t"].to_numpy(np.int64), tr["exit_t"].to_numpy(np.int64)
        k = np.searchsorted(gi, b, side="left") - 1
        hit |= (tr["side"].to_numpy() == s) & (k >= 0) & (run_max[np.clip(k, 0, None)] > a)
    return float(hit.mean())


def cross_cell(trades: dict[str, pd.DataFrame], dev: dict[str, pd.DataFrame] | None, bar_ms: dict[str, int]) -> dict:
    """trades: cell ('A/B tf') -> run F trades; dev: tf -> the development pair's run F trades."""
    out = {}
    for c, tr in trades.items():
        pair, tf = c.split(" ")
        if pair != "NZDUSD/USDCAD":
            out.setdefault(c, {})["overlap_with_discovery"] = empty("only reported for NZDUSD/USDCAD")
        elif not dev or tf not in dev:
            out.setdefault(c, {})["overlap_with_discovery"] = empty("no development-pair trades passed")
        else:
            out.setdefault(c, {})["overlap_with_discovery"] = val({"share_overlapping": overlap_share(tr, dev[tf])})
    for tf in decision.TIMEFRAMES:
        ent = {c: t.rename(columns={"side": "dir"}) for c, t in trades.items() if c.endswith(f" {tf}")}
        res = decision.cross_pair_overlap(ent, bar_ms[tf]) if len(ent) > 1 else {}
        for c in ent:
            out[c]["cross_pair_overlap"] = val(res[c]) if res.get(c, {}).get("pairs_sharing_a_currency") else \
                empty("no other pair sharing a currency was run")
    pairs = {c.split(" ")[0] for c in trades}
    for p in pairs:
        holds = {c.split(" ")[1]: t.rename(columns={"side": "dir"}) for c, t in trades.items() if c.startswith(p + " ")}
        res = decision.cross_timeframe_overlap(holds)
        for tf in holds:
            out[f"{p} {tf}"]["cross_timeframe_overlap"] = val(res[tf]) if tf in res else \
                empty("15m is the fastest timeframe")
    return out
