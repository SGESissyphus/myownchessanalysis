"""Rule-based first guess for the mistake type.

These rules are the baseline the trained classifier has to beat, and the
suggestion shown while labelling. The first rule that fires wins.
"""

from __future__ import annotations

RULES = [
    ("rushed_in_time_trouble", lambda f: f["in_time_trouble"] and f["time_spent"] < 3, "time_pressure"),
    ("allows_mate", lambda f: f["allows_mate"], "tactic_allowed"),
    ("opponent_line_wins_material", lambda f: f["reply_line_swing"] >= 2, "tactic_allowed"),
    ("missed_mate", lambda f: f["best_is_mate"], "tactic_missed"),
    ("best_line_wins_material", lambda f: f["best_line_swing"] >= 2, "tactic_missed"),
    ("forcing_move_went_wrong", lambda f: f["played_capture"] or f["played_check"], "calculation"),
    ("early_in_game", lambda f: f["phase_opening"], "opening"),
    ("endgame", lambda f: f["phase_endgame"], "endgame_technique"),
]


def weak_label(f: dict) -> tuple[str, str]:
    """Return (label, name of the rule that fired)."""
    for name, cond, label in RULES:
        if cond(f):
            return label, name
    return "positional", "default_quiet_position"
