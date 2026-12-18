"""Label my own mistakes in the terminal. Most significant mistakes come first."""

from __future__ import annotations

import sqlite3
import time

import chess
import pandas as pd

from ..features import pv_to_san
from .labels import KEYS, LABELS


def lichess_url(fen: str) -> str:
    return "https://lichess.org/analysis/standard/" + fen.replace(" ", "_")


def _show(row: pd.Series) -> None:
    board = chess.Board(row.fen_before)
    flip = row.color == "black"
    print("\n" + "=" * 70)
    print(board.unicode(orientation=not flip, empty_square="·"))
    move_no = f"{board.fullmove_number}{'.' if board.turn else '...'}"
    clock = f"{row.clock_before:.0f}s" if pd.notna(row.clock_before) else "-"
    print(f"\n{row.time_class}, {row.phase}, clock {clock}, win% before {row.wp_before:.0f}")
    print(f"I played:   {move_no}{row.san}   ({row.judgment}, -{row.wp_loss:.0f} win%)")
    print(f"Engine:     {pv_to_san(row.fen_before, row.best_pv)}")
    print(f"Rule guess: {row.weak_label} ({row.weak_rule})")
    if row.discounted_by:
        print(f"Discounted: {row.discounted_by} (weight {row.weight:.2f})")
    print(f"Game: {row.game_url}\nBoard: {lichess_url(row.fen_before)}")


def run(con: sqlite3.Connection, df: pd.DataFrame, n: int = 50) -> int:
    todo = df[df.manual_label.isna()].sort_values("weight", ascending=False).head(n)
    if todo.empty:
        print("Nothing left to label.")
        return 0
    help_text = "  ".join(f"{k}={v}" for k, v in KEYS.items()) + "  s=skip  q=quit  ?=explain"
    saved = 0
    for _, row in todo.iterrows():
        _show(row)
        while True:
            ans = input(f"\n{help_text}\n> ").strip().lower()
            if ans == "?":
                for k, v in KEYS.items():
                    print(f"  {k} {v}: {LABELS[v]}")
                continue
            if ans in ("q", "s") or ans in KEYS:
                break
            if ans == "" and row.weak_label:
                ans = next(k for k, v in KEYS.items() if v == row.weak_label)
                break
            print("Unknown key. Enter accepts the rule guess.")
        if ans == "q":
            break
        if ans == "s":
            continue
        con.execute(
            "INSERT OR REPLACE INTO labels VALUES (?, ?, 'manual', ?, 1.0, ?)",
            (row.game_url, int(row.ply), KEYS[ans], int(time.time())),
        )
        con.commit()
        saved += 1
    print(f"\nSaved {saved} labels.")
    return saved
