"""Build the report notebook from the outputs alone (design D10, task 10.1).

Run: uv run python -m analysis.report      (writes and executes notebooks/report.ipynb)

The notebook reads outputs/confirmatory, outputs/usdjpy and outputs/validation; it recomputes nothing
but the GO/NO-GO check, which it repeats with analysis.decision and asserts equal to decision.json.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

CELLS = [
    ("md", """# S1-modified (directive v1): GO/NO-GO report

The strategy under test is "S1, modified (directive v1)": the S1 neckline breakout of the reference note with the directive's stop and neckline rules, on 15m, 1h, 4h and 1d bars. A result supports this rule set only, not a replication of the daily USDJPY study (directive, "Naming"). The 60-bar time stop and setup expiry are counted in bars of each timeframe and not rescaled: on 15m they are 15 hours.

Everything below is read from the outputs of the confirmatory run (`analysis/confirmatory.py`), the development-pair run and the validation; nothing is re-estimated here."""),
    ("code", """import json
import sys
from pathlib import Path
import pandas as pd

ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
sys.path.insert(0, str(ROOT))
from analysis.decision import go_decision, TIMEFRAMES

OUT = ROOT / "outputs"
decision = json.loads((OUT / "confirmatory" / "decision.json").read_text())
tests = {tf: json.loads((OUT / "confirmatory" / tf / "tests.json").read_text()) for tf in TIMEFRAMES}
print("freeze commit:", decision["freeze_hash"], "| run from HEAD:", decision["head"])
print("window: entries from", decision["study_start_ny"], "to", decision["end_ny"], "New York | pairs:", ", ".join(decision["pairs"]))
assert all(t["freeze_hash"] == decision["freeze_hash"] for t in tests.values())"""),
    ("md", "## GO/NO-GO per timeframe (pooled over the ten pairs)"),
    ("code", """rows = []
for tf in TIMEFRAMES:
    t, d = tests[tf], decision["decision"][tf]
    rows.append({"timeframe": tf, "S1 trades": t["n_s1"], "S1 net mean/trade %": 100 * t["mean_s1"],
                 "S3 net mean/trade %": 100 * t["mean_s3"], "p_rd": t["p_rd"], "p_S3mean": t["p_S3mean"],
                 "p_S3sharpe": t["p_S3sharpe"], "p_TF": t["p_TF"], "Holm rank": d["rank"],
                 "Holm threshold": d["threshold"], "passed Holm": d["passed"], "GO": "GO" if d["go"] else "NO-GO"})
go_table = pd.DataFrame(rows).set_index("timeframe")
go_table.round(5)"""),
    ("code", """# the GO/NO-GO repeated with analysis.decision from the p-values and means above
check = go_decision({tf: tests[tf]["p_TF"] for tf in TIMEFRAMES}, {tf: tests[tf]["mean_s1"] for tf in TIMEFRAMES})
assert all(check[tf]["go"] == decision["decision"][tf]["go"] for tf in TIMEFRAMES)
print("GO/NO-GO matches analysis/decision.py for all four timeframes")"""),
    ("md", "## Cross-check: sign flip (method A, reported only)"),
    ("code", """pd.DataFrame({tf: {"p_A": tests[tf]["p_A"], "p_rd": tests[tf]["p_rd"],
                    "A rejects, B does not (edge from exits, not patterns)": decision["sign_flip_rejects_but_random_direction_does_not"][tf]}
              for tf in TIMEFRAMES}).T"""),
    ("md", "## Power: minimum detectable net mean per trade (80% power)"),
    ("code", """pw = pd.DataFrame({tf: {"n": p["n"], "sd %": 100 * p["sd"], "MDE at its Holm threshold %": 100 * p["mde_at_threshold"],
                         "MDE at 0.0125 %": 100 * p["mde_at_strictest"]} for tf, p in decision["power"].items()}).T
pw["note"] = ["NO-GO cannot rule out the note's +1.50%/trade" if (not decision["decision"][tf]["go"] and pw.loc[tf, "MDE at its Holm threshold %"] > 1.5) else ""
              for tf in pw.index]
pw.round(4)"""),
    ("md", "## Secondary results (not part of the GO rule)\n\n### Long and short"),
    ("code", """pd.DataFrame({tf: {"long n": tests[tf]["long"]["n"], "long mean %": 100 * (tests[tf]["long"]["mean"] or 0),
                   "short n": tests[tf]["short"]["n"], "short mean %": 100 * (tests[tf]["short"]["mean"] or 0),
                   "closed at end of data": tests[tf]["closed_at_end"]} for tf in TIMEFRAMES}).T.round(4)"""),
    ("md", "### Per pair (random-direction p, Holm step-down across the ten pairs; the best pair must be below 0.005)"),
    ("code", """frames = []
for tf in TIMEFRAMES:
    pp = pd.DataFrame(tests[tf]["per_pair"]).T
    pp.insert(0, "timeframe", tf)
    frames.append(pp)
per_pair = pd.concat(frames)
per_pair["mean %"] = 100 * per_pair["mean"].astype(float)
per_pair[["timeframe", "n", "mean %", "p_rd", "holm_threshold", "holm_passed"]]"""),
    ("md", "### USDJPY, the development pair (reported on its own)"),
    ("code", """dev = {tf: json.loads((OUT / "usdjpy" / tf / "tests.json").read_text()) for tf in TIMEFRAMES}
pd.DataFrame({tf: {"S1 trades": d["n_s1"], "S1 mean %": 100 * d["mean_s1"], "S3 mean %": 100 * d["mean_s3"], "p_rd": d["p_rd"],
                   "p_A": d["p_A"], "p_S3mean": d["p_S3mean"], "p_S3sharpe": d["p_S3sharpe"], "p_TF": d["p_TF"]}
              for tf, d in dev.items()}).T.round(4)"""),
    ("md", "## Validation and TICKS-mode fill gap\n\nBARS mode: Python and the Java reference agree trade by trade on USDJPY 15m, 1h and 4h, 2015-2020, and their 1h, 4h and 1d bars are identical over the whole window (`outputs/validation/README.md`). TICKS mode (real tester orders) on the same sample:"),
    ("code", """from analysis.validation import ticks_report
rep = {tf: ticks_report(OUT / "validation" / f"ticks_USDJPY_{tf}_2015_2020.jsonl") for tf in ("4h", "1h")}
pd.DataFrame({tf: {k: r[k] for k in ("trades", "gap_mean", "gap_sd", "gap_min", "gap_max", "gap_zero", "stops_bars", "stops_ticks",
                                    "commission_match_18", "pnl_match_cent", "pnl_max_diff")} for tf, r in rep.items()}).T"""),
    ("md", "## Deviations from the directive"),
    ("code", """from IPython.display import Markdown
Markdown((ROOT / "docs" / "deviations.md").read_text())"""),
]


def build(path: Path) -> None:
    nb = new_notebook()
    nb.cells = [new_markdown_cell(src) if kind == "md" else new_code_cell(src) for kind, src in CELLS]
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    path.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, path)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("notebooks/report.ipynb"))
    ap.add_argument("--no-execute", action="store_true")
    args = ap.parse_args(argv)
    build(args.out)
    if not args.no_execute:
        from nbconvert.preprocessors import ExecutePreprocessor
        nb = nbformat.read(args.out, as_version=4)
        ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(nb, {"metadata": {"path": str(args.out.parent)}})
        nbformat.write(nb, args.out)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
