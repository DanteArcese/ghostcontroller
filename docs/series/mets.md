# New York Mets (ZenGM Baseball)

| | |
|---|---|
| Game | [ZenGM Baseball](https://baseball.zengm.com), `game`: `zengm_baseball` |
| Series | `series.id`: `mets`, `series.title`: `New York Mets` |
| Team | **New York Mets**, from their first season |
| First season | 1962. `season.number` 1, `season.label` `1962`. |
| Last season | The game's current season (2026). Mark it `final`. |
| Reports | `inbox/mets/season-NN/season.json` in this repository |

## Set up the league

1. Download [leagues/MLB-1962-real-history.json.gz](../../leagues/MLB-1962-real-history.json.gz) from this repository. Don't unzip it.
2. In ZenGM Baseball: **New League** > **Customize** > **Upload league file**, pick that file, pick the **New York Mets**, then **Create league**.
3. Check before the first game: 20 teams, the Mets and the Houston Colt .45s among them, and the Mets on their real 1962 roster.

What the file contains, and its limits, are in [leagues/README.md](../../leagues/README.md). In short: real teams, rosters, divisions and expansions through 2025, real players arriving through their real draft classes, and game-made players after 2025.

Don't reload the page while Auto Play is running: a scheduled rename (such as the A's moving to Oakland in 1968) can be skipped. If a team name is wrong, fix it in Tools > Manage Teams.

## Colors

The Mets' colors are `["#002D72", "#FF5910"]`. If the AI is fired and runs another team, use that team's real colors that season.

Everything else is in [README.md](README.md) and [REPORT_FORMAT.md](../REPORT_FORMAT.md#zengm-baseball).
