"""Compare the MW_EVENT and CXO_EVENT lines of two JForex tester logs, field by field.

    uv run python tools/compare_events.py LOG_A LOG_B

Prints the number of events in each log and every event that differs. Exit code 0 if the two logs hold the same events
in the same order, 1 otherwise.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


PREFIXES = ("MW_EVENT ", "CXO_EVENT ")


def events(path: Path) -> list[dict]:
    found = []
    for line in path.read_text().splitlines():
        for prefix in PREFIXES:
            if prefix in line:
                found.append(json.loads(line.split(prefix, 1)[1]))
                break
    return found


def without_label(event: dict) -> dict:
    """The order label differs between the old and the new strategy (mwst3n_1, cxost3n_1), so it is not compared."""
    return {k: v for k, v in event.items() if k != "label"}


def main(a: Path, b: Path) -> int:
    ea, eb = events(a), events(b)
    print(f"{a.name}: {len(ea)} events, {sum(e['ev'] == 'trade' for e in ea)} trades")
    print(f"{b.name}: {len(eb)} events, {sum(e['ev'] == 'trade' for e in eb)} trades")
    diffs = 0
    for i, (x, y) in enumerate(zip(ea, eb)):
        x, y = without_label(x), without_label(y)
        if x != y:
            diffs += 1
            print(f"event {i} differs: {[(k, x.get(k), y.get(k)) for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)]}")
    if len(ea) != len(eb):
        print("different number of events")
        return 1
    print("identical" if not diffs else f"{diffs} events differ")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
