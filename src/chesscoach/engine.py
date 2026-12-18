"""Run Stockfish over every position of a game and store per-move evaluations."""

from __future__ import annotations

import io
import sqlite3
import time

import chess
import chess.engine
import chess.pgn

from .config import Settings
from .winprob import MATE_CP, judgment, win_pct


def parse_time_control(tc: str | None) -> tuple[float | None, float]:
    """'180+2' -> (180, 2). Daily games ('1/259200') have no meaningful clock -> (None, 0)."""
    if not tc or "/" in tc:
        return None, 0.0
    base, _, inc = tc.partition("+")
    try:
        return float(base), float(inc or 0)
    except ValueError:
        return None, 0.0


def extract_moves(pgn: str, time_control: str | None = None) -> tuple[list[dict], chess.Board]:
    """Moves of the main line with FEN and clock data. No engine needed."""
    game = chess.pgn.read_game(io.StringIO(pgn))
    if game is None:
        return [], chess.Board()
    base, inc = parse_time_control(time_control or game.headers.get("TimeControl"))
    last_clock = {chess.WHITE: base, chess.BLACK: base}
    board = game.board()
    rows = []
    for ply, node in enumerate(game.mainline()):
        move = node.move
        mover = board.turn
        clock_after = node.clock()  # from chess.com's {[%clk 0:02:59.9]} comments
        clock_before = last_clock[mover]
        spent = None
        if clock_before is not None and clock_after is not None:
            spent = max(0.0, clock_before - clock_after + inc)
        rows.append(
            {
                "ply": ply,
                "mover": "white" if mover == chess.WHITE else "black",
                "san": board.san(move),
                "uci": move.uci(),
                "fen_before": board.fen(),
                "clock_before": clock_before,
                "clock_after": clock_after,
                "time_spent": spent,
            }
        )
        if clock_after is not None:
            last_clock[mover] = clock_after
        board.push(move)
    return rows, board


def _terminal_cp(board: chess.Board) -> int | None:
    if board.is_checkmate():
        return -MATE_CP if board.turn == chess.WHITE else MATE_CP
    if board.is_game_over(claim_draw=False):
        return 0
    return None


def _evaluate(engine: chess.engine.SimpleEngine, board: chess.Board, limit: chess.engine.Limit):
    terminal = _terminal_cp(board)
    if terminal is not None:
        return terminal, []
    info = engine.analyse(board, limit)
    return info["score"].white().score(mate_score=MATE_CP), info.get("pv", [])


def analyze_game(engine, pgn: str, my_color: str, time_control: str | None, limit) -> list[dict]:
    rows, final_board = extract_moves(pgn, time_control)
    boards = [chess.Board(r["fen_before"]) for r in rows] + [final_board]
    evals = [_evaluate(engine, b, limit) for b in boards]
    for i, r in enumerate(rows):
        cp_before, pv = evals[i]
        cp_after = evals[i + 1][0]
        sign = 1 if r["mover"] == "white" else -1
        wp_before, wp_after = win_pct(sign * cp_before), win_pct(sign * cp_after)
        best = pv[0].uci() if pv else None
        loss = 0.0 if best == r["uci"] else max(0.0, wp_before - wp_after)
        r.update(
            is_mine=int(r["mover"] == my_color),
            cp_before=cp_before,
            cp_after=cp_after,
            best_uci=best,
            best_pv=" ".join(m.uci() for m in pv[:8]),
            wp_before=wp_before,
            wp_after=wp_after,
            wp_loss=loss,
            judgment=judgment(loss),
        )
    return rows


def analyze_pending(
    con: sqlite3.Connection,
    settings: Settings,
    depth: int | None = None,
    max_games: int | None = None,
    time_class: str | None = None,
) -> int:
    """Analyse every game not yet analysed at `depth` (newest first). Safe to interrupt."""
    if not settings.stockfish_path:
        raise SystemExit("Stockfish not found. Install it (brew install stockfish) or set STOCKFISH_PATH.")
    depth = depth or settings.engine_depth
    sql = "SELECT url, pgn, color, time_control FROM games WHERE (analyzed_depth IS NULL OR analyzed_depth < ?)"
    params: list = [depth]
    if time_class:
        sql += " AND time_class = ?"
        params.append(time_class)
    sql += " ORDER BY end_time DESC"
    if max_games:
        sql += " LIMIT ?"
        params.append(max_games)
    games = con.execute(sql, params).fetchall()

    limit = chess.engine.Limit(depth=depth)
    done = 0
    with chess.engine.SimpleEngine.popen_uci(settings.stockfish_path) as engine:
        engine.configure({"Threads": settings.engine_threads, "Hash": settings.engine_hash_mb})
        for g in games:
            t0 = time.time()
            rows = analyze_game(engine, g["pgn"], g["color"], g["time_control"], limit)
            con.execute("DELETE FROM moves WHERE game_url = ?", (g["url"],))
            con.executemany(
                """INSERT INTO moves (game_url, ply, mover, is_mine, san, uci, fen_before, clock_before,
                   clock_after, time_spent, cp_before, cp_after, best_uci, best_pv, wp_before, wp_after,
                   wp_loss, judgment)
                   VALUES (:game_url, :ply, :mover, :is_mine, :san, :uci, :fen_before, :clock_before,
                   :clock_after, :time_spent, :cp_before, :cp_after, :best_uci, :best_pv, :wp_before,
                   :wp_after, :wp_loss, :judgment)""",
                [{**r, "game_url": g["url"]} for r in rows],
            )
            con.execute("UPDATE games SET analyzed_depth = ? WHERE url = ?", (depth, g["url"]))
            con.commit()
            done += 1
            print(f"  [{done}/{len(games)}] {g['url']} ({len(rows)} plies, {time.time() - t0:.1f}s)")
    return done
