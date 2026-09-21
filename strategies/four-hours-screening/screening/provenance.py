"""Chain of custody for the bars this study reads.

Emitted as a committed artifact so that a future re-pull or correction of the source
data is detectable, and so the study's one un-versioned input stops being un-versioned.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import pandas as pd

from . import config as cfg, dataio

SERIES = [(i, tf, s) for i in cfg.ALL_INSTRUMENTS
          for tf, s in [("4H", "Ask"), ("4H", "Bid"), ("1H", "Ask"), ("1H", "Bid")]] + \
         [(i, "5m", s) for i in cfg.DISCOVERY_INSTRUMENTS for s in ("Ask", "Bid")]


def _sha256(path, chunk=1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def build() -> dict:
    gate = json.load(open(cfg.QUALITY_DIR / "quality_report.json"))
    sq = pd.read_csv(cfg.QUALITY_DIR / "series_quality.csv")

    files, checks = [], []
    for inst, tf, side in SERIES:
        p = dataio.interim_path(inst, tf, side)
        bars = dataio.load_bars(inst, tf, side)
        row = sq[(sq.instrument == inst) & (sq.timeframe == tf)
                 & (sq.side == side.lower())]
        files.append({
            "instrument": inst, "timeframe": tf, "side": side,
            "path": str(p.relative_to(cfg.REPO_ROOT)),
            "sha256": _sha256(p), "bars": len(bars),
            "first_bar": str(bars["timestamp"].iloc[0]),
            "last_bar": str(bars["timestamp"].iloc[-1]),
            "gate_passed": bool(row.passed.iloc[0]) if len(row) else None,
            "gate_ohlc_defects_excluded":
                int(row.known_ohlc_defect_excluded_count.iloc[0]) if len(row) else None,
            "gate_negative_spreads_excluded":
                int(row.known_negative_spread_excluded_count.iloc[0]) if len(row) else None,
        })
        if tf in ("4H", "5m"):
            checks.append(dataio.verify_against_raw(inst, tf, side))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": {
            "layer": str(cfg.INTERIM_DIR.relative_to(cfg.REPO_ROOT)),
            "upstream_quality_gate": {
                "report": str((cfg.QUALITY_DIR / "quality_report.json")
                              .relative_to(cfg.REPO_ROOT)),
                "config_hash": gate["config_hash"],
                "generated_at": gate["generated_at"],
                "overall_passed": gate["overall_passed"],
            },
            "originator_asserted_origin": (
                "Dukascopy historical data export tool, downloaded manually as CSV "
                "(bb-breakout-standard/docs/bollinger-squeeze-breakout-fx-spec.md, "
                "Section 7). NOT independently verified by this study -- recorded as "
                "an assertion, not a checked fact."
            ),
        },
        "raw_cross_check": {
            "all_identical": all(c["identical"] for c in checks),
            "series_checked": len(checks),
            "detail": checks,
        },
        "files": files,
    }


def main() -> None:
    man = build()
    out = cfg.OUT_DIR / "quality" / "provenance_manifest.json"
    json.dump(man, open(out, "w"), indent=2)
    pd.DataFrame(man["files"]).to_csv(
        cfg.OUT_DIR / "quality" / "provenance_files.csv", index=False)
    print(f"source layer      : {man['source']['layer']}")
    g = man["source"]["upstream_quality_gate"]
    print(f"upstream gate     : config {g['config_hash'][:16]}…  passed={g['overall_passed']}")
    print(f"series pinned     : {len(man['files'])}")
    print(f"raw cross-check   : {man['raw_cross_check']['series_checked']} series, "
          f"all identical = {man['raw_cross_check']['all_identical']}")
    print(f"written           : {out.relative_to(cfg.REPO_ROOT)}")


if __name__ == "__main__":
    main()
