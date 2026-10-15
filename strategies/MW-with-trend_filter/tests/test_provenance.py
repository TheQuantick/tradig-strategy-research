"""Every file copied verbatim from mw-s1-freeze must keep the sha256 recorded in engine/PROVENANCE.md (task 1.3)."""

import hashlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\| `(?P<file>[^`]+)` \| .* \| verbatim \| `(?P<sha>[0-9a-f]{64})` \|$")


def verbatim_rows(text: str) -> list[tuple[str, str]]:
    return [(m["file"], m["sha"]) for line in text.splitlines() if (m := ROW.match(line))]


ROWS = verbatim_rows((ROOT / "engine" / "PROVENANCE.md").read_text())


def check(root: Path, rows) -> list[str]:
    """Files whose content no longer matches the recorded hash (missing files count as changed)."""
    bad = []
    for f, sha in rows:
        p = root / f
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            bad.append(f)
    return bad


def test_provenance_lists_the_copied_files():
    files = {f for f, _ in ROWS}
    assert {"engine/swings.py", "engine/setups.py", "engine/costs.py"} <= files
    vectors = {f"tests/vectors/{p.name}" for p in (ROOT / "tests" / "vectors").iterdir()}
    assert vectors <= files


@pytest.mark.parametrize("f,sha", [r for r in ROWS if not r[0].startswith("data/")], ids=lambda x: x if "/" in x else "")
def test_verbatim_file_unchanged(f, sha):
    assert check(ROOT, [(f, sha)]) == []


def test_swap_tables_unchanged():
    rows = [r for r in ROWS if r[0].startswith("data/")]
    if not all((ROOT / f).exists() for f, _ in rows):
        pytest.skip("swap tables are gitignored and not present in this checkout")
    assert check(ROOT, rows) == []


def test_one_byte_change_is_caught(tmp_path):
    f, sha = next(r for r in ROWS if r[0] == "engine/swings.py")
    copy = tmp_path / f
    copy.parent.mkdir(parents=True)
    data = bytearray((ROOT / f).read_bytes())
    copy.write_bytes(bytes(data))
    assert check(tmp_path, [(f, sha)]) == []
    data[0] ^= 1
    copy.write_bytes(bytes(data))
    assert check(tmp_path, [(f, sha)]) == [f]
