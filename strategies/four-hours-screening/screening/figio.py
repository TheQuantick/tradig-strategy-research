"""Figure provenance: every chart carries the hash of the frozen parameter set.

A chart produced by a configuration that no longer exists is otherwise undetectable
once it is pasted into a slide.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache

from . import config as cfg


@lru_cache(maxsize=1)
def config_hash() -> str:
    """SHA-256 of `config.py` -- this study's frozen parameter set."""
    return hashlib.sha256((cfg.STUDY_ROOT / "screening" / "config.py").read_bytes()).hexdigest()


def stamp(fig, note: str = "") -> None:
    txt = f"4H screening · config {config_hash()[:12]}"
    if note:
        txt += f" · {note}"
    fig.text(0.995, 0.004, txt, ha="right", va="bottom", fontsize=5.5, color="0.55")


def save(fig, path, note: str = "") -> None:
    stamp(fig, note)
    fig.savefig(path)
