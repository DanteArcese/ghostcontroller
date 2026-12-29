# The LeafGreen player

An AI that plays Pokémon LeafGreen as a hardcore Nuzlocke, in [mGBA](https://mgba.io) on a Mac. It is told to play as if it had never seen the game, decides from the screen, and keeps its own notes. Its milestones become Shorts.

## How it works

| File | What it does |
|---|---|
| `bridge.lua` | Runs inside mGBA. Lets the player read memory, press buttons and take screenshots, from this computer only. |
| `gba.py`, `game.py` | Talk to the bridge, and turn memory into places, Pokémon and battles. **Nothing is ever written to the game's memory.** |
| `referee.py` | Keeps the rules and the record of the run. |
| `player.py` | The controller the AI holds: look, press, walk, take notes, and tell what happened. |
| `prompt.md` | What the AI is told. |
| `run.py` | Plays one stretch after another with Claude Code. After about 150 actions the AI forgets everything but its notes. |
| `reports.py` | Writes milestones to `inbox/leafgreen-nuzlocke/`, in the [report format](../docs/REPORT_FORMAT.md). |

The AI has no web access and no files, only the controller. It sees the screen, plus a text version of things a player could see anyway: its team, the place, the tiles on screen, and roughly how healthy the opponent is.

It was still trained on text about Pokémon, and nothing can remove that. The prompt forbids using it, and every action is saved with its reason in `journal.jsonl`, so you can check.

## The rules

| Rule | How it's kept |
|---|---|
| Only the first Pokémon met in each area may be caught | Any other ball thrown is taken back. Areas count once the AI owns a ball. |
| A fainted Pokémon is gone for good | It can be healed, but sending it out is taken back. |
| No items in battle | Taken back, except balls. Held items are fine. |
| Level caps | Checked when the fight starts: Brock 14, Misty 21, Lt. Surge 24, Erika 29, Koga 43, Sabrina 43, Blaine 47, Giovanni 50, and 63 on entering the Elite Four. |
| The run ends if the whole team faints | The player stops for good, even in the very first fight. |

"Taken back" means the game rewinds to just before the button, or to just before the battle if it should never have started. Rewinds are never used for anything else. The one case that can't always be taken back is an opponent's move dragging out a lost Pokémon; after five tries it is allowed and written down under `fouls` in `run.json`.

Pokémon that people give the AI are allowed and don't use up an area.

## Setup on the Mac

1. **Install it**, from the `ghostcontroller` folder. This needs Python 3.11 or newer, and [Claude Code](https://claude.com/claude-code) signed in to your plan.

   ```sh
   ./pokebot/setup.sh
   ```

2. **Get the game ready.** Use the US version, dumped from your own cartridge, in a folder with no save file next to it. **Keep the game and its saves out of this repository.** It's public.
3. **Open it in mGBA with the script.** In mGBA 0.11 or newer:

   ```sh
   /Applications/mGBA.app/Contents/MacOS/mGBA --script pokebot/bridge.lua ~/path/to/LeafGreen.gba
   ```

   In 0.10, open the game first, then use **Tools > Scripting**, **File > Load script**. The script only answers while a game is open.
4. **Check it:**

   ```sh
   ./pokebot/start.sh --check
   ```

5. **Try a practice run.** It's kept apart from the real one, and its reports can never be uploaded.

   ```sh
   ./pokebot/start.sh --test --stretches 1
   ```

6. **Start the real run** from a new game:

   ```sh
   ./pokebot/start.sh
   ```

It keeps the Mac awake while it plays. Ctrl-C stops it, and starting it again carries on from the last action.

## Good to know

- **It uses your Claude plan's limits**, not an API key. When the limit is reached it waits and tries again. `--model` and `--effort` change how much each move uses.
- **Don't pause mGBA** while it plays, and don't press buttons yourself. Speeding it up is fine.
- **Everything about the run is in `~/GhostController/leafgreen/`:** the notes, the journal, the save state and the record. Back it up.
- **Reports are only on the Mac until they're committed.** `inbox/` is ignored by Git, so use `git add -f inbox/leafgreen-nuzlocke`.
- **Reports leave out `script`.** Add one before the video is uploaded to get a funnier Short.
