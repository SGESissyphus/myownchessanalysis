"""Command line: chesscoach fetch | analyze | patterns | openings | label | train | predict | report | status"""

from __future__ import annotations

import argparse

import pandas as pd

from . import db
from .config import Settings


def _mistakes(con, args):
    from .dataset import load_mistakes, total_analyzed_games

    judgments = ("inaccuracy", "mistake", "blunder") if getattr(args, "inaccuracies", False) else ("mistake", "blunder")
    return load_mistakes(con, judgments), total_analyzed_games(con)


def cmd_status(con, settings, args):
    games = con.execute("SELECT COUNT(*), SUM(analyzed_depth IS NOT NULL) FROM games").fetchone()
    by_class = con.execute("SELECT time_class, COUNT(*) FROM games GROUP BY time_class").fetchall()
    labels = con.execute("SELECT source, COUNT(*) FROM labels GROUP BY source").fetchall()
    print(f"Games: {games[0]} ({games[1] or 0} analysed)")
    print("By time class: " + ", ".join(f"{r[0]} {r[1]}" for r in by_class))
    print("Labels: " + (", ".join(f"{r[0]} {r[1]}" for r in labels) or "none"))
    print(f"Stockfish: {settings.stockfish_path or 'NOT FOUND'}")


def cmd_fetch(con, settings, args):
    from .fetch import fetch_all

    user = args.user or settings.username
    if not user:
        raise SystemExit("Give --user or set CHESSCOM_USERNAME.")
    print(f"Fetching games of {user} ...")
    print(f"{fetch_all(con, user)} new games stored.")


def cmd_analyze(con, settings, args):
    from .engine import analyze_pending

    n = analyze_pending(con, settings, depth=args.depth, max_games=args.max_games, time_class=args.time_class)
    print(f"Analysed {n} games.")


def cmd_patterns(con, settings, args):
    from .patterns import summarize

    df, total = _mistakes(con, args)
    s = summarize(con, df, total, args.min_games)
    pd.set_option("display.width", 140)
    print(f"{s['analyzed_games']} analysed games, {s['mistakes_considered']} mistakes considered\n")
    for key in ("by_mistake_type", "by_phase", "by_motif", "by_opening", "opening_results"):
        print(f"--- {key} ---")
        print(s[key].head(10).round(2).to_string(index=False) if len(s[key]) else "(nothing recurring yet)")
        print()
    print("--- time_management ---", s["time_management"])
    print("--- discounted_one_offs ---", s["discounted_one_offs"])


def _print_block(title: str, df, render) -> None:
    print(f"\n=== {title} ===")
    if df.empty:
        print("(nothing recurring yet)")
        return
    for i, r in enumerate(df.head(10).itertuples(), 1):
        print(f"\n{i}. " + render(r))


def cmd_openings(con, settings, args):
    from .openings import summarize

    s = summarize(con, args.max_moves, args.min_times, args.time_class, args.color)
    print(f"{s['games']} games, {s['analysed_games']} analysed, first {args.max_moves} moves")

    _print_block(
        "Recurring opening decisions (same position, same move, loses every time)",
        s["recurring_decisions"],
        lambda r: (
            f"[{r.color}] after {r.line or '(start)'}\n"
            f"   you play {r.move}  {r.times}× (of {r.reached}× reached)  "
            f"-{r.avg_loss:.0f}% win chance on average  you score {r.score:.0%}\n"
            f"   engine: {r.engine_line}\n   {r.board}"
        ),
    )
    _print_block(
        "Problem positions (high loss whatever you play)",
        s["problem_positions"],
        lambda r: (
            f"[{r.color}] after {r.line or '(start)'}  reached {r.times}×\n"
            f"   your moves: {r.my_moves}  -{r.avg_loss:.0f}% on average  you score {r.score:.0%}\n"
            f"   engine: {r.engine_line}\n   {r.board}"
        ),
    )
    _print_block(
        "No fixed answer yet (different move each time)",
        s["inconsistent_positions"],
        lambda r: f"[{r.color}] after {r.line or '(start)'}  reached {r.times}×\n   your moves: {r.my_moves}",
    )
    print("\n=== How deep you know your lines (first mistake = 10%+ lost) ===")
    kd = s["knowledge_depth"]
    print(kd.head(15).to_string(index=False) if len(kd) else "(not enough analysed games yet)")


def cmd_label(con, settings, args):
    from .mistake_types.label_cli import run

    df, _ = _mistakes(con, args)
    run(con, df, args.n)


def cmd_train(con, settings, args):
    from .mistake_types.train import train

    df, _ = _mistakes(con, args)
    train(df, settings.models_dir, include_weak=args.include_weak, min_labels=args.min_labels)


def cmd_predict(con, settings, args):
    from .mistake_types.predict import predict

    df, _ = _mistakes(con, args)
    print(f"Labelled {predict(con, df, settings.models_dir)} mistakes.")


def cmd_report(con, settings, args):
    from .coach import export_prompt, write_report
    from .patterns import summarize

    df, total = _mistakes(con, args)
    if df.empty:
        raise SystemExit("No analysed mistakes yet. Run fetch and analyze first.")
    summary = summarize(con, df, total, args.min_games)
    from .openings import summarize as summarize_openings

    summary["openings"] = summarize_openings(con)
    if args.export:
        path = export_prompt(summary, df, settings.reports_dir)
        print(f"Prompt written to {path}\nPaste its content into any chat assistant (Claude, ChatGPT, ...).")
        return
    provider = args.provider or settings.coach_provider
    path = write_report(summary, df, settings.reports_dir, provider, args.model or settings.coach_model)
    print(f"Study plan written to {path}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="chesscoach", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="what is stored so far")

    s = sub.add_parser("fetch", help="download my games from chess.com")
    s.add_argument("--user")

    s = sub.add_parser("analyze", help="run Stockfish over games not analysed yet")
    s.add_argument("--depth", type=int)
    s.add_argument("--max-games", type=int)
    s.add_argument("--time-class", choices=["bullet", "blitz", "rapid", "daily"])

    for name, help_ in [("patterns", "show recurring weaknesses"), ("report", "write a study plan with an AI model")]:
        s = sub.add_parser(name, help=help_)
        s.add_argument("--min-games", type=int, default=3, help="a pattern must appear in this many games")
        s.add_argument("--inaccuracies", action="store_true", help="also count inaccuracies")
        if name == "report":
            s.add_argument("--provider", choices=["anthropic", "abacus", "ollama", "openai"],
                           help="who writes the plan (default: CHESSCOACH_PROVIDER or anthropic)")
            s.add_argument("--model", help="model name (default depends on the provider)")
            s.add_argument("--export", action="store_true",
                           help="no API: write the prompt to a file to paste into any chat assistant")

    s = sub.add_parser("openings", help="recurring bad decisions in the opening, by exact position")
    s.add_argument("--color", choices=["white", "black"])
    s.add_argument("--max-moves", type=int, default=15, help="look at the first N moves")
    s.add_argument("--min-times", type=int, default=3, help="a decision must repeat this often")
    s.add_argument("--time-class", choices=["bullet", "blitz", "rapid", "daily"])

    s = sub.add_parser("label", help="label my mistakes by hand")
    s.add_argument("-n", type=int, default=50)

    s = sub.add_parser("train", help="train the mistake-type classifier")
    s.add_argument("--include-weak", action="store_true", help="add rule labels with low weight")
    s.add_argument("--min-labels", type=int, default=60)

    sub.add_parser("predict", help="label all mistakes with the trained classifier")

    args = p.parse_args(argv)
    settings = Settings()
    con = db.connect(settings.db_path)
    globals()[f"cmd_{args.cmd}"](con, settings, args)


if __name__ == "__main__":
    main()
