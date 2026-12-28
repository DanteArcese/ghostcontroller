# Full video scripts

A full video is one Markdown file in `films/`, named after the series: `films/chargers-insane.md` goes with the reports in `inbox/chargers-insane/`. `ghost check` finds mistakes in it, and `ghost make` renders it once every season is in. Only the shots you changed are drawn again.

## The file

```markdown
# The YouTube title

- Thumbnail big: FIRED TWICE
- Thumbnail small: 61 years. 15 titles.
- Thumbnail sign: YOU'RE FIRED
- Thumbnail team: San Diego
- Description: The first lines of the YouTube description.
- Team San Diego: #2a8fd8 #f7c548

## 1967 to 1972: The perfect start

[[talk year="1967" team="San Diego" titles=0 mood=smug]]
What the ghost says during this shot.

A blank line is a short pause.

[[trade vs=Pittsburgh label="DAN MARINO"]]
The next shot starts here.

## Notes

Sources and reminders. Nothing below this heading is in the video.
```

- A name the voice gets wrong goes in [names.toml](../names.toml).
- `- Team` lines give every team its two colours.
- Each `##` heading is a chapter on YouTube. YouTube needs at least three, each 10 seconds or longer.
- Every `[[shot]]` needs words, or `dur=2` for that many silent seconds. Aim for under 7 seconds of talking per shot.
- Quote settings that contain spaces.

## Settings that stay until you change them

| Setting | What it does |
|---|---|
| `team`, `vs` | Our team and the other one, for the colours and the scoreboard |
| `year` | The year in the top left corner |
| `titles` | The trophy counter in the top right corner |
| `sky` | `day`, `sunset` or `night` |
| `music` | `calm`, `drive`, `tense`, `warm`, `sad` or `none` |

## Settings for one shot

| Setting | What it does |
|---|---|
| `mood` | The ghost's face, as in Shorts |
| `label` | A tag in the bottom left corner |
| `pause`, `lead` | Extra seconds after or before the words |
| `dur` | The shortest the shot may be, in seconds |
| `when="1,2,4"` | Which sentence makes each part of a card appear |

## Cartoon scenes

Every scene in [REPORT_FORMAT.md](REPORT_FORMAT.md) works here. Full videos also have:

| Scene | Shows |
|---|---|
| `wall` | The ghost breaks through a brick wall |
| `letter`, `page text="JOB OFFER / SAN DIEGO"` | An envelope, or a page with words |
| `city`, `bus`, `store`, `alone`, `bench` | The ghost, or a player, in a new place |
| `shelf` | The trophy shelf, with the newest trophy landing. `still` leaves it as it is. |
| `slowkick` | A long field goal in slow motion |
| `gameshow` | The ghost as a host. `gold` adds confetti. |
| `cake`, `smiths`, `legends` | A birthday cake, two players with one name, old players together |

## Cards

| Card | Shows |
|---|---|
| `chapter big="..." small="..." years="..."` | A chapter title |
| `real` | "Meanwhile, in real life" |
| `words items="one / two"` | Big words |
| `versus title="..." left="2 rings" right="0 rings"` | My league next to real life. `heads="A / B"` changes the names. |
| `seasons upto=32` | A square for every season: titles, lost finals, the rest. Taken from the reports. |
| `bars what=wins from=7 to=11` | Bars from `series.json`. `profit` works too. |
| `line values="5,109" names="2007 / -"` | A line. `-` leaves a name out. |
| `calendar`, `steps`, `totals`, `clock` | Calendar pages, a numbered list, big numbers, a game clock |
| `screen file="series/player-moon.png" focus="x,y,w,h" boxes="x,y,w,h"` | A real screenshot, zoomed in on `focus`, with a box drawn around `boxes`. All are fractions of the picture. |
| `end` | The last card |

`films/chargers-insane.md` uses all of these, so copy from there.

## Facts

Check every number against the reports and `series.json`. For real careers, write the source in `## Notes`.
