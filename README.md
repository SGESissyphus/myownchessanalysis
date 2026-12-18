# myownchessanalysis

**A personal chess coach for your own chess.com games.**

It downloads all your games, checks every move with the Stockfish engine, and looks
for the mistakes you make *again and again*, not the one-off blunder with 3 seconds on
the clock. You can teach it what kind of mistakes you make, and it can write a study
plan with concepts to learn and examples from your own games.

Everything runs on your own computer. Your games stay in a local database.

![tests](https://github.com/SGESissyphus/myownchessanalysis/actions/workflows/tests.yml/badge.svg)

---

## What you get

```
$ chesscoach patterns

412 analysed games, 1,093 mistakes considered

--- by_mistake_type ---
         label  games  share_of_games  score  avg_wp_loss
tactic_allowed    131            0.32   98.4        24.10
       opening     77            0.19   61.2        16.80
   calculation     54            0.13   40.9        21.35
...
--- time_management --- {'games_with_time_trouble_mistake': 88, 'share_of_games': 0.21, ...}
```

*(Example numbers.)*

- **Recurring weaknesses** by mistake type, game phase, tactical motif (forks, mates) and opening.
- **Your opening mistakes by exact position**: the moves you keep playing that cost you, and what the engine plays instead.
- **Your worst-scoring openings**, by colour.
- **Time management**: how often time trouble costs you games.
- **A written study plan** (optional, by Claude, a local model, or any chat assistant): your top 3 weaknesses, what to study,
  example positions from your games with links, and exercises.

---

## Quick start

You need **Python 3.11 or newer**, **git** and **Stockfish**.

### 1. Install Stockfish

| System | Command |
|---|---|
| macOS | `brew install stockfish` |
| Ubuntu / Debian | `sudo apt install stockfish` |
| Windows | Download from [stockfishchess.org](https://stockfishchess.org/download/), unzip, and set `STOCKFISH_PATH` to the `.exe` (see [Settings](#settings)) |

Check it works: `stockfish` should start and wait for input (type `quit` to leave).

### 2. Install this project

```bash
git clone https://github.com/SGESissyphus/myownchessanalysis.git
cd myownchessanalysis
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e .
```

(If you use [uv](https://docs.astral.sh/uv/): `uv venv && uv pip install -e .`)

### 3. Download and analyse your games

Replace `your_username` with your chess.com username. No password or login is needed:
the games come from chess.com's public API.

```bash
chesscoach fetch --user your_username
chesscoach analyze --max-games 100
chesscoach patterns
```

That's it. Run `chesscoach status` any time to see what is stored.

---

## How long does it take?

Fetching is quick: a few seconds for thousands of games.

Analysis takes roughly **5 to 20 seconds per game**, depending on your computer.
Some ways to handle that:

- Start with `--max-games 100` (newest games first). That is already enough for patterns.
- Stop any time with `Ctrl+C`. The next `analyze` continues where it stopped.
- Run it overnight without `--max-games` to analyse everything.
- `--time-class rapid` analyses only rapid games, for example.
- `--depth 10` is faster but less exact (the default is 14).

To get new games later, just run `fetch` and `analyze` again.

---

## How it decides what matters

**Mistakes are measured in lost winning chances, not pawns.** Losing a piece when you
are +12 anyway barely counts. Losing a pawn in an equal position does. The thresholds
are the same as Lichess: inaccuracy 5%, mistake 10%, blunder 15% lost winning chance.

**One-off mistakes count less.** Each mistake gets a weight:

| Situation | Weight |
|---|---|
| Normal mistake | 1.0 |
| In time trouble (less than 10% of the starting time, at least 10 s) | × 0.3 |
| Position already decided (≥ 90% and still ≥ 75% after the move, or ≤ 10%) | × 0.3 |
| Bullet / blitz game | × 0.5 / × 0.8 |
| Throwing away a won position (≥ 90% → below 75%) | stays 1.0: converting wins is a skill |

**A weakness has to repeat.** It is only shown if it happened in at least 3 different
games (`--min-games` changes that), and each game counts once per weakness. Five
blunders in one disaster game are not a pattern.

Time-trouble mistakes are still counted under *time management*, so if they happen
often you will see that.

---

## Opening analysis

```bash
chesscoach openings                  # both colours, first 15 moves
chesscoach openings --color black --min-times 5
```

This looks at exact **positions**, not opening names, so the same position reached
through a different move order counts together. It shows four things:

1. **Recurring opening decisions:** the same move in the same position, played again
   and again, that costs winning chances every time. With the engine's move and line, so
   you know exactly what to play instead next time.
2. **Problem positions:** positions you handle badly whatever you play. Usually an
   opponent move (or trap) you don't know how to answer.
3. **No fixed answer yet:** positions you reach often but answer differently each time
   (at least 3 real alternatives and no clear main move).
4. **How deep you know your lines:** for each start (first two moves each), how many
   games have a 10%+ mistake in the first 15 moves, and at which move.

```
1. [white] after 1.d4 e5 2.dxe5 Nc6 3.Nf3 Qe7 4.Bf4 Qb4+ 5.Bd2 Qxb2  reached 6×
   your moves: Nc3 5×, Bc3 1×  -30% on average  you score 50%
   engine: 6.Nc3 Bb4 7.Rb1 Qa3 8.Nd5 Bxd2+
```

How often you play something counts all your games. The engine numbers come only from
analysed games, so analyse more games to find more recurring decisions. Small losses of a
few percent in the opening can be engine noise, so a decision is only flagged when it
loses at least 5% on average and repeats.

The study plan (`chesscoach report`) uses these results too, so its opening advice
names exact positions and moves.

---

## Mistake types and the classifier (optional)

Each mistake gets one of seven types:

| Type | Meaning |
|---|---|
| `tactic_missed` | You had a tactic (winning material or mate) and missed it |
| `tactic_allowed` | Your move let the opponent win material or mate |
| `calculation` | You chose a forcing line (capture, check) and calculated it wrongly |
| `positional` | Quiet position: wrong plan, bad piece placement or pawn structure |
| `opening` | Early deviation that left you worse |
| `endgame_technique` | King activity, pawn races, opposition, conversion |
| `time_pressure` | Rushed move with little time left |

At first, simple rules guess the type. They are rough. You can make it much better by
teaching it with your own judgement:

```bash
chesscoach label -n 50     # you label mistakes in the terminal
chesscoach train           # trains a model on your labels
chesscoach predict         # the model labels all other mistakes
```

`label` shows the position, your move and the engine's line, with a link to open the
position on Lichess. Press a number for the type, **Enter** to accept the rules' guess,
`s` to skip, `q` to stop, `?` for explanations. The most important mistakes come first.

`train` needs at least 60 labels; about 100 work better. It shows how well the model
does on mistakes from games it has not seen, next to how well the simple rules do, so
you can tell whether training helped.

---

## Written study plan (optional)

`chesscoach report` turns your patterns into a study plan: your top 3 weaknesses, what
to study, example positions from your games with links, and exercises. It is saved in
`reports/`. The AI model only gets the facts from Stockfish (numbers, positions,
engine lines) and is told not to invent its own variations.

You can choose who writes it:

| Option | Cost | Command |
|---|---|---|
| **Paste into any chat** (Claude, ChatGPT, ...) | Free with your chat account | `chesscoach report --export` |
| **Ollama** (local model on your computer) | Free, nothing leaves your computer | `chesscoach report --provider ollama` |
| **Anthropic Claude API** (default) | Pay per use, usually well under a dollar | `chesscoach report` |
| **Abacus.AI RouteLLM** | Abacus.AI API pricing | `chesscoach report --provider abacus` |
| **Any OpenAI-compatible API** (OpenAI, OpenRouter, ...) | Depends on the provider | `chesscoach report --provider openai` |

**Paste into any chat.** `--export` writes the instructions and your data into one file
(`reports/study-plan-prompt-<date>.md`). Open it, copy everything, and paste it into a
chat with your AI assistant.

**Ollama.** Install [Ollama](https://ollama.com), download a model (`ollama pull llama3.1`),
then:
```bash
pip install -e ".[openai]"
chesscoach report --provider ollama            # or --model qwen2.5:14b etc.
```
Small local models write weaker plans than large hosted ones.

**Anthropic Claude API.** Needs an Anthropic Console account with credits (separate from
a Claude chat subscription). Sign in with `ant auth login`, or create a key at
[platform.claude.com](https://platform.claude.com/keys/api-keys) and
`export ANTHROPIC_API_KEY=...`.

**Abacus.AI.** Create an API key in your Abacus.AI account, then:
```bash
pip install -e ".[openai]"
export ABACUS_API_KEY=...
chesscoach report --provider abacus            # default model: route-llm
```
Enterprise workspaces use their own URL: `export CHESSCOACH_BASE_URL=https://<workspace>.abacus.ai/v1`.

**Other OpenAI-compatible APIs.**
```bash
pip install -e ".[openai]"
export CHESSCOACH_BASE_URL=https://openrouter.ai/api/v1   # leave out for OpenAI itself
export CHESSCOACH_API_KEY=...
chesscoach report --provider openai --model <model name>
```

---

## Settings

All optional, set as environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `CHESSCOM_USERNAME` | – | So you can run `fetch` without `--user` |
| `STOCKFISH_PATH` | found on `PATH` | Full path to the Stockfish program |
| `STOCKFISH_THREADS` | 4 | CPU threads for Stockfish |
| `CHESSCOACH_DATA` | `./data` | Where games, analysis and models are stored |
| `CHESSCOACH_PROVIDER` | `anthropic` | Who writes the study plan: `anthropic`, `abacus`, `ollama`, `openai` |
| `CHESSCOACH_MODEL` | depends on provider | Model for `report` |
| `CHESSCOACH_BASE_URL` | depends on provider | API address for OpenAI-compatible providers |
| `CHESSCOACH_API_KEY` | – | API key for OpenAI-compatible providers |

The weights and thresholds are in [`src/chesscoach/significance.py`](src/chesscoach/significance.py)
and [`src/chesscoach/features.py`](src/chesscoach/features.py).

---

## All commands

| Command | What it does |
|---|---|
| `chesscoach fetch --user NAME` | Download all games (only new ones on later runs) |
| `chesscoach analyze` | Run Stockfish over games not analysed yet |
| `chesscoach patterns` | Show recurring weaknesses |
| `chesscoach openings` | Recurring bad decisions in the opening, by exact position |
| `chesscoach label` | Label your mistakes by hand |
| `chesscoach train` | Train the mistake-type classifier |
| `chesscoach predict` | Label all mistakes with the classifier |
| `chesscoach report` | Write a study plan with an AI model (or `--export` to paste it into a chat) |
| `chesscoach status` | What is stored so far |

Add `--help` to any command for its options.

---

## Troubleshooting

- **`Stockfish not found`**: install it (see above) or set `STOCKFISH_PATH` to the full path.
- **`404` when fetching**: check the spelling of your chess.com username.
- **`nothing recurring yet`**: analyse more games, or lower the bar with `--min-games 2`.
- **`command not found: chesscoach`**: activate the virtual environment first
  (`source .venv/bin/activate`).
- **Variants**: Chess960 and other variants are skipped.

---

## How it works

```
chess.com API ──► fetch ──► SQLite ──► Stockfish (every position) ──► per-move evals
                                                                          │
                     features: phase, clock, material, tactical motifs ◄──┘
                                          │
        significance weight (time trouble, decided positions ⇒ low weight)
                                          │
  mistake type: rules ──► your labels ──► trained classifier
                                          │
        recurring patterns (at least N different games, each game counted once)
                                          │
                     AI model writes the study plan (explains, never calculates)
```

```
src/chesscoach/
  fetch.py          chess.com archive API -> games table
  engine.py         Stockfish over every position, clocks from the PGN
  winprob.py        centipawns -> winning chance, inaccuracy / mistake / blunder
  features.py       phase, material, clock, forks, mates, material won in engine lines
  significance.py   weighting of single mistakes
  dataset.py        all mistakes as one table
  patterns.py       recurring weaknesses across games
  openings.py       opening analysis by position (recurring decisions, problem positions)
  mistake_types/    labels, rule baseline, labelling, training, prediction
  coach.py          study plan (Anthropic, Abacus.AI, Ollama, OpenAI-compatible, or export)
  cli.py            commands
```

## Contributing

Ideas and pull requests are welcome. See [TODO.md](TODO.md) for the roadmap. To run the tests:

```bash
pip install -e ".[dev]"
pytest
```

## License

[MIT](LICENSE). Not affiliated with chess.com, Lichess or Stockfish.
