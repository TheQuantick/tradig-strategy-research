"""Loads the frozen, pre-registered parameter set and hashes it.

Every module downstream reads strategy constants from the `FrozenParams`
object this returns; none may hold a numeric literal that belongs in
`config/frozen_params.yaml`. The SHA-256 computed here at run start travels
into every output artefact, Parquet file's metadata and figure caption — a
chart whose hash does not match the configuration on disk is stale.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping

import yaml

from strategy.paths import Paths


@dataclass(frozen=True)
class FrozenParams:
    meta: Mapping[str, Any]
    calendar: str
    universe: Mapping[str, Any]
    indicators: Mapping[str, Any]
    execution: Mapping[str, Any]
    portfolio: Mapping[str, Any]
    costs: Mapping[str, Any]
    data_quality: Mapping[str, Any]
    metrics: Mapping[str, Any]
    config_hash: str


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(v) for key, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def load(paths: Paths) -> FrozenParams:
    raw_bytes = paths.frozen_params.read_bytes()
    config_hash = hashlib.sha256(raw_bytes).hexdigest()
    raw = yaml.safe_load(raw_bytes)

    return FrozenParams(
        meta=_freeze(raw["meta"]),
        calendar=raw["calendar"],
        universe=_freeze(raw["universe"]),
        indicators=_freeze(raw["indicators"]),
        execution=_freeze(raw["execution"]),
        portfolio=_freeze(raw["portfolio"]),
        costs=_freeze(raw["costs"]),
        data_quality=_freeze(raw["data_quality"]),
        metrics=_freeze(raw["metrics"]),
        config_hash=config_hash,
    )
