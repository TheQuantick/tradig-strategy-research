"""Swap tables for pairs the earlier FX studies did not cover (spec Section 6).

Uses the M/W study's method unchanged (strategies/MW-patterns-forex/engine/swaps.py,
imported read-only): BIS policy-rate differential minus a per-pair markup, with the
markup and the triple-swap weekday read from this folder's JForex swap probe.
The 15-minute bars that give ref_bid come from data/raw instead of the M/W export.

Run from the repository root:
    uv run python strategies/donchian-breakout-turtles/tools/build_swaps.py GBPJPY
    uv run python strategies/donchian-breakout-turtles/tools/build_swaps.py --check EURJPY

--check rebuilds a pair that already has a table, with its existing probe, and
compares it with that table (the data/raw bars must give the same swaps).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[3]
HERE = REPO / "strategies" / "donchian-breakout-turtles"
MW = REPO / "strategies" / "MW-patterns-forex"
sys.path.insert(0, str(MW))
from engine.bars import filter_15m  # noqa: E402
from engine.swaps import policy_rates, read_probe, build_table  # noqa: E402

RAW = REPO / "data" / "raw"
RATES_ZIP = MW / "data" / "rates" / "WS_CBPOL_csv_flat.zip"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raw_15m(pair: str) -> pd.DataFrame:
    """data/raw 15-minute bid and ask bars in the M/W engine's column layout."""
    sides = {}
    for side in ("Bid", "Ask"):
        (path,) = RAW.glob(f"{pair}_15 Mins_{side}_*.parquet")
        d = pd.read_parquet(path)
        d = d.rename(columns={c: f"{side.lower()}_{c}" for c in ("open", "high", "low", "close", "volume")})
        d["time_ms"] = d.pop("timestamp").astype("datetime64[ms, UTC]").astype("int64")
        sides[side] = d
    df = sides["Bid"].merge(sides["Ask"], on="time_ms", how="inner", validate="one_to_one")
    if len(df) != len(sides["Bid"]) or len(df) != len(sides["Ask"]):
        raise ValueError(f"{pair}: bid and ask 15-minute timestamps differ")
    return df.sort_values("time_ms").reset_index(drop=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pairs", nargs="+")
    ap.add_argument("--check", action="store_true", help="compare with the existing M/W table instead of writing")
    args = ap.parse_args(argv)
    rates = policy_rates(RATES_ZIP)
    out_dir = HERE / "data" / "swaps"
    manifest_path = out_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"files": {}, "swap_probe": {}}
    for pair in args.pairs:
        probe_dir = (MW if args.check else HERE) / "data" / "swaps" / "probe"
        probe = read_probe(pair, probe_dir)
        table = build_table(pair, filter_15m(raw_15m(pair)), rates, probe)
        if args.check:
            ref = pd.read_parquet(MW / "data" / "swaps" / f"{pair}_swaps.parquet")
            m = ref.merge(table, on="time_ms", suffixes=("_ref", "_new"))
            dl = (m.long_pips_ref - m.long_pips_new).abs()
            ds = (m.short_pips_ref - m.short_pips_new).abs()
            print(f"{pair} check: {len(m)} common rollovers of {len(ref)} (ref) / {len(table)} (new); "
                  f"days equal {np.mean(m.days_ref == m.days_new):.4f}; "
                  f"max |diff| long {dl.max():.4f} pips, short {ds.max():.4f} pips")
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{pair}_swaps.parquet"
        table.to_parquet(path, index=False)
        csv_path = out_dir / f"{pair}_swaps.csv"  # the same table for the JForex reference
        table.to_csv(csv_path, index=False, float_format="%.17g")
        for f in (path, csv_path):
            manifest["files"][str(f.relative_to(HERE))] = {"sha256": sha256(f), "rows": len(table)}
        for side in ("LONG", "SHORT"):
            f = probe_dir / pair / f"{pair}_{side}_swaps.csv"
            manifest["files"][str(f.relative_to(HERE))] = {"sha256": sha256(f)}
        manifest["files"][str(RATES_ZIP.relative_to(REPO))] = {"sha256": sha256(RATES_ZIP)}
        manifest["swap_probe"][pair] = probe.__dict__ | {"rollover_utc_times": list(probe.rollover_utc_times)}
        print(f"{pair}: markup {probe.markup_pct:.3f}%/yr, triple on weekday {probe.triple_weekday}, "
              f"probe times {probe.rollover_utc_times}, {len(table)} rollovers "
              f"{table.session.iloc[0]} .. {table.session.iloc[-1]}")
    if not args.check:
        manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
