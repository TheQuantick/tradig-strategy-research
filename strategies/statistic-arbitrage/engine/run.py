"""The run driver's access to bar data, with the guard that keeps the confirmation data blind (design D8).

The spec allows no indicator, signal or P&L on a confirmation pair before the freeze tag. So every bar file a
run reads goes through `load_leg`, and `load_leg` refuses any instrument outside the development pair unless
both of these hold:

- HEAD is the commit tagged `statarb-freeze`;
- the working tree under `strategies/statistic-arbitrage/` has no uncommitted changes to tracked files.

The guarded instruments are every leg of the four confirmation pairs (NZDUSD/USDCAD, EURUSD/GBPUSD,
AUDJPY/NZDJPY, EURJPY/GBPJPY) and USDJPY, which converts their JPY legs, except the two legs of the
development pair AUDUSD/USDCAD. USDCAD is a leg of both, so the development pair stays loadable.

The data-quality gate (`engine.quality`) reads the raw files directly and computes no indicator, so it does
not go through this guard, as the spec allows.

`pair_frame` joins the two legs of a spread (spec market-data), `prepare` builds a run's inputs, and `run_cell`
runs F or S on one pair and timeframe and writes its trades and manifest (design D10).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from engine import bars, core, indicators, swaps

TAG = "statarb-freeze"
STUDY_DIR = Path(__file__).resolve().parents[1]

DEV_PAIR = ("AUDUSD", "USDCAD")
CONFIRMATION_PAIRS = (("NZDUSD", "USDCAD"), ("EURUSD", "GBPUSD"), ("AUDJPY", "NZDJPY"), ("EURJPY", "GBPJPY"))
CONVERSION_ONLY = ("USDJPY",)
GUARDED = tuple(sorted(({leg for p in CONFIRMATION_PAIRS for leg in p} | set(CONVERSION_ONLY)) - set(DEV_PAIR)))


class NotFrozen(RuntimeError):
    pass


def _git(*args) -> str:
    return subprocess.run(["git", *args], cwd=STUDY_DIR, capture_output=True, text=True, check=False).stdout.strip()


def freeze_commit(git=_git) -> str:
    """The commit to run from: HEAD, which must carry the freeze tag, with a clean study folder."""
    if git("status", "--porcelain", "--untracked-files=no", "--", str(STUDY_DIR)):
        raise NotFrozen(f"{STUDY_DIR.name}/ has uncommitted changes; commit them and tag {TAG} first")
    head = git("rev-parse", "HEAD")
    tagged = git("rev-list", "-n", "1", TAG)
    if not tagged:
        raise NotFrozen(f"tag {TAG} does not exist")
    if tagged != head:
        raise NotFrozen(f"HEAD {head[:10]} is not the {TAG} commit {tagged[:10]}")
    return head


def check_blind(pair: str, git=_git) -> None:
    """Raise NotFrozen if loading this instrument's bars for a run would break the blind."""
    if pair in GUARDED:
        try:
            freeze_commit(git)
        except NotFrozen as e:
            raise NotFrozen(f"{pair} is confirmation data and is loaded only from {TAG}: {e}") from None


def load_leg(pair: str, tf: str, raw_dir: Path = bars.RAW, git=_git) -> bars.Bars:
    """Bid/ask bars of one instrument for a run, after the blind check."""
    check_blind(pair, git)
    return bars.load_bars(pair, tf, raw_dir)


# --- Pair frame (spec market-data) --------------------------------------------------------------------

@dataclass(frozen=True)
class Leg:
    """One leg on the pair frame's rows: bid and ask opens and closes, and their mids."""

    pair: str
    ob: np.ndarray
    oa: np.ndarray
    cb: np.ndarray
    ca: np.ndarray

    @property
    def mid_open(self) -> np.ndarray:
        return (self.ob + self.oa) / 2

    @property
    def mid_close(self) -> np.ndarray:
        return (self.cb + self.ca) / 2


@dataclass(frozen=True)
class PairFrame:
    """Both legs of a spread on their common bar open times (UTC ms). Leg A is the first pair as written."""

    tf: str
    t: np.ndarray
    a: Leg
    b: Leg

    def __len__(self) -> int:
        return len(self.t)


def join_legs(tf: str, ba: bars.Bars, bb: bars.Bars, a: str, b: str) -> PairFrame:
    """Inner join on exact timestamps. A bar missing in either leg is dropped, never filled."""
    t, ia, ib = np.intersect1d(ba.t, bb.t, assume_unique=True, return_indices=True)
    leg = lambda x, name, i: Leg(name, x.o[i], x.oa[i], x.c[i], x.ca[i])  # noqa: E731
    return PairFrame(tf, t, leg(ba, a, ia), leg(bb, b, ib))


def pair_frame(a: str, b: str, tf: str, raw_dir: Path = bars.RAW, git=_git) -> PairFrame:
    """The pair frame of spread a/b on one timeframe. Both legs go through the blind check first."""
    check_blind(a, git)
    check_blind(b, git)
    return join_legs(tf, load_leg(a, tf, raw_dir, git), load_leg(b, tf, raw_dir, git), a, b)


def conversions(pf: PairFrame, raw_dir: Path = bars.RAW, git=_git) -> tuple[bars.Conversion, bars.Conversion]:
    """V of leg A and leg B on the pair frame's rows. The conversion pair (USDCAD or USDJPY) is loaded through
    the blind check, from the same timeframe."""
    out = []
    for leg in (pf.a, pf.b):
        conv_pair = bars.CONVERSION[leg.pair][0]
        conv = None if conv_pair is None else load_leg(conv_pair, pf.tf, raw_dir, git)
        out.append(bars.conversion_on(leg.pair, pf.t, conv))
    return out[0], out[1]


# --- Run inputs -----------------------------------------------------------------------------------------

def prepare(a: str, b: str, tf: str, p: indicators.Params = indicators.BASE, hedge: str = "kalman",
            raw_dir: Path = bars.RAW, git=_git, pf: PairFrame | None = None) -> tuple[PairFrame, core.Inputs]:
    """The pair frame and the core inputs of one run: indicators with `hedge` ('kalman' for run F, 'ols' for
    run S) and both legs' swap arrays, checked to cover the window from the first signal bar M."""
    pf = pf if pf is not None else pair_frame(a, b, tf, raw_dir, git)
    ind = indicators.of_frame(pf, p, hedge)
    start = int(pf.t[ind.w.m])
    sw = [swaps.leg_swaps(swaps.load(leg), pf.t, start) for leg in (a, b)]
    return pf, core.Inputs.build(pf, ind, sw[0], sw[1])


# --- Per-run driver (design D10) ------------------------------------------------------------------------

OUT_RUNS = STUDY_DIR / "outputs" / "runs"
RUNS = {"F": "kalman", "S": "ols"}          # run name -> hedge


def _sha256(path: Path) -> str:
    return swaps.sha256(path)


def _rel(path: Path) -> str:
    path = Path(path)
    return str(path.relative_to(bars.REPO)) if path.is_relative_to(bars.REPO) else str(path)


def git_state(git=_git) -> dict:
    """The commit, the tags on it and whether the study folder has uncommitted changes to tracked files."""
    return {"commit": git("rev-parse", "HEAD"),
            "tags": sorted(t for t in git("tag", "--points-at", "HEAD").splitlines() if t),
            "dirty": bool(git("status", "--porcelain", "--untracked-files=no", "--", str(STUDY_DIR)))}


def run_cell(a: str, b: str, tf: str, run: str = "F", p: indicators.Params = indicators.BASE,
             commission: bool = True, swaps_on: bool = True, out_dir: Path | None = None,
             raw_dir: Path = bars.RAW, git=_git, prepared: tuple[PairFrame, core.Inputs] | None = None,
             seeds: dict | None = None) -> tuple[core.Result, dict]:
    """Run F or S on one pair and timeframe, and write trades.parquet and manifest.json under
    outputs/runs/<A><B>/<tf>/<run>/ (or out_dir). Returns the result and the manifest."""
    hedge = RUNS[run]
    pf, inp = prepared if prepared is not None else prepare(a, b, tf, p, hedge, raw_dir, git)
    if inp.ind.hedge != hedge:
        raise ValueError(f"run {run} needs the {hedge} hedge, got {inp.ind.hedge}")
    res = core.simulate(inp, p.z_entry, core.RULE, commission, swaps_on)
    va, vb = conversions(pf, raw_dir, git)
    files = {f"{leg} {side}": bars.raw_path(leg, tf, side, raw_dir) for leg in (a, b) for side in ("Bid", "Ask")}
    for leg in (a, b):
        conv = bars.CONVERSION[leg][0]
        if conv not in (None, a, b):
            files.update({f"{conv} {side}": bars.raw_path(conv, tf, side, raw_dir) for side in ("Bid", "Ask")})
    tables = {leg: swaps.table_path(leg) for leg in (a, b)}
    w = inp.ind.w
    manifest = {
        "pair": f"{a}/{b}", "tf": tf, "run": run, "hedge": hedge,
        "params": {"h_days": p.h_days, "m_mult": p.m_mult, "z_entry": p.z_entry, "z_stop": core.Z_STOP,
                   "H": w.h, "M": w.m, "T_max": w.t_max},
        "costs": {"bid_ask": True, "commission": commission, "commission_per_fill": core.COMMISSION,
                  "swaps": swaps_on},
        "seeds": seeds or {},
        "git": git_state(git),
        "data": {k: {"path": _rel(v), "sha256": _sha256(v)} for k, v in files.items()},
        "swap_tables": {k: {"path": _rel(v), "sha256": _sha256(v)} for k, v in tables.items()},
        "rows": {"pair_frame": len(pf), "first_bar": int(pf.t[0]), "last_bar": int(pf.t[-1]),
                 "first_signal_bar": int(pf.t[w.m]), "trades": len(res.trades)},
        "conversion_fallbacks": {a: va.n_fallback, b: vb.n_fallback},
    }
    out = Path(out_dir) if out_dir is not None else OUT_RUNS / f"{a}{b}" / tf / run
    out.mkdir(parents=True, exist_ok=True)
    res.trades.to_parquet(out / "trades.parquet", index=False)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return res, manifest
