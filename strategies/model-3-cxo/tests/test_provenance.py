"""Every file PROVENANCE.md lists as verbatim must still match its sha256."""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\| `(?P<file>[^`]+)` \| `[^`]+` \| `(?P<sha>[0-9a-f]{64})` \|$")


def test_verbatim_files_unchanged():
    rows = [m for m in map(ROW.match, (ROOT / "PROVENANCE.md").read_text().splitlines()) if m]
    assert rows
    bad = [m["file"] for m in rows if hashlib.sha256((ROOT / m["file"]).read_bytes()).hexdigest() != m["sha"]]
    assert not bad, f"edited since the copy: {bad}"
