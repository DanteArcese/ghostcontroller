# The Minecraft bot

An AI that starts out knowing only which buttons there are, plays hardcore Minecraft Java Edition, and learns from every life. The goal is to beat the Ender Dragon. Each death ends that world for good, and a new one starts by itself. Its milestones become Shorts.

## How it works

| File | What it does |
|---|---|
| `brain.mjs` | What the bot believes, and how it picks what to do. **It starts empty** and carries over between lives. |
| `body.mjs` | Its eyes and hands: looking around, walking, digging, crafting, hitting. |
| `life.mjs` | One life: sense, decide, act, learn, until it dies. |
| `server.mjs` | Runs Minecraft's own server on this computer, with a new random hardcore world for each life. |
| `milestones.mjs` | Spots firsts and records, and writes them to `inbox/ghost-minecraft/` for the video pipeline. |
| `run.mjs` | Goes from one life to the next. |

It learns two things:

- **What works.** For each thing it tries, such as breaking stone by hand, it remembers what it got, how long it took and whether it got hurt. When something leads somewhere new, it trusts similar things more. When something gives nothing by hand, it wants to try a tool on it, even one it has to make again. It plans backwards from what it wants: a pickaxe needs sticks, sticks need planks, planks need a tree.
- **How to stay alive.** For each kind of situation, such as "hurt, at night, danger close", it learns from how things turned out whether to keep working, eat, fight, run, hide, swim up or dig its head free. It also learns how that went with each monster it fears. Doing the same thing over and over gets dull, so it can't settle for hiding all day.

**What it isn't told:** what anything is for, which tool suits which block, what is food, what is dangerous, that night matters, or what order to do things in.

**What it does get:**

- The controls. Walking somewhere, digging a hole to hide in and so on are single moves to it, and [mineflayer-pathfinder](https://github.com/PrismarineJS/mineflayer-pathfinder) picks its footing, which includes not walking into lava or off cliffs. When it wanders, it prefers dry land in sight to open water. When its air runs low, it comes up by reflex, and when walking keeps failing, it pushes off by hand or cuts steps out of the hole it is in.
- What a player sees on screen: health, hunger, the names of things, and blocks in its line of sight. It can't see through walls.
- The recipe book, but only recipes whose ingredients it has held.
- A wish to find new things, and to earn the game's own achievements again in later lives.

**Leave these for later versions**, so the improvement is real and on camera: copying structures it has seen, which it will need for a Nether portal unless it finds a broken one it can light; aiming a bow; and fighting the dragon's crystals. Each one should come from something its own lives showed was going wrong. Until then, don't expect it to reach the dragon.

## Setup on the Mac

1. **Install Node and Java**, if you don't have them:

   ```sh
   brew install node openjdk
   ```

2. **Install the bot**, from the `ghostcontroller` folder. This downloads Minecraft's server from Mojang. `--accept-eula` says you agree to [Minecraft's terms](https://aka.ms/MinecraftEULA).

   ```sh
   ./minecraftbot/setup.sh --accept-eula
   ```

3. **Start it:**

   ```sh
   ./minecraftbot/start.sh
   ```

It keeps the Mac awake while it runs. Press Ctrl-C to stop; it saves the world, and the next start carries on the same life.

## Watching

In the Minecraft Launcher, play version **26.1**, choose **Multiplayer**, then **Direct Connection**, and enter `localhost`. You join as a spectator, looking through the bot's eyes. Sneak to fly around freely. Each new life is a new server start, which takes about 20 seconds, so join again after a death. The bot plays as **GhostBot**. Nobody watching may use that name, because the server allows one player per name.

## Good to know

- **Nobody else can join.** The server only listens to this Mac. That's also why it can let the bot in without a second Minecraft account.
- **Early lives are short and silly.** It pokes, eats and punches things to find out what they do.
- **Back up `minecraftbot/data/`.** `brain.json` holds everything the bot has learned, and Git ignores it. `notes.md` is the same thing in plain words, `lives.jsonl` has one line per life, and `log.txt` has every action.
- **Old worlds are deleted**, except the last three and any where a milestone happened. Those are in `data/server/`.
- **Reports are only on the Mac until they're committed.** `inbox/` is ignored by Git, so use `git add -f inbox/ghost-minecraft`.
- **Tests:** `cd minecraftbot && npm test`.
