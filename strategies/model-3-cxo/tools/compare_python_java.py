"""Set the Python S2-0 trades next to the trades of a native JForex tester log, for the log's window.

    uv run python tools/compare_python_java.py LOG FROM_UTC TO_UTC     e.g. ... log.log 2020-07-20 2020-07-31

Python's trades come from outputs/study3/validation/s20_trades_1h.csv (run `uv run python -m analysis.study3_run check`
first). Python fills at the bar open and the stop level; JForex fills at the first tick, so fills differ by a fraction
of a pip. The table is for reading, not an equality test.
"""

from __future__ import annotations

import json
import sys

import pandas as pd

KEYS = ["dir", "entry_t", "entry_fill", "exit_t", "exit_fill", "exit_reason"]


def main(log: str, start: str, end: str) -> None:
    ms = lambda s: pd.Timestamp(s, tz="UTC").value // 10**6
    py = pd.read_csv("outputs/study3/validation/s20_trades_1h.csv")
    py = py[(py.entry_t >= ms(start)) & (py.entry_t < ms(end))]
    java = [json.loads(line.split("MW_EVENT ", 1)[1]) for line in open(log) if "MW_EVENT " in line]
    java = pd.DataFrame([e for e in java if e["ev"] == "trade"])
    print("Python\n", py[KEYS].to_string(), "\n\nJava\n", java[KEYS].to_string())


if __name__ == "__main__":
    main(*sys.argv[1:4])
