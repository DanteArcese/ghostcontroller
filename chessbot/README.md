# The chess bot

An AI that starts out knowing only the rules of chess, plays rated blitz on Lichess as [GhostController](https://lichess.org/@/GhostController), and learns from every game. Its milestones become Shorts.

## How it works

| File | What it does |
|---|---|
| `practice.net` | What the bot believes: a small neural network it taught itself by playing itself. |
| `practice.py` | Makes `practice.net`. `practice.c` does the playing and learning. |
| `brain.py` | What it learns from its real games: a number for each piece, and for each piece on each square. **They all start at zero.** |
| `think.c` | How it thinks: tries moves and replies ahead, and keeps the line it believes ends best. `thinker.py` compiles it and passes positions over. |
| `search.py` | Version 1 of the same, in Python. Used, without the net, if `think.c` can't be compiled. |
| `diary.py` | Every game it has played, in `data/games.jsonl`. |
| `player.py` | Connects it to [lichess-bot](https://github.com/lichess-bot-devs/lichess-bot), which talks to Lichess. |
| `milestones.py` | Spots first wins, rating marks, upsets and the like, and writes them to `inbox/ghost-chess/` for the video pipeline. |
| `board.py` | Copies moves out of a game, so a script can show them on the board. |
| `closings.py` | Picks what each milestone's Short ends on, so they don't all end the same way. |

The bot learns in two ways, and both use only its own games:

- **From real games.** After each one it looks back over its last 1,000 games and works out which pieces, on which squares, belonged to the side that won. Losses teach it too, because it sees what the winner had. This was its whole brain at first. Now it is where practice starts from, so new lessons reach its play the next time it practices.
- **From practice.** The first round of practice started from what 75 real games had taught it. It played itself thousands of times, and a blank network learned to predict what each position led to. The next round used that network, and so on for five rounds and about 93,000 games. Version 4 carried on from there with a bigger network and about 147,000 more games, half of them starting from positions in its real games.

It has no opening book, endgame tables or built-in piece values, nobody told it any strategy, and it uses no other chess engine. The [`chess`](https://python-chess.readthedocs.io) Python package supplies the rules, such as which moves are legal, and lichess-bot needs it anyway.

### Versions

Each upgrade comes from something the bot's own games showed was going wrong. What it has learned carries over.

| Version | Games | What changed |
|---|---|---|
| 1 | 1 to 40 | The first one. It settled around 1500, with 10 wins, 3 draws and 27 losses. |
| 2 | 41 to the switch | Follows captures to the end before judging a position, spends less time on unlikely moves, and is written in C, so it sees about 50 times as many positions. It won all 71 test games against version 1, with the same brain. |
| 3 | 81 to the switch | Judges positions with a neural network it taught itself, instead of 390 numbers. Version 2 kept thinking it was better in games it was slowly losing. Version 3 won 112 of 114 test games against version 2, with the same thinking time. |
| 4 | After that | A network twice the size, much more practice, and several processor cores thinking at once. It also challenges stronger bots more often. On one core, with the same thinking time, it won 112, drew 8 and lost 14 test games against version 3. With four cores against one, version 4 won 52, drew 19 and lost 9 against itself. |

Each game in `data/games.jsonl` says which version played it.

**Left for later versions:** more practice, which was still helping a little when it stopped, now with version 4's own games to start from.

## Setup on the Mac

1. **Install it**, from the `ghostcontroller` folder. This needs Python 3.11 or newer, git and a C compiler. On a Mac, `xcode-select --install` adds the last two.

   ```sh
   ./chessbot/setup.sh
   ```

2. **Save the token in the Mac's keychain.** Paste it when asked. Nothing shows while you paste, and it isn't kept in your command history or in any file here.

   ```sh
   security add-generic-password -a GhostController -s ghost-lichess -w
   ```

   To replace it later, run the same command with `-U` before `-w`.

3. **Turn the account into a BOT account.** Do this once, when you're ready for it to go live. **It can't be undone**, and it only works while the account has played no games. The bot then starts playing rated games straight away.

   ```sh
   ./chessbot/start.sh -u
   ```

After that, and after every `git pull`, start it with:

```sh
./chessbot/start.sh
```

It keeps the Mac awake while it runs. Press Ctrl-C to stop; it finishes the game it's in first.

## Good to know

- **The rating falls before it climbs.** Lichess starts bot accounts at 3000, because most of them run very strong engines. This one will drop fast until it meets its level. Rating milestones only count once Lichess is sure of the rating (no `?` next to it).
- **It plays other bots**, and any person who challenges it. Lichess doesn't let bots join the normal pools, and allows 100 games a day against bots. It also allows 200 challenges a day, counting ones that are turned down. If the bot says it is "rate limited", leave it running: it starts again by itself, at most 24 hours after the first of those challenges.
- **It plays one kind of game**, 3 minutes plus 2 seconds a move, so there is one rating to follow. People can challenge it to anything from 3+1 to 5+5.
- **Back up `chessbot/data/`.** It holds everything the bot has learned, and Git ignores it. If only `brain.json` is lost, the bot rebuilds it from `games.jsonl` after its next game.
- **Reports are only on the Mac until they're committed.** `inbox/` is ignored by Git, so use `git add -f inbox/ghost-chess`.
- **Never put the token in this repository.** It's public.
