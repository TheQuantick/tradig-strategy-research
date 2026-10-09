"""Swap table from policy rates (spec market-data, "Swap table from policy rates"; task 3.3).

The JForex tester applies current swap rates to every year (run sheet 2.3), so
swaps are rebuilt:
- rates: BIS central-bank policy rates (WS_CBPOL, daily), carried forward over
  days without a value; JPY filled for the BoJ's no-policy-rate period;
- markup: per pair, m = -(L + S) / 2 from the tester's adjustments recorded by
  the swap probe (per day of swap, annualised as pips x pip / price x 365);
- schedule: one rollover per trading session, at 17:00 New York for every pair
  (the tester rolls the NZD pairs at 17:00 New York too, so the directive's
  19:00/18:00 GMT is not used); 3 swap days on the pair's triple weekday from the probe, 1 otherwise;
- adjustment: s_long = (r_base - r_quote - m) / 100 x n / 365,
  s_short = (r_quote - r_base - m) / 100 x n / 365, stored in pips with ref_bid,
  the bid close of the last 15-minute bar before the rollover.

Run: uv run python -m engine.swaps        (all eleven pairs -> data/swaps/{PAIR}_swaps.parquet and .csv)
"""

from __future__ import annotations

import argparse
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import NY, filter_15m, load_15m, sha256
from engine.build_bars import PAIRS

RATES_ZIP = Path("data/rates/WS_CBPOL_csv_flat.zip")
BIS_AREA = {"USD": "US", "JPY": "JP", "EUR": "XM", "GBP": "GB", "AUD": "AU", "NZD": "NZ", "CAD": "CA", "CHF": "CH"}
# BIS reports no BoJ policy rate from 2013-04-04 to 2016-09-20 (decision of 2026-10-08, run sheet).
JPY_FILL = (("2013-04-04", "2016-02-15", 0.05), ("2016-02-16", "2016-09-20", -0.10))
SLOT_MS = 15 * 60_000
DAY_MS = 86_400_000


def pip_size(pair: str) -> float:
    return 0.01 if pair.endswith("JPY") else 0.0001


def policy_rates(zip_path: Path = RATES_ZIP, start="2013-01-01", end="2026-12-31") -> pd.DataFrame:
    """Daily policy rates in per cent, one column per currency, every calendar day, carried forward."""
    with zipfile.ZipFile(zip_path) as z:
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
    for a, b, v in JPY_FILL:
        out.loc[a:b, "JPY"] = v
    if out.loc["2013-06-01":].isna().any().any():
        missing = out.loc["2013-06-01":].isna().sum()
        raise ValueError(f"policy rates missing after 2013-06-01: {missing[missing > 0].to_dict()}")
    return out


@dataclass(frozen=True)
class ProbeResult:
    pair: str
    markup_pct: float          # per side, per cent per year
    triple_weekday: int        # New York session weekday (0 = Monday) of the triple rollover
    long_pct: float
    short_pct: float
    rollovers: int
    rollover_utc_times: tuple  # distinct HH:MM UTC of the observed rollovers (minute after the change)


def session_date(t_ms) -> pd.DatetimeIndex:
    """New York trading-session date (sessions run 17:00 to 17:00) of instants; an instant at 17:00 ends its session."""
    ny = pd.DatetimeIndex(pd.to_datetime(np.asarray(t_ms, dtype="int64") - 1, unit="ms", utc=True)).tz_convert(NY)
    return (ny + pd.Timedelta(hours=7)).normalize().tz_localize(None)


def read_probe(pair: str, probe_dir: Path = Path("data/swaps/probe")) -> ProbeResult:
    """Markup and triple weekday from the long and short probe runs."""
    sides = {}
    for side in ("LONG", "SHORT"):
        d = pd.read_csv(probe_dir / pair / f"{pair}_{side}_swaps.csv")
        if len(d) < 3:
            raise ValueError(f"{pair} {side}: only {len(d)} rollovers in the probe")
        sides[side] = d
    l, s = sides["LONG"], sides["SHORT"]
    if not np.array_equal(l["time_ms"], s["time_ms"]):
        raise ValueError(f"{pair}: long and short rollover times differ")
    ratio = (l["adj_pips"] / l["adj_pips"].median()).round()
    if not set(ratio.unique()) <= {1.0, 3.0} or (ratio == 3).sum() == 0:
        raise ValueError(f"{pair}: unexpected swap-day multiples {sorted(ratio.unique())}")
    wd = session_date(l["time_ms"] - 60_000).dayofweek  # the probe stamps the minute after the change
    triple = set(wd[ratio.to_numpy() == 3])
    if len(triple) != 1 or set(wd[ratio.to_numpy() == 1]) & triple:
        raise ValueError(f"{pair}: triple rollovers not on one weekday: {sorted(triple)}")
    pip = pip_size(pair)
    days = ratio.to_numpy()
    price = l["open_before"].to_numpy()
    long_pct = float(np.mean(l["adj_pips"].to_numpy() / days * pip / price * 365 * 100))
    short_pct = float(np.mean(s["adj_pips"].to_numpy() / days * pip / price * 365 * 100))
    times = tuple(sorted(set(pd.to_datetime(l["time_ms"], unit="ms", utc=True).dt.strftime("%H:%M"))))
    return ProbeResult(pair, -(long_pct + short_pct) / 2, int(next(iter(triple))), long_pct, short_pct, len(l), times)


def rollover_times(pair: str, sessions: pd.DatetimeIndex) -> np.ndarray:
    """UTC ms of each session's rollover: 17:00 New York for every pair, NZD pairs included, as the JForex
    tester applies it (probe, run sheet 3.3; decision of 2026-10-08)."""
    local = (sessions + pd.Timedelta(hours=17)).tz_localize(NY)
    return local.tz_convert("UTC").as_unit("ms").asi8


def build_table(pair: str, bars15: pd.DataFrame, rates: pd.DataFrame, probe: ProbeResult) -> pd.DataFrame:
    """One row per trading session with bars: rollover time, swap days, long/short pips, ref_bid."""
    t = bars15["time_ms"].to_numpy(dtype="int64")
    # sessions of the bars: a bar opening at 17:00 New York starts the next session (not session_date,
    # which is for instants such as rollovers)
    ny = pd.DatetimeIndex(pd.to_datetime(t, unit="ms", utc=True)).tz_convert(NY)
    sessions = pd.DatetimeIndex(np.unique((ny + pd.Timedelta(hours=7)).tz_localize(None).normalize()))
    r = rollover_times(pair, sessions)
    # ref_bid: bid close of the last 15-minute bar that ends at or before the rollover
    idx = np.searchsorted(t + SLOT_MS, r, side="right") - 1
    if (idx < 0).any():
        raise ValueError(f"{pair}: rollover before the first bar")
    ref_bid = bars15["bid_close"].to_numpy()[idx]
    ny_date = pd.DatetimeIndex(pd.to_datetime(r, unit="ms", utc=True)).tz_convert(NY).normalize().tz_localize(None)
    base, quote = pair[:3], pair[3:]
    rb = rates[base].reindex(ny_date).to_numpy()
    rq = rates[quote].reindex(ny_date).to_numpy()
    if np.isnan(rb).any() or np.isnan(rq).any():
        raise ValueError(f"{pair}: policy rate missing on a rollover date")
    n = np.where(sessions.dayofweek == probe.triple_weekday, 3, 1)
    s_long = (rb - rq - probe.markup_pct) / 100 * n / 365
    s_short = (rq - rb - probe.markup_pct) / 100 * n / 365
    pip = pip_size(pair)
    return pd.DataFrame({
        "time_ms": r, "session": sessions.strftime("%Y-%m-%d"), "days": n,
        "rate_base": rb, "rate_quote": rq, "markup": probe.markup_pct,
        "long_pips": s_long * ref_bid / pip, "short_pips": s_short * ref_bid / pip, "ref_bid": ref_bid,
    })


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the swap tables from policy rates and the probe")
    ap.add_argument("pairs", nargs="*", default=list(PAIRS))
    ap.add_argument("--data", type=Path, default=Path("data"))
    args = ap.parse_args(argv)
    rates = policy_rates(args.data / "rates" / RATES_ZIP.name)
    out_dir = args.data / "swaps"
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.data / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    rz = args.data / "rates" / RATES_ZIP.name
    manifest["files"][str(rz.relative_to(args.data))] = {"sha256": sha256(rz), "bytes": rz.stat().st_size}
    probes = {}
    for pair in args.pairs:
        probe = read_probe(pair, args.data / "swaps" / "probe")
        table = build_table(pair, filter_15m(load_15m(pair, args.data)), rates, probe)
        path = out_dir / f"{pair}_swaps.parquet"
        table.to_parquet(path, index=False)
        csv_path = out_dir / f"{pair}_swaps.csv"  # the same table for the Java reference
        table.to_csv(csv_path, index=False, float_format="%.17g")
        for f in (path, csv_path):
            manifest["files"][str(f.relative_to(args.data))] = {"sha256": sha256(f), "rows": len(table)}
        probes[pair] = probe.__dict__ | {"rollover_utc_times": list(probe.rollover_utc_times)}
        print(f"{pair}: markup {probe.markup_pct:.3f}%/yr, triple on weekday {probe.triple_weekday}, "
              f"probe times {probe.rollover_utc_times}, {len(table)} rollovers")
    manifest["swap_probe"] = probes
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")


if __name__ == "__main__":
    main()
