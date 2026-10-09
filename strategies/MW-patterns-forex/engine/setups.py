"""The four S1-modified setups (spec swing-pattern-detection, "Setup shapes").

When a turning point is confirmed, the latest points P1 (oldest) .. Pn (just
confirmed) are tested; θ is read at the extreme bar of the just-confirmed point.

| Setup | Points          | Dir   | Condition                                   | Neckline | Stop |
| DB    | H L H L         | long  | P3 < P1 and |ln P4 - ln P2| <= 0.5 θ        | P3       | P4   |
| DT    | L H L H         | short | P3 > P1 and |ln P4 - ln P2| <= 0.5 θ        | P3       | P4   |
| HS    | H L H L H       | short | P3 > P1 and P3 > P5                         | P4       | P5   |
| IHS   | L H L H L       | long  | P3 < P1 and P3 < P5                         | P4       | P5   |

Matches on the same bar are returned doubles first, then head-and-shoulders.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from engine.swings import TurningPoint


@dataclass(frozen=True)
class Shape:
    kind: str       # DB, DT, HS, IHS
    direction: int  # +1 long, -1 short
    neckline: float
    stop: float


def match(tps: list[TurningPoint], theta_at_last_extreme: float) -> list[Shape]:
    """Setups completed by the last turning point of tps."""
    out = []
    if len(tps) >= 4:
        p1, p2, p3, p4 = tps[-4:]
        close_enough = abs(math.log(p4.price) - math.log(p2.price)) <= 0.5 * theta_at_last_extreme
        if p4.type == "L" and p3.price < p1.price and close_enough:
            out.append(Shape("DB", 1, p3.price, p4.price))
        if p4.type == "H" and p3.price > p1.price and close_enough:
            out.append(Shape("DT", -1, p3.price, p4.price))
    if len(tps) >= 5:
        p1, p2, p3, p4, p5 = tps[-5:]
        if p5.type == "H" and p3.price > p1.price and p3.price > p5.price:
            out.append(Shape("HS", -1, p4.price, p5.price))
        if p5.type == "L" and p3.price < p1.price and p3.price < p5.price:
            out.append(Shape("IHS", 1, p4.price, p5.price))
    return out
