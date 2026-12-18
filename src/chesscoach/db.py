"""SQLite storage: games, per-move engine analysis and mistake labels."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS archives (
    url TEXT PRIMARY KEY,
    fetched_at INTEGER,
    complete INTEGER            -- 1 once the month is over and will not change any more
);

CREATE TABLE IF NOT EXISTS games (
    url TEXT PRIMARY KEY,
    username TEXT,
    color TEXT,                 -- the colour I played
    time_class TEXT,            -- bullet / blitz / rapid / daily
    time_control TEXT,          -- e.g. "180+2"
    end_time INTEGER,
    result TEXT,                -- win / draw / loss (from my side)
    my_rating INTEGER,
    opp_rating INTEGER,
    opening TEXT,
    eco TEXT,
    pgn TEXT,
    analyzed_depth INTEGER      -- NULL until the engine has analysed the game
);

CREATE TABLE IF NOT EXISTS moves (
    game_url TEXT,
    ply INTEGER,
    mover TEXT,
    is_mine INTEGER,
    san TEXT,
    uci TEXT,
    fen_before TEXT,
    clock_before REAL,          -- seconds on the mover's clock before the move
    clock_after REAL,
    time_spent REAL,
    cp_before INTEGER,          -- centipawns, white's point of view, mate = +-10000
    cp_after INTEGER,
    best_uci TEXT,
    best_pv TEXT,               -- engine's best line from fen_before, space-separated UCI
    wp_before REAL,             -- win % for the mover
    wp_after REAL,
    wp_loss REAL,
    judgment TEXT,              -- ok / inaccuracy / mistake / blunder
    PRIMARY KEY (game_url, ply)
);

CREATE TABLE IF NOT EXISTS labels (
    game_url TEXT,
    ply INTEGER,
    source TEXT,                -- manual / model
    label TEXT,
    confidence REAL,
    created_at INTEGER,
    PRIMARY KEY (game_url, ply, source)
);

CREATE INDEX IF NOT EXISTS moves_mine ON moves (is_mine, judgment);
"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con
