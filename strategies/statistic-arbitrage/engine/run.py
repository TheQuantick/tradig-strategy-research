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

The per-run driver (trades and manifests, design D10) is added in task 4.5.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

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
