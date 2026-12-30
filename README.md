# Ghost Controller

Makes and posts videos for [@GhostController](https://www.youtube.com/@GhostController), where AI plays video games.

The games are played in other projects. Each one writes a small report per season: what happened, why the AI did it, and any screenshots or clips. This project turns those reports into:

- a **Short** for every season, where cartoon ghosts act out what happened
- a **full video** for every finished series that has a script, telling the story of the whole run: highs, lows, and the players' careers next to real life

An AI voice explains each decision. Shorts also show the words on screen for people watching muted. Titles, descriptions and thumbnails are generated too. Videos are uploaded as private and scheduled to go public at the times you choose.

## 1. Install (Mac)

```sh
brew install python ffmpeg
git clone https://github.com/DanteArcese/ghostcontroller.git
cd ghostcontroller
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

You need an Apple silicon Mac on macOS 14 or newer, which the voice needs, and [Google Chrome](https://www.google.com/chrome), which draws the cartoons in the background.

Run `source .venv/bin/activate` again whenever you open a new terminal. Try it with the sample season:

```sh
ghost make --folder examples
open library/football_gm/gold-club
```

The first run downloads the voice (about 350 MB, one time). It then runs on your Mac with no account or fees. Sample videos can't be uploaded.

## 2. Add the YouTube login file

Do this once, signed in to the Google account that owns the channel.

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project.
2. Search for **YouTube Data API v3** and click **Enable**.
3. Open **Google Auth Platform** and click **Get started**. Enter an app name and your email, and choose **External**.
4. Under **Audience**, click **Publish app**. If you leave it in "Testing", Google signs you out every 7 days.
5. Under **Clients**, click **Create client**, choose **Desktop app**, then download the JSON.
6. Move it into this project with exactly this name:

   ```sh
   mkdir -p secrets
   mv ~/Downloads/client_secret_*.json secrets/client_secret.json
   ```

7. Sign in:

   ```sh
   ghost auth
   ```

   Your browser opens. Google warns that it hasn't verified the app, which is expected because it's your own: click **Advanced**, then **Go to** your app, and allow both permissions. If you're asked to pick a channel, pick Ghost Controller.

`ghost auth` confirms you're on the channel named in `ghost.toml`. Uploads stop if you aren't.

Git ignores everything in `secrets/`. The saved sign-in (`secrets/token.json`) can upload to your channel, so don't share it.

Also verify the channel's phone number at [youtube.com/verify](https://www.youtube.com/verify). Custom thumbnails and videos over 15 minutes need it.

## 3. Connect a gameplay project

Give [docs/REPORT_FORMAT.md](docs/REPORT_FORMAT.md) to the project that plays the game, with its series page from [docs/series/](docs/series/) (team, league file and seasons for the Wizards, Mets and Stars). Then either have it write into `inbox/`, or add its folder to `folders` in `ghost.toml`. `ghost check` reads every report and lists anything to fix, without making videos.

Each series gets its own folder under `library/` and its own place in the posting queue: `[series] order` in `ghost.toml` says which series posts first. League files for the baseball and hockey series are in [leagues/](leagues/).

## 4. First upload

```sh
ghost make                       # make videos from new reports
ghost status                     # see what's ready
ghost upload --private --limit 1 # upload one video, private, not scheduled
```

Check it in [YouTube Studio](https://studio.youtube.com/). You publish or schedule that one yourself in Studio. Try setting it to Public: YouTube can lock videos to private when they come from a Google project it hasn't reviewed. If yours is locked, fill in YouTube's API review form before uploading the rest. After that, upload the rest on the schedule in `ghost.toml`:

```sh
ghost upload --dry-run           # show each video and its publish time
ghost upload
```

From then on, `ghost run` does both steps: it makes anything new, then uploads and schedules it.

### Upload every day without you

A launch agent at `~/Library/LaunchAgents/com.ghostcontroller.upload.plist` runs this every day at 4:17 AM (just after Google's daily quota resets), or when the Mac next wakes:

```sh
ghost upload --shorts --limit 10 --no-browser
```

That's the next 10 Shorts in the queue, each given the next free time in `short_times`, after every Short already scheduled. Full videos are left for you to upload with `ghost upload`. After the uploads and thumbnails, it adds any video already on YouTube that's missing from its series' playlist (see [Series playlists](#series-playlists)). `--no-browser` makes the run stop if the sign-in has expired instead of waiting for someone to sign in. Run `ghost auth` to fix that. Its output goes to `~/Library/Logs/ghostcontroller-upload.log`.

```sh
launchctl kickstart gui/$(id -u)/com.ghostcontroller.upload            # run it now
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.ghostcontroller.upload.plist  # turn it off
```

### Change publish times

You can change a video's time in YouTube Studio. `ghost upload` reads every uploaded video's time from YouTube before it schedules anything new, so it works around your changes. `ghost sync` does just that reading, and updates `library/videos.json` to match.

To move every scheduled video onto the times now in `ghost.toml`, for example after adding a slot to `short_times`:

```sh
ghost sync --reschedule --dry-run   # show the old and new time of each video
ghost sync --reschedule             # change them on YouTube
```

Videos are kept in queue order, and full videos still come after their series' Shorts. Videos that are already public, private with no date, or due within 30 minutes are left alone. This also puts back into queue order any Shorts you reordered in Studio.

The first `--reschedule` opens your browser to sign in again, because changing a video that's already up needs one more permission than uploading. Allow all three permissions.

### Series playlists

Each series gets its own YouTube playlist, so someone who likes one Short can watch the rest of the run. `ghost upload` adds each video to its series' playlist as it goes up: Shorts by season number, then the full video last. The full video's description also gets a line linking the playlist, just above the channel's name. Shorts don't, because YouTube doesn't make links in a Short's description clickable.

The playlists' names are under `[playlists.titles]` in `ghost.toml`. Change one before its playlist is made: ghost finds a playlist by that name and never renames one. Playlists are public from the start, so the link in a full video's description works the moment that video goes public. Private and scheduled videos in a public playlist stay hidden from viewers until they go public. Set `privacy` to `"unlisted"` or `"private"` to change that, or `fill = false` to turn playlists off. Which playlist belongs to which series is kept in `library/playlists.json`; if it's lost, ghost finds the playlists by name again.

Every `ghost upload`, the daily one included, also fills in what's missing: after its own uploads and thumbnails, so they get the day's quota first, it adds any video already on YouTube that isn't in its series' playlist yet. When the quota runs out partway, it stops there and the next run carries on. To do that now instead, run:

```sh
ghost playlists --dry-run   # show which playlists would be made and which videos added
ghost playlists             # make them and add the videos
```

`--series football_gm/chargers-insane` does one series. A full video already on YouTube keeps its description unless you add the link yourself:

```sh
ghost playlists --add-links --dry-run
ghost playlists --add-links
```

Videos already in a playlist stay where they are, and anything you added to one by hand stays too. YouTube sometimes refuses an add for a moment, often the first one into a new playlist, so ghost waits and tries again. A video it still can't add is named and skipped, and running `ghost playlists` again adds it to the same playlist. Each playlist change costs 50 of the 10,000 daily quota units, so adding 40 videos uses about 2,000. When the quota runs out, ghost stops adding and says so; it resets at midnight Pacific time.

The first `ghost playlists` (or `ghost upload`) opens your browser to sign in again, because making playlists needs the same permission as `ghost sync --reschedule`: "See, edit, and permanently delete your YouTube videos, ratings, comments and captions". Allow all of them. If the daily upload runs before you've done that, it still uploads but leaves the playlists for `ghost playlists`.

### Link Shorts to the full video

A Short can show a "Related video" link to the full video, but YouTube's API can't set it, so it's done in YouTube Studio. When a series' full video uploads, ghost writes the list of its Shorts to `library/<game>/<series>/short-links.txt`, each with its Studio link. `ghost short-links` prints the lists again (`--series` for one).

Studio can only pick the full video once it's public or unlisted, so do this once it has gone public: open each Short's link, find **Related video**, pick the full video, and save.

### See how videos are doing

`ghost stats` lists every public video, newest first, with its views, likes and comments, and how long people watched on average:

```sh
ghost stats                    # every public video
ghost stats --limit 3          # the 3 that went public most recently
ghost stats --since 2027-01-04 # videos that went public on or after Jan 4
```

Each video looks like this:

```
<the video's title>
  Short, public since Mon Jan 04 2027  https://youtu.be/...
  1,200 views, 40 likes, 3 comments
  Average watched: 0:31 (87%), 900 engaged views
```

It ends with totals, and a count of videos that aren't public yet. Views, likes and comments are live. The watch numbers come from YouTube Analytics, which runs a day or two behind, so a video that just went public shows "not in Analytics yet". On a Short, the average can be over 100% because the video loops. Engaged views leave out plays that stopped at the first frame, like the views count Shorts used before March 2025.

Before the first run, turn on the Analytics API once:

1. In [Google Cloud Console](https://console.cloud.google.com/), open the same project as in part 2.
2. Search for **YouTube Analytics API** and click **Enable**.

The first `ghost stats` opens your browser to sign in again, because reading Analytics needs one more permission. It's read-only. Allow all the permissions, as before. Uploads keep working with the new sign-in.

The Analytics API doesn't give the Shorts "Viewed vs. swiped away" number, so that one is only in each Short's Analytics in YouTube Studio.

### Save the stats every day

`ghost daily-stats` reads the same numbers as `ghost stats` and pushes them to a branch of the repo named `stats`, so anything that can read the repo can follow them without your sign-in. The branch shares no history with main, so the daily commits never show up in main's history or in pull requests. Only the stats files are committed there, straight into git: your checked-out branch and any work in progress are left alone, and nothing in `secrets/` is ever read into it. The repo is public, so anyone can see these numbers.

Set it up once:

```sh
git pull
ghost daily-stats --dry-run   # read the stats without a browser and show them, saving nothing
ghost daily-stats             # save them: this makes the stats branch on GitHub
ghost daily-stats --install   # do that every day at 10:00 AM
```

The second line has to push without asking for a password, because the daily run can't ask. If it can't push, `gh auth setup-git` usually fixes that.

A launch agent at `~/Library/LaunchAgents/com.ghostcontroller.stats.plist` then runs it every day at 10:00 AM, or when the Mac next wakes if it was asleep then. A Mac that's shut down misses that day. Use `--install --at 9:30` for another time. Its output goes to `~/Library/Logs/ghostcontroller-stats.log`.

```sh
launchctl kickstart gui/$(id -u)/com.ghostcontroller.stats   # run it now
tail ~/Library/Logs/ghostcontroller-stats.log                  # see how the last run went
ghost daily-stats --remove                                     # turn it off
```

If you move the ghostcontroller folder or make a new `.venv`, run `ghost daily-stats --install` again.

On the `stats` branch:

- `status.json`: how the last run went. `ok` is false when it failed, with the reason in `error` (an expired sign-in says to run `ghost auth`). `ran_at` is when it ran, in UTC, and `day` is that day on the Mac.
- `latest.json` and `latest.txt`: the numbers from the last run that worked. A failed run leaves them as they were.
- `days/YYYY-MM-DD.json` and `.txt`: the numbers from each day. Running it twice in a day replaces that day's files.

The `.txt` files hold what `ghost stats` prints. `ghost stats --json FILE` saves the same JSON as the `.json` files:

```json
{
  "format": 1,
  "channel": "Ghost Controller",
  "made_at": "2027-01-10T15:00:00Z",
  "analytics_through": "2027-01-10",
  "videos": [
    {
      "video_id": "...",
      "url": "https://youtu.be/...",
      "title": "<the video's title>",
      "kind": "short",
      "series": "football_gm/chargers-insane",
      "public_since": "2027-01-04T17:00:00Z",
      "views": 1200,
      "likes": 40,
      "comments": 3,
      "average_view_seconds": 31.4,
      "average_view_percent": 87.2,
      "engaged_views": 900
    }
  ],
  "totals": {"videos": 1, "views": 1200, "likes": 40, "comments": 3},
  "not_public_yet": 4,
  "no_longer_on_channel": 0
}
```

Videos are newest first. `kind` is `short` or `long`. `likes` is null when the channel hides a video's like count. The three watch numbers are null until the video is in Analytics, and `engaged_views` is null if Analytics stops giving it. `analytics_through` is the last day Analytics was asked about, in Pacific time, and is null when no video is on YouTube yet.

## Good to know

- **Nothing uploads twice.** `library/videos.json` records what's been posted. If an upload is interrupted, the next run checks the channel first. Keep that file.
- **A stopped upload is sent again.** Stopping `ghost upload` partway can leave a copy on the channel that sits pending in Studio and never goes public. `ghost upload` and `ghost sync` spot it (YouTube still hasn't got the whole file an hour later, or 12 hours for a full video), name it so you can delete it in Studio, and put the video back in line. A scheduled video deleted in Studio before it went public is uploaded again too; one deleted after it went public isn't.
- **Uploaded videos aren't remade** if a report changes later. Videos not yet uploaded are.
- **Full videos come last.** A series' full video gets the first `long_times` slot after the last of its Shorts, whichever was made first.
- **Shorts thumbnails** can only be set once YouTube finishes processing. Shorts still processing wait together, so one slow Short holds up no other thumbnail. If that takes over 10 minutes, the next `ghost upload` sets it. `ghost upload --limit 0` sets missing thumbnails without uploading anything.
- **Funnier Shorts** come from the `script` in each season report. Without one, a Short just tells the biggest events.
- **Full videos** are made from a script in [films/](films/), named after the series, such as `films/chargers-insane.md`. [docs/FILMS.md](docs/FILMS.md) explains how to write or change one. A finished series gets no full video until its script is there.
- **Voice:** change `voice` in `ghost.toml`. Videos not yet uploaded are remade with the new voice.
- **Names:** if the voice says a name wrong, add how it sounds to `names.toml`. The videos that use it are remade, unless they are on YouTube already.
- **Music:** set `music` in `ghost.toml` to a track you have the rights to, and it plays quietly under the voice.
- **Limits:** Google allows 100 uploads per day per project. The channel itself may have a lower limit.

## Add another game

Football GM, Basketball GM, ZenGM Baseball, ZenGM Hockey, Chess and Minecraft are already here. The bots that play the last two live in [chessbot/](chessbot/README.md) and [minecraftbot/](minecraftbot/README.md). To add another game, put one file in `ghostcontroller/games/`. The smallest version:

```python
from . import Game


class Checkers(Game):
    key = "checkers"
    name = "Checkers"
    tags = ["ai plays checkers", "checkers"]


GAME = Checkers()
```

It's picked up automatically and works with any report whose `game` is `checkers` and whose `result` has a `text`, such as `{"text": "won in 34 moves"}`. Add methods for better titles, result screens and drawn cards; `football_gm.py` shows how, and the other ZenGM games share `_zengm.py`.

A game's `sport` picks where its Shorts take place: a stadium (`football`, the default), a court (`basketball`), a ballpark (`baseball`), a rink (`hockey`), a giant chessboard (`chess`) or open country made of blocks (`minecraft`). Scenes made for one sport, such as `dunk` or `goal`, are marked in `ghostcontroller/script.py`. A new venue or scene goes in `ghostcontroller/assets/cartoon/stage.js` and is described in `script.py`.

## Development

```sh
pip install -e '.[dev]'
pytest
```

The voice is [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0), downloaded rather than stored here. The fonts (Anton and Inter) are under the SIL Open Font License; see `ghostcontroller/assets/fonts/`. The cartoons use [three.js](https://threejs.org) (MIT).
