# TODO

## Next
- [ ] Install Stockfish, fetch all games, analyse a first batch (~50 games) and look at `chesscoach patterns`
- [ ] Sanity-check the thresholds in `significance.py` and `features.in_time_trouble` on real games
- [ ] Label ~100 mistakes, train, compare classifier vs. rule baseline

## Classifier
- [ ] Active learning: label the mistakes the model is least sure about next instead of the heaviest ones
- [ ] Better features: piece activity, king safety, pawn structure, opponent rating difference, eval volatility
- [ ] Consider multi-label (a mistake can be both "endgame" and "tactic allowed")
- [ ] Hold-out set of labels that is never used for tuning, for an honest final number

## Analysis
- [ ] Parallel analysis with several Stockfish processes
- [ ] Group openings into families: chess.com names are very specific ("Giuoco Piano Game 4.O O Nf6 5.d3 h6"), so each one has only a few games
- [x] Opening analysis by position: recurring decisions, problem positions, consistency, depth (`chesscoach openings`)
- [ ] Opening drill: quiz me on my own recurring opening positions (spaced repetition), or export them as a Lichess study / PGN
- [ ] Compare my opening moves with the Lichess opening explorer (theory or rare sideline?)
- [ ] Re-check flagged opening decisions at higher engine depth to filter out noise
- [ ] More motifs: pins, skewers, back-rank, hanging pieces, discovered attacks
- [ ] Trends over time: is a weakness getting better after studying it?

## Coach
- [ ] Map weaknesses to Lichess puzzle themes and link puzzle sets directly
- [ ] Track which study plan was given and check progress in the next report
