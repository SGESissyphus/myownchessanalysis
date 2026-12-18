"""Label every mistake with the trained classifier."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import joblib
import pandas as pd

from .train import MODEL_FILE


def predict(con: sqlite3.Connection, df: pd.DataFrame, models_dir: Path) -> int:
    path = models_dir / MODEL_FILE
    if not path.exists():
        raise SystemExit("No trained model yet. Run `chesscoach train` first.")
    bundle = joblib.load(path)
    model, features = bundle["model"], bundle["features"]
    if df.empty:
        return 0
    proba = model.predict_proba(df[features].astype(float))
    labels = model.classes_[proba.argmax(axis=1)]
    now = int(time.time())
    con.execute("DELETE FROM labels WHERE source = 'model'")
    con.executemany(
        "INSERT INTO labels VALUES (?, ?, 'model', ?, ?, ?)",
        [
            (url, int(ply), str(lab), float(p.max()), now)
            for url, ply, lab, p in zip(df.game_url, df.ply, labels, proba)
        ],
    )
    con.commit()
    return len(df)
