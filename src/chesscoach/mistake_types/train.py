"""Train the mistake-type classifier on my manual labels.

Evaluation is grouped by game (GroupKFold): mistakes from the same game never
end up in both train and test, otherwise the score would be too optimistic.
The rule-based labels are reported on the same data as the baseline to beat.
"""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import classification_report, f1_score
from sklearn.model_selection import GroupKFold

from ..features import FEATURE_COLUMNS

MODEL_FILE = "mistake_type.joblib"


def _model() -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=200, learning_rate=0.05, max_leaf_nodes=15, class_weight="balanced", random_state=0
    )


def _fit(train: pd.DataFrame, weak: pd.DataFrame | None, weak_weight: float):
    X, y = train[FEATURE_COLUMNS].astype(float), train.manual_label
    w = np.ones(len(train))
    if weak is not None and not weak.empty:
        X = pd.concat([X, weak[FEATURE_COLUMNS].astype(float)])
        y = pd.concat([y, weak.weak_label])
        w = np.concatenate([w, np.full(len(weak), weak_weight)])
    return _model().fit(X, y, sample_weight=w)


def train(
    df: pd.DataFrame,
    models_dir: Path,
    include_weak: bool = False,
    weak_weight: float = 0.3,
    min_labels: int = 60,
    n_splits: int = 5,
) -> dict:
    manual = df[df.manual_label.notna()].reset_index(drop=True)
    if len(manual) < min_labels:
        raise SystemExit(
            f"Only {len(manual)} manual labels. Label at least {min_labels} with `chesscoach label` first."
        )
    weak_pool = df[df.manual_label.isna()] if include_weak else None

    # Cross-validated predictions, grouped by game.
    groups = manual.game_url
    n_splits = min(n_splits, groups.nunique())
    pred = pd.Series(index=manual.index, dtype=object)
    for tr, te in GroupKFold(n_splits=n_splits).split(manual, groups=groups):
        test_games = set(manual.loc[te, "game_url"])
        weak = weak_pool[~weak_pool.game_url.isin(test_games)] if weak_pool is not None else None
        pred.loc[te] = _fit(manual.loc[tr], weak, weak_weight).predict(manual.loc[te, FEATURE_COLUMNS].astype(float))

    y = manual.manual_label
    model_f1 = f1_score(y, pred, average="macro", zero_division=0)
    rules_f1 = f1_score(y, manual.weak_label, average="macro", zero_division=0)
    print(f"Manual labels: {len(manual)} from {groups.nunique()} games, {n_splits}-fold grouped CV")
    print("\n--- Trained model (cross-validated) ---")
    print(classification_report(y, pred, zero_division=0))
    print("--- Rule-based baseline ---")
    print(classification_report(y, manual.weak_label, zero_division=0))
    print(f"Macro F1: model {model_f1:.3f} vs rules {rules_f1:.3f}")

    final = _fit(manual, weak_pool, weak_weight)
    models_dir.mkdir(parents=True, exist_ok=True)
    path = models_dir / MODEL_FILE
    joblib.dump({"model": final, "features": FEATURE_COLUMNS, "n_labels": len(manual)}, path)
    print(f"Saved model to {path}")
    return {"model_macro_f1": model_f1, "rules_macro_f1": rules_f1, "path": str(path)}
