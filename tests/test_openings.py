import chess
import pytest

from chesscoach import db, openings


def _game(con, url, moves, result="loss", color="white"):
    pgn = f'[Event "t"]\n[TimeControl "600"]\n\n{moves} *\n'
    con.execute(
        "INSERT INTO games (url, color, time_class, time_control, result, pgn) VALUES (?, ?, 'rapid', '600', ?, ?)",
        (url, color, result, pgn),
    )


def _eval(con, url, ply, loss, best_uci, best_pv):
    con.execute(
        "INSERT INTO moves (game_url, ply, is_mine, wp_loss, best_uci, best_pv) VALUES (?, ?, 1, ?, ?, ?)",
        (url, ply, loss, best_uci, best_pv),
    )


@pytest.fixture
def con(tmp_path):
    c = db.connect(tmp_path / "t.sqlite")
    # Three games: after 1.e4 e5 2.Nf3 Nc6 I (White) play 3.Bc4; the "engine" prefers 3.Bb5.
    for i, order in enumerate(["1. e4 e5 2. Nf3 Nc6 3. Bc4", "1. Nf3 Nc6 2. e4 e5 3. Bc4", "1. e4 e5 2. Nf3 Nc6 3. Bc4"]):
        url = f"g{i}"
        _game(c, url, order)
        _eval(c, url, 0, 0.0, None, None)
        _eval(c, url, 2, 0.0, None, None)
        _eval(c, url, 4, 8.0, "f1b5", "f1b5 a7a6")
    # One game where I answer differently: not a recurring decision.
    _game(c, "g9", "1. e4 e5 2. Nf3 Nc6 3. d4", result="win")
    c.commit()
    return c


def test_position_key_ignores_move_order():
    a, b = chess.Board(), chess.Board()
    for m in ["e4", "e5", "Nf3", "Nc6"]:
        a.push_san(m)
    for m in ["Nf3", "Nc6", "e4", "e5"]:
        b.push_san(m)
    assert openings.position_key(a) == openings.position_key(b)


def test_recurring_decision_found_across_transpositions(con):
    df = openings.opening_decisions(con, max_moves=3)
    rec = openings.recurring_decisions(df, min_times=3)
    assert len(rec) == 1
    r = rec.iloc[0]
    assert r.move == "Bc4" and r.times == 3 and r.reached == 4
    assert r.avg_loss == pytest.approx(8.0) and r.score == 0.0
    assert r.engine_move == "Bb5" and r.engine_line.startswith("3.Bb5")
    assert r.line == "1.e4 e5 2.Nf3 Nc6"  # most common way I got there


def test_engine_move_is_not_flagged(con):
    con.execute("UPDATE moves SET best_uci = 'f1c4', best_pv = 'f1c4' WHERE ply = 4")
    df = openings.opening_decisions(con, max_moves=3)
    assert openings.recurring_decisions(df, min_times=3).empty


def test_inconsistent_and_problem_positions(con):
    df = openings.opening_decisions(con, max_moves=3)
    # Bc4 3× vs d4 1×: one clear main move, so not inconsistent.
    assert openings.inconsistent_positions(df, min_times=4, min_moves=2).empty
    prob = openings.problem_positions(df, min_times=3, min_loss=5)
    assert prob.iloc[0].times == 4 and prob.iloc[0].avg_loss == pytest.approx(8.0)


def test_knowledge_depth(con):
    df = openings.opening_decisions(con, max_moves=3)
    kd = openings.knowledge_depth(df, min_games=2, mistake_loss=5)
    row = kd[kd.start == "1.e4 e5 2.Nf3 Nc6"].iloc[0]
    assert row.games == 2 and row.with_early_mistake == 2 and row.median_first_mistake_move == 3


def test_inconsistent_needs_real_alternatives():
    import pandas as pd

    def rows(moves):
        return [{"color": "black", "key": "k", "line": "1.e4", "move": m, "fen": chess.STARTING_FEN} for m in moves]

    spread = pd.DataFrame(rows(["d6"] * 4 + ["e5"] * 4 + ["c6"] * 3 + ["c5"] * 3))
    assert len(openings.inconsistent_positions(spread)) == 1
    two_main = pd.DataFrame(rows(["d4"] * 10 + ["e4"] * 10 + ["b4"]))
    assert openings.inconsistent_positions(two_main).empty
    one_main = pd.DataFrame(rows(["Bf4"] * 20 + ["c4"] * 3 + ["Nf3"] * 3))
    assert openings.inconsistent_positions(one_main).empty
