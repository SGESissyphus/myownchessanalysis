"""Centipawns -> win probability, and move judgments.

Judging moves by lost *win probability* instead of lost centipawns means that
dropping 3 pawns in a position that is +12 anyway barely counts, while dropping
1 pawn in an equal position does. Same formula and thresholds as Lichess.
"""

from __future__ import annotations

import math

MATE_CP = 10_000

# Lost win-% points for a move to count as ...
INACCURACY = 5.0
MISTAKE = 10.0
BLUNDER = 15.0


def win_pct(cp: float) -> float:
    """Win % (0-100) for the side whose point of view `cp` is given in."""
    cp = max(-1000.0, min(1000.0, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def judgment(wp_loss: float) -> str:
    if wp_loss >= BLUNDER:
        return "blunder"
    if wp_loss >= MISTAKE:
        return "mistake"
    if wp_loss >= INACCURACY:
        return "inaccuracy"
    return "ok"
