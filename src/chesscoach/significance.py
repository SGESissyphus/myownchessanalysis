"""How much a single mistake should count when looking for weaknesses.

A blunder with 3 seconds on the clock, or a sloppy move in a position that is
already completely won or lost, says little about what I need to study. Those
mistakes are kept (and counted for "time management"), but they get a low
weight so they cannot dominate the chess patterns.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SignificanceConfig:
    time_trouble_weight: float = 0.3
    # Position already decided: my win % before the move is above / below these ...
    decided_winning: float = 90.0
    decided_losing: float = 10.0
    # ... and (when winning) still at least this after the move, i.e. no real damage done.
    still_winning_after: float = 75.0
    decided_weight: float = 0.3
    time_class_weight: dict[str, float] = field(
        default_factory=lambda: {"bullet": 0.5, "blitz": 0.8, "rapid": 1.0, "daily": 1.0}
    )


def weight(f: dict, wp_after: float, time_class: str | None, cfg: SignificanceConfig | None = None):
    """Return (weight in 0..1, list of reasons for any discount)."""
    cfg = cfg or SignificanceConfig()
    w, reasons = 1.0, []

    if f["in_time_trouble"]:
        w *= cfg.time_trouble_weight
        reasons.append("time_trouble")

    wp_before = f["wp_before"]
    if wp_before >= cfg.decided_winning and wp_after >= cfg.still_winning_after:
        w *= cfg.decided_weight
        reasons.append("still_winning")
    elif wp_before <= cfg.decided_losing:
        w *= cfg.decided_weight
        reasons.append("already_lost")
    # Note: going from >= 90% to below 75% is a failed conversion and keeps full weight.

    tc_w = cfg.time_class_weight.get(time_class or "", 1.0)
    if tc_w < 1.0:
        w *= tc_w
        reasons.append(time_class)

    return w, reasons
