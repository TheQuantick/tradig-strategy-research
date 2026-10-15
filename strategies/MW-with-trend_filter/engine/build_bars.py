"""Convert the JForex per-timeframe bid/ask export into the study's bar files (task 2.2).

Adapted from mw-s1-freeze engine/build_bars.py (see PROVENANCE.md).

Input: one CSV per pair, timeframe and side, as exported by JForex, named
`{PAIR}_{15 Mins|Hourly|4 Hours}_{Bid|Ask}_{from}_{to}.csv`, with columns
`Time (UTC),Open,High,Low,Close,Volume`.

Output, under data/:
- bars/{PAIR}_{15m|1h|4h}.parquet: time_ms and {bid,ask}_{open,high,low,close,volume};
- manifest.json: sha256 of every source CSV and every bar and swap file, plus the
  JForex daily-candle offset setting used for the export.

Run: uv run python -m engine.build_bars <csv folder> --daily-offset "<JForex setting>"
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import BAR_MS, COLUMNS, PAIRS, TIMEFRAMES, sha256

TF_NAMES = {"15 Mins": "15m", "Hourly": "1h", "1 Hour": "1h", "4 Hours": "4h"}
NAME = re.compile(r"^(?P<pair>[A-Z]{6})_(?P<tf>15 Mins|Hourly|1 Hour|4 Hours)_(?P<side>Bid|Ask)_"
                  r"(?P<start>\d{4}\.\d{2}\.\d{2})_(?P<end>\d{4}\.\d{2}\.\d{2})\.csv$")


def read_side(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path)
    d.columns = [c.strip() for c in d.columns]
    if list(d.columns) != ["Time (UTC)", "Open", "High", "Low", "Close", "Volume"]:
        raise ValueError(f"{path}: unexpected columns {list(d.columns)}")
    t = pd.to_datetime(d["Time (UTC)"], format="%Y.%m.%d %H:%M:%S").dt.tz_localize("UTC")
    out = pd.DataFrame({"time_ms": t.dt.as_unit("ms").astype("int64")})
    for c in ("Open", "High", "Low", "Close", "Volume"):
        out[c.lower()] = d[c].astype(float)
    if not (out["time_ms"].is_monotonic_increasing and out["time_ms"].is_unique):
        raise ValueError(f"{path}: times not strictly increasing")
    return out


def build(pair: str, timeframe: str, bid_csv: Path, ask_csv: Path) -> pd.DataFrame:
    bid, ask = read_side(bid_csv), read_side(ask_csv)
    if not np.array_equal(bid["time_ms"].to_numpy(), ask["time_ms"].to_numpy()):
        raise ValueError(f"{pair} {timeframe}: bid and ask bar times differ")
    if timeframe != "4h" and (bid["time_ms"].to_numpy() % BAR_MS[timeframe]).any():
        raise ValueError(f"{pair} {timeframe}: bar times not on the {timeframe} grid")
    out = pd.DataFrame({"time_ms": bid["time_ms"].to_numpy()})
    for side, d in (("bid", bid), ("ask", ask)):
        for k in ("open", "high", "low", "close", "volume"):
            out[f"{side}_{k}"] = d[k].to_numpy()
    return out[COLUMNS]


def find_sources(folder: Path) -> dict[tuple[str, str, str], Path]:
    found = {}
    for p in sorted(folder.glob("*.csv")):
        m = NAME.match(p.name)
        if m and m["pair"] in PAIRS:
            found[(m["pair"], TF_NAMES[m["tf"]], m["side"])] = p
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path, help="folder with the 66 JForex CSVs (11 pairs x 3 timeframes x 2 sides)")
    ap.add_argument("--data", type=Path, default=Path("data"))
    ap.add_argument("--daily-offset", required=True, help="JForex daily-candle offset setting used for the export")
    args = ap.parse_args(argv)

    found = find_sources(args.source)
    missing = [(p, tf, s) for p in PAIRS for tf in TIMEFRAMES for s in ("Bid", "Ask") if (p, tf, s) not in found]
    if missing:
        raise SystemExit(f"missing source CSVs: {missing}")

    (args.data / "bars").mkdir(parents=True, exist_ok=True)
    manifest_path = args.data / "manifest.json"
    old = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    manifest = {"created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "jforex_daily_offset": args.daily_offset, "sources": {},
                "files": {k: v for k, v in old.get("files", {}).items() if k.startswith("swaps/")}}
    for pair in PAIRS:
        for tf in TIMEFRAMES:
            for s in ("Bid", "Ask"):
                p = found[(pair, tf, s)]
                manifest["sources"][p.name] = {"sha256": sha256(p), "bytes": p.stat().st_size}
            df = build(pair, tf, found[(pair, tf, "Bid")], found[(pair, tf, "Ask")])
            out = args.data / "bars" / f"{pair}_{tf}.parquet"
            df.to_parquet(out, index=False)
            first = pd.Timestamp(int(df.time_ms.iloc[0]), unit="ms", tz="UTC")
            last = pd.Timestamp(int(df.time_ms.iloc[-1]), unit="ms", tz="UTC")
            manifest["files"][f"bars/{pair}_{tf}.parquet"] = {
                "sha256": sha256(out), "rows": len(df), "first_utc": first.isoformat(), "last_utc": last.isoformat(),
                "from": [found[(pair, tf, "Bid")].name, found[(pair, tf, "Ask")].name]}
            print(f"{pair} {tf}: {len(df)} bars {first} .. {last}")
    for p in sorted((args.data / "swaps").glob("*_swaps.parquet")):
        manifest["files"][f"swaps/{p.name}"] = {"sha256": sha256(p)}
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"manifest: {len(manifest['sources'])} sources, {len(manifest['files'])} files")


if __name__ == "__main__":
    main()
