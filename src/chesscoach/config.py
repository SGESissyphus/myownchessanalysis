"""Paths and settings. Everything can be overridden with environment variables."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _data_dir() -> Path:
    return Path(os.environ.get("CHESSCOACH_DATA", ROOT / "data"))


@dataclass
class Settings:
    username: str | None = field(default_factory=lambda: os.environ.get("CHESSCOM_USERNAME"))
    db_path: Path = field(default_factory=lambda: _data_dir() / "games.sqlite")
    models_dir: Path = field(default_factory=lambda: _data_dir() / "models")
    reports_dir: Path = field(default_factory=lambda: ROOT / "reports")
    stockfish_path: str | None = field(
        default_factory=lambda: os.environ.get("STOCKFISH_PATH") or shutil.which("stockfish")
    )
    engine_depth: int = 14
    engine_threads: int = int(os.environ.get("STOCKFISH_THREADS", "4"))
    engine_hash_mb: int = 256
    coach_provider: str = field(default_factory=lambda: os.environ.get("CHESSCOACH_PROVIDER", "anthropic"))
    coach_model: str | None = field(default_factory=lambda: os.environ.get("CHESSCOACH_MODEL"))
