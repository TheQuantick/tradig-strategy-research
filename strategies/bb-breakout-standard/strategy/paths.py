"""Resolves every path the pipeline reads or writes from a single PROJECT_ROOT.

This is the only module that knows directory names. No other module may build
a path by concatenating a hard-coded segment, and no absolute path may appear
anywhere outside this module and `config/frozen_params.yaml`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Paths:
    root: Path
    config_dir: Path
    frozen_params: Path
    data_raw: Path
    data_interim: Path
    notebooks: Path
    docs: Path
    specification: Path
    escalation_register: Path
    known_ohlc_defects: Path
    known_negative_spread_exceptions: Path
    tests: Path
    outputs: Path
    outputs_quality: Path
    outputs_trades: Path
    outputs_metrics: Path
    outputs_figures: Path
    outputs_tearsheets: Path


def resolve(root: Path) -> Paths:
    root = Path(root).resolve()
    config_dir = root / "config"
    data = root / "data"
    outputs = root / "outputs"

    # Raw market data is shared across every strategy in the monorepo, so it
    # lives once under `<repo_root>/data/raw/` instead of being duplicated per
    # strategy. `root` is `<repo_root>/strategies/<name>`, so the repo root is
    # two levels up.
    repo_root = root.parent.parent
    data_raw = repo_root / "data" / "raw"

    return Paths(
        root=root,
        config_dir=config_dir,
        frozen_params=config_dir / "frozen_params.yaml",
        data_raw=data_raw,
        data_interim=data / "interim",
        notebooks=root / "notebooks",
        docs=root / "docs",
        specification=root / "docs" / "bollinger-squeeze-breakout-fx-spec.md",
        escalation_register=(
            root / "openspec" / "changes" / "implement-bb-breakout-standard" / "escalation-register.md"
        ),
        known_ohlc_defects=root / "docs" / "raw-data-ohlc-defects.csv",
        known_negative_spread_exceptions=root / "docs" / "raw-data-negative-spread-exceptions.csv",
        tests=root / "tests",
        outputs=outputs,
        outputs_quality=outputs / "quality",
        outputs_trades=outputs / "trades",
        outputs_metrics=outputs / "metrics",
        outputs_figures=outputs / "figures",
        outputs_tearsheets=outputs / "tearsheets",
    )
