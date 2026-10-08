"""Build the study's 15-minute bars from the JForex 1-minute bid/ask export (task 3.1).

Input: one CSV per pair and side, as exported by JForex, named
`{PAIR}_1 Min_{Bid|Ask}_{from}_{to}.csv`, with columns
`Time (UTC),Open,High,Low,Close,Volume`. The export skips weekends and market
closures and keeps zero-volume minutes.

Output, under data/:
- bars/{PAIR}_15m.parquet: time_ms and {bid,ask}_{open,high,low,close,volume},
  one row per UTC 15-minute slot that has at least one minute (first open,
  max high, min low, last close, summed volume, each side separately);
- manifest.json: sha256 of every source CSV and every parquet file.

Summing JForex 1-minute candles reproduces its 15-minute history candles
exactly (run sheet, task 3.1). Filtering and aggregation to larger bars happen
later, in engine/bars.py.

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

from engine.bars import COLUMNS, sha256

PAIRS = ("EURUSD", "USDJPY", "GBPUSD", "EURGBP", "EURJPY", "AUDUSD", "NZDUSD", "AUDJPY", "NZDJPY", "USDCAD", "USDCHF")
NAME = re.compile(r"^(?P<pair>[A-Z]{6})_1 Min_(?P<side>Bid|Ask)_(?P<start>\d{4}\.\d{2}\.\d{2})_(?P<end>\d{4}\.\d{2}\.\d{2})\.csv$")
SLOT_MS = 15 * 60_000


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


def to_15m(side: pd.DataFrame, prefix: str) -> pd.DataFrame:
    key = side["time_ms"].to_numpy() - side["time_ms"].to_numpy() % SLOT_MS
    g = side.groupby(key, sort=True).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                         close=("close", "last"), volume=("volume", "sum"))
    return g.add_prefix(f"{prefix}_")


def build_pair(pair: str, bid_csv: Path, ask_csv: Path) -> pd.DataFrame:
    bid, ask = read_side(bid_csv), read_side(ask_csv)
    if not np.array_equal(bid["time_ms"].to_numpy(), ask["time_ms"].to_numpy()):
        raise ValueError(f"{pair}: bid and ask minutes differ")
    out = to_15m(bid, "bid").join(to_15m(ask, "ask"), how="inner")
    out.insert(0, "time_ms", out.index.astype("int64"))
    return out.reset_index(drop=True)[COLUMNS]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path, help="folder with the 22 JForex 1-minute CSVs")
    ap.add_argument("--data", type=Path, default=Path("data"))
    args = ap.parse_args(argv)

    found: dict[tuple[str, str], Path] = {}
    for p in sorted(args.source.glob("*.csv")):
        m = NAME.match(p.name)
        if m and m["pair"] in PAIRS:
            found[(m["pair"], m["side"])] = p
    missing = [(pr, s) for pr in PAIRS for s in ("Bid", "Ask") if (pr, s) not in found]
    if missing:
        raise SystemExit(f"missing source CSVs: {missing}")

    (args.data / "bars").mkdir(parents=True, exist_ok=True)
    manifest = {"created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "sources": {}, "files": {}}
    for pair in PAIRS:
        for s in ("Bid", "Ask"):
            p = found[(pair, s)]
            manifest["sources"][p.name] = {"sha256": sha256(p), "bytes": p.stat().st_size}
        df = build_pair(pair, found[(pair, "Bid")], found[(pair, "Ask")])
        out = args.data / "bars" / f"{pair}_15m.parquet"
        df.to_parquet(out, index=False)
        first = pd.Timestamp(int(df.time_ms.iloc[0]), unit="ms", tz="UTC")
        last = pd.Timestamp(int(df.time_ms.iloc[-1]), unit="ms", tz="UTC")
        manifest["files"][str(out.relative_to(args.data))] = {
            "sha256": sha256(out), "rows": len(df), "first_utc": first.isoformat(), "last_utc": last.isoformat(),
            "from": [found[(pair, "Bid")].name, found[(pair, "Ask")].name],
        }
        print(f"{pair}: {len(df)} bars {first} .. {last}")
    (args.data / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(f"manifest: {len(manifest['sources'])} sources, {len(manifest['files'])} files")


if __name__ == "__main__":
    main()
