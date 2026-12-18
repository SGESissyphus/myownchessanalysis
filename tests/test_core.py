import pandas as pd
import pytest

from chesscoach.engine import extract_moves, parse_time_control
from chesscoach.features import in_time_trouble, line_has_fork, line_material_swing, phase, pv_to_san
from chesscoach.fetch import parse_game
from chesscoach.mistake_types.weak_labels import weak_label
from chesscoach.patterns import recurring
from chesscoach.significance import weight
from chesscoach.winprob import judgment, win_pct

import chess

PGN = """[Event "Live Chess"]
[TimeControl "180+2"]

1. e4 {[%clk 0:03:01]} 1... e5 {[%clk 0:02:59]} 2. Nf3 {[%clk 0:02:55]} 2... Nc6 {[%clk 0:02:50]} 1-0
"""


def test_win_pct_symmetric_and_judgment():
    assert win_pct(0) == pytest.approx(50)
    assert win_pct(300) + win_pct(-300) == pytest.approx(100)
    assert win_pct(5000) == win_pct(1000)  # clamped
    assert judgment(4) == "ok" and judgment(12) == "mistake" and judgment(30) == "blunder"


def test_time_control_and_clocks():
    assert parse_time_control("180+2") == (180, 2)
    assert parse_time_control("600") == (600, 0)
    assert parse_time_control("1/259200") == (None, 0)
    rows, board = extract_moves(PGN)
    assert [r["san"] for r in rows] == ["e4", "e5", "Nf3", "Nc6"]
    assert rows[0]["time_spent"] == pytest.approx(1)  # 180 - 181 + 2
    assert rows[2]["clock_before"] == 181 and rows[2]["time_spent"] == pytest.approx(8)


def test_time_trouble():
    assert in_time_trouble(15, 180)
    assert not in_time_trouble(60, 180)
    assert in_time_trouble(9, 60) and not in_time_trouble(12, 60)  # 10 s floor
    assert not in_time_trouble(5, None)  # daily


def test_fork_and_material_swing():
    # White knight on e5 can go to f7, forking the queen on d8 and rook on h8.
    fen = "3qk2r/8/8/4N3/8/8/8/4K3 w - - 0 1"
    assert line_has_fork(fen, "e5f7", chess.WHITE)
    # Nf7, then black moves the king, knight takes the queen.
    assert line_material_swing(fen, "e5f7 e8e7 f7d8", chess.WHITE) == 9
    assert pv_to_san(fen, "e5f7 e8e7") == "1.Nf7 Ke7"


def test_phase():
    assert phase(chess.Board()) == "opening"
    assert phase(chess.Board("4k3/8/8/8/8/8/4P3/4K2R w - - 0 40")) == "endgame"


def _f(**kw):
    base = dict(in_time_trouble=0, wp_before=50.0, time_spent=10.0, allows_mate=0, reply_line_swing=0,
                best_is_mate=0, best_line_swing=0, played_capture=0, played_check=0,
                phase_opening=0, phase_endgame=0)
    return {**base, **kw}


def test_significance():
    assert weight(_f(), 30, "rapid")[0] == 1.0
    w, why = weight(_f(in_time_trouble=1), 30, "rapid")
    assert w == pytest.approx(0.3) and why == ["time_trouble"]
    assert weight(_f(wp_before=97), 85, "rapid")[0] == pytest.approx(0.3)  # still winning
    assert weight(_f(wp_before=97), 40, "rapid")[0] == 1.0  # threw the win away
    assert weight(_f(), 30, "bullet")[0] == pytest.approx(0.5)


def test_weak_labels():
    assert weak_label(_f(in_time_trouble=1, time_spent=1))[0] == "time_pressure"
    assert weak_label(_f(reply_line_swing=3))[0] == "tactic_allowed"
    assert weak_label(_f(best_line_swing=3))[0] == "tactic_missed"
    assert weak_label(_f())[0] == "positional"


def test_recurring_counts_each_game_once_and_needs_min_games():
    df = pd.DataFrame(
        {
            "label": ["tactic_allowed"] * 5 + ["positional"] * 3,
            "game_url": ["g1", "g1", "g1", "g1", "g1", "g2", "g3", "g4"],
            "weight": [1.0] * 8,
            "wp_loss": [20.0] * 8,
        }
    )
    out = recurring(df, "label", total_games=10, min_games=3)
    assert list(out.label) == ["positional"]  # 5 blunders in one game are not a pattern
    assert out.games.iloc[0] == 3


def test_parse_game():
    g = {
        "url": "https://www.chess.com/game/live/1",
        "pgn": PGN.replace("[TimeControl", '[ECOUrl "https://www.chess.com/openings/Kings-Pawn-Opening"]\n[TimeControl'),
        "rules": "chess",
        "time_class": "blitz",
        "time_control": "180+2",
        "end_time": 1,
        "white": {"username": "Example_Player", "rating": 1500, "result": "win"},
        "black": {"username": "other", "rating": 1480, "result": "resigned"},
    }
    row = parse_game("example_player", g)
    assert row["color"] == "white" and row["result"] == "win"
    assert row["opening"] == "Kings Pawn Opening"
    assert parse_game("example_player", {**g, "rules": "chess960"}) is None


def test_openai_compatible_provider_sends_system_and_prompt(monkeypatch):
    import sys
    import types

    from chesscoach import coach

    sent = {}

    class FakeOpenAI:
        def __init__(self, base_url, api_key):
            sent.update(base_url=base_url, api_key=api_key)
            self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self.create))

        def create(self, model, messages):
            sent.update(model=model, messages=messages)
            msg = types.SimpleNamespace(content="plan")
            return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg, finish_reason="stop")])

    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=FakeOpenAI))
    monkeypatch.setenv("ABACUS_API_KEY", "test-key")
    url, key_env, model = coach.PROVIDERS["abacus"]
    assert coach._ask_openai_compatible("data", model, url, key_env) == "plan"
    assert sent["base_url"] == "https://routellm.abacus.ai/v1" and sent["api_key"] == "test-key"
    assert sent["messages"][0]["role"] == "system" and sent["messages"][1]["content"] == "data"

    monkeypatch.delenv("ABACUS_API_KEY")
    with pytest.raises(SystemExit, match="ABACUS_API_KEY"):
        coach._ask_openai_compatible("data", model, url, key_env)
