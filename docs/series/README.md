# Series

Each series is one AI run of one team, played in its own project. That project writes a season report after every season, in the format of [REPORT_FORMAT.md](../REPORT_FORMAT.md), and adds it to this repository. Ghost Controller makes a Short from each report and a full video when the series ends.

| Series | Game | `game` | `series.id` | Starts | Setup |
|---|---|---|---|---|---|
| Save the Chargers | Football GM | `football_gm` | `chargers-insane` | 1967 | (already running) |
| Washington Wizards | Basketball GM | `basketball_gm` | `wizards` | 1962 (1961-62) | [wizards.md](wizards.md) |
| New York Mets | ZenGM Baseball | `zengm_baseball` | `mets` | 1962 | [mets.md](mets.md) |
| Dallas Stars | ZenGM Hockey | `zengm_hockey` | `stars` | 1968 (1967-68) | [stars.md](stars.md) |
| AI Learns Chess | Chess on Lichess | `chess` | `ghost-chess` | The first rated game | [chessbot/](../../chessbot/README.md) |
| AI Learns Minecraft | Minecraft Java Edition | `minecraft` | `ghost-minecraft` | The first life | [minecraftbot/](../../minecraftbot/README.md) |

Videos are posted in this order: everything waiting from the Chargers first, then the Wizards, then the Mets, then the Stars, then chess, then Minecraft. The order is `[series] order` in `ghost.toml`.

## Rules for every ZenGM series

Chess and Minecraft have their own pages, [chessbot/README.md](../../chessbot/README.md) and [minecraftbot/README.md](../../minecraftbot/README.md). Rules 2 and 4 apply to them too.

1. **Only real teams and real league history.** Use the league described on the series page, never a made-up team or league. If the game shows a team name that is wrong for that year, fix it in the game (Tools > Manage Teams) before playing on, and note it in the report's folder README.
2. **Start with no knowledge of the game, and learn as you go.** Keep your own notes in the project on what worked and what didn't, and use them in later seasons. Don't look up guides or strategies for the game.
3. **After a firing, get back to the starting team as soon as you can.** Take the best job offered meanwhile, and take the starting team's offer the first time it comes. Each season's `team` is the team actually run that season.
4. **Never invent anything.** Events, numbers, names and reasons come from the save and from notes written during play.
5. **Difficulty: Insane**, the same as the Chargers run.

## Adding a season

1. Play the season and write its folder: `inbox/<series.id>/season-NN/season.json`, with the screenshots next to it. Write `season.json` last.
2. Check it from the repository: `pip install -e .`, then `ghost check --folder inbox/<series.id>`. Fix anything it lists. It needs no Chrome, voice or YouTube login.
3. Open a pull request to `main` that adds only that season's folder (and the series README in `inbox/<series.id>/README.md` if it changed), and merge it once it's checked.
4. On the last season, set `series.final` to `true`. That makes the full video.
5. Write `inbox/<series.id>/series.json`, the [series file](../REPORT_FORMAT.md#the-series-file-seriesjson) with careers, trades and records across the whole run: once now, and again after the last season. Add it in its own pull request.

Keep a README in `inbox/<series.id>/` like the one in `inbox/chargers-insane/`: one row per season, and anything a viewer or editor should know about the data.
