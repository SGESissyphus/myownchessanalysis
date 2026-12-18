"""Opening analysis by *position*, not by opening name.

Every position I had on the board in the first moves becomes a node, whatever
move order led there (transpositions count together). For each node we know
how often I was there, what I played, what the engine thought of it and how
the games ended. From that:

- recurring_decisions: the same move in the same position, played again and
  again, that loses winning chances every time.
- problem_positions:   positions I handle badly whatever I play (usually an
  opponent move I do not know how to answer).
- inconsistent_positions: positions where I play something different each time.
- knowledge_depth:     per opening line, how early my first mistake comes.

Frequency and results use all games; engine numbers use analysed games only.
"""

from __future__ import annotations

import io
import sqlite3

import chess
import chess.pgn
import pandas as pd

from .features import pv_to_san

POINTS = {"win": 1.0, "draw": 0.5, "loss": 0.0}


def position_key(board: chess.Board) -> str:
    """Placement, side to move, castling rights and en passant: same key after transpositions."""
    return " ".join(board.fen().split()[:4])


def numbered_line(sans: list[str]) -> str:
    return " ".join(f"{i // 2 + 1}.{s}" if i % 2 == 0 else s for i, s in enumerate(sans))


def lichess_url(fen: str) -> str:
    return "https://lichess.org/analysis/standard/" + fen.replace(" ", "_")


def opening_decisions(
    con: sqlite3.Connection, max_moves: int = 15, time_class: str | None = None
) -> pd.DataFrame:
    """One row per move I made in the first `max_moves` moves of every game."""
    max_ply = 2 * max_moves
    evals = {
        (r["game_url"], r["ply"]): r
        for r in con.execute(
            "SELECT game_url, ply, wp_loss, wp_before, best_uci, best_pv FROM moves WHERE is_mine = 1 AND ply < ?",
            (max_ply,),
        )
    }
    sql = "SELECT url, pgn, color, result, time_class FROM games"
    params: tuple = ()
    if time_class:
        sql += " WHERE time_class = ?"
        params = (time_class,)

    rows = []
    for g in con.execute(sql, params):
        game = chess.pgn.read_game(io.StringIO(g["pgn"]))
        if game is None:
            continue
        my_color = chess.WHITE if g["color"] == "white" else chess.BLACK
        board = game.board()
        sans: list[str] = []
        game_rows = []
        for ply, move in enumerate(game.mainline_moves()):
            if ply >= max_ply:
                break
            san = board.san(move)
            if board.turn == my_color:
                e = evals.get((g["url"], ply))
                game_rows.append(
                    {
                        "game_url": g["url"],
                        "ply": ply,
                        "color": g["color"],
                        "key": position_key(board),
                        "fen": board.fen(),
                        "line": numbered_line(sans),
                        "move": san,
                        "uci": move.uci(),
                        "points": POINTS.get(g["result"], 0.0),
                        "time_class": g["time_class"],
                        "wp_loss": e["wp_loss"] if e else None,
                        "best_uci": e["best_uci"] if e else None,
                        "best_pv": e["best_pv"] if e else None,
                    }
                )
            sans.append(san)
            board.push(move)
        start = numbered_line(sans[:4])
        for r in game_rows:
            r["start"] = start
        rows.extend(game_rows)
    df = pd.DataFrame(rows)
    if not df.empty:
        df["wp_loss"] = df.wp_loss.astype(float)
    return df


def _mode(s: pd.Series):
    s = s.dropna()
    return s.mode().iloc[0] if not s.empty else None


def _engine_suggestion(group: pd.DataFrame) -> tuple[str | None, str | None]:
    """Most common engine best move in this position, as SAN, plus its line."""
    analysed = group[group.best_uci.notna()]
    if analysed.empty:
        return None, None
    best = _mode(analysed.best_uci)
    row = analysed[analysed.best_uci == best].iloc[0]
    line = pv_to_san(row.fen, row.best_pv)
    board = chess.Board(row.fen)
    return board.san(chess.Move.from_uci(best)), line


def recurring_decisions(
    df: pd.DataFrame, min_times: int = 3, min_loss: float = 5.0, min_analysed: int = 2
) -> pd.DataFrame:
    """Same move in the same position, played repeatedly, losing at least `min_loss` win-% on average."""
    cols = ["color", "line", "move", "times", "reached", "analysed", "avg_loss", "score",
            "engine_move", "engine_line", "board", "games", "cost"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    reached = df.groupby(["color", "key"]).size().rename("reached")
    out = []
    for (color, key, move), grp in df.groupby(["color", "key", "move"]):
        times, analysed = len(grp), int(grp.wp_loss.notna().sum())
        avg_loss = grp.wp_loss.mean()
        if times < min_times or analysed < min_analysed or not avg_loss >= min_loss:
            continue
        engine_move, engine_line = _engine_suggestion(df[(df.color == color) & (df.key == key)])
        if engine_move == move:
            continue  # the engine's own choice; the loss comes from depth noise
        out.append(
            {
                "color": color,
                "line": _mode(grp.line),
                "move": move,
                "times": times,
                "reached": int(reached[(color, key)]),
                "analysed": analysed,
                "avg_loss": round(avg_loss, 1),
                "score": round(grp.points.mean(), 2),
                "engine_move": engine_move,
                "engine_line": engine_line,
                "board": lichess_url(grp.fen.iloc[0]),
                "games": list(grp.game_url.head(5)),
                "cost": round(times * avg_loss, 1),
            }
        )
    res = pd.DataFrame(out, columns=cols)
    return res.sort_values("cost", ascending=False).reset_index(drop=True)


def _move_counts(moves: pd.Series) -> str:
    return ", ".join(f"{m} {n}×" for m, n in moves.value_counts().items())


def problem_positions(
    df: pd.DataFrame, min_times: int = 3, min_loss: float = 8.0, min_analysed: int = 2
) -> pd.DataFrame:
    """Positions where my average loss is high, whichever move I choose."""
    cols = ["color", "line", "times", "analysed", "avg_loss", "score", "my_moves",
            "engine_move", "engine_line", "board", "cost"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    out = []
    for (color, key), grp in df.groupby(["color", "key"]):
        times, analysed = len(grp), int(grp.wp_loss.notna().sum())
        avg_loss = grp.wp_loss.mean()
        if times < min_times or analysed < min_analysed or not avg_loss >= min_loss:
            continue
        engine_move, engine_line = _engine_suggestion(grp)
        out.append(
            {
                "color": color,
                "line": _mode(grp.line),
                "times": times,
                "analysed": analysed,
                "avg_loss": round(avg_loss, 1),
                "score": round(grp.points.mean(), 2),
                "my_moves": _move_counts(grp.move),
                "engine_move": engine_move,
                "engine_line": engine_line,
                "board": lichess_url(grp.fen.iloc[0]),
                "cost": round(times * avg_loss, 1),
            }
        )
    res = pd.DataFrame(out, columns=cols)
    return res.sort_values("cost", ascending=False).reset_index(drop=True)


def inconsistent_positions(
    df: pd.DataFrame, min_times: int = 4, min_moves: int = 3, max_top_share: float = 0.6
) -> pd.DataFrame:
    """Positions I reach often but answer differently each time: no fixed repertoire yet.

    Only "real" alternatives count (played at least twice and in at least 10% of the
    cases), and no single move may be my clear main choice (> `max_top_share`).
    Choosing 1.e4 and 1.d4 equally is two real alternatives, so it is not flagged.
    """
    cols = ["color", "line", "times", "different_moves", "main_move_share", "my_moves", "board"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    out = []
    for (color, key), grp in df.groupby(["color", "key"]):
        times = len(grp)
        if times < min_times:
            continue
        counts = grp.move.value_counts()
        real = counts[counts >= max(2, 0.1 * times)]
        top_share = counts.iloc[0] / times
        if len(real) >= min_moves and top_share <= max_top_share:
            out.append(
                {
                    "color": color,
                    "line": _mode(grp.line),
                    "times": times,
                    "different_moves": len(real),
                    "main_move_share": round(top_share, 2),
                    "my_moves": _move_counts(grp.move),
                    "board": lichess_url(grp.fen.iloc[0]),
                }
            )
    res = pd.DataFrame(out, columns=cols)
    return res.sort_values("times", ascending=False).reset_index(drop=True)


def knowledge_depth(df: pd.DataFrame, min_games: int = 5, mistake_loss: float = 10.0) -> pd.DataFrame:
    """Per opening line (first two moves each) and colour: how early does my first mistake come?"""
    cols = ["color", "start", "games", "with_early_mistake", "share", "median_first_mistake_move"]
    analysed = df[df.wp_loss.notna()] if not df.empty else df
    if analysed.empty:
        return pd.DataFrame(columns=cols)
    out = []
    for (color, start), grp in analysed.groupby(["color", "start"]):
        games = grp.game_url.nunique()
        if games < min_games:
            continue
        first = grp[grp.wp_loss >= mistake_loss].groupby("game_url").ply.min()
        out.append(
            {
                "color": color,
                "start": start,
                "games": games,
                "with_early_mistake": len(first),
                "share": round(len(first) / games, 2),
                "median_first_mistake_move": int(first.median() // 2 + 1) if len(first) else None,
            }
        )
    res = pd.DataFrame(out, columns=cols)
    return res.sort_values(["share", "games"], ascending=False).reset_index(drop=True)


def summarize(
    con: sqlite3.Connection,
    max_moves: int = 15,
    min_times: int = 3,
    time_class: str | None = None,
    color: str | None = None,
) -> dict:
    df = opening_decisions(con, max_moves, time_class)
    if color and not df.empty:
        df = df[df.color == color]
    return {
        "games": int(df.game_url.nunique()) if not df.empty else 0,
        "analysed_games": int(df[df.wp_loss.notna()].game_url.nunique()) if not df.empty else 0,
        "recurring_decisions": recurring_decisions(df, min_times),
        "problem_positions": problem_positions(df, min_times),
        "inconsistent_positions": inconsistent_positions(df, max(min_times, 4)),
        "knowledge_depth": knowledge_depth(df),
    }
