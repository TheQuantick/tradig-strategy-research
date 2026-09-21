"""Everything `notebooks/research_report.ipynb` calls.

House rule (research-notebook spec): the notebook imports, calls and renders. It
defines no indicator, signal, execution, metric or statistic of its own. If a number
appears in the notebook, the function that produced it lives here or deeper in the
package, where it is versioned and testable.
"""

from __future__ import annotations

import json
import platform
import sys
from datetime import datetime, timezone

import pandas as pd
from IPython.display import Image, Markdown, display

from . import config as cfg, figio

MET = cfg.OUT_DIR / "metrics"
QUA = cfg.OUT_DIR / "quality"
FIG = cfg.OUT_DIR / "figures"


# --- Section 0: provenance -------------------------------------------------

def config_hash() -> str:
    return figio.config_hash()


def frozen_params() -> pd.DataFrame:
    """Every constant in config.py, verbatim -- printed, not summarised."""
    rows = []
    for k in sorted(dir(cfg)):
        if k.startswith("_") or k in {"annotations", "Path"}:
            continue
        v = getattr(cfg, k)
        if callable(v) or type(v).__module__ not in ("builtins", "pathlib", "posixpath"):
            continue
        rows.append({"parameter": k, "value": str(v)})
    return pd.DataFrame(rows)


def environment() -> pd.DataFrame:
    import matplotlib, numpy, scipy
    return pd.DataFrame([
        {"item": "run timestamp (UTC)", "value": datetime.now(timezone.utc).isoformat()},
        {"item": "PROJECT_ROOT", "value": str(cfg.STUDY_ROOT)},
        {"item": "REPO_ROOT", "value": str(cfg.REPO_ROOT)},
        {"item": "config.py SHA-256", "value": config_hash()},
        {"item": "python", "value": sys.version.split()[0]},
        {"item": "platform", "value": platform.platform()},
        {"item": "pandas", "value": pd.__version__},
        {"item": "numpy", "value": numpy.__version__},
        {"item": "scipy", "value": scipy.__version__},
        {"item": "matplotlib", "value": matplotlib.__version__},
    ])


def data_inventory() -> pd.DataFrame:
    return pd.read_csv(QUA / "provenance_files.csv")


def source_provenance() -> pd.DataFrame:
    m = json.load(open(QUA / "provenance_manifest.json"))
    g = m["source"]["upstream_quality_gate"]
    return pd.DataFrame([
        {"item": "source layer", "value": m["source"]["layer"]},
        {"item": "upstream gate config hash", "value": g["config_hash"]},
        {"item": "upstream gate passed", "value": str(g["overall_passed"])},
        {"item": "series pinned by SHA-256", "value": str(len(m["files"]))},
        {"item": "cross-check vs data/raw",
         "value": f"{m['raw_cross_check']['series_checked']} series, all identical = "
                  f"{m['raw_cross_check']['all_identical']}"},
        {"item": "origin (ASSERTED, not verified)",
         "value": m["source"]["originator_asserted_origin"]},
    ])


# --- Section 1: data quality and the split --------------------------------

def data_quality() -> pd.DataFrame:
    return pd.read_csv(QUA / "stage0_data_quality.csv")


def split_table() -> pd.DataFrame:
    return pd.read_csv(MET / "stage0_split.csv")


# --- Section 2: cost -------------------------------------------------------

def cost_model() -> pd.DataFrame:
    return pd.read_csv(MET / "stage0_cost_model.csv")


def cost_feasibility() -> pd.DataFrame:
    return pd.read_csv(MET / "stage0_cost_feasibility.csv")


# --- Section 3-4: the two discovery passes --------------------------------

def pass1_ledger() -> pd.DataFrame:
    return pd.read_parquet(cfg.OUT_DIR / "trial_ledger_discovery.parquet")


def pass2_ledger(mode: str = "seq") -> pd.DataFrame:
    return pd.read_parquet(cfg.OUT_DIR / f"trial_ledger_pass2_{mode}.parquet")


def pass1_family_summary() -> pd.DataFrame:
    return pd.read_csv(MET / "stage2_family_summary.csv")


def pass2_geometry_summary() -> pd.DataFrame:
    return pd.read_csv(MET / "pass2_geometry_summary.csv")


def pass2_gate_inertness() -> pd.DataFrame:
    return pd.read_csv(MET / "pass2_gate_inertness.csv")


def pass2_overlap_effect() -> pd.DataFrame:
    m = pd.read_csv(MET / "pass2_overlap_comparison.csv")
    return pd.DataFrame([
        {"statistic": "median simultaneous open positions", "value": round(float((m.events_overlap / m.events_seq).median()), 2)},
        {"statistic": "max simultaneous open positions", "value": round(float((m.events_overlap / m.events_seq).max()), 1)},
        {"statistic": "max control z, overlapping (invalid)", "value": round(float(m.control_z_overlap.max()), 2)},
        {"statistic": "max control z, one position at a time", "value": round(float(m.control_z_seq.max()), 2)},
        {"statistic": "median z shrinkage once gated", "value": round(float((m.control_z_seq / m.control_z_overlap.replace(0, float('nan'))).median()), 2)},
    ])


# --- Section 5: replication ------------------------------------------------

def replication_ledger() -> pd.DataFrame:
    return pd.read_parquet(cfg.OUT_DIR / "replication_ledger.parquet")


def replication_summary() -> dict:
    return json.load(open(MET / "replication_summary.json"))


def replication_cluster() -> pd.DataFrame:
    return pd.read_csv(MET / "replication_cluster_test.csv")


def replication_headline() -> pd.DataFrame:
    s = pd.read_csv(MET / "replication_sign_test.csv")
    return s[s.origin == "headline_ungated"][
        ["params", "atr_tp_mult", "atr_sl_mult", "n_positive", "n_unseen",
         "net_mean_across", "net_min", "net_max", "net_mean_reference"]]


# --- Section 6: the verdict ------------------------------------------------

def verdict_table() -> pd.DataFrame:
    import numpy as np
    p1, p2, p2o = pass1_ledger(), pass2_ledger(), pass2_ledger("overlap")
    r = replication_summary()
    m2 = json.load(open(MET / "pass2_multiplicity_seq.json"))
    noise_max = float(np.sqrt(2 * np.log(m2["meff_cumulative"])))
    return pd.DataFrame([
        {"stage": "Pass 1 — 10-15 pip anchor", "trials": len(p1),
         "best net pips/trade": round(float(p1.net_mean_pips.max()), 3),
         "survived its own correction": "no (0 cells positive)"},
        {"stage": "Pass 2 — ATR barriers, overlapping", "trials": len(p2o),
         "best net pips/trade": round(float(p2o.net_mean_pips.max()), 3),
         "survived its own correction": "invalid — trades overlap up to 15.8x"},
        {"stage": "Pass 2 — ATR barriers, gated", "trials": len(p2),
         "best net pips/trade": round(float(p2.net_mean_pips.max()), 3),
         "survived its own correction": f"no (max z {p2.control_z.max():.2f}, below "
                                        f"noise's expected best of {noise_max:.2f})"},
        {"stage": "Replication — 6 unseen pairs", "trials": r["trials_logged"],
         "best net pips/trade": round(float(replication_ledger().query("role=='unseen'").net_mean_pips.max()), 3),
         "survived its own correction":
             f"no (t({r['cluster_test']['df']})={r['cluster_test']['t_stat']:+.2f}, "
             f"p={r['cluster_test']['p_one_sided']:.2f})"},
    ])


def cumulative_trials() -> dict:
    r = replication_summary()
    return {"pass 1": cfg.PRIOR_TRIALS, "pass 2": 9000,
            "replication": r["trials_logged"], "cumulative": r["cumulative_N_including_prior"]}


# --- rendering helpers -----------------------------------------------------

def show(df: pd.DataFrame, caption: str = "", **kw) -> None:
    if caption:
        display(Markdown(f"**{caption}**"))
    display(df.style.hide(axis="index").format(precision=4, **kw)
            if len(df) < 60 else df)


def figure(name: str, caption: str = "") -> None:
    """Figures are rendered from the committed artifacts, each stamped in-image with
    the config hash, so what the notebook shows is what the repo holds."""
    display(Image(filename=str(FIG / name)))
    if caption:
        display(Markdown(f"*{caption}* — `config {config_hash()[:12]}`"))
