"""Find weaknesses that recur across many games, not single bad moments.

Two rules keep one-off disasters from looking like a pattern:
1. Each game counts at most once per category (its most significant mistake).
2. A category only shows up if it happened in at least `min_games` different games.
"""

from __future__ import annotations

import sqlite3

import pandas as pd


def recurring(df: pd.DataFrame, by: str, total_games: int, min_games: int = 3) -> pd.DataFrame:
    cols = [by, "games", "share_of_games", "score", "avg_wp_loss"]
    if df.empty or total_games == 0:
        return pd.DataFrame(columns=cols)
    per_game = (
        df.groupby([by, "game_url"])
        .agg(weight=("weight", "max"), loss=("wp_loss", "max"))
        .reset_index()
    )
    out = (
        per_game.groupby(by)
        .agg(games=("game_url", "nunique"), score=("weight", "sum"), avg_wp_loss=("loss", "mean"))
        .reset_index()
    )
    out["share_of_games"] = out.games / total_games
    out = out[out.games >= min_games].sort_values("score", ascending=False)
    return out[cols].reset_index(drop=True)


def time_management(df: pd.DataFrame, total_games: int) -> dict:
    """Time trouble is not a chess-content weakness, but if it happens a lot it is its own one."""
    if df.empty or total_games == 0:
        return {"games_with_time_trouble_mistake": 0, "share_of_games": 0.0}
    tt = df[df.in_time_trouble == 1]
    games = tt.game_url.nunique()
    return {
        "games_with_time_trouble_mistake": int(games),
        "share_of_games": games / total_games,
        "time_trouble_blunders": int((tt.judgment == "blunder").sum()),
    }


def discounted_one_offs(df: pd.DataFrame) -> dict:
    if df.empty:
        return {}
    low = df[df.weight < 0.5]
    reasons = low.discounted_by.str.split(",").explode().value_counts().to_dict()
    return {"count": int(len(low)), "of_total": int(len(df)), "reasons": reasons}


def opening_results(con: sqlite3.Connection, min_games: int = 5) -> pd.DataFrame:
    g = pd.read_sql_query(
        "SELECT opening, color, result FROM games WHERE opening IS NOT NULL", con
    )
    if g.empty:
        return g
    g["points"] = g.result.map({"win": 1.0, "draw": 0.5, "loss": 0.0})
    out = g.groupby(["opening", "color"]).agg(games=("points", "size"), score=("points", "mean")).reset_index()
    return out[out.games >= min_games].sort_values("score").reset_index(drop=True)


def summarize(con: sqlite3.Connection, df: pd.DataFrame, total_games: int, min_games: int = 3) -> dict:
    return {
        "analyzed_games": total_games,
        "mistakes_considered": int(len(df)),
        "by_mistake_type": recurring(df, "label", total_games, min_games),
        "by_phase": recurring(df, "phase", total_games, min_games),
        "by_motif": recurring(df[df.motif != "none"] if not df.empty else df, "motif", total_games, min_games),
        "by_opening": recurring(
            df[df.phase == "opening"] if not df.empty else df, "opening", total_games, min_games
        ),
        "opening_results": opening_results(con),
        "time_management": time_management(df, total_games),
        "discounted_one_offs": discounted_one_offs(df),
    }
