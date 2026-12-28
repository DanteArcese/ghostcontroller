# The chess bot

An AI that starts out knowing only the rules of chess, plays rated blitz on Lichess as [GhostController](https://lichess.org/@/GhostController), and learns from every game. Its milestones become Shorts.

## How it works

| File | What it does |
|---|---|
| `brain.py` | What the bot believes: a number for each piece, and for each piece on each square. **They all start at zero.** |
| `search.py` | How it thinks: tries moves and replies ahead, and keeps the line it believes ends best. |
| `diary.py` | Every game it has played, in `data/games.jsonl`. |
| `player.py` | Connects it to [lichess-bot](https://github.com/lichess-bot-devs/lichess-bot), which talks to Lichess. |
| `milestones.py` | Spots first wins, rating marks, upsets and the like, and writes them to `inbox/ghost-chess/` for the video pipeline. |

After each game the bot looks back over its last 1,000 games and works out which pieces, on which squares, belonged to the side that won. Losses teach it too, because it sees what the winner had. It knows no openings, no piece values and no strategy, and it uses no other chess engine. The [`chess`](https://python-chess.readthedocs.io) Python package supplies the rules, such as which moves are legal, and lichess-bot needs it anyway.

**Leave these for later versions**, so the improvement is real and on camera: following captures to the end before judging a position, a brain that sees how pieces work together, and a faster language. Each one should come from something the bot's own games showed was going wrong.

## Setup on the Mac

1. **Install it**, from the `ghostcontroller` folder. This needs Python 3.11 or newer and git.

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

After that, start it with:

```sh
./chessbot/start.sh
```

It keeps the Mac awake while it runs. Press Ctrl-C to stop; it finishes the game it's in first.

## Good to know

- **The rating falls before it climbs.** Lichess starts bot accounts at 3000, because most of them run very strong engines. This one will drop fast until it meets its level. Rating milestones only count once Lichess is sure of the rating (no `?` next to it).
- **It plays other bots**, and any person who challenges it. Lichess doesn't let bots join the normal pools, and allows 100 games a day against bots.
- **It plays one kind of game**, 3 minutes plus 2 seconds a move, so there is one rating to follow. People can challenge it to anything from 3+1 to 5+5.
- **Back up `chessbot/data/`.** It holds everything the bot has learned, and Git ignores it. If only `brain.json` is lost, the bot rebuilds it from `games.jsonl` after its next game.
- **Reports are only on the Mac until they're committed.** `inbox/` is ignored by Git, so use `git add -f inbox/ghost-chess`.
- **Never put the token in this repository.** It's public.
