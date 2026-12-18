"""The mistake taxonomy. One label per mistake: its *main* cause."""

LABELS: dict[str, str] = {
    "tactic_missed": "There was a tactic for me (wins material or mates) and I did not see it.",
    "tactic_allowed": "My move let the opponent win material or mate by force.",
    "calculation": "I chose a forcing line (capture, check, attack) and calculated it wrongly.",
    "positional": "Quiet position, no forcing tactic: wrong plan, bad piece placement or pawn structure.",
    "opening": "Early deviation from sound opening play that left me worse.",
    "endgame_technique": "Endgame handled wrongly: king activity, pawn races, opposition, conversion.",
    "time_pressure": "Rushed move with little time left; with time I would have found better.",
}

# Keys for the labelling CLI.
KEYS: dict[str, str] = {str(i + 1): name for i, name in enumerate(LABELS)}
