"""Study 3 (directive-s3 v1): the one study run, with its freeze guard (design D9).

Two modes:

- `check` (allowed before the freeze): runs S2-0 on USDJPY 15m and 1h and S2-0G on 1h, writes trade lists and gap
  lists to outputs/study3/validation/, checks S2-0 against the frozen S2 run (outputs/s2/usdjpy/), checks every
  opposite-direction outcome in the trade's own direction against the real trade, checks the S2-0G state machine
  against the mask, and compares the gaps and trades with the Java strategy's BARS log when one is given. It
  computes no return summary, statistic or performance figure.
- `run` (after the freeze only): see `guard`. Computes the tests, Holm, power, every reported result and the extra
  H2 into outputs/study3/run/, with the commit hash in every file.

Run:
    uv run python -m analysis.study3_run check [--java outputs/study3/validation/java_bars_1h.jsonl]
    uv run python -m analysis.study3_run run
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.study import BAR_MS, END_NY, STUDY_START_NY, end_ms
from engine.bars import Bars, aggregate, filter_15m, load_15m, to_bars
from engine.costs import SwapTable
from engine.s2 import Params, price_scale
from engine.study3 import GAP_CUTOFF, TRADE_KEYS, Study3Run, ny_ms, outcomes, run_study3
from engine.swaps import pip_size

PAIR = "USDJPY"
FREEZE_TAG = "mw-s3-freeze"
GUARDED = ("engine", "analysis", "tests/vectors/study3")
VALIDATION_START_NY, VALIDATION_END_NY = "2015-01-01T00:00", "2021-01-01T00:00"
FROZEN_S2 = Path("outputs/s2/usdjpy")
OUT_VALIDATION = Path("outputs/study3/validation")
OUT_RUN = Path("outputs/study3/run")


class PreFreezeError(RuntimeError):
    pass


# ---------------------------------------------------------------- data

def load(tf: str, data: Path = Path("data")) -> dict:
    """The USDJPY bars of one timeframe (checked against data/manifest.json), the 15m bars and the swap table."""
    raw = filter_15m(load_15m(PAIR, data))
    swaps = SwapTable.from_frame(pd.read_parquet(data / "swaps" / f"{PAIR}_swaps.parquet"), pip_size(PAIR))
    return from_raw(raw, swaps, tf)


def from_raw(raw: pd.DataFrame, swaps: SwapTable, tf: str) -> dict:
    """Cut filtered 15m bars at the end of the window and build the timeframe's bars (as in the frozen S2 run)."""
    raw = raw[raw["time_ms"] < end_ms(END_NY)].reset_index(drop=True)
    return {"tf": tf, "raw": raw, "bars": to_bars(aggregate(raw, tf)), "swaps": swaps,
            "params": Params(price_scale=price_scale(PAIR), study_start_ny=STUDY_START_NY)}


def run_tf(d: dict) -> tuple[Study3Run, list[dict]]:
    r = run_study3(d["bars"], d["params"], d["swaps"], BAR_MS[d["tf"]])
    return r, outcomes(d["bars"], r.s2, d["params"], d["swaps"], BAR_MS[d["tf"]])


# ---------------------------------------------------------------- correctness checks (trade lists only)

def compare_frozen(r: Study3Run, tf: str, frozen_dir: Path = FROZEN_S2) -> dict:
    """S2-0's trades against the frozen S2 run's USDJPY trades, field by field."""
    want = pd.read_csv(frozen_dir / tf / "trades.csv", float_precision="round_trip")
    want = want[want["S2-0"]].reset_index(drop=True)
    got = pd.DataFrame(r.trades, columns=list(TRADE_KEYS))
    out = {"tf": tf, "n_study3": len(got), "n_frozen": len(want), "fields": {}}
    if len(got) != len(want):
        out["equal"] = False
        return out
    for k in TRADE_KEYS:
        a, b = got[k].to_numpy(), want[k].to_numpy()
        if a.dtype.kind in "fc":
            same = np.array_equal(a.astype(float), b.astype(float))
            out["fields"][k] = {"equal": bool(same), "max_abs_diff": float(np.max(np.abs(a - b))) if len(a) else 0.0}
        else:
            out["fields"][k] = {"equal": bool((a == b).all())}
    out["equal"] = all(f["equal"] for f in out["fields"].values())
    return out


def check_own_direction(r: Study3Run, oc: list[dict], tol: float = 1e-12) -> dict:
    """The outcome in each trade's own direction equals the real trade's return (design D3)."""
    diffs = [abs((o["long"] if t["dir"] == 1 else o["short"])["ret"] - t["ret"]) for o, t in zip(oc, r.trades)]
    same = [(o["long"] if t["dir"] == 1 else o["short"]) == t for o, t in zip(oc, r.trades)]
    return {"n": len(diffs), "max_abs_diff": float(max(diffs)) if diffs else 0.0,
            "all_within_tol": bool(all(x <= tol for x in diffs)), "all_identical": bool(all(same))}


def trade_rows(trades: list[dict], extra: dict[str, np.ndarray] | None = None) -> pd.DataFrame:
    df = pd.DataFrame(trades, columns=list(TRADE_KEYS))
    for k, v in (extra or {}).items():
        df[k] = v
    return df


def outcome_rows(oc: list[dict]) -> pd.DataFrame:
    rows = []
    for o in oc:
        row = {"cross_bar": o["cross_bar"]}
        for side in ("long", "short"):
            for k in ("entry_fill", "stop", "exit_bar", "exit_fill", "exit_reason", "swap", "ret"):
                row[f"{side}_{k}"] = o[side][k]
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- Python vs Java (BARS mode)

def read_java(path: Path) -> dict[str, list[dict]]:
    """The Java strategy's MW_EVENT lines (JSON objects, one per line, optional "MW_EVENT " prefix), by event type."""
    ev: dict[str, list[dict]] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if "MW_EVENT " in line:
            line = line.split("MW_EVENT ", 1)[1]
        if not line.startswith("{"):
            continue
        e = json.loads(line)
        ev.setdefault(e["ev"], []).append(e)
    return ev


def compare_java(r: Study3Run, d: dict, java: dict[str, list[dict]], start_ny: str = VALIDATION_START_NY,
                 end_ny: str = VALIDATION_END_NY) -> dict:
    """Python vs Java on the validation sample (spec study3-validation, "Java check of the gap filter").

    Crossovers and trades are matched by the bar's open time (UTC ms), since the two sides index bars from
    different starts. A crossover found by one side only is allowed under the tie rule: Python's 50 x sum20 and
    20 x sum50 differ by at most 1,000 points at that bar or at the bar before it (a tie can move the same crossover
    by one bar). Trades whose crossover is a tie case are listed apart, not as mismatches."""
    lo, hi = ny_ms(start_ny), ny_ms(end_ny)
    bars, p = d["bars"], d["params"]
    t = bars.t
    py_cross = {c["t"]: c for c in r.cross if lo <= c["t"] < hi}
    jv_cross = {int(c["t"]): c for c in java.get("cross", []) if c.get("counted", True) and lo <= int(c["t"]) < hi}

    pts = np.rint(bars.bid[:, 3] * p.price_scale).astype(np.int64)
    cs = np.concatenate([[0], np.cumsum(pts)])
    idx_of = {int(x): i for i, x in enumerate(t)}

    def tie_points(tm: int, back: int = 0) -> int | None:
        i = idx_of.get(tm)
        if i is None:
            return None
        i -= back
        if i < p.sma_slow - 1:
            return None
        s_f, s_s = cs[i + 1] - cs[i + 1 - p.sma_fast], cs[i + 1] - cs[i + 1 - p.sma_slow]
        return int(abs(p.sma_slow * s_f - p.sma_fast * s_s))

    only_py = sorted(set(py_cross) - set(jv_cross))
    only_jv = sorted(set(jv_cross) - set(py_cross))
    ties, bad = [], []
    for tm, side in [(x, "python") for x in only_py] + [(x, "java") for x in only_jv]:
        pts_diff, pts_prev = tie_points(tm), tie_points(tm, 1)
        row = {"t": tm, "only_in": side, "points_diff": pts_diff, "points_diff_bar_before": pts_prev}
        tie = any(x is not None and x <= 1000 for x in (pts_diff, pts_prev))
        (ties if tie else bad).append(row)

    gap_rows, mism = [], []
    near = []
    for tm in sorted(set(py_cross) & set(jv_cross)):
        a, b = py_cross[tm], jv_cross[tm]
        row = {"t": tm, "dir_py": a["dir"], "dir_java": int(b["dir"]), "gap_py": a["gap"], "gap_java": float(b["gap"]),
               "take_py": a["take"], "take_java": bool(b["take"]), "gap_diff": abs(a["gap"] - float(b["gap"]))}
        gap_rows.append(row)
        if row["dir_py"] != row["dir_java"] or row["take_py"] != row["take_java"] or row["gap_diff"] > 1e-9:
            mism.append(row)
        if abs(a["gap"] - GAP_CUTOFF) <= 1e-6 or abs(float(b["gap"]) - GAP_CUTOFF) <= 1e-6:
            near.append(row)

    def by_entry(ts):
        return {int(x["entry_t"]): x for x in ts if lo <= int(x["entry_t"]) < hi}

    py_tr = by_entry(r.s20g_trades())
    jv_tr = by_entry([x for x in java.get("trade", []) if x.get("version", "S2-0G") == "S2-0G"])
    tie_t = {x["t"] for x in ties}
    trade_mism, tie_trades = [], []
    for tm in sorted(set(py_tr) | set(jv_tr)):
        a, b = py_tr.get(tm), jv_tr.get(tm)
        cross_t = {int(t[a["cross_bar"]])} if a is not None else set()
        cross_t |= {int(b["cross_t"])} if b is not None and "cross_t" in b else set()
        if cross_t & tie_t:
            tie_trades.append({"entry_t": tm, "cross_t": sorted(cross_t), "in_python": a is not None,
                               "in_java": b is not None})
            continue
        if a is None or b is None:
            trade_mism.append({"entry_t": tm, "missing_in": "python" if a is None else "java"})
            continue
        prob = []
        if int(b["dir"]) != a["dir"] or b["exit_reason"] != a["exit_reason"] or int(b["exit_t"]) != a["exit_t"]:
            prob.append("dir/exit")
        for k in ("entry_fill", "exit_fill"):
            if abs(float(b[k]) - a[k]) > 0.0001 + 1e-9:          # 0.1 pip on USDJPY
                prob.append(k)
        if abs(float(b["ret"]) - a["ret"]) > 1e-8:
            prob.append("ret")
        if prob:
            trade_mism.append({"entry_t": tm, "problems": prob, "python": {k: a[k] for k in TRADE_KEYS},
                               "java": b})
    return {"window_ny": [start_ny, end_ny], "crossovers_python": len(py_cross), "crossovers_java": len(jv_cross),
            "crossovers_common": len(gap_rows), "tie_rule_cases": ties, "crossover_disagreements": bad,
            "gap_or_decision_mismatches": mism, "max_gap_diff": max((x["gap_diff"] for x in gap_rows), default=0.0),
            "near_cutoff": near, "s20g_trades_python": len(py_tr), "s20g_trades_java": len(jv_tr),
            "trade_mismatches": trade_mism, "tie_rule_trades": tie_trades,
            "passed": not bad and not mism and not trade_mism}


def java_bars(path: Path) -> Bars:
    """The 1h candles the Java strategy used (its MW_BAR lines: t, bid o h l c, ask o h l c)."""
    rows = [line.split()[1:] for line in path.read_text().splitlines() if line.startswith("MW_BAR ")]
    if not rows:
        raise ValueError(f"{path} has no MW_BAR lines: run the BARS mode with p.logBars=true")
    t = np.array([int(r[0]) for r in rows], dtype=np.int64)
    x = np.array([[float(v) for v in r[1:]] for r in rows], dtype=float)
    return Bars(t=t, bid=x[:, :4], ask=x[:, 4:])


def bar_differences(py: Bars, jv: Bars) -> dict:
    """Candles only one side has, and common candles whose bid or ask OHLC differ, over Java's time range."""
    keep = (py.t >= jv.t[0]) & (py.t <= jv.t[-1])
    pt, px = py.t[keep], np.hstack([py.bid, py.ask])[keep]
    jx = np.hstack([jv.bid, jv.ask])
    only_py = np.setdiff1d(pt, jv.t)
    only_jv = np.setdiff1d(jv.t, pt)
    common, ip, ij = np.intersect1d(pt, jv.t, return_indices=True)
    d = np.abs(px[ip] - jx[ij])
    bad = d.max(axis=1) > 1e-9
    bid_bad = d[:, :4].max(axis=1) > 1e-9
    return {"python_bars": int(len(pt)), "java_bars": int(len(jv.t)), "only_python": only_py.tolist(),
            "only_java": only_jv.tolist(), "differing": [{"t": int(t), "max_abs_diff": float(m), "bid_differs": bool(b)}
                                                          for t, m, b in zip(common[bad], d[bad].max(axis=1), bid_bad[bad])]}


def attribute(mismatch_t: list[int], data_t: np.ndarray, bar_t: np.ndarray, memory: int = 400) -> list[dict]:
    """For each mismatch time, the latest data difference (a candle only one side has, or a differing bid candle)
    at most `memory` 1h bars earlier. ATR forgets a difference by (13/14) per bar: after 400 bars, about 1e-13."""
    out = []
    for t in mismatch_t:
        i = np.searchsorted(bar_t, t, side="right")
        lo = bar_t[max(0, i - memory)] if i else t
        prior = data_t[(data_t <= t) & (data_t >= lo)]
        out.append({"t": int(t), "data_difference_t": int(prior.max()) if len(prior) else None,
                    "bars_since": int(i - np.searchsorted(bar_t, prior.max(), side="left")) if len(prior) else None})
    return out


def check_java(r_py: Study3Run, d: dict, log: Path) -> dict:
    """Python vs Java in two parts (spec study3-validation, "Java check of the gap filter"; design D7 risks).

    - logic: Python's engine run on the candles Java used (its MW_BAR log) against Java. Only the tie rule may
      excuse a difference here.
    - data: Python on the exported bars against Java, with every difference traced to the candles the two sources
      disagree on. Those are logged as deviations, not fixed on either side."""
    jv = java_bars(log)
    ev = read_java(log)
    r_jb = run_study3(jv, d["params"], d["swaps"], BAR_MS[d["tf"]])
    logic = compare_java(r_jb, {**d, "bars": jv}, ev)
    data = compare_java(r_py, d, ev)
    diffs = bar_differences(d["bars"], jv)
    data_t = np.array(sorted(diffs["only_python"] + diffs["only_java"]
                             + [x["t"] for x in diffs["differing"] if x["bid_differs"]]), dtype=np.int64)
    bar_t = np.union1d(d["bars"].t, jv.t)
    mism_t = sorted({x["t"] for x in data["gap_or_decision_mismatches"]}
                    | {x["t"] for x in data["crossover_disagreements"]}
                    | {x["entry_t"] for x in data["trade_mismatches"]})
    traced = attribute(mism_t, data_t, bar_t)
    tie_t = {x["t"] for x in data["tie_rule_cases"]} | {x["entry_t"] for x in data["tie_rule_trades"]}
    untraced = [x for x in traced if x["data_difference_t"] is None and x["t"] not in tie_t]
    agree = not any(x["take_py"] != x["take_java"] for x in data["gap_or_decision_mismatches"])
    return {"logic": logic, "data": data, "bar_differences": diffs, "data_mismatches_traced": traced,
            "untraced_data_mismatches": untraced, "decisions_agree_on_exported_bars": agree,
            "passed": bool(logic["passed"] and agree and not untraced and not data["crossover_disagreements"])}


def check(java: Path | None = None, out: Path = OUT_VALIDATION) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    report = {"note": "Correctness checks only: trade lists, no summaries (spec study3-validation)."}
    for tf in ("15m", "1h"):
        d = load(tf)
        r, oc = run_tf(d)
        report[f"frozen_s2_{tf}"] = compare_frozen(r, tf)
        report[f"own_direction_{tf}"] = check_own_direction(r, oc)
        trade_rows(r.trades, {"gap": r.gap, "S2-0G": r.mask}).to_csv(out / f"s20_trades_{tf}.csv", index=False)
        outcome_rows(oc).to_csv(out / f"outcomes_{tf}.csv", index=False)
        report[f"counts_{tf}"] = {"s20_trades": len(r.trades), "counted_crossovers": len(r.cross)}
        if tf == "1h":
            pd.DataFrame(r.cross).to_csv(out / "gaps_1h.csv", index=False)
            report["counts_1h"].update({"s20g_trades": int(r.mask.sum()), "s20g_skipped": int((~r.mask).sum())})
            if java is not None:
                report["java_1h"] = check_java(r, d, java)
                report["java_1h"]["log"] = str(java)
    (out / "check.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    return report


# ---------------------------------------------------------------- the freeze guard and the study run

def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def guard() -> str:
    """Stop unless the tag exists, HEAD is at or after it, and the study's code folders are clean. Returns HEAD."""
    if git("tag", "-l", FREEZE_TAG) != FREEZE_TAG:
        raise PreFreezeError(f"the tag {FREEZE_TAG} does not exist: no statistic may be computed before the freeze")
    head = git("rev-parse", "HEAD")
    if subprocess.run(["git", "merge-base", "--is-ancestor", FREEZE_TAG, head]).returncode != 0:
        raise PreFreezeError(f"HEAD {head[:12]} is not at or after {FREEZE_TAG}")
    dirty = git("status", "--porcelain", "--", *GUARDED)
    if dirty:
        raise PreFreezeError(f"uncommitted changes under {', '.join(GUARDED)}:\n{dirty}")
    return head


def run(n_rep: int = 10_000, out: Path = OUT_RUN) -> dict:
    head = guard()
    from analysis.study3_tests import study  # imported after the guard on purpose
    return study(head, n_rep=n_rep, out=out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["check", "run"])
    ap.add_argument("--java", type=Path, default=None, help="Java BARS-mode log for the 1h validation sample")
    ap.add_argument("--n-rep", type=int, default=10_000)
    args = ap.parse_args(argv)
    if args.mode == "check":
        rep = check(args.java)
        print(json.dumps({k: v for k, v in rep.items() if not k.startswith("java")}, indent=1, default=str))
        if "java_1h" in rep:
            for part in ("logic", "data"):
                j = rep["java_1h"][part]
                print(f"java 1h {part}: passed={j['passed']} common={j['crossovers_common']} "
                      f"ties={len(j['tie_rule_cases'])} bad={len(j['crossover_disagreements'])} "
                      f"gap/decision mismatches={len(j['gap_or_decision_mismatches'])} max gap diff={j['max_gap_diff']:.3g} "
                      f"trade mismatches={len(j['trade_mismatches'])} near cut-off={len(j['near_cutoff'])}")
            bd = rep["java_1h"]["bar_differences"]
            print(f"java 1h overall: passed={rep['java_1h']['passed']}")
            print(f"candles: only python {len(bd['only_python'])}, only java {len(bd['only_java'])}, "
                  f"differing {len(bd['differing'])}; untraced data mismatches "
                  f"{len(rep['java_1h']['untraced_data_mismatches'])}; decisions agree on exported bars "
                  f"{rep['java_1h']['decisions_agree_on_exported_bars']}")
    else:
        run(args.n_rep)


if __name__ == "__main__":
    main()
