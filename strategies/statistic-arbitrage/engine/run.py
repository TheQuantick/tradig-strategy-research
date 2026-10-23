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

`pair_frame` joins the two legs of a spread (spec market-data). The per-run driver (trades and manifests,
design D10) is added in task 4.5.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from engine import bars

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
