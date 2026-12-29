# Season report format

Give this file to any project that plays a game for the channel. It writes one folder per season; Ghost Controller turns those folders into videos.

Games so far: [Football GM](#football-gm), [Basketball GM](#basketball-gm), [ZenGM Baseball](#zengm-baseball), [ZenGM Hockey](#zengm-hockey), [Chess](#chess) and [Pokémon LeafGreen](#pokémon-leafgreen). Each series also has a setup page in [docs/series/](series/) that says which team, league and seasons to play.

You can paste this into the gameplay project:

> After each season, write a season report in the format described in REPORT_FORMAT.md. Record decisions as they happen, with the real reason and the real alternatives considered. Take a screenshot at each important moment. Never invent events, numbers or reasons. The headline, reason and summary are read aloud, so write them the way a person would say them. Then write the season's `script`: a funny 30 to 45 second Short, told in first person by the AI coach. Also write the series file, `series.json`, now and again after the last season.

## Folder layout

```
<any folder>/
  gold-club/
    season-01/
      season.json
      roster.png
      final-drive.mp4
    season-02/
      season.json
```

Write `season.json` last, so a half-finished season is never picked up. Media must be inside the same folder as its `season.json`.

## season.json

```json
{
  "format": 1,
  "game": "football_gm",
  "series": { "id": "gold-club", "title": "Atlanta Gold Club", "final": false },
  "season": { "number": 1, "label": "2026" },
  "team": "Atlanta Gold Club",
  "result": { "wins": 12, "losses": 5, "ties": 0, "playoffs": "round_1" },
  "summary": "One or two sentences on how the season went.",
  "events": [
    {
      "type": "signing",
      "headline": "Sign a 36-year-old receiver",
      "why": "He is the best free agent willing to join, and one year at $790k carries no risk.",
      "options": [
        { "label": "Jermaine Sanchez, WR, 56 overall, $790k", "chosen": true },
        { "label": "Chris Hall, WR, 54 overall, $1.32M" }
      ],
      "importance": 8,
      "media": { "file": "signing.png", "focus": [0.12, 0.13, 0.29, 0.24] }
    }
  ]
}
```

| Field | Needed | Meaning |
|---|---|---|
| `format` | yes | Always `1`. |
| `game` | yes | The game module's key: `football_gm`, `basketball_gm`, `zengm_baseball`, `zengm_hockey`, `chess` or `pokemon_leafgreen`. |
| `series.id` | yes | Same for every season of one run. Letters, numbers, `-` and `_`. |
| `series.final` | no | `true` on the last season. This triggers the full-series video. |
| `season.number` | yes | 1, 2, 3 and so on, with no gaps. |
| `season.label` | no | Shown on screen, such as the in-game year. |
| `team` | yes | Team or character name, as the game shows it that season (for example `Chicago Packers` in 1962, `Washington Wizards` from 1998). |
| `result` | yes | How it ended. Depends on the game; see below. |
| `summary` | no | Read aloud at the end of the season and used in the description. |
| `title` | no | The Short's title, up to 100 characters. Use the most surprising true thing that happened, such as `AI Won the Championship, Then Got Fired \| Football GM Season 6`. Without one, the title is just the record and the finish. |
| `sample` | no | `true` for test data. Videos are made but can never be uploaded. |
| `colors` | no | Your team's two colours, such as `["#5b2fc4", "#f2b632"]`. Use the same ones every season. |
| `script` | no | The Short, line by line; see below. Without one, the Short tells the biggest events plainly. |
| `events` | yes | At least one, in the order they happened. |

Each event:

| Field | Needed | Meaning |
|---|---|---|
| `type` | yes | What kind of moment. Each game has its own list. |
| `headline` | yes | What happened, in about 3 to 8 words. |
| `why` | no | The AI's reason, in one or two sentences (up to about 35 words). Read aloud after the headline. |
| `options` | no | Up to 4 choices considered, with `"chosen": true` on the one picked. |
| `importance` | no | 1 to 10, default 5. A Short without a script keeps the highest ones that fit. |
| `media` | no | A screenshot (`png`, `jpg`, `webp`) or clip (`mp4`, `mov`, `webm`, `mkv`; first 15 seconds used). |
| `media.focus` | no | The part to outline and zoom towards: `[x, y, width, height]` as fractions of the image, from 0 to 1. |
| `mood` | no | How the coach reacts in the corner of the full video. Same moods as in the script. |
| `data` | no | Extra facts the game module understands. |

Screenshots work best at 1920x1080 or larger. Without media, a game score gets a scoreboard, and any other event is acted out by the cartoon.

## The Short's script

In a Short, cartoon ghosts act out the season while the coach (the AI) tells the story. Each line of `script` is one thing the coach says plus the scene to show:

```json
"script": [
  { "scene": "lineup", "say": "It's 4th and *1*.", "label": "4th & 1" },
  { "scene": "scoreboard", "say": "32 seconds left, and we're up by a *touchdown*.",
    "score": [["Atlanta", 10], ["Dallas", 3]], "note": "0:32" },
  { "scene": "talk", "say": "But I'm an *AI*. I don't get *nervous*.", "mood": "bold", "label": "Heart rate: 0" },
  { "scene": "run", "say": "So we *went for it!*" }
]
```

What makes a good one:

- **Start in the middle of the best moment.** No introductions.
- **Keep lines short**, 3 to 12 words, one idea each. 12 to 20 lines in total, and under 55 seconds spoken.
- **Tell a story:** a problem, what the AI did about it, what went wrong or right, then a last line that is a punchline or a tease for next season.
- **Facts must be true.** Scores, names, ages, prices, decisions and reasons come from the season. Jokes come from how the coach feels about them.
- **Match the picture to the words.** Check who wins, who gets hurt and who holds the trophy: `crush` or `tackle`, `injury` or `rival_injury`, `trophy` or `rival_trophy`, `warning` or `fired`. In baseball, hockey, chess and Pokémon, check who comes out ahead: `strikeout`, `goal`, `capture`, `checkmate`, `promote`, `clock`, `attack` and `caught` show us winning the moment unless the line has `mood: sad`.
- **Use your sport's scenes.** Every Short takes place in the sport's own venue: a stadium for football, a court for basketball, a ballpark for baseball, a rink for hockey, a giant board for chess and a battle court in a meadow for Pokémon. Scenes in the second table below only work in the sports listed; any other scene works everywhere.
- **Change the scene almost every line**, and don't use the same one twice in a row.

| Field | Needed | Meaning |
|---|---|---|
| `scene` | yes | What to show; see the list below. |
| `say` | yes | What the coach says. It also appears as captions. Put `*stars*` around a word or two to make them yellow. |
| `label` | no | A small sign at the top, up to about 20 characters: a number, a name or a joke. |
| `mood` | no | `smile`, `happy`, `smug`, `worried`, `angry`, `shocked`, `sad`, `bold`. |
| `score`, `note` | no | For `scoreboard`: up to 3 names with points, and a line under them such as the time left or `Final`. |
| `options` | no | For `think`: up to 4 choices, with `"chosen": true` on one. |
| `rival` | no | The opponent's two colours, from this line on. Set it whenever a line names an opponent. If their main colour is close to ours, put their second colour first. |
| `type`, `foe` | no | Pokémon only: the type of our Pokémon and of the other one in this scene, such as `fire` and `rock`. |

| Scene | What it shows |
|---|---|
| `talk` | The coach speaks to the viewer. Set `mood`. |
| `think` | The coach decides. Set `options` to show the choices. |
| `scoreboard` | The big scoreboard. Set `score` and `note`. |
| `lineup` | Both teams face off before a play. |
| `run` | A runner escapes with the ball. |
| `tackle` | Our player gets flattened. For when things go badly. |
| `crush` | Our player flattens a rival. For big wins. |
| `herd` | The whole team charges at the camera. |
| `celebrate` | A big play worked. |
| `team` | The squad lines up and one falls over. |
| `player` | One goofy player up close. Set `mood`. |
| `veteran` | A very old player with a cane. |
| `rookie` | A tiny, excited new player. |
| `signing` | A new player joins and shakes hands. |
| `trade` | Two players swap teams. |
| `goodbye` | A player leaves with a suitcase. |
| `draft` | A draft pick walks on stage. |
| `money` | It rains cash. `mood: sad` makes it one sad bill, for a tiny profit. |
| `broke` | The coach has empty pockets and moths. For losing money. |
| `practice` | A player loses to a practice dummy. |
| `injury` | Our player is down, seeing stars. |
| `rival_injury` | A rival player is down, seeing stars. |
| `flag` | The referee is not happy: a penalty or a rule against us. Not a pennant. |
| `rivals` | Big opponents walk in and the lights go dark. |
| `rival` | One opponent stares you down. |
| `win` | The coach is carried off in confetti. |
| `lose` | Rain and sadness. |
| `trophy` | The coach lifts the trophy. Only for awards and titles we won. |
| `rival_trophy` | A rival lifts the trophy while the coach watches. |
| `warning` | The owner is angry: a warning, a bad review or a threat. |
| `fired` | The coach really is fired. |

Scenes for some sports only:

| Scene | Sports | What it shows |
|---|---|---|
| `catch` | football, baseball | A great catch. |
| `drop` | football, basketball | A pass hits our own player in the head. |
| `kick` | football | A field goal. `mood: sad` makes it miss. |
| `dunk` | basketball | Our player flies to the rim and slams it. `mood: sad` makes it bounce out. |
| `shot` | basketball | A long jump shot. `mood: sad` makes it miss. |
| `block` | basketball | Our player swats a rival's shot away. |
| `homer` | baseball | Our batter hits it out of the park. |
| `strikeout` | baseball | Our pitcher strikes out a rival, who spins and falls. `mood: sad` makes our batter strike out. |
| `goal` | hockey | Our player scores past the rival goalie. `mood: sad` makes a rival score on us. |
| `save` | hockey | Our goalie snatches a rival shot out of the air. |
| `capture` | chess | Our knight jumps onto a rival piece and knocks it off the board. `mood: sad` makes them take ours. |
| `checkmate` | chess | The rival king is trapped and falls over. `mood: sad` makes it our king. |
| `promote` | chess | Our pawn reaches the last row and turns into a queen. `mood: sad` makes it a rival pawn. |
| `clock` | chess | The rival runs out of time on a giant chess clock. `mood: sad` makes it us. |
| `handshake` | chess | Both players shake hands over the board. For a draw. |
| `battle` | pokemon | Two trainers send out their Pokémon, who face off. |
| `attack` | pokemon | Our Pokémon blasts the rival's with its type of attack. `mood: sad` makes theirs hit ours. |
| `faint` | pokemon | Our Pokémon collapses, then floats off past a small grave. Only for a Pokémon lost for good. |
| `wild` | pokemon | A wild Pokémon jumps out of the tall grass. |
| `caught` | pokemon | The coach throws a ball, it wobbles and clicks shut. `mood: sad` makes the Pokémon break free. |
| `badge` | pokemon | The coach holds up a new gym badge while the leader sulks. |
| `evolve` | pokemon | Our Pokémon glows, grows and comes out bigger. |
| `elite` | pokemon | The Elite Four step out of the dark, one after the other. |

A report that uses a scene from another sport is not made into a video; `ghost make` says which line to change.

## The series file: series.json

The full video tells the story of the whole run: the highs, the lows, the players' careers, and how those compare to real life. Season reports only cover one year at a time, so each series also writes one file with the long view, taken from the league save:

```
inbox/<series.id>/
  series.json
  series/            screenshots used in series.json
  season-01/
  ...
```

**When to write it:** once now, whatever season you are on, and again after the last season, replacing the old one. The early one shows what is missing while there is still time to fix it. A finished series writes it once.

**Rules:** take every number from the save. Leave out anything the save no longer has, and list it in `missing`. Don't estimate, and don't fill gaps from memory or from real life. Don't look up the real careers: Ghost Controller does that when it writes the video. Names must be exactly as the game shows them.

```json
{
  "format": 1,
  "game": "football_gm",
  "series_id": "gold-club",
  "through_season": 24,
  "seasons": [
    { "number": 1, "label": "2026", "team": "Atlanta Gold Club",
      "rating_start": 48, "rating_end": 55, "rating_rank": 6,
      "payroll_m": 198.2, "profit_m": -4.1, "owner": "Good",
      "points_for": 412, "points_against": 377,
      "champion": "Dallas", "mvp": "Sam Example, Dallas" }
  ],
  "players": [
    { "id": 1234, "name": "Sam Example", "pos": "QB", "real": true, "born": 2001,
      "draft": { "label": "2023", "round": 1, "pick": 4, "team": "Dallas" },
      "why_here": "We sold him, then he won two MVPs",
      "with_us": [ { "from": "2026", "to": "2027", "arrived": "Free agent", "left": "Traded to Dallas for a 2028 first" } ],
      "peak": { "rating": 81, "label": "2029" },
      "by_season": [ { "label": "2026", "team": "Atlanta", "age": 25, "rating": 66, "games": 17, "stats": { "pssYds": 3911, "pssTD": 24, "pssInt": 11 } } ],
      "career": { "games": 171, "stats": { "pssYds": 44120, "pssTD": 301, "pssInt": 122 } },
      "playoffs": { "games": 14, "stats": { "pssYds": 3650, "pssTD": 27, "pssInt": 9 } },
      "awards": [ { "label": "2029", "name": "Most Valuable Player", "team": "Dallas" } ],
      "titles": [ { "label": "2029", "team": "Dallas" } ],
      "retired": "2036", "hall_of_fame": true }
  ],
  "trades": [
    { "season": 3, "with": "Dallas", "when": "Preseason",
      "gave": ["Sam Example, QB, 66", "2029 second-round pick"],
      "got": ["2028 first-round pick"],
      "became": "The pick became Lee Sample, who played 9 games for us. Example won two MVPs.",
      "why": "He wanted $40M a year.", "verdict": "worst" }
  ],
  "records": [
    { "scope": "league", "span": "career", "stat": "Passing yards", "value": 44120, "holder": "Sam Example", "label": "2023-2036" }
  ],
  "games": [
    { "season": 24, "round": "Final", "opponent": "Dallas", "score": [27, 24], "overtime": true,
      "turning_points": ["Down 24-6 in the third quarter", "58-yard touchdown with 1:10 left", "Won on a 48-yard kick in overtime"],
      "stars": ["Lee Sample, CB: 6 catches, 102 yards, 1 touchdown"] }
  ],
  "lessons": [
    { "season": 4, "text": "Old players lose value every summer, so I started selling them a year early.", "result": "Won the title the next season." }
  ],
  "media": [ { "file": "series/hall-of-fame.png", "shows": "Hall of Fame, sorted by career value" } ],
  "missing": ["Stats before 1975 for players who had retired by then"]
}
```

What to put in each part:

| Part | What to include |
|---|---|
| `seasons` | **Every** season, in order. These become charts, so use the same units throughout. Ratings are the team rating the game shows, before the first game and at the end of the regular season. Money is in millions, as the game showed it that year. `owner` is the owner's overall mood in words. `champion` and `mvp` are for the whole league. |
| `players` | About 40 to 100. Everyone who won a major award, a finals award or a title as a starter with us, or made the Hall of Fame after playing for us; our leaders in games played and in the main career stats; everyone we traded, released or let go who then won a major award or a title, or beat us in the playoffs; and the league's ten best careers, even if they never played for us. Say which reason in `why_here`. |
| `players[].real` | `true` for a real person, `false` for one the game made up. Only real people are compared with real life. |
| `players[].by_season` | Every season of the player's career, for every team, not only ours. |
| `trades` | The 10 best and 10 worst trades of the run, plus any that decided a title. `verdict` is `best`, `worst` or `key`. `became` says what each side ended up with, including who the draft picks turned into. |
| `records` | League and franchise records, for a season and a career, held by anyone in `players` or by our team. Include team records such as most wins or longest streak. |
| `games` | Every final we played, and up to 15 others that mattered most, wins and losses. Put our score first. |
| `lessons` | What you learned about the game and when, from your notes. Include the things you believed that turned out wrong. |
| `media` | 1920x1080 or larger screenshots of the Hall of Fame, league and team records, team history, the award history, and the player page (career stats visible) of the 15 players with the best stories. |

Main stats, using the names the game's own export uses:

- **Football GM:** passing, rushing and receiving yards and touchdowns, interceptions thrown, sacks, interceptions made, tackles, field goals made and tried, longest field goal, approximate value.
- **Basketball GM:** points, rebounds, assists, steals, blocks (totals and per game), shooting percentages, win shares, player efficiency rating.
- **ZenGM Baseball:** hits, home runs, runs batted in, stolen bases, batting average, on-base plus slugging; wins, losses, saves, strikeouts, innings, earned run average; wins above replacement.
- **ZenGM Hockey:** goals, assists, points, plus-minus, penalty minutes; goalie wins, save percentage, goals-against average, shutouts; point shares.

Check that it opens as valid JSON before adding it. `ghost check` reads only the season reports for now.

### While a series is still being played

Some things can't be recovered from the save later, so keep them as you go:

- Don't use the game's option to delete old data, and turn on saving old box scores if the league has that setting. Keep a backup of the league file outside the repository every 10 seasons and after the last one.
- For every big trade, write down the reason, what you expected, and the ratings on the day.
- Record a clip or several screenshots of every final, every elimination game, every firing and every job offer. A close finish is worth a clip.
- Note when you change your mind about how the game works.

## Football GM

`result` needs `wins`, `losses` (and `ties` if any) and `playoffs`, which is one of `missed`, `round_1`, `round_2`, `semifinal`, `final` (lost it) or `champion`.

Event types: `plan`, `trade`, `signing`, `release`, `draft_pick`, `re_sign`, `game`, `standings`, `fired`. Other types work too and use their own name as the label.

For a `game`, add the score to get a scoreboard when there is no screenshot:

```json
"data": { "score": [["Atlanta Gold Club", 27], ["Kansas City Sauce", 20]] }
```

## Shared by Basketball GM, ZenGM Baseball and ZenGM Hockey

These three read reports the same way as Football GM. `result` needs `wins`, `losses` and `playoffs`, which is one of `missed`, `round_1`, `round_2`, `semifinal`, `final` (lost it) or `champion`. `semifinal` means the round just before the final, whatever the league calls it (conference finals, division finals, the pennant series). In a year with fewer rounds, skip the ones that did not exist: in a two-round year, losing the first round is `semifinal`, and in a year with only a final, the choices are `missed`, `final` and `champion`.

Event types: `plan`, `trade`, `signing`, `release`, `draft_pick`, `re_sign`, `game`, `standings`, `injury`, `award`, `job_offer`, `warning`, `fired`. Other types work too and use their own name as the label.

For a `game`, add the score, ours first, to get a scoreboard when there is no screenshot:

```json
"data": { "score": [["Washington", 112], ["Boston", 104]] }
```

Only real teams, players and league history appear in these series. Write the names the game shows. Never add a team, player, trade or result that did not happen in the save.

## Basketball GM

`game` is `basketball_gm`. `result` has `wins`, `losses` and `playoffs`.

Abbreviations such as `PG`, `SG`, `SF`, `PF` and `PPG` are read out in full.

## ZenGM Baseball

`game` is `zengm_baseball`. `result` has `wins`, `losses`, `ties` if the game shows any, and `playoffs`. Until 1968 there were no playoffs before the World Series, so a team that won its league but lost the World Series is `final`, and every other team is `missed`.

Positions such as `SP`, `RP`, `1B`, `SS` and `DH`, and `ERA` and `RBI`, are read out in full.

## ZenGM Hockey

`game` is `zengm_hockey`. `result` has `wins`, `losses` and `playoffs`, plus:

| Field | Needed | Meaning |
|---|---|---|
| `ties` | when the game shows them | Tied games. The NHL had ties until 2003-04. |
| `otl` | when the game shows them | Overtime and shootout losses. |
| `points` | no | Standings points, shown on the season result card. |

```json
"result": { "wins": 42, "losses": 26, "ties": 12, "points": 96, "playoffs": "round_2" }
```

The record is shown as wins, losses, ties, then overtime losses, leaving out any that are 0: `42-26-12`.

## Chess

`game` is `chess`. The bot in [chessbot/](../chessbot/) writes these reports by itself, into `inbox/ghost-chess/`. There are no seasons in chess, so each report is one milestone, such as the first win, and `season.number` counts them.

| Field | Needed | Meaning |
|---|---|---|
| `result.text` | yes | The milestone in a few words, such as `first win`. Used in the title. |
| `result.big` | no | One or two words for the thumbnail, such as `FIRST WIN`. |

Event types: `first_game`, `win`, `draw`, `upset`, `rating`, `count` (a round number of games) and `lesson` (what the bot has worked out so far). `data` holds the facts and the link to the game on Lichess, and `game.pgn`, next to the report, holds the moves.

The bot leaves out `script`. Add one before the video is uploaded to get a funnier Short. Name other bots, but call people who play it "a human player".

Chess Shorts take place on a giant board, where the ghosts wear the tops of chess pieces as hats. Only use `checkmate` and `clock` when a game really ended that way; `data.ending` says how it did.

## Pokémon LeafGreen

`game` is `pokemon_leafgreen`, a hardcore Nuzlocke. There are no seasons, so each report is one milestone, and `season.number` counts them: each gym, each Pokémon lost, the Elite Four, and how the run ends. Set `series.final` to `true` on the last one. If several Pokémon are lost in one battle, write one report with an event for each.

Write reports to `inbox/leafgreen-nuzlocke/`. Never put a ROM or a save file in the repository.

| Field | Needed | Meaning |
|---|---|---|
| `result.milestone` | yes | `gym`, `loss`, `elite_four`, `champion`, `wiped_out` or `other`. |
| `result.text` | yes | The milestone in a few words, such as `beat the first gym leader`. Used in the title. |
| `result.badges`, `result.alive`, `result.lost` | yes | Badges so far (0 to 8), Pokémon still alive, and Pokémon lost so far. |
| `result.big` | no | One or two words for the thumbnail, such as `BADGE 1`. |
| `result.team` | no | The Pokémon in the party, written like `data.pokemon` below. Kept for the full video. |

Event types: `start`, `catch`, `evolve`, `battle`, `close_call`, `gym_win`, `loss`, `elite_four`, `champion`, `wiped_out`, `plan` and `lesson`. A report needs the event its milestone is about: `gym_win` for `gym`, and the event with the same name for `loss`, `elite_four`, `champion` and `wiped_out`.

| In `data` | For | Meaning |
|---|---|---|
| `pokemon` | `catch`, `evolve`, `loss` (needed, with a `name`) | `{ "name": "Pidgey", "nickname": "Gust", "level": 9, "type": "flying" }`. |
| `foe` | `battle`, `loss` | What we fought or what beat us, written the same way, plus `trainer` and `move`. |
| `leader` | `gym_win` and `elite_four` (needed), `champion` | Who was beaten. |
| `badge`, `level_cap` | `gym_win` | The badge's number and the level cap for that gym. |
| `area` | `catch`, `loss` | Where it happened. |
| `score` | any battle | Pokémon left on each side, ours first: `[["Ghost", 3], ["Brock", 0]]`. |

`type` picks the ghost that plays the Pokémon. It is one of `normal`, `fire`, `water`, `grass`, `electric`, `ice`, `fighting`, `poison`, `ground`, `flying`, `psychic`, `bug`, `rock`, `ghost`, `dragon`, `dark` or `steel`; for a Pokémon with two types, use the first. Leave it out if you don't know it.

The player leaves out `script`. Add one before the video is uploaded to get a funnier Short. The cartoon Pokémon are ghosts in our own style, not drawings of the real ones, so say the Pokémon's name in the line.
