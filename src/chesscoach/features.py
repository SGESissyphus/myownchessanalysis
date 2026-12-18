"""Features of a single move: game phase, clock, material and simple tactical motifs.

These feed both the significance weighting, the rule-based (weak) mistake labels
and the trained mistake-type classifier.
"""

from __future__ import annotations

import chess

from .winprob import MATE_CP

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}

# Columns the classifier trains on (all numeric). Keep in sync with move_features().
FEATURE_COLUMNS = [
    "ply",
    "phase_opening",
    "phase_middlegame",
    "phase_endgame",
    "pieces_on_board",
    "material_balance",
    "legal_moves",
    "in_check",
    "cp_before",
    "wp_before",
    "wp_loss",
    "played_capture",
    "played_check",
    "best_capture",
    "best_check",
    "best_line_swing",
    "reply_line_swing",
    "best_line_fork",
    "reply_line_fork",
    "best_is_mate",
    "allows_mate",
    "clock_frac",
    "time_spent",
    "time_spent_frac",
    "in_time_trouble",
]


def material(board: chess.Board, color: chess.Color) -> int:
    return sum(len(board.pieces(pt, color)) * v for pt, v in VALUES.items())


def balance(board: chess.Board, color: chess.Color) -> int:
    return material(board, color) - material(board, not color)


def pieces_on_board(board: chess.Board) -> int:
    """Knights, bishops, rooks and queens of both sides."""
    return sum(
        len(board.pieces(pt, c))
        for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
        for c in (chess.WHITE, chess.BLACK)
    )


def phase(board: chess.Board) -> str:
    if pieces_on_board(board) <= 6:
        return "endgame"
    if board.fullmove_number <= 12:
        return "opening"
    return "middlegame"


def _parse_line(board: chess.Board, uci_line: str | None, plies: int) -> list[chess.Move]:
    return [chess.Move.from_uci(u) for u in (uci_line or "").split()[:plies]]


def line_material_swing(fen: str, uci_line: str | None, pov: chess.Color, plies: int = 6) -> int:
    """Material gained by `pov` along an engine line, measured at the last quiet point.

    "Quiet" means the next move of the line is not a capture, so we do not
    measure in the middle of an exchange.
    """
    board = chess.Board(fen)
    start = balance(board, pov)
    moves = _parse_line(board, uci_line, plies)
    result = start
    for i, mv in enumerate(moves):
        if not board.is_legal(mv):
            break
        board.push(mv)
        nxt = moves[i + 1] if i + 1 < len(moves) else None
        if nxt is None or not (board.is_legal(nxt) and board.is_capture(nxt)):
            result = balance(board, pov)
    return result - start


def is_fork(board: chess.Board, square: chess.Square) -> bool:
    """Piece on `square` attacks two or more valuable targets (king, higher value or undefended)."""
    piece = board.piece_at(square)
    if piece is None:
        return False
    targets = 0
    for sq in board.attacks(square):
        t = board.piece_at(sq)
        if t is None or t.color == piece.color:
            continue
        if t.piece_type == chess.KING:
            targets += 1
        elif VALUES[t.piece_type] >= 3 and (
            VALUES[t.piece_type] > VALUES[piece.piece_type] or not board.is_attacked_by(t.color, sq)
        ):
            targets += 1
    return targets >= 2


def line_has_fork(fen: str, uci_line: str | None, by: chess.Color, plies: int = 3) -> bool:
    board = chess.Board(fen)
    for mv in _parse_line(board, uci_line, plies):
        if not board.is_legal(mv):
            return False
        mover = board.turn
        board.push(mv)
        if mover == by and is_fork(board, mv.to_square):
            return True
    return False


def in_time_trouble(clock: float | None, base: float | None, frac: float = 0.10, floor: float = 10.0) -> bool:
    """Less than 10% of the starting time left (at least 10 s). Daily games never count."""
    if clock is None or base is None:
        return False
    return clock < max(frac * base, floor)


def pv_to_san(fen: str, uci_line: str | None, plies: int = 6) -> str:
    board = chess.Board(fen)
    out = []
    for mv in _parse_line(board, uci_line, plies):
        if not board.is_legal(mv):
            break
        prefix = f"{board.fullmove_number}." if board.turn == chess.WHITE else ""
        if not out and board.turn == chess.BLACK:
            prefix = f"{board.fullmove_number}..."
        out.append(prefix + board.san(mv))
        board.push(mv)
    return " ".join(out)


def move_features(row: dict, next_best_pv: str | None, base_seconds: float | None) -> dict:
    """Features for one of my moves. `next_best_pv` = engine's best line for the opponent afterwards."""
    board = chess.Board(row["fen_before"])
    pov = board.turn
    sign = 1 if pov == chess.WHITE else -1
    played = chess.Move.from_uci(row["uci"])
    best = chess.Move.from_uci(row["best_uci"]) if row.get("best_uci") else None
    after = board.copy()
    after.push(played)

    ph = phase(board)
    cp_before = sign * (row["cp_before"] or 0)
    cp_after = sign * (row["cp_after"] or 0)
    clock, spent = row.get("clock_before"), row.get("time_spent")

    return {
        "phase": ph,
        "ply": row["ply"],
        "phase_opening": int(ph == "opening"),
        "phase_middlegame": int(ph == "middlegame"),
        "phase_endgame": int(ph == "endgame"),
        "pieces_on_board": pieces_on_board(board),
        "material_balance": balance(board, pov),
        "legal_moves": board.legal_moves.count(),
        "in_check": int(board.is_check()),
        "cp_before": max(-1500, min(1500, cp_before)),
        "wp_before": row["wp_before"],
        "wp_loss": row["wp_loss"],
        "played_capture": int(board.is_capture(played)),
        "played_check": int(board.gives_check(played)),
        "best_capture": int(bool(best) and board.is_capture(best)),
        "best_check": int(bool(best) and board.gives_check(best)),
        "best_line_swing": line_material_swing(row["fen_before"], row.get("best_pv"), pov),
        "reply_line_swing": line_material_swing(after.fen(), next_best_pv, not pov),
        "best_line_fork": int(line_has_fork(row["fen_before"], row.get("best_pv"), pov)),
        "reply_line_fork": int(line_has_fork(after.fen(), next_best_pv, not pov)),
        "best_is_mate": int(cp_before >= MATE_CP - 100),
        "allows_mate": int(cp_after <= -(MATE_CP - 100)),
        "clock_frac": (clock / base_seconds) if clock is not None and base_seconds else 1.0,
        "time_spent": spent or 0.0,
        "time_spent_frac": (spent / clock) if spent is not None and clock else 0.0,
        "in_time_trouble": int(in_time_trouble(clock, base_seconds)),
    }
