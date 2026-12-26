# Season report format

Give this file to any project that plays a game for the channel. It writes one folder per season; Ghost Controller turns those folders into videos.

You can paste this into the gameplay project:

> After each season, write a season report in the format described in REPORT_FORMAT.md. Record decisions as they happen, with the real reason and the real alternatives considered. Take a screenshot at each important moment. Never invent events, numbers or reasons. The headline, reason and summary are read aloud, so write them the way a person would say them.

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
| `game` | yes | The game module's key, such as `football_gm`. |
| `series.id` | yes | Same for every season of one run. Letters, numbers, `-` and `_`. |
| `series.final` | no | `true` on the last season. This triggers the full-series video. |
| `season.number` | yes | 1, 2, 3 and so on, with no gaps. |
| `season.label` | no | Shown on screen, such as the in-game year. |
| `team` | yes | Team or character name. |
| `result` | yes | How it ended. Depends on the game; see below. |
| `summary` | no | Read aloud at the end of the season and used in the description. |
| `title` | no | Replaces the generated title of the Short. |
| `sample` | no | `true` for test data. Videos are made but can never be uploaded. |
| `events` | yes | At least one, in the order they happened. |

Each event:

| Field | Needed | Meaning |
|---|---|---|
| `type` | yes | What kind of moment. Each game has its own list. |
| `headline` | yes | What happened, in about 3 to 8 words. |
| `why` | no | The AI's reason, in one or two sentences (up to about 35 words). Read aloud after the headline. |
| `options` | no | Up to 4 choices considered, with `"chosen": true` on the one picked. |
| `importance` | no | 1 to 10, default 5. A Short keeps the highest ones that fit. The full video shows everything. |
| `media` | no | A screenshot (`png`, `jpg`, `webp`) or clip (`mp4`, `mov`, `webm`, `mkv`; first 15 seconds used). |
| `media.focus` | no | The part to outline and zoom towards: `[x, y, width, height]` as fractions of the image, from 0 to 1. |
| `data` | no | Extra facts the game module understands. |

Screenshots work best at 1920x1080 or larger. Events without media get a drawn card instead.

## Football GM

`result` needs `wins`, `losses` (and `ties` if any) and `playoffs`, which is one of `missed`, `round_1`, `round_2`, `semifinal`, `final` (lost it) or `champion`.

Event types: `plan`, `trade`, `signing`, `release`, `draft_pick`, `re_sign`, `game`, `standings`, `fired`. Other types work too and use their own name as the label.

For a `game`, add the score to get a scoreboard when there is no screenshot:

```json
"data": { "score": [["Atlanta Gold Club", 27], ["Kansas City Sauce", 20]] }
```
