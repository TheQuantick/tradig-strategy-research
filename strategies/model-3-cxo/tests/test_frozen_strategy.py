"""The old strategy MwStudy3Native is frozen (2026-10-28, after TOM-17): all changes go to CxoNative.

PROVENANCE.md already hashes the files that are verbatim copies, but a file can leave that list when it is edited on
purpose. This list does not move: to change one of these files, change CxoNative instead.
"""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FROZEN = {
    "java/jforex/MwStudy3Native.java": "72ef912aa2446f44c97ceeb41cf5791fbab7cc975b7b44fcf1305eefa2e6b0ae",
    "java/jforex/MwStudy3Native.jfx": "d4c0520e30bc2dccfd4085bbd6abbeb32c4fbb0bd3da702b3e677035f882c22c",
    "java/jforex/MwStudy3Native.xml": "a27ace8403a3c4dba9abd3bf18743f5f5cb50353e9d0425ea353f30c28e35bb2",
    "java/tester/ref-native.sh": "d0a7a0ebdd39a2193de3d583cf89e502be4eed4ec0a0775988679130a335e142",
}


def test_old_strategy_files_are_frozen():
    changed = [f for f, sha in FROZEN.items() if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != sha]
    assert not changed, f"MwStudy3Native is frozen, make the change in CxoNative instead: {changed}"
