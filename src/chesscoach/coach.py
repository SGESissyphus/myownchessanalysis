"""Turn the recurring patterns into a personal study plan with Claude.

Claude only explains: every chess fact (best moves, lines, evaluations) comes
from Stockfish and is passed in. Claude is told not to calculate on its own.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import anthropic
import pandas as pd

from .features import pv_to_san
from .mistake_types.label_cli import lichess_url
from .mistake_types.labels import LABELS

SYSTEM = """You are a patient, concrete chess coach writing a personal study plan for one player, \
based on an analysis of all of their own games.

Rules:
- Every chess claim must come from the engine data in the input: best moves, engine lines and \
win percentages. Do not invent variations and do not evaluate positions yourself. If the data \
does not explain why a move is bad, say what the engine prefers and leave it at that.
- Build the plan on recurring patterns. `games` is the number of different games a pattern \
appeared in; mistakes in time trouble or in already decided positions are down-weighted as \
one-offs. Do not build advice on a single game. Mention time management only if \
`time_management` shows it is itself frequent.
- For each of the top 3 weaknesses: what goes wrong (with numbers), the concept to study and \
why it matters, one or two example positions from the data (link them), and a concrete \
exercise (for example Lichess puzzle themes such as "fork", "hangingPiece", "endgame").
- End with a short weekly plan. Markdown, at most about 1200 words, address the player as "you"."""


def _examples(df: pd.DataFrame, column: str, value: str, n: int = 2) -> list[dict]:
    rows = df[df[column] == value].sort_values(["weight", "wp_loss"], ascending=False)
    rows = rows.drop_duplicates("game_url").head(n)
    return [
        {
            "game": r.game_url,
            "board": lichess_url(r.fen_before),
            "phase": r.phase,
            "played": r.san,
            "engine_line": pv_to_san(r.fen_before, r.best_pv),
            "win_pct_before": round(r.wp_before),
            "win_pct_after": round(r.wp_after),
            "clock_seconds": None if pd.isna(r.clock_before) else round(r.clock_before),
            "motif": r.motif,
        }
        for r in rows.itertuples()
    ]


def build_payload(summary: dict, df: pd.DataFrame, top_n: int = 5) -> dict:
    def table(key: str) -> list[dict]:
        t = summary[key]
        return t.head(top_n).round(3).to_dict("records") if isinstance(t, pd.DataFrame) else t

    types = summary["by_mistake_type"].head(top_n)
    return {
        "analyzed_games": summary["analyzed_games"],
        "mistakes_considered": summary["mistakes_considered"],
        "mistake_type_definitions": LABELS,
        "recurring_mistake_types": [
            {**row, "examples": _examples(df, "label", row["label"])}
            for row in types.round(3).to_dict("records")
        ],
        "recurring_by_phase": table("by_phase"),
        "recurring_tactical_motifs": table("by_motif"),
        "openings_with_early_mistakes": table("by_opening"),
        "worst_scoring_openings": table("opening_results"),
        "time_management": summary["time_management"],
        "discounted_one_offs": summary["discounted_one_offs"],
    }


def write_report(summary: dict, df: pd.DataFrame, out_dir: Path, model: str) -> Path:
    payload = build_payload(summary, df)
    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or an `ant auth login` profile
    response = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        messages=[
            {
                "role": "user",
                "content": "Here is the analysis of my games as JSON. Write my study plan.\n\n"
                + json.dumps(payload, indent=1, default=str),
            }
        ],
    )
    if response.stop_reason == "refusal":
        raise SystemExit("The model declined to write the report.")
    text = "".join(b.text for b in response.content if b.type == "text")
    if response.stop_reason == "max_tokens":
        text += "\n\n_(Report cut off at the token limit.)_"

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"study-plan-{time.strftime('%Y-%m-%d')}.md"
    path.write_text(text)
    (out_dir / f"study-plan-{time.strftime('%Y-%m-%d')}.json").write_text(
        json.dumps(payload, indent=1, default=str)
    )
    return path
