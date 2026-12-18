"""Mistake-type classifier: what *kind* of mistake was it?

Pipeline:
1. weak_labels.py  - hand-written rules give every mistake a first guess.
2. label_cli.py    - I label mistakes myself in the terminal (ground truth).
3. train.py        - a gradient-boosting model learns from my labels,
                     evaluated with cross-validation grouped by game.
4. predict.py      - the model labels all remaining mistakes.
"""
