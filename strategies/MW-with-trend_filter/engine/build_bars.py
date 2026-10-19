"""Convert the JForex 15-minute bid/ask export into the study's bar files (task 2.1).

Adapted from mw-s1-freeze engine/build_bars.py (see PROVENANCE.md).

Input: one CSV per pair and side, as exported by JForex, named
`{PAIR}_15 Mins_{Bid|Ask}_{from}_{to}.csv`, with columns `Time (UTC),Open,High,Low,Close,Volume`
(study 1's export; other files in the folder are ignored).

Output, under data/:
- bars/{PAIR}_15m.parquet: JForex's 15m candles, unchanged (zero-volume bars kept; they are dropped at load);
- bars/{PAIR}_1h.parquet, bars/{PAIR}_4h.parquet: aggregated from the valid 15m candles on UTC boundaries
  (engine.bars.aggregate_utc), the way the JForex feed builds its own 1h and 4h candles;
- manifest.json: sha256 of every source CSV, bar file and swap file. Aggregation checks recorded by
  engine/check_aggregation.py are kept.

Run: uv run python -m engine.build_bars /media/mchiuminatto/sdisk/dukascopy
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from engine.bars import BAR_MS, COLUMNS, PAIRS, TIMEFRAMES, aggregate_utc, sha256

NAME = re.compile(r"^(?P<pair>[A-Z]{6})_15 Mins_(?P<side>Bid|Ask)_(?P<start>\d{4}\.\d{2}\.\d{2})_(?P<end>\d{4}\.\d{2}\.\d{2})\.csv$")
AGGREGATION = "1h and 4h from valid 15m candles (bid and ask volume > 0), UTC boundaries; see engine.bars.aggregate_utc"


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


def build_15m(pair: str, bid_csv: Path, ask_csv: Path) -> pd.DataFrame:
    bid, ask = read_side(bid_csv), read_side(ask_csv)
    if not np.array_equal(bid["time_ms"].to_numpy(), ask["time_ms"].to_numpy()):
        raise ValueError(f"{pair}: bid and ask bar times differ")
    if (bid["time_ms"].to_numpy() % BAR_MS["15m"]).any():
        raise ValueError(f"{pair}: bar times not on the 15-minute grid")
    out = pd.DataFrame({"time_ms": bid["time_ms"].to_numpy()})
    for side, d in (("bid", bid), ("ask", ask)):
        for k in ("open", "high", "low", "close", "volume"):
            out[f"{side}_{k}"] = d[k].to_numpy()
    return out[COLUMNS]


def find_sources(folder: Path) -> dict[tuple[str, str], Path]:
    found = {}
    for p in sorted(folder.glob("*.csv")):
        m = NAME.match(p.name)
        if m and m["pair"] in PAIRS:
            found[(m["pair"], m["side"])] = p
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path, help="folder with the 22 JForex 15-minute CSVs")
    ap.add_argument("--data", type=Path, default=Path("data"))
    args = ap.parse_args(argv)

    found = find_sources(args.source)
    missing = [(p, s) for p in PAIRS for s in ("Bid", "Ask") if (p, s) not in found]
    if missing:
        raise SystemExit(f"missing source CSVs: {missing}")

    (args.data / "bars").mkdir(parents=True, exist_ok=True)
    manifest_path = args.data / "manifest.json"
    old = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    manifest = {"created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "aggregation": AGGREGATION,
                "sources": {}, "files": {k: v for k, v in old.get("files", {}).items() if k.startswith("swaps/")},
                "aggregation_checks": old.get("aggregation_checks", {})}
    for pair in PAIRS:
        for s in ("Bid", "Ask"):
            p = found[(pair, s)]
            manifest["sources"][p.name] = {"sha256": sha256(p), "bytes": p.stat().st_size}
        df15 = build_15m(pair, found[(pair, "Bid")], found[(pair, "Ask")])
        for tf in TIMEFRAMES:
            df = df15 if tf == "15m" else aggregate_utc(df15, tf)
            out = args.data / "bars" / f"{pair}_{tf}.parquet"
            df.to_parquet(out, index=False)
            first = pd.Timestamp(int(df.time_ms.iloc[0]), unit="ms", tz="UTC")
            last = pd.Timestamp(int(df.time_ms.iloc[-1]), unit="ms", tz="UTC")
            manifest["files"][f"bars/{pair}_{tf}.parquet"] = {
                "sha256": sha256(out), "rows": len(df), "first_utc": first.isoformat(), "last_utc": last.isoformat(),
                "from": [found[(pair, "Bid")].name, found[(pair, "Ask")].name]}
            print(f"{pair} {tf}: {len(df)} bars {first} .. {last}")
    for p in sorted((args.data / "swaps").glob("*_swaps.parquet")):
        manifest["files"][f"swaps/{p.name}"] = {"sha256": sha256(p)}
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"manifest: {len(manifest['sources'])} sources, {len(manifest['files'])} files")


if __name__ == "__main__":
    main()
