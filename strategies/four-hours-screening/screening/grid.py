"""Enumeration of every search cell, and the arming/direction predicate each one
resolves to.  One cell == one logged trial, win or lose.

Family A -- return-distribution: a rolling statistic in an extreme trailing tercile
arms the bar; direction is the sign of the trailing W-bar return, or its opposite.

Family B -- MA-based.  Four constructions, of which B1 is logged as a *deliberate
replication* of the vault's already-rejected trend-alignment family rather than as
a novel candidate (Operating principle 4); B2/B3/B4 are argued structurally
distinct in the write-up because they fire on a standardised *distance* threshold
rather than on an ordering change (a crossover), which is a different event
population, not different periods on the same one.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import features as ft


@dataclass(frozen=True)
class Cell:
    family: str
    construction: str
    params: dict
    novelty: str            # "novel" | "replication"
    hypothesis: str

    @property
    def param_str(self) -> str:
        return ",".join(f"{k}={v}" for k, v in sorted(self.params.items()))


def enumerate_cells() -> list[Cell]:
    cells: list[Cell] = []

    # ---- Family A ---------------------------------------------------------
    stat_words = {
        "mean": "the rolling mean 4H log return",
        "vol": "rolling realised volatility",
        "skew": "rolling return skewness",
        "kurt": "rolling return kurtosis",
        "acf1": "the rolling lag-1 return autocorrelation",
        "acf4": "the rolling lag-4 return autocorrelation",
    }
    for stat in ft.RETURN_STATS:
        for w in ft.WINDOWS:
            for side in ("high", "low"):
                for direction in ("momentum", "reversion"):
                    verb = ("go with" if direction == "momentum" else "go against")
                    cells.append(Cell(
                        family="A_return_distribution",
                        construction=f"{stat}_tercile",
                        params={"stat": stat, "window": w, "side": side, "direction": direction},
                        novelty="novel",
                        hypothesis=(f"When {stat_words[stat]} over {w} bars sits in its own trailing "
                                    f"2000-bar {side} tercile, {verb} the sign of the trailing "
                                    f"{w}-bar return."),
                    ))

    # ---- Family B ---------------------------------------------------------
    for s in ft.MA_SLOWS:
        cells.append(Cell(
            family="B_ma_based", construction="trend_alignment",
            params={"slow": s},
            novelty="replication",
            hypothesis=(f"Go long when close is above EMA{s} and EMA{s} is rising, short when "
                        f"below and falling.  Structurally the vault's rejected trend-alignment "
                        f"family; logged as a replication attempt, not a novel candidate."),
        ))
    for s in ft.MA_SLOWS:
        for k in ft.Z_THRESHOLDS:
            cells.append(Cell(
                family="B_ma_based", construction="ma_distance_reversion",
                params={"slow": s, "k": k},
                novelty="novel",
                hypothesis=(f"When close sits at least {k} dispersion units away from EMA{s}, "
                            f"trade back toward the EMA."),
            ))
            cells.append(Cell(
                family="B_ma_based", construction="ma_distance_continuation",
                params={"slow": s, "k": k},
                novelty="novel",
                hypothesis=(f"When close sits at least {k} dispersion units away from EMA{s}, "
                            f"trade further away from the EMA."),
            ))
    for fast, slow in ft.MA_PAIRS:
        for k in ft.GAP_THRESHOLDS:
            cells.append(Cell(
                family="B_ma_based", construction="ma_gap_momentum",
                params={"fast": fast, "slow": slow, "k": k},
                novelty="novel",
                hypothesis=(f"When the EMA{fast}-EMA{slow} gap is at least {k} dispersion units "
                            f"wide, trade in the direction of the gap.  Distinct from a crossover: "
                            f"k>0 excludes the zero-crossing event the vault already rejected."),
            ))
    return cells


def replication_cells(windows=(30, 60, 120, 240)) -> list[Cell]:
    """The headline hypothesis for the 8-pair replication.

    Pass 2 established two things about its own 95-cell shortlist: the cells are one
    claim wearing many gates (S4.1), and the gates are inert -- their high/low tercile
    contribution disagrees in sign across instruments in 8 of 12 cases (S4.2).  The
    honest hypothesis to carry to unseen instruments is therefore the UNGATED one:

        at wide ATR-scaled barriers, 4H FX reverts.

    This is deliberately not in `enumerate_cells()`: adding it there would change the
    pass-1 and pass-2 grids and their trial counts after the fact.
    """
    return [Cell(
        family="R_replication", construction="unconditional_reversion",
        params={"window": w}, novelty="pre-specified replication",
        hypothesis=(f"Trade against the sign of the trailing {w}-bar return. No gate, "
                    f"no regime condition -- every bar is armed."),
    ) for w in windows]


def resolve(cell: Cell, f: dict) -> np.ndarray:
    """Signed position per 4H bar: +1 long, -1 short, 0 not armed.

    The value at bar t is formed on the close of bar t and filled at the open of
    bar t+1 -- the shift is applied by the caller, never here.
    """
    p = cell.params
    if cell.family == "A_return_distribution":
        gate = ft.trailing_tercile_side(f[f"stat::{p['stat']}::{p['window']}"], p["side"])
        trend = np.nan_to_num(f[f"trend::{p['window']}"].to_numpy())
        d = trend if p["direction"] == "momentum" else -trend
        return np.where(gate, d, 0.0)

    c = cell.construction
    if c == "unconditional_reversion":
        trend = np.nan_to_num(f[f"trend::{p['window']}"].to_numpy())
        return -trend

    if c == "trend_alignment":
        s = p["slow"]
        above = (f["close"] > f[f"ema::{s}"]).to_numpy()
        rising = np.nan_to_num(f[f"emaslope::{s}"].to_numpy())
        return np.where(above & (rising > 0), 1.0, np.where((~above) & (rising < 0), -1.0, 0.0))

    if c in ("ma_distance_reversion", "ma_distance_continuation"):
        z = f[f"z::{p['slow']}"].to_numpy()
        armed = np.abs(np.nan_to_num(z)) >= p["k"]
        d = np.sign(np.nan_to_num(z))
        return np.where(armed, -d if c.endswith("reversion") else d, 0.0)

    if c == "ma_gap_momentum":
        g = f[f"gap::{p['fast']}::{p['slow']}"].to_numpy()
        armed = np.abs(np.nan_to_num(g)) >= p["k"]
        return np.where(armed, np.sign(np.nan_to_num(g)), 0.0)

    raise ValueError(cell.construction)
