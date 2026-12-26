# Dallas Stars (ZenGM Hockey)

| | |
|---|---|
| Game | [ZenGM Hockey](https://hockey.zengm.com), `game`: `zengm_hockey` |
| Series | `series.id`: `stars`, `series.title`: `Dallas Stars` |
| Team | The franchise that is now the Dallas Stars. From 1967-68 to 1992-93 it is the **Minnesota North Stars**; it becomes the Dallas Stars in 1993-94. |
| First season | 1967-68, which the game calls 1968. `season.number` 1, `season.label` `1968`. |
| Last season | The game's current season (2026-27, which the game calls 2027). Mark it `final`. |
| Reports | `inbox/stars/season-NN/season.json` in this repository |

## Set up the league

1. Download [leagues/NHL-1967-68-real-history.json.gz](../../leagues/NHL-1967-68-real-history.json.gz) from this repository. Don't unzip it.
2. In ZenGM Hockey: **New League** > **Customize** > **Upload league file**, pick that file, pick the **Minnesota North Stars**, then **Create league**.
3. Check before the first game: 12 teams, the Original Six plus the six 1967 expansion teams (Los Angeles, Minnesota, Oakland, Philadelphia, Pittsburgh, St. Louis), on their real 1967-68 rosters.

What the file contains, and its limits, are in [leagues/README.md](../../leagues/README.md). In short: real teams, moves and expansions through Utah, real players through 2017-18, and game-made players after that. Ties (the real NHL had them until 2003-04) go in `result.ties`, and overtime losses (from 1999-2000) in `result.otl`. The file still plays the 2004-05 season, which the real NHL lost to a lockout; say so in that season's report.

Don't reload the page while Auto Play is running. If a team name is wrong, fix it in Tools > Manage Teams.

## Colors

Use the team's real colors for the season: the North Stars' green and gold, then the Dallas Stars' green and silver. Today's Stars colors are `["#006847", "#8F8F8C"]`. Look up the North Stars' before using them.

Everything else is in [README.md](README.md) and [REPORT_FORMAT.md](../REPORT_FORMAT.md#zengm-hockey).
