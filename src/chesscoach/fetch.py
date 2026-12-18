"""Download all my games from the public chess.com API (no login needed).

API docs: https://www.chess.com/news/view/published-data-api
"""

from __future__ import annotations

import io
import sqlite3
import time

import chess.pgn
import requests

ARCHIVES_URL = "https://api.chess.com/pub/player/{user}/games/archives"
HEADERS = {"User-Agent": "myownchessanalysis/0.1 (personal game analysis)"}

DRAW_CODES = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}


def parse_game(username: str, g: dict) -> dict | None:
    """Turn one game object from the archive API into a `games` row. Skips variants."""
    if g.get("rules") != "chess" or not g.get("pgn"):
        return None
    me_white = g["white"]["username"].lower() == username.lower()
    me, opp = (g["white"], g["black"]) if me_white else (g["black"], g["white"])

    if me["result"] == "win":
        result = "win"
    elif me["result"] in DRAW_CODES:
        result = "draw"
    else:
        result = "loss"

    headers = chess.pgn.read_headers(io.StringIO(g["pgn"])) or {}
    eco_url = headers.get("ECOUrl", "")
    opening = eco_url.rstrip("/").rsplit("/", 1)[-1].replace("-", " ") if eco_url else None

    return {
        "url": g["url"],
        "username": username,
        "color": "white" if me_white else "black",
        "time_class": g.get("time_class"),
        "time_control": g.get("time_control"),
        "end_time": g.get("end_time"),
        "result": result,
        "my_rating": me.get("rating"),
        "opp_rating": opp.get("rating"),
        "opening": opening,
        "eco": headers.get("ECO"),
        "pgn": g["pgn"],
    }


def store_game(con: sqlite3.Connection, row: dict) -> bool:
    cur = con.execute(
        f"INSERT OR IGNORE INTO games ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
        tuple(row.values()),
    )
    return cur.rowcount == 1


def fetch_all(con: sqlite3.Connection, username: str, session: requests.Session | None = None) -> int:
    """Fetch every monthly archive not yet stored completely. Returns the number of new games."""
    s = session or requests.Session()
    s.headers.update(HEADERS)

    resp = s.get(ARCHIVES_URL.format(user=username.lower()), timeout=30)
    resp.raise_for_status()
    archives = resp.json()["archives"]

    done = {r["url"] for r in con.execute("SELECT url FROM archives WHERE complete = 1")}
    current_month = time.strftime("%Y/%m", time.gmtime())
    new = 0
    for url in archives:
        if url in done:
            continue
        r = s.get(url, timeout=60)
        r.raise_for_status()
        for g in r.json().get("games", []):
            row = parse_game(username, g)
            if row and store_game(con, row):
                new += 1
        complete = not url.endswith(current_month)
        con.execute(
            "INSERT OR REPLACE INTO archives VALUES (?, ?, ?)", (url, int(time.time()), int(complete))
        )
        con.commit()
        print(f"  {url.rsplit('/', 2)[-2]}/{url.rsplit('/', 1)[-1]}: {new} new games so far")
        time.sleep(0.3)  # chess.com asks clients to make requests one after another
    return new
