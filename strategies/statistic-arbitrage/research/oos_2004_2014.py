"""Out-of-sample test of the AUDUSD/USDCAD Kalman spread strategy on 2004-2014 (docs/arbitrage-kalman-spec.md, 9.1).

Steps, in the order the spec fixes them:

1. Convert the originator's Dukascopy CSVs to parquet in data/raw-2004-2014/, with data/raw's column names.
2. Data gate: duplicates, bid/ask timestamps, OHLC consistency, ask close >= bid close. Stops if bid and ask
   timestamps differ or more than 0.01% of any file's bars fail.
3. Swaps for 2004-2014, rebuilt with the method of strategies/MW-patterns-forex/engine/swaps.py (BIS policy rates,
   17:00 New York rollovers, the existing tables' markup and triple weekday). The rebuild is first checked against
   the existing tables on their overlap with this data (2013-07 to 2014-08).
4. Run F (Kalman hedge, frozen parameters) on 15m, 1h and 4h with all costs, and with bid/ask only and without
   swaps; the verdict on 15m; the Section 10 diagnostics and run D.

Run from strategies/statistic-arbitrage/:  uv run python -m research.oos_2004_2014
Writes outputs/oos-2004-2014/ (verdict.json, diagnostics.json, quality.json, swaps_check.json, trades per timeframe).
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from engine import bars, controls, core, diagnostics, indicators, swaps
from engine import account as account_mod
from engine.run import join_legs

SRC = Path("/media/mchiuminatto/sdisk/data/dukascopy")
RAW = bars.REPO / "data" / "raw-2004-2014"
OUT = Path(__file__).resolve().parents[1] / "outputs" / "oos-2004-2014"
SPEC = Path(__file__).resolve().parents[1] / "docs" / "arbitrage-kalman-spec.md"
RATES_ZIP = bars.REPO / "strategies" / "MW-patterns-forex" / "data" / "rates" / "WS_CBPOL_csv_flat.zip"
NY = "America/New_York"

A, B = "AUDUSD", "USDCAD"
LABEL = {"15m": "15 Mins", "1h": "Hourly", "4h": "4 Hours"}
SPAN = "2004.01.01_2014.08.31"
SEED = 20261030                 # spec 9.1, rule 3
MAX_FAIL_SHARE = 1e-4           # spec 9.1: stop above 0.01% failing bars in any file
BP = 1e4
BIS_AREA = {"USD": "US", "AUD": "AU", "CAD": "CA"}


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- 1. Convert ----------------------------------------------------------------------------------------

def convert() -> dict:
    """CSV -> parquet, unchanged values. Returns the source hashes."""
    RAW.mkdir(parents=True, exist_ok=True)
    sources = {}
    for pair in (A, B):
        for tf, label in LABEL.items():
            for side in ("Bid", "Ask"):
                name = f"{pair}_{label}_{side}_{SPAN}"
                src = next(SRC.glob(f"{pair}/*/{name}.csv"))
                df = pd.read_csv(src)
                df.columns = [c.strip() for c in df.columns]
                out = pd.DataFrame({"timestamp": pd.to_datetime(df["Time (UTC)"], format="%Y.%m.%d %H:%M:%S", utc=True)})
                for c in ("Open", "High", "Low", "Close", "Volume"):
                    out[c.lower()] = df[c].astype(float)
                out.to_parquet(RAW / f"{name}.parquet", index=False)
                sources[src.name] = {"sha256": sha256(src), "rows": len(out)}
    return sources


def read(pair: str, tf: str, side: str) -> pd.DataFrame:
    df = pd.read_parquet(RAW / f"{pair}_{LABEL[tf]}_{side}_{SPAN}.parquet")
    df["t"] = pd.DatetimeIndex(df["timestamp"]).as_unit("ms").asi8
    return df


# --- 2. Data gate --------------------------------------------------------------------------------------

def gate() -> dict:
    """The four checks of spec Section 7 on every file; every failure is listed (no known-defect list for 2004-2014)."""
    report = {}
    for pair in (A, B):
        for tf in LABEL:
            frames = {s: read(pair, tf, s) for s in ("Bid", "Ask")}
            fails = {}
            for side, df in frames.items():
                o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
                bad = (pd.Series(df["t"]).duplicated().to_numpy() | (np.maximum(o, c) > h) | (l > np.minimum(o, c)))
                fails[side] = [str(pd.Timestamp(x, unit="ms", tz="UTC")) for x in df["t"].to_numpy()[bad]]
            bid, ask = frames["Bid"], frames["Ask"]
            same = len(bid) == len(ask) and np.array_equal(bid["t"].to_numpy(), ask["t"].to_numpy())
            spread_bad = []
            if same:
                neg = ask["close"].to_numpy() < bid["close"].to_numpy()
                spread_bad = [str(pd.Timestamp(x, unit="ms", tz="UTC")) for x in bid["t"].to_numpy()[neg]]
            n = len(bid)
            worst = max(len(fails["Bid"]), len(fails["Ask"]))
            crossed_open = int((ask["open"].to_numpy() < bid["open"].to_numpy()).sum()) if same else None
            # Crossed quotes are kept and listed, not a stop (originator decision 2026-10-30, spec 9.1).
            rep = {"rows": n, "first": str(bid["timestamp"].iat[0]), "last": str(bid["timestamp"].iat[-1]),
                   "bid_ask_timestamps_equal": bool(same), "ohlc_or_duplicate_bid": fails["Bid"],
                   "ohlc_or_duplicate_ask": fails["Ask"], "ask_close_below_bid_close": spread_bad,
                   "ask_open_below_bid_open": crossed_open, "crossed_close_share": len(spread_bad) / n,
                   "fail_share": worst / n, "flat_bars": int(((bid["high"] == bid["low"]) | (bid["volume"] == 0)
                                                             | (ask["high"] == ask["low"]) | (ask["volume"] == 0)).sum())}
            report[f"{pair} {tf}"] = rep
            if not same or rep["fail_share"] > MAX_FAIL_SHARE:
                raise SystemExit(f"data gate stops on {pair} {tf}: timestamps equal={same}, "
                                 f"fail share={rep['fail_share']:.2e} (spec 9.1: go to the originator)")
    return report


def load_bars(pair: str, tf: str) -> bars.Bars:
    return bars.Bars.from_frames(read(pair, tf, "Bid"), read(pair, tf, "Ask"))


# --- 3. Swaps ------------------------------------------------------------------------------------------

def policy_rates(start="2003-06-01", end="2014-12-31") -> pd.DataFrame:
    """Daily BIS policy rates in per cent, every calendar day, carried forward (as MW-patterns-forex/engine/swaps.py)."""
    with zipfile.ZipFile(RATES_ZIP) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        raw = pd.read_csv(io.BytesIO(z.read(name)), usecols=[3, 4, 5, 6], dtype=str)
    raw.columns = ["freq", "area", "date", "value"]
    raw = raw[raw["freq"].str.startswith("D")]
    raw["area"] = raw["area"].str.split(":").str[0]
    days = pd.date_range(start, end, freq="D")
    out = pd.DataFrame(index=days)
    for ccy, area in BIS_AREA.items():
        s = raw[raw["area"] == area]
        s = pd.Series(pd.to_numeric(s["value"]).to_numpy(), index=pd.to_datetime(s["date"])).dropna().sort_index()
        out[ccy] = s.reindex(days.union(s.index)).ffill().reindex(days)
    if out.isna().any().any():
        raise ValueError("policy rate missing")
    return out


def rebuild_table(pair: str, b15: bars.Bars, rates: pd.DataFrame, markup: float, triple: int) -> pd.DataFrame:
    """One row per New York session with bars: 17:00 New York rollover, swap days, long/short pips, ref_bid.
    The same steps as build_table in strategies/MW-patterns-forex/engine/swaps.py."""
    t = b15.t
    ny = pd.DatetimeIndex(pd.to_datetime(t, unit="ms", utc=True)).tz_convert(NY)
    sessions = pd.DatetimeIndex(np.unique((ny + pd.Timedelta(hours=7)).tz_localize(None).normalize()))
    r = (sessions + pd.Timedelta(hours=17)).tz_localize(NY).tz_convert("UTC").as_unit("ms").asi8
    idx = np.searchsorted(t + 15 * 60_000, r, side="right") - 1
    if (idx < 0).any():
        raise ValueError(f"{pair}: rollover before the first bar")
    ref_bid = b15.c[idx]
    ny_date = pd.DatetimeIndex(pd.to_datetime(r, unit="ms", utc=True)).tz_convert(NY).normalize().tz_localize(None)
    rb, rq = rates[pair[:3]].reindex(ny_date).to_numpy(), rates[pair[3:]].reindex(ny_date).to_numpy()
    n = np.where(sessions.dayofweek == triple, 3, 1)
    s_long = (rb - rq - markup) / 100 * n / 365
    s_short = (rq - rb - markup) / 100 * n / 365
    pip = bars.pip_size(pair)
    return pd.DataFrame({"time_ms": r, "session": sessions.strftime("%Y-%m-%d"), "days": n, "rate_base": rb,
                         "rate_quote": rq, "markup": markup, "long_pips": s_long * ref_bid / pip,
                         "short_pips": s_short * ref_bid / pip, "ref_bid": ref_bid})


def build_swaps() -> tuple[dict, dict]:
    """The rebuilt tables, and the check against the existing tables on the overlap 2013-07 .. 2014-08."""
    rates = policy_rates()
    tables, check = {}, {}
    for pair in (A, B):
        old = pd.read_parquet(swaps.table_path(pair))
        markup = float(old["markup"].iat[0])
        triple = int(pd.to_datetime(old["session"])[old["days"] == 3].dt.dayofweek.mode().iat[0])
        new = rebuild_table(pair, load_bars(pair, "15m"), rates, markup, triple)
        tables[pair] = new
        both = new.merge(old, on="time_ms", suffixes=("_new", "_old"))
        both = both[both["time_ms"] < new["time_ms"].iat[-1]]      # the last session of the files is cut short
        check[pair] = {"markup": markup, "triple_weekday": triple, "overlap_rollovers": len(both),
                       "max_abs_diff_long_pips": float((both["long_pips_new"] - both["long_pips_old"]).abs().max()),
                       "max_abs_diff_short_pips": float((both["short_pips_new"] - both["short_pips_old"]).abs().max()),
                       "days_equal": bool((both["days_new"] == both["days_old"]).all()),
                       "median_long_pips_2004_2014": float(new["long_pips"].median()),
                       "median_short_pips_2004_2014": float(new["short_pips"].median())}
    return tables, check


def leg_swaps(table: pd.DataFrame, pair: str, t: np.ndarray, start: int) -> swaps.LegSwaps:
    sw = swaps.Swaps.from_frame(table, pair)
    swaps.check_coverage(sw, start, end=int(t[-1]) - 1)            # the table runs to the files' last session
    return swaps.LegSwaps(sw.cum_long, sw.cum_short, sw.index(t).astype("int64"))


# --- 4. Runs -------------------------------------------------------------------------------------------

def run_tf(tf: str, tables: dict) -> tuple[dict, pd.DataFrame]:
    ba, bb = load_bars(A, tf), load_bars(B, tf)
    pf = join_legs(tf, ba, bb, A, B)
    x_f = indicators.of_frame(pf, indicators.BASE, "kalman")
    x_s = indicators.of_frame(pf, indicators.BASE, "ols")       # only for the hedge-ratio diagnostic
    start = int(pf.t[x_f.w.m])
    inp = core.Inputs.build(pf, x_f, leg_swaps(tables[A], A, pf.t, start), leg_swaps(tables[B], B, pf.t, start))
    res = core.simulate(inp, 2.0, core.TRACE, True, True)
    core.check_transitions(res.transitions)
    tr = res.trades
    layers = {"bid_ask_only": core.simulate(inp, 2.0, core.RULE, False, False).trades["net"],
              "bid_ask_commission": core.simulate(inp, 2.0, core.RULE, True, False).trades["net"],
              "all_costs": tr["net"]}
    conv_a = bars.conversion_on(A, pf.t, None)
    conv_b = bars.conversion_on(B, pf.t, bb)
    acc = account_mod.build(tr, pf, conv_a, conv_b)
    rd = controls.run_d(inp, res)
    boot = controls.bootstrap_p(tr["net"].to_numpy(), seed=SEED)
    years = tr.groupby(pd.to_datetime(tr["entry_t"], unit="ms").dt.year)["net"].sum()
    out = {"pair_frame_rows": len(pf), "first_bar": str(pd.Timestamp(pf.t[0], unit="ms", tz="UTC")),
           "last_bar": str(pd.Timestamp(pf.t[-1], unit="ms", tz="UTC")),
           "first_signal_bar": str(pd.Timestamp(start, unit="ms", tz="UTC")),
           "H": x_f.w.h, "M": x_f.w.m, "T_max": x_f.w.t_max, "trades": len(tr),
           "mean_bp": {k: BP * float(v.mean()) for k, v in layers.items()},
           "trades_per_layer": {k: len(v) for k, v in layers.items()},
           "gross_bp": BP * float(tr["gross"].mean()),
           "bootstrap_p": boot.p_value, "bootstrap_seed": SEED, "se_bp": BP * float(tr["net"].std(ddof=1) / np.sqrt(len(tr))),
           "yearly_net_bp_sum": {int(k): BP * float(v) for k, v in years.items()},
           "diagnostics": diagnostics.cell(pf, x_f, x_s, tr, "F", acc, res.lookahead, None, rd,
                                           run_r_error="not part of spec 9.1")}
    return out, tr


def verdict(r15: dict) -> str:
    n, mean, p = r15["trades"], r15["mean_bp"]["all_costs"], r15["bootstrap_p"]
    if n < 100:
        return "INSUFFICIENT"
    if mean <= 0:
        return "FAIL"
    return "CONFIRMED" if p < 0.05 else "NOT CONFIRMED"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"spec": {"path": "docs/arbitrage-kalman-spec.md", "sha256_at_run": sha256(SPEC)}}
    manifest["sources"] = convert()
    quality = gate()
    (OUT / "quality.json").write_text(json.dumps(quality, indent=1) + "\n")
    tables, check = build_swaps()
    (OUT / "swaps_check.json").write_text(json.dumps(check, indent=1) + "\n")
    for pair, tab in tables.items():
        tab.to_parquet(OUT / f"{pair}_swaps_2004_2014.parquet", index=False)
    results = {}
    for tf in ("15m", "1h", "4h"):
        results[tf], tr = run_tf(tf, tables)
        tr.to_parquet(OUT / f"trades_{tf}.parquet", index=False)
        m = results[tf]["mean_bp"]
        print(f"{tf}: {results[tf]['trades']} trades, net {m['all_costs']:+.2f} bp (bid/ask {m['bid_ask_only']:+.2f}, "
              f"+comm {m['bid_ask_commission']:+.2f}), p {results[tf]['bootstrap_p']:.4f}")
    v = verdict(results["15m"])
    summary = {"verdict_15m": v, "rule": "spec 9.1", "results": {k: {kk: vv for kk, vv in r.items() if kk != "diagnostics"}
                                                                   for k, r in results.items()}}
    no_swap = results["15m"]["mean_bp"]["bid_ask_commission"]
    summary["verdict_without_swaps"] = ("FAIL" if no_swap <= 0 else "positive") + f" ({no_swap:+.2f} bp)"
    (OUT / "verdict.json").write_text(json.dumps(summary, indent=1) + "\n")
    (OUT / "diagnostics.json").write_text(json.dumps({k: r["diagnostics"] for k, r in results.items()}, indent=1,
                                                     default=float) + "\n")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print("verdict (15m):", v)


if __name__ == "__main__":
    main()
