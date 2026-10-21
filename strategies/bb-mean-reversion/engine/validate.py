"""Parity between the JForex strategy and the Python pipeline (spec jforex-validation).

parse_log() reads a BbMeanReversionAdx log: one event per line, KEY,field=value,... A run counts only
if RUN_SUMMARY is printed; lines after it are ignored. The checks, in order:

1. Bars: at least 99% of the logged bars equal the Python bars (data/raw on 5m, 15m and 1h; the
   JForex-grid rebuild on 4h) on all four bid prices to 1e-9. Every mismatch is listed.
2. Indicators, on matching bars: the bands within 1e-9 relative. JForex's feed ADX and ATR are seeded
   only a limited number of candles back, whatever count is requested, so the check is that JForex's
   value at t equals TA-Lib's on the same bars seeded k candles back: ADX to 1e-9 with k in 125..155,
   ATR to 1e-9 relative with k in 100..150 (measured: ADX 126-151, ATR 100-130). k is reported, with
   the gap to the full-history value Python uses (user decisions, 2026-10-20; a deviation from spec
   rev. 3).
3. Signals: the same signal bars, directions and enter / skip decisions up to the first divergence,
   which is reported with both sides' ADX at that bar.
4. Trades: at least 95% of JForex positions match a Python position with the same entry signal bar,
   direction and exit reason per half. On matched positions, market fills (entries, E4 exits) are within
   0.1 pip, and stop and target fills within 1.0 pip. Gross P&L of the matched positions (quote currency)
   is within 2%. End-of-data exits are not compared: JForex closes at the last tick, Python at the close
   of the last bar.

Reported, not criteria: swaps and commission side by side (the tester uses its own commission and
current swap rates); take-profit timing (target fills in the first second of a bar, when the take-profit
may still hold the previous bar's level) and the rejection and market-close counts; on 5m, the stop-first
bias (positions where JForex's ticks and Python's stop-first rule disagree on stop versus target, and the
mean-R difference).
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import talib

from engine import bars, core
from engine.bars import pip_size

BAR_TOL = 1e-9
BAND_REL_TOL = 1e-9
ADX_TOL = 1e-9
ATR_REL_TOL = 1e-9
SEED_RANGE = {"adx": range(125, 156), "atr": range(100, 151)}   # the criterion (user decisions, 2026-10-20)
SEED_SEARCH = range(100, 201)       # searched, so a seed outside the criterion is still reported
MARKET_PIPS = 0.1
STOP_TARGET_PIPS = 1.0
GROSS_REL = 0.02
TFS = {"FIVE_MINS": "5m", "FIFTEEN_MINS": "15m", "ONE_HOUR": "1h", "FOUR_HOURS": "4h"}
REASON = {v: k for k, v in core.EXIT_NAMES.items()}
MARKET_REASONS = ("E4_ADX",)


class IncompleteRun(RuntimeError):
    pass


def _value(v: str):
    if v in ("true", "false"):
        return v == "true"
    try:
        return float(v)
    except ValueError:
        return v


def parse_log(path: Path) -> dict[str, pd.DataFrame]:
    rows: dict[str, list] = {}
    complete = False
    prev = None
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line == prev or "," not in line or "=" not in line:
            continue
        prev = line
        key, _, rest = line.partition(",")
        if not key.isupper() or not key.replace("_", "").isalpha():
            continue
        rec = {}
        for kv in rest.split(","):
            k, _, v = kv.partition("=")
            rec[k] = _value(v)
        rows.setdefault(key, []).append(rec)
        if key == "RUN_SUMMARY":
            complete = True
            break
    if not complete:
        raise IncompleteRun(f"{path}: no RUN_SUMMARY; the run is treated as failed")
    out = {k: pd.DataFrame(v) for k, v in rows.items()}
    for df in out.values():
        for k in ("t", "sig", "pos", "dir", "tick_t"):
            if k in df and pd.api.types.is_numeric_dtype(df[k]):
                df[k] = df[k].astype("Int64")
    return out


@dataclass
class Check:
    name: str
    passed: bool
    summary: dict
    details: list = field(default_factory=list)


def check_bars(jf: pd.DataFrame, py_t: np.ndarray, py: dict[str, np.ndarray]) -> Check:
    idx = pd.Series(np.arange(len(py_t)), index=py_t)
    mismatches = []
    match = np.zeros(len(jf), bool)
    for i, r in enumerate(jf.itertuples(index=False)):
        k = idx.get(int(r.t))
        if k is None:
            mismatches.append({"t": int(r.t), "problem": "no Python bar"})
            continue
        d = {f: abs(getattr(r, f) - py[f][k]) for f in ("o", "h", "l", "c")}
        if max(d.values()) <= BAR_TOL:
            match[i] = True
        else:
            mismatches.append({"t": int(r.t), "problem": "prices differ",
                               **{f"jf_{f}": getattr(r, f) for f in d}, **{f"py_{f}": float(py[f][k]) for f in d}})
    jf_t = set(jf["t"].astype(int))
    in_window = (py_t >= jf["t"].min()) & (py_t <= jf["t"].max())
    py_only = [int(t) for t in py_t[in_window] if int(t) not in jf_t]
    share = float(match.mean()) if len(match) else 0.0
    return Check("bars", share >= 0.99, {"jforex_bars": len(jf), "python_bars": int(in_window.sum()),
                                         "matching": int(match.sum()), "share": share, "python_only": len(py_only)},
                 mismatches + [{"t": t, "problem": "no JForex bar"} for t in py_only])


def _seeded(fn, x, k: int, value: float, tol: float, relative: bool, guess: int | None):
    """The first seed n in SEED_SEARCH (trying guess first) for which TA-Lib on bars k-n+1 .. k gives value."""
    order = ([guess] if guess in SEED_SEARCH else []) + [n for n in SEED_SEARCH if n != guess]
    for n in order:
        if k - n + 1 < 0:
            continue
        a, b = k - n + 1, k + 1
        v = fn(x.h[a:b], x.l[a:b], x.c[a:b], 14)[-1]
        if abs(v - value) <= (tol * abs(v) if relative else tol):
            return n
    return None


def check_indicators(jf_bar: pd.DataFrame, prep, matching_t: set) -> Check:
    x = prep.inputs
    idx = pd.Series(np.arange(len(x.t0)), index=x.t0)
    bad = []
    seeds = {"adx": [], "atr": []}
    gap = {"adx": [], "atr": []}
    guess = {"adx": None, "atr": None}
    n_checked = 0
    for r in jf_bar.itertuples(index=False):
        t = int(r.t)
        if t not in matching_t:
            continue
        k = int(idx[t])
        n_checked += 1
        for f, arr in (("mid", x.mid), ("ub", x.ub), ("lb", x.lb)):
            if not abs(getattr(r, f) - arr[k]) <= BAND_REL_TOL * abs(arr[k]):
                bad.append({"t": t, "what": f, "jforex": getattr(r, f), "python": float(arr[k])})
        for f, fn, full, tol, rel in (("adx", talib.ADX, x.adx, ADX_TOL, False), ("atr", talib.ATR, x.atr, ATR_REL_TOL, True)):
            jv = getattr(r, f)
            n = _seeded(fn, x, k, jv, tol, rel, guess[f])
            if n is None or n not in SEED_RANGE[f]:
                bad.append({"t": t, "what": f"{f}_seeded", "jforex": jv, "python_full": float(full[k]), "seed": n})
            if n is not None:
                seeds[f].append(n)
                guess[f] = n
            gap[f].append(abs(jv - full[k]))
    kinds = pd.Series([b["what"] for b in bad]).value_counts().to_dict() if bad else {}
    summ = {"bars_checked": n_checked, "mismatches": len(bad), "by_indicator": kinds}
    for f in ("adx", "atr"):
        summ.update({f"{f}_seed_candles_min": min(seeds[f]) if seeds[f] else None,
                     f"{f}_seed_candles_max": max(seeds[f]) if seeds[f] else None,
                     f"{f}_gap_to_full_history_max": max(gap[f]) if gap[f] else None,
                     f"{f}_gap_to_full_history_mean": float(np.mean(gap[f])) if gap[f] else None})
    return Check("indicators", not bad, summ, bad)


def python_signals(f: dict, t0: np.ndarray, start_bar: int) -> pd.DataFrame:
    sg = f["signals"]
    sg = sg[sg["t"] >= start_bar]
    return pd.DataFrame({"t": t0[sg["t"].astype(int)].astype("int64"),
                         "decision": np.where(sg["pos"] >= 0, "ENTER", "SKIP"),
                         "dir": sg["dir"].astype(int).to_numpy()})


def jforex_signals(jf: dict[str, pd.DataFrame]) -> pd.DataFrame:
    sig = jf.get("SIGNAL", pd.DataFrame(columns=["t", "dir"]))
    skip = jf.get("SKIP", pd.DataFrame(columns=["t", "dir"]))
    sk = set(zip(skip["t"].astype(int), skip["dir"].astype(int))) if len(skip) else set()
    t = sig["t"].astype(int).to_numpy()
    d = sig["dir"].astype(int).to_numpy()
    return pd.DataFrame({"t": t, "decision": ["SKIP" if (a, b) in sk else "ENTER" for a, b in zip(t, d)], "dir": d})


def check_signals(j: pd.DataFrame, p: pd.DataFrame) -> Check:
    a, b = list(j.itertuples(index=False, name=None)), list(p.itertuples(index=False, name=None))
    first = None
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else None
        y = b[i] if i < len(b) else None
        if x != y:
            first = {"index": i, "jforex": x, "python": y}
            break
    same = len(a) if first is None else first["index"]
    return Check("signals", first is None, {"jforex_signals": len(a), "python_signals": len(b),
                                            "same_before_divergence": same, "first_divergence": first},
                 [first] if first else [])


def jforex_positions(jf: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per JForex position and half: signal, direction, fill, exit reason and price, amount."""
    fill = jf.get("FILL", pd.DataFrame(columns=["pos", "half", "price", "amount", "t", "sig", "dir", "stop"]))
    hc = jf.get("HALF_CLOSED", pd.DataFrame(columns=["pos", "half", "reason", "price", "t"]))
    m = fill.merge(hc, on=["pos", "half"], how="inner", suffixes=("_in", "_out"))
    return m


def check_trades(jf: dict[str, pd.DataFrame], f: dict, t0: np.ndarray, pair: str, bar_ms: int) -> tuple[Check, dict]:
    pip = pip_size(pair)
    pos, hf = f["positions"], f["halves"]
    py_key = {(int(t0[int(r.sig)]), int(r.dir)): i for i, r in pos.iterrows()}
    jh = jforex_positions(jf)
    rows = []
    matched = 0
    worst_market = worst_other = 0.0
    g_jf = g_py = g_py_at_jf_size = g_abs = 0.0
    bias = []                                                # (disagree, R_jf, R_py) per signal-matched position
    for p_id, g in jh.groupby("pos"):
        g = g.set_index("half")
        sig, d = int(g["sig"].iloc[0]), int(g["dir"].iloc[0])
        row = {"pos": int(p_id), "sig": sig, "dir": d, "reasons": {h: g.loc[h, "reason"] for h in g.index}}
        k = py_key.get((sig, d))
        if k is None:
            rows.append({**row, "match": False, "why": "no Python position with this signal bar and direction"})
            continue
        ph = hf[hf["pos"] == k].set_index(hf[hf["pos"] == k]["half"].map({core.HALF_A: "A", core.HALF_B: "B"}))
        p = pos.loc[k]
        r_jf = sum(d * (g.loc[h, "price_out"] - g.loc[h, "price_in"]) for h in g.index) / (2 * p["D"])
        r_py = sum(d * (ph.loc[h, "exit_px"] - p["entry_px"]) for h in ph.index) / (2 * p["D"])
        stop_jf = {h for h in g.index if g.loc[h, "reason"] == "E1_STOP"}
        stop_py = {h for h in ph.index if int(ph.loc[h, "reason"]) == core.E1}
        tgt = lambda s, h: s in ("E2_TARGET1", "E3_TARGET2")  # noqa: E731
        disagree = any((h in stop_jf) != (h in stop_py) and (tgt(g.loc[h, "reason"], h) or
                       int(ph.loc[h, "reason"]) in (core.E2, core.E3)) for h in g.index if h in ph.index)
        bias.append((disagree, r_jf, r_py))
        same_reason = set(g.index) == set(ph.index) and all(
            REASON.get(g.loc[h, "reason"], -1) == int(ph.loc[h, "reason"]) for h in g.index)
        if not same_reason:
            rows.append({**row, "match": False, "why": "exit reasons differ: Python "
                         + str({h: core.EXIT_NAMES[int(ph.loc[h, 'reason'])] for h in ph.index})})
            continue
        matched += 1
        entry_pips = max(abs(g.loc[h, "price_in"] - p["entry_px"]) / pip for h in g.index)
        market, other, eod, gaps = [entry_pips], [], [], []
        for h in g.index:
            dp = abs(g.loc[h, "price_out"] - ph.loc[h, "exit_px"]) / pip
            reason = g.loc[h, "reason"]
            (eod if reason == "END_OF_DATA" else market if reason in MARKET_REASONS else other).append(dp)
            if reason in ("E1_STOP", "E2_TARGET1", "E3_TARGET2") and dp > STOP_TARGET_PIPS:
                # A tick gap: JForex fills at the first tick beyond the level, so a target fills at a better price
                # and a stop at a worse one than Python's fill at the level.
                s = -d if reason == "E1_STOP" else d
                gaps.append({"half": h, "reason": reason, "pips": dp, "t": int(g.loc[h, "t_out"]),
                             "beyond_level": bool(s * (g.loc[h, "price_out"] - ph.loc[h, "exit_px"]) > 0)})
            amt = g.loc[h, "amount"]
            g_jf += d * amt * (g.loc[h, "price_out"] - g.loc[h, "price_in"])
            g_abs += abs(amt * (g.loc[h, "price_out"] - g.loc[h, "price_in"]))
            g_py += float(ph.loc[h, "gross_q"])
            g_py_at_jf_size += d * amt * (ph.loc[h, "exit_px"] - p["entry_px"])
        m, o = max(market), max(other, default=0.0)
        worst_market, worst_other = max(worst_market, m), max(worst_other, o)
        ok = m <= MARKET_PIPS + 1e-9 and o <= STOP_TARGET_PIPS + 1e-9
        rows.append({**row, "match": True, "fills_ok": ok, "max_market_pips": m, "max_stop_target_pips": o,
                     "entry_pips": entry_pips, "eod_exit_pips": max(eod, default=None), "outside": gaps})
    n_jf = jh["pos"].nunique()
    share = matched / n_jf if n_jf else 0.0
    gross_ok = abs(g_jf - g_py) <= GROSS_REL * abs(g_py) if g_py else abs(g_jf) < 1e-9
    fills_ok = all(x["fills_ok"] for x in rows if x.get("match"))
    outside = [o for x in rows if x.get("match") for o in x["outside"]]
    summ = {"jforex_positions": int(n_jf), "python_positions": int(len(pos)), "matched": matched, "share": share,
            "fills_within_tolerance": fills_ok, "worst_market_pips": worst_market, "worst_stop_target_pips": worst_other,
            "gross_quote_jforex": g_jf, "gross_quote_python": g_py,
            "gross_rel_diff": (g_jf - g_py) / abs(g_py) if g_py else None, "gross_ok": gross_ok,
            "gross_gap_over_absolute_gross": abs(g_jf - g_py) / g_abs if g_abs else None,
            "gross_quote_python_at_jforex_sizes": g_py_at_jf_size,
            "fills_outside_tolerance": len(outside),
            "fills_outside_beyond_level": sum(o["beyond_level"] for o in outside)}
    b = np.array(bias, dtype=float) if bias else np.zeros((0, 3))
    dis = b[:, 0] == 1 if len(b) else np.array([], bool)
    stop_first = {"signal_matched_positions": len(b), "disagree_stop_vs_target": int(dis.sum()),
                  "disagree_share": float(dis.mean()) if len(b) else None,
                  "mean_R_gross_jforex": float(b[:, 1].mean()) if len(b) else None,
                  "mean_R_gross_python": float(b[:, 2].mean()) if len(b) else None,
                  "mean_R_difference": float((b[:, 1] - b[:, 2]).mean()) if len(b) else None,
                  "mean_R_difference_on_disagreements": float((b[dis, 1] - b[dis, 2]).mean()) if dis.any() else None}
    return Check("trades", share >= 0.95 and fills_ok and gross_ok, summ,
                 [x for x in rows if not x.get("match") or not x.get("fills_ok")]), stop_first


def platform_events(jf: dict[str, pd.DataFrame], bar_ms: int) -> dict:
    hc = jf.get("HALF_CLOSED", pd.DataFrame(columns=["t", "by_tp"]))
    tp = hc[hc["by_tp"] == True] if len(hc) else hc  # noqa: E712
    early = tp[(tp["t"].astype("int64") % bar_ms) < 1000] if len(tp) else tp
    n = lambda k: int(len(jf[k])) if k in jf else 0  # noqa: E731
    return {"target_updates": n("TARGET_UPDATE"), "target_fills": int(len(tp)),
            "target_fills_in_first_second_of_a_bar": int(len(early)),
            "target_market_closes_level_crossed": n("TARGET_CROSSED"),
            "target_rejected": n("TARGET_REJECTED"), "stop_rejected": n("STOP_REJECTED"),
            "order_rejected": n("ORDER_REJECTED"), "order_change_rejected": n("ORDER_CHANGE_REJECTED")}


def costs_side_by_side(jf: dict[str, pd.DataFrame], f: dict) -> dict:
    hc = jf.get("HALF_CLOSED", pd.DataFrame(columns=["commission_usd"]))
    pos = f["positions"]
    return {"commission_usd_jforex_logged": float(pd.to_numeric(hc["commission_usd"], errors="coerce").sum()),
            "commission_usd_python": float(pos["comm"].sum()),
            "swap_cost_usd_python": float(pos["swap"].sum()),
            "note": "JForex commission is logged per half close except end-of-data closes, which the tester completes "
                    "after onStop; JForex swaps are its current rates for every year and are not parsed."}


def validate(log: Path, pair: str, tf: str, start: str, end: str) -> dict:
    from engine import jforex_grid, run
    jf = parse_log(log)
    # 1. Bars against the plain Python bars; every mismatch is listed.
    plain, _ = jforex_grid.prepare(pair, tf, start, end)
    x0 = plain.inputs
    bars_ck = check_bars(jf["BAR"], x0.t0, {"o": x0.o, "h": x0.h, "l": x0.l, "c": x0.c})
    bad_t = {d["t"] for d in bars_ck.details if d["problem"] == "prices differ"}
    # 2-4 on Python bars patched with JForex's own prices for those bars (Python follows JForex).
    jb = jf["BAR"].set_index(jf["BAR"]["t"].astype(int))
    patch = {t: tuple(float(jb.loc[t, k]) for k in ("o", "h", "l", "c", "oa", "ha", "la", "ca")) for t in bad_t}
    prep, start_bar = jforex_grid.prepare(pair, tf, start, end, patch=patch)
    _, f = run.run_pair(pair, tf, "F", out=None, prep=prep, params=jforex_grid.params(start_bar))
    x = prep.inputs
    matching = set(int(t) for t in jf["BAR"]["t"]) - bad_t
    ind_ck = check_indicators(jf["BAR"], prep, matching)
    sig_ck = check_signals(jforex_signals(jf), python_signals(f, x.t0, start_bar))
    first = sig_ck.summary["first_divergence"]
    if first is not None:
        t = min(int(v[0]) for v in (first["jforex"], first["python"]) if v is not None)
        i = int(np.searchsorted(x.t0, t))
        first.update({"bar_t": t, "adx_jforex": float(jb.loc[t, "adx"]) if t in jb.index else None,
                      "adx_python": float(x.adx[i]), "state_jforex": jb.loc[t, "state"] if t in jb.index else None})
    tr_ck, stop_first = check_trades(jf, f, x.t0, pair, x.bar_ms)
    summary = jf["RUN_SUMMARY"].iloc[0].to_dict()
    # Coverage: a run that ends early (for example a dropped data connection) still prints RUN_SUMMARY from
    # onStop, so its bars are counted against Python's bars in the window (task 7.3).
    # Only bars that close inside the window: JForex's onBar never fires for a bar that closes after the run ends.
    py_window = int(((x.t0 >= bars.ms(start)) & (x.t0 + x.bar_ms <= bars.ms(end))).sum())
    coverage = {"jforex_bars": int(len(jf["BAR"])), "python_bars_in_window": py_window,
                "jforex_last_bar": _ts(int(jf["BAR"]["t"].max())), "python_last_bar": _ts(int(x.t0[-1])),
                "complete": int(len(jf["BAR"])) == py_window}
    return {"pair": pair, "timeframe": tf, "log": str(log), "window": [start, end], "grid": x.meta,
            "coverage": coverage,
            "checks": {c.name: {"passed": c.passed, **c.summary, "details": c.details[:200]}
                       for c in (bars_ck, ind_ck, sig_ck, tr_ck)},
            "costs": costs_side_by_side(jf, f), "platform": platform_events(jf, x.bar_ms),
            "stop_first_bias": stop_first, "jforex_summary": summary,
            "python_bars_in_window": int(len(x.t0) - start_bar)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Parity of one JForex log against the Python pipeline.")
    ap.add_argument("log")
    ap.add_argument("pair")
    ap.add_argument("tf", choices=bars.TIMEFRAMES)
    ap.add_argument("start")
    ap.add_argument("end")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    res = validate(Path(a.log), a.pair, a.tf, a.start, a.end)
    text = json.dumps(res, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    if a.json:
        Path(a.json).write_text(text + "\n")
    for name, c in res["checks"].items():
        print(name, "PASS" if c["passed"] else "FAIL", {k: v for k, v in c.items() if k not in ("details", "passed")})
    print("coverage", res["coverage"])
    print("platform", res["platform"])
    print("stop_first_bias", res["stop_first_bias"])
    return 0



# --- The validation report (task 7.4) ---------------------------------------------------------------

def _ts(ms) -> str:
    return pd.Timestamp(int(ms), unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M")


def _ok(c: dict) -> str:
    return "PASS" if c["passed"] else "FAIL"


def _f(x, nd=3) -> str:
    return "n/a" if x is None else f"{x:.{nd}g}"


def _adx_trace(fd: dict) -> str:
    """Whether the two ADX values at a divergence straddle a threshold: then the ADX seed explains it."""
    a, b = fd.get("adx_jforex"), fd.get("adx_python")
    if a is None or b is None:
        return ""
    for thr, what in ((25.0, "entry filter, ADX < 25"), (30.0, "E4 exit, ADX > 30")):
        if (a < thr) != (b < thr) or (a > thr) != (b > thr):
            return (f". The two values lie on opposite sides of {thr:g} ({what}), so the gap between JForex's seeded "
                    "ADX and the full-history ADX (criterion 2) explains the divergence")
    return ". The ADX values are on the same side of 25 and 30, so the ADX seed does not explain it"


def _bar_cause(d: dict) -> str:
    if d["problem"] != "prices differ":
        return d["problem"]
    if d["jf_h"] == d["jf_l"] and d["py_h"] != d["py_l"]:
        return "JForex logs a flat candle while the Python bar has a range: the tester had no ticks for it"
    ts = pd.Timestamp(int(d["t"]), unit="ms", tz="UTC")
    only_open = all(d["jf_" + k] == d["py_" + k] for k in "hc")
    if only_open and ts.hour in (20, 21, 22) and (ts.dayofweek == 6 or (ts.month, ts.day) in ((12, 25), (1, 1))):
        return ("the market re-opens in this bar (after the weekend or a holiday) and JForex's open, its first tick, "
                "differs from the first 5-minute bar's open")
    diff = ", ".join(f"{k} {d['jf_' + k]} vs {d['py_' + k]}" for k in "ohlc" if d["jf_" + k] != d["py_" + k])
    return f"prices differ (JForex vs Python: {diff})"


def write_report(results: list[dict], path: Path, notes: dict[str, list[str]] | None = None) -> str:
    """Markdown report: the four criteria per pair and timeframe, costs and platform events side by side, the 5m
    stop-first bias, and the deviations note. notes[timeframe] holds traces written by hand, added under it."""
    by_tf: dict[str, list[dict]] = {}
    for r in results:
        by_tf.setdefault(r["timeframe"], []).append(r)
    lines = ["# JForex validation report", "",
             "Run F, every tick, inside IS. Positions are sized from 50,000 USD and do not compound (user decision, "
             "2026-10-20). The tester deposit is 1,000,000 USD instead of the spec's 50,000 USD: with fixed sizes, a "
             "losing run's equity falls below the margin that a 20x position of 50,000 USD needs at the tester's 1:30 "
             "leverage, and the tester then rejects every entry ('No margin available'; 1,474 rejections on EURUSD 5m "
             "with a 50,000 USD deposit, logs in `outputs/validation/logs_deposit50k/`). The deposit changes no size "
             "and no rule. JForex logs from "
             "`java/tester/validation_runs.sh`; Python on the same grid (`engine/jforex_grid.py`: data/raw on 5m, 15m "
             "and 1h, 4h rebuilt on 00:00 UTC from the 5-minute bars), with signals from the window's first bar and a "
             "fresh account.", ""]
    status = {}
    for tf in [t for t in bars.TIMEFRAMES if t in by_tf]:
        rs = by_tf[tf]
        lines += [f"## {tf} ({rs[0]['window'][0]} to {rs[0]['window'][1]} UTC)", "",
                  "| Pair | 1. Bars | 2. Indicators | 3. Signals | 4. Trades |", "| --- | --- | --- | --- | --- |"]
        for r in rs:
            b, i, s, t = (r["checks"][k] for k in ("bars", "indicators", "signals", "trades"))
            fd = s["first_divergence"]
            lines.append(
                f"| {r['pair']} | {_ok(b)}: {b['matching']}/{b['jforex_bars']} ({b['share']:.2%}), Python-only "
                f"{b['python_only']}; {'complete' if r['coverage']['complete'] else 'INCOMPLETE: JForex ends ' + r['coverage']['jforex_last_bar']} | {_ok(i)}: {i['bars_checked']} bars, {i['mismatches']} mismatches; ADX seed "
                f"{i['adx_seed_candles_min']}-{i['adx_seed_candles_max']}, gap max {_f(i['adx_gap_to_full_history_max'])}; "
                f"ATR seed {i['atr_seed_candles_min']}-{i['atr_seed_candles_max']}, gap max "
                f"{_f(i['atr_gap_to_full_history_max'])} | {_ok(s)}: {s['same_before_divergence']}/{s['jforex_signals']} "
                f"identical{'' if fd is None else ', first divergence at ' + _ts(fd['bar_t'])} | {_ok(t)}: "
                f"{t['matched']}/{t['jforex_positions']} ({t['share']:.1%}); worst market {t['worst_market_pips']:.1f} pip, "
                f"worst stop/target {t['worst_stop_target_pips']:.1f} pip; gross {t['gross_quote_jforex']:,.0f} vs "
                f"{t['gross_quote_python']:,.0f} ({t['gross_rel_diff']:+.2%}; {t['gross_gap_over_absolute_gross']:.2%} of absolute "
                f"half P&L) |")
        lines += ["", "| Pair | Commission JForex / Python (USD) | Swap cost Python (USD) | Target updates | Target fills "
                  "(first second of a bar) | Level crossed, closed at market | Rejections (target, stop, order, change) |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        for r in rs:
            k, p = r["costs"], r["platform"]
            lines.append(f"| {r['pair']} | {k['commission_usd_jforex_logged']:,.2f} / {k['commission_usd_python']:,.2f} | "
                         f"{k['swap_cost_usd_python']:,.2f} | {p['target_updates']} | {p['target_fills']} "
                         f"({p['target_fills_in_first_second_of_a_bar']}) | {p['target_market_closes_level_crossed']} | "
                         f"{p['target_rejected']}, {p['stop_rejected']}, {p['order_rejected']}, {p['order_change_rejected']} |")
        if tf == "5m":
            lines += ["", "**Stop-first bias (reported, not a criterion).** Positions with the same signal bar and "
                      "direction on both sides, where one side closed a half at the stop and the other at a target:", "",
                      "| Pair | Positions | Disagree | Share | Mean R gross JForex | Mean R gross Python | Difference | "
                      "Difference on disagreements |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            for r in rs:
                b = r["stop_first_bias"]
                lines.append(f"| {r['pair']} | {b['signal_matched_positions']} | {b['disagree_stop_vs_target']} | "
                             f"{_f(b['disagree_share'])} | {_f(b['mean_R_gross_jforex'])} | {_f(b['mean_R_gross_python'])} | "
                             f"{_f(b['mean_R_difference'])} | {_f(b['mean_R_difference_on_disagreements'])} |")
        failed = [r for r in rs if not all(c["passed"] for c in r["checks"].values())]
        lines += [""]
        if failed:
            lines += [f"### Deviations note, {tf}", ""]
            for r in failed:
                c = r["checks"]
                for d in c["bars"]["details"]:
                    lines.append(f"- {r['pair']} bar {_ts(d['t'])}: {_bar_cause(d)}. Python is patched with JForex's "
                                 "prices for this bar before criteria 2-4.")
                kinds = c["indicators"]["by_indicator"]
                if kinds:
                    lines.append(f"- {r['pair']} indicators: {kinds}.")
                fd = c["signals"]["first_divergence"]
                if fd is not None:
                    lines.append(f"- {r['pair']} signals: first divergence at {_ts(fd['bar_t'])}: JForex {fd['jforex']}, "
                                 f"Python {fd['python']}; ADX there JForex {_f(fd.get('adx_jforex'), 6)}, Python "
                                 f"{_f(fd.get('adx_python'), 6)}; JForex state {fd.get('state_jforex')}"
                                 + _adx_trace(fd) + ".")
                t = c["trades"]
                if t["fills_outside_tolerance"]:
                    outs = [o for d in t["details"] if d.get("match") for o in d["outside"]]
                    mins = pd.Series([pd.Timestamp(o["t"], unit="ms").strftime("%H:%M") for o in outs]).value_counts()
                    lines.append(f"- {r['pair']} fills: {t['fills_outside_tolerance']} stop or target fills are more "
                                 f"than {STOP_TARGET_PIPS} pip from Python's, on {t['matched']} matched positions; "
                                 f"{t['fills_outside_beyond_level']} of them lie beyond the level in the gap direction "
                                 "(a target at a better price, a stop at a worse one): JForex fills at the first tick "
                                 "past the level, Python at the level. Most common fill times (UTC): "
                                 + ", ".join(f"{k} ({v})" for k, v in mins.head(5).items()) + ".")
                for d in c["trades"]["details"]:
                    if d.get("match"):
                        continue
                    if not d.get("match"):
                        lines.append(f"- {r['pair']} position {d['pos']} (signal {_ts(d['sig'])}, dir {d['dir']}): "
                                     f"not matched, {d['why']}.")
                lines.append("")
            for n in (notes or {}).get(tf, []):
                lines += [n, ""]
        status[tf] = not failed
        lines += [f"**{tf}: " + ("all four criteria hold on the three pairs; research results unblocked.**" if not failed
                  else "not every criterion holds as written; see the deviations note above.**"), ""]
    text = "\n".join(lines) + "\n"
    Path(path).write_text(text)
    return text


# --- All 12 validation runs (tasks 7.3, 7.4) -------------------------------------------------------------

VALIDATION = {"pairs": ("EURUSD", "USDJPY", "EURGBP"),
              "windows": {"1h": ("2019-01-01 00:00", "2021-12-31 23:59"), "4h": ("2019-01-01 00:00", "2021-12-31 23:59"),
                          "15m": ("2020-01-01 00:00", "2021-12-31 23:59"), "5m": ("2021-01-01 00:00", "2021-12-31 23:59")}}
PERIOD = {v: k for k, v in TFS.items()}


def validate_all(log_dir: Path, out_dir: Path, notes: dict | None = None) -> list[dict]:
    """Validate the latest log of each pair and timeframe, write one JSON per run and outputs/validation/report.md."""
    out_dir = Path(out_dir)
    (out_dir / "json").mkdir(parents=True, exist_ok=True)
    results = []
    for tf, (start, end) in VALIDATION["windows"].items():
        for pair in VALIDATION["pairs"]:
            logs = sorted(Path(log_dir).glob(f"BbMeanReversionAdx_{pair}_{PERIOD[tf]}_val_{tf}_*.log"))
            if not logs:
                print(f"{pair} {tf}: no log")
                continue
            res = validate(logs[-1], pair, tf, start, end)
            (out_dir / "json" / f"{pair}_{tf}.json").write_text(
                json.dumps(res, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
            print(pair, tf, {k: c["passed"] for k, c in res["checks"].items()}, "complete:", res["coverage"]["complete"])
            results.append(res)
    write_report(results, out_dir / "report.md", notes)
    return results


if __name__ == "__main__":
    raise SystemExit(main())
