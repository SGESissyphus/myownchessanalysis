"""Load all my analysed mistakes into one DataFrame with features, weights and labels."""

from __future__ import annotations

import sqlite3

import pandas as pd

from .engine import parse_time_control
from .features import move_features
from .mistake_types.weak_labels import weak_label
from .significance import SignificanceConfig, weight

MOTIFS = [
    ("allows_mate", "allowed_mate"),
    ("best_is_mate", "missed_mate"),
    ("reply_line_fork", "allowed_fork"),
    ("best_line_fork", "missed_fork"),
]


def total_analyzed_games(con: sqlite3.Connection) -> int:
    return con.execute("SELECT COUNT(*) FROM games WHERE analyzed_depth IS NOT NULL").fetchone()[0]


def load_mistakes(
    con: sqlite3.Connection,
    judgments: tuple[str, ...] = ("mistake", "blunder"),
    cfg: SignificanceConfig | None = None,
) -> pd.DataFrame:
    rows = con.execute(
        f"""SELECT m.*, n.best_pv AS next_best_pv, g.time_control, g.time_class, g.opening,
                   g.color, g.result, g.end_time
            FROM moves m
            JOIN games g ON g.url = m.game_url
            LEFT JOIN moves n ON n.game_url = m.game_url AND n.ply = m.ply + 1
            WHERE m.is_mine = 1 AND m.judgment IN ({','.join('?' * len(judgments))})""",
        judgments,
    ).fetchall()

    records = []
    for r in rows:
        r = dict(r)
        base, _ = parse_time_control(r["time_control"])
        f = move_features(r, r["next_best_pv"], base)
        w, reasons = weight(f, r["wp_after"], r["time_class"], cfg)
        motif = next((name for col, name in MOTIFS if f[col]), "none")
        label, rule = weak_label(f)
        records.append(
            {
                **{k: r[k] for k in ("game_url", "ply", "san", "uci", "fen_before", "best_uci", "best_pv",
                                     "judgment", "wp_after", "clock_before", "time_class", "opening",
                                     "color", "result", "end_time")},
                **f,
                "motif": motif,
                "weight": w,
                "discounted_by": ",".join(reasons),
                "weak_label": label,
                "weak_rule": rule,
            }
        )
    df = pd.DataFrame.from_records(records)
    if df.empty:
        return df

    labels = pd.read_sql_query("SELECT game_url, ply, source, label, confidence FROM labels", con)
    for source in ("manual", "model"):
        part = labels[labels.source == source].rename(
            columns={"label": f"{source}_label", "confidence": f"{source}_conf"}
        )[["game_url", "ply", f"{source}_label", f"{source}_conf"]]
        df = df.merge(part, on=["game_url", "ply"], how="left")
    # Best available label: my own > trained model > rules.
    df["label"] = df.manual_label.fillna(df.model_label).fillna(df.weak_label)
    return df
