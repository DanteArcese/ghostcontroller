# Washington Wizards (Basketball GM)

| | |
|---|---|
| Game | [Basketball GM](https://basketball-gm.com), `game`: `basketball_gm` |
| Series | `series.id`: `wizards`, `series.title`: `Washington Wizards` |
| Team | The franchise that is now the Washington Wizards. In 1961-62 it is the **Chicago Packers**. |
| First season | 1961-62, which the game calls 1962. `season.number` 1, `season.label` `1962`. |
| Last season | The latest season the game offers (2026-27, which the game calls 2027). Mark it `final`. |
| Reports | `inbox/wizards/season-NN/season.json` in this repository |

The franchise's real names, which the game should show on its own once set up: Chicago Packers (1961-62), Chicago Zephyrs (1962-63), Baltimore Bullets (1963-64 to 1972-73), Capital Bullets (1973-74), Washington Bullets (1974-75 to 1996-97), Washington Wizards (from 1997-98).

## Set up the league

1. **Real team names.** Basketball GM's real players leagues use real cities and rosters but made-up team names (in 1962 it shows teams like "Boston Massacre"). The fan-made team file `team data.json` in [domini7/Rosters](https://github.com/domini7/Rosters) has the real names for every season. Load it in Basketball GM's Global Settings, in the setting for real team info, before you create the league.
2. **New league.** Choose **Real players**, season **1962**, and pick the **Chicago Packers**.
3. **Force Historical Rosters.** Turn this on in the league settings. Each preseason it puts every real player on his real team for that season, through the current season, and it also turns on Force Retire Real Players. Contracts are random. This keeps league history real, but it also means the AI's roster changes last only until the next preseason; say so in the reports when it matters.
4. **Check before the first game.** The 1961-62 league should have exactly these 9 teams: Boston Celtics, Chicago Packers, Cincinnati Royals, Detroit Pistons, Los Angeles Lakers, New York Knicks, Philadelphia Warriors, St. Louis Hawks and Syracuse Nationals. If any name is made up, stop and fix the team names first.

Don't reload the page while Auto Play is running.

## Colors

Use the team's real colors for the season being played, in `colors`. Today's Wizards colors are `["#002B5C", "#E31837"]`. Look up older ones (Packers, Zephyrs, Bullets) before using them, and keep the same pair for every season with the same name and look.

Everything else is in [README.md](README.md) and [REPORT_FORMAT.md](../REPORT_FORMAT.md#basketball-gm).
