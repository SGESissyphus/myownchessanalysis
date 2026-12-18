"""Turn the recurring patterns into a personal study plan with a language model.

The model only explains: every chess fact (best moves, lines, evaluations) comes
from Stockfish and is passed in. The model is told not to calculate on its own.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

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
- For openings, prefer `recurring_opening_decisions`: name the exact position (the move \
sequence in `line`), the move the player keeps choosing, how often, and the engine's move. \
These are concrete fixes the player can learn before the next game.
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
    openings = summary.get("openings")
    opening_part = {}
    if openings:
        opening_part = {
            "recurring_opening_decisions": openings["recurring_decisions"].head(top_n)
            .drop(columns=["cost"]).to_dict("records"),
            "opening_problem_positions": openings["problem_positions"].head(3)
            .drop(columns=["cost"]).to_dict("records"),
        }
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
        **opening_part,
        "worst_scoring_openings": table("opening_results"),
        "time_management": summary["time_management"],
        "discounted_one_offs": summary["discounted_one_offs"],
    }


PROVIDERS = {
    # name: (default base URL, environment variable with the key, default model)
    "anthropic": (None, "ANTHROPIC_API_KEY", "claude-opus-5-5"),
    "abacus": ("https://routellm.abacus.ai/v1", "ABACUS_API_KEY", "route-llm"),
    "ollama": ("http://localhost:11434/v1", None, "llama3.1"),
    "openai": (None, "OPENAI_API_KEY", None),  # any OpenAI-compatible API: set CHESSCOACH_BASE_URL
}


def user_prompt(payload: dict) -> str:
    return "Here is the analysis of my games as JSON. Write my study plan.\n\n" + json.dumps(
        payload, indent=1, default=str
    )


def _ask_anthropic(prompt: str, model: str) -> str:
    import anthropic

    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or an `ant auth login` profile
    response = client.beta.messages.create(
        model=model,
        max_tokens=16000,
        output_config={"effort": "high"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise SystemExit("The model declined to write the report.")
    text = "".join(b.text for b in response.content if b.type == "text")
    if response.stop_reason == "max_tokens":
        text += "\n\n_(Report cut off at the token limit.)_"
    return text


def _ask_openai_compatible(prompt: str, model: str, base_url: str | None, key_env: str | None) -> str:
    try:
        from openai import OpenAI
    except ImportError:
        raise SystemExit('This provider needs the OpenAI client: pip install -e ".[openai]"')
    api_key = os.environ.get("CHESSCOACH_API_KEY") or (os.environ.get(key_env) if key_env else None)
    if key_env and not api_key:
        raise SystemExit(f"Set {key_env} (or CHESSCOACH_API_KEY) to your API key.")
    client = OpenAI(base_url=base_url, api_key=api_key or "not-needed")
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
    )
    choice = response.choices[0]
    text = choice.message.content or ""
    if choice.finish_reason == "length":
        text += "\n\n_(Report cut off at the token limit.)_"
    return text


def _write(out_dir: Path, name: str, text: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    path.write_text(text)
    return path


def export_prompt(summary: dict, df: pd.DataFrame, out_dir: Path) -> Path:
    """Write instructions + data to one file to paste into any chat assistant (no API needed)."""
    payload = build_payload(summary, df)
    text = f"{SYSTEM}\n\n---\n\n{user_prompt(payload)}\n"
    return _write(out_dir, f"study-plan-prompt-{time.strftime('%Y-%m-%d')}.md", text)


def write_report(summary: dict, df: pd.DataFrame, out_dir: Path, provider: str, model: str | None) -> Path:
    if provider not in PROVIDERS:
        raise SystemExit(f"Unknown provider {provider!r}. Choose one of: {', '.join(PROVIDERS)}")
    default_url, key_env, default_model = PROVIDERS[provider]
    model = model or default_model
    if not model:
        raise SystemExit("Set CHESSCOACH_MODEL (or --model) to the model name for this provider.")

    payload = build_payload(summary, df)
    prompt = user_prompt(payload)
    if provider == "anthropic":
        text = _ask_anthropic(prompt, model)
    else:
        base_url = os.environ.get("CHESSCOACH_BASE_URL") or default_url
        text = _ask_openai_compatible(prompt, model, base_url, key_env)

    day = time.strftime("%Y-%m-%d")
    _write(out_dir, f"study-plan-{day}.json", json.dumps(payload, indent=1, default=str))
    return _write(out_dir, f"study-plan-{day}.md", text + f"\n\n---\n_Written by {provider} / {model}._\n")
