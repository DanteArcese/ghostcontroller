import json
import sys
from types import SimpleNamespace

import pytest
from test_upload import Call, FakeYouTube, http_error

from ghostcontroller import cli, config, playlists, youtube
from ghostcontroller.config import GhostError
from ghostcontroller.store import Store, Video

SERIES = "football_gm/run"
DESCRIPTION = "The season.\n\nAn AI plays Football GM.\n\nGhost Controller @GhostController\n#AI #gaming"


class Refused:
    """A request YouTube turns down when it's sent, as the real client does."""

    def __init__(self, error):
        self.error = error

    def execute(self):
        raise self.error


class ListTube(FakeYouTube):
    """FakeYouTube with playlists: id -> {"title", "privacy", "items": [video ids, in order]}."""

    def __init__(self, **k):
        super().__init__(**k)
        self.lists, self.adds, self.snippets, self.made = {}, [], [], 0
        self.manual = True  # False: the playlist sorts itself, so YouTube refuses a position
        # Inserts to answer with an error first: (reason, whether the insert went through anyway[, HTTP status]).
        self.hiccups = []
        self.log = []  # what changed on the "channel", in order: ("video" | "thumbnail" | "playlist", id)
        self.tries = 0  # playlistItems.insert calls, refused ones included

    def playlists(self):
        def list_(**k):
            if "id" in k:
                return Call({"items": [{"id": k["id"]}] if k["id"] in self.lists else []})
            return Call({"items": [{"id": i, "snippet": {"title": p["title"]}} for i, p in self.lists.items()]})

        def insert(**k):
            self.made += 1
            pid = f"PL{self.made}"
            b = k["body"]
            self.lists[pid] = {"title": b["snippet"]["title"], "privacy": b["status"]["privacyStatus"], "items": []}
            return Call({"id": pid})

        return SimpleNamespace(list=list_, insert=insert)

    def playlistItems(self):
        uploads = super().playlistItems()

        def list_(**k):
            if k["playlistId"] not in self.lists:
                return uploads.list(**k)
            vids = self.lists[k["playlistId"]]["items"]
            return Call({"items": [{"snippet": {"position": n, "resourceId": {"videoId": v}}} for n, v in enumerate(vids)]})

        def insert(**k):
            s = k["body"]["snippet"]
            items = self.lists[s["playlistId"]]["items"]
            if "position" in s and not self.manual:
                raise http_error(400, "manualSortRequired")
            vid = s["resourceId"]["videoId"]
            self.tries += 1
            if self.hiccups:
                reason, went_through, *status = self.hiccups.pop(0)
                if went_through:
                    items.insert(s.get("position", len(items)), vid)
                    self.adds.append(vid)
                return Refused(http_error(status[0] if status else 409, reason))
            items.insert(s.get("position", len(items)), vid)
            self.adds.append(vid)
            self.log.append(("playlist", vid))
            return Call({})

        return SimpleNamespace(list=list_, insert=insert)

    def videos(self):
        v = super().videos()

        def update(**k):
            if k["part"] != "snippet":
                return v.update(**k)
            self.snippets.append(k["body"])
            self.extra.setdefault(k["body"]["id"], {})["snippet"] = dict(k["body"]["snippet"])
            return Call({})

        def insert(**k):
            call = v.insert(**k)
            self.log.append(("video", f"vid{len(self.inserted)}"))
            return call

        return SimpleNamespace(insert=insert, list=v.list, update=update)

    def thumbnails(self):
        t = super().thumbnails()

        def set_(**k):
            self.log.append(("thumbnail", k["videoId"]))
            return t.set(**k)

        return SimpleNamespace(set=set_)

    def titles(self, pid):
        """Titles of a playlist's videos, in playlist order."""
        by_id = {vid: b["snippet"]["title"] for vid, b in zip((f"vid{n}" for n in range(1, 99)), self.inserted, strict=False)}
        return [by_id.get(i, i) for i in self.lists[pid]["items"]]


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(playlists, "WAITS", (0, 0, 0, 0))


@pytest.fixture
def lcfg(cfg):
    cfg.series_order = [SERIES, "football_gm/other"]
    cfg.fill_playlists = True
    cfg.short_times = ["12:00"]
    cfg.long_times = ["11:00"]
    cfg.playlist_titles = {SERIES: "Run: AI Plays Football GM"}
    return cfg


def add(cfg, store, key, kind="short", **extra):
    name = key.replace("/", "-")
    cfg.library.mkdir(exist_ok=True)
    for ext in ("mp4", "jpg"):
        (cfg.library / f"{name}.{ext}").write_bytes(b"x")
    v = Video(key, kind, extra.pop("title", key), DESCRIPTION, ["t"], f"{name}.mp4", f"{name}.jpg", "f", **extra)
    store.put(v)
    return v


def series(cfg, store, shorts=(1, 2, 3), long=True, name=SERIES):
    for n in shorts:
        add(cfg, store, f"{name}/season-{n:02d}/short", title=f"Season {n}")
    if long:
        add(cfg, store, f"{name}/long", "long", title="Full")


def plug(monkeypatch, yt):
    asked = []

    def connect(c, browser=True, edit=False):
        asked.append(edit)
        return yt

    monkeypatch.setattr(youtube, "connect", connect)
    return asked


def test_upload_fills_one_public_playlist_per_series_in_posting_order(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    # Made out of order: the full video and a later Short before an earlier one.
    for n in (2, 1):
        add(lcfg, store, f"{SERIES}/season-{n:02d}/short", title=f"Season {n}")
    add(lcfg, store, f"{SERIES}/long", "long", title="Full")
    add(lcfg, store, f"{SERIES}/season-03/short", title="Season 3")
    add(lcfg, store, "football_gm/other/season-01/short", title="Other 1")
    yt = ListTube()
    asked = plug(monkeypatch, yt)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    assert asked == [True]
    assert [p["title"] for p in yt.lists.values()] == ["Run: AI Plays Football GM", "AI Plays Football GM: other"]
    assert all(p["privacy"] == "public" for p in yt.lists.values())
    assert yt.titles("PL1") == ["Season 1", "Season 2", "Season 3", "Full"] and yt.titles("PL2") == ["Other 1"]
    # Only the full video links the playlist: links in a Short's description can't be clicked.
    sent = {b["snippet"]["title"]: b["snippet"]["description"] for b in yt.inserted}
    assert sent["Season 1"] == DESCRIPTION
    assert sent["Full"] == DESCRIPTION.replace(
        "\n\nGhost Controller", "\n\nEvery season of this run, in order: https://www.youtube.com/playlist?list=PL1\n\nGhost Controller"
    )
    # What's saved is the video as made, so a remake never sees a changed description.
    assert Store(lcfg.library).videos[f"{SERIES}/long"].description == DESCRIPTION
    assert json.loads((lcfg.library / "playlists.json").read_text()) == {SERIES: "PL1", "football_gm/other": "PL2"}
    links = (lcfg.library / SERIES / "short-links.txt").read_text()
    assert links.index("Season 1") < links.index("Season 2") < links.index("Season 3")
    assert "https://studio.youtube.com/video/vid1/edit" in links and "Full video: Full" in links
    assert "short-links.txt" in capsys.readouterr().out


def test_later_uploads_go_into_the_same_playlist(lcfg, monkeypatch):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1,), long=False)
    yt = ListTube()
    plug(monkeypatch, yt)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    series(lcfg, store, shorts=(2,), long=False)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    # Its record lost: found again by name, not made twice.
    (lcfg.library / "playlists.json").unlink()
    series(lcfg, store, shorts=(3,), long=False)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    assert list(yt.lists) == ["PL1"] and yt.titles("PL1") == ["Season 1", "Season 2", "Season 3"]


def test_a_playlist_deleted_in_studio_is_made_again(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1,), long=False)
    yt = ListTube()
    plug(monkeypatch, yt)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    del yt.lists["PL1"]
    series(lcfg, store, shorts=(2,), long=False)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    # The new playlist gets Season 1 back too, in its place.
    assert yt.lists["PL2"]["items"] == ["vid1", "vid2"] and "no longer on the channel" in capsys.readouterr().out


def test_upload_asks_for_no_new_permission_with_playlists_off(cfg, monkeypatch):
    store = Store(cfg.library)
    series(cfg, store, shorts=(1,), long=False)
    yt = ListTube()
    asked = plug(monkeypatch, yt)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert asked == [False] and not yt.lists


def test_a_run_nobody_watches_still_uploads_without_the_playlist_permission(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2), long=False)
    yt = ListTube()

    def connect(c, browser=True, edit=False):
        if edit:
            raise GhostError("The YouTube sign-in is missing or has expired. Run: ghost auth")
        return yt

    monkeypatch.setattr(youtube, "connect", connect)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False, browser=False)
    assert len(yt.inserted) == 2 and not yt.lists
    assert "Run ghost playlists once" in capsys.readouterr().out


def test_a_playlist_failure_never_stops_an_upload(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2), long=False)
    yt = ListTube()
    plug(monkeypatch, yt)

    def refuse(**k):
        raise http_error(403, "playlistItemsNotAccessible")

    monkeypatch.setattr(ListTube, "playlistItems", lambda self: SimpleNamespace(list=lambda **k: Call({"items": []}), insert=refuse))
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    assert all(v.status == "uploaded" for v in Store(lcfg.library).videos.values())
    out = capsys.readouterr().out
    # Each is tried once: filling in playlists after the uploads doesn't ask again.
    assert out.count("The next ghost upload tries again") == 2 and out.count("was not added") == 2


def uploaded(cfg, store, yt, keys_ids):
    """Mark videos as already on YouTube, as before playlists existed."""
    for key, vid in keys_ids:
        v = store.videos[key]
        v.status, v.video_id = "uploaded", vid
        store.put(v)
        yt.remote[vid] = {"privacyStatus": "private", "uploadStatus": "processed"}
        yt.extra[vid] = {"snippet": {"title": v.title, "description": v.description, "tags": ["t"], "categoryId": "20"}}


def test_playlists_backfills_in_order_around_what_is_already_there(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2, 3, 4))
    yt = ListTube()
    uploaded(lcfg, store, yt, [(f"{SERIES}/season-0{n}/short", f"s{n}") for n in (1, 2, 3, 4)] + [(f"{SERIES}/long", "full")])
    # Made by hand, with season 3 and a video of someone else's already in it.
    yt.lists["PLx"] = {"title": "Run: AI Plays Football GM", "privacy": "public", "items": ["s3", "elsewhere"]}
    asked = plug(monkeypatch, yt)

    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=True, browser=True)
    assert asked == [False] and yt.lists["PLx"]["items"] == ["s3", "elsewhere"] and not yt.adds
    assert not (lcfg.library / "playlists.json").exists()
    assert "would add Season 1" in capsys.readouterr().out

    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert asked == [False, True]
    assert yt.lists["PLx"]["items"] == ["s1", "s2", "s3", "s4", "full", "elsewhere"]
    assert "4 videos added to playlists." in capsys.readouterr().out
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert len(yt.adds) == 4 and "every one is already in the playlist" in capsys.readouterr().out


def test_playlists_leaves_out_videos_gone_from_the_channel(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2), long=False)
    yt = ListTube()
    uploaded(lcfg, store, yt, [(f"{SERIES}/season-01/short", "s1"), (f"{SERIES}/season-02/short", "s2")])
    del yt.remote["s1"]
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert yt.lists["PL1"]["items"] == ["s2"] and "no longer on the channel" in capsys.readouterr().out


def test_add_links_changes_only_full_videos_and_only_once(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1,))
    yt = ListTube()
    uploaded(lcfg, store, yt, [(f"{SERIES}/season-01/short", "s1"), (f"{SERIES}/long", "full")])
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, None, add_links=True, dry_run=True, browser=True)
    assert not yt.snippets and "would add the new playlist's link" in capsys.readouterr().out
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert not yt.snippets
    cli.do_playlists(lcfg, store, None, add_links=True, dry_run=True, browser=True)
    assert not yt.snippets and "would add the playlist's link to the description of Full" in capsys.readouterr().out
    cli.do_playlists(lcfg, store, None, add_links=True, dry_run=False, browser=True)
    assert [b["id"] for b in yt.snippets] == ["full"]
    sent = yt.snippets[0]["snippet"]
    assert sent["title"] == "Full" and sent["tags"] == ["t"] and sent["categoryId"] == "20"
    assert "https://www.youtube.com/playlist?list=PL1" in sent["description"]
    cli.do_playlists(lcfg, store, None, add_links=True, dry_run=False, browser=True)
    assert len(yt.snippets) == 1 and "0 full video descriptions changed." in capsys.readouterr().out


def test_one_series_only(lcfg, monkeypatch):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1,), long=False)
    series(lcfg, store, shorts=(1,), long=False, name="football_gm/other")
    yt = ListTube()
    uploaded(lcfg, store, yt, [(f"{SERIES}/season-01/short", "a"), ("football_gm/other/season-01/short", "b")])
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, "football_gm/other", add_links=False, dry_run=False, browser=True)
    assert [p["items"] for p in yt.lists.values()] == [["b"]]


def test_a_playlist_sorted_by_youtube_takes_videos_without_a_position(lcfg, monkeypatch):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2), long=False)
    yt = ListTube()
    yt.manual = False
    plug(monkeypatch, yt)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    assert yt.lists["PL1"]["items"] == ["vid1", "vid2"]


def test_where_the_link_goes():
    linked = playlists.with_link("A.\n\nB.\n\nGhost Controller @GhostController", "PL9")
    assert linked == "A.\n\nB.\n\nEvery season of this run, in order: https://www.youtube.com/playlist?list=PL9\n\nGhost Controller @GhostController"
    assert playlists.with_link(linked, "PL9") == linked
    assert playlists.with_link("x" * 4990, "PL9") == "x" * 4990
    assert playlists.with_link("Only one part", "PL9").endswith("\n\nEvery season of this run, in order: https://www.youtube.com/playlist?list=PL9")


def test_short_links_wait_for_the_full_video(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(2, 1))
    yt = ListTube()
    uploaded(lcfg, store, yt, [(f"{SERIES}/season-01/short", "s1"), (f"{SERIES}/season-02/short", "s2")])
    assert cli.do_short_links(lcfg, store, None) == 0
    assert "No series has its full video on YouTube yet." in capsys.readouterr().out
    uploaded(lcfg, store, yt, [(f"{SERIES}/long", "full")])
    store.videos[f"{SERIES}/long"].publish_at = "2027-01-16T16:00:00+00:00"
    cli.do_short_links(lcfg, store, SERIES)
    out = capsys.readouterr().out
    assert "https://youtu.be/full  (goes public Sat Jan 16 2027, 11:00 EST)" in out
    assert out.index("studio.youtube.com/video/s1/edit") < out.index("studio.youtube.com/video/s2/edit")
    assert "[ ] Season 1" in out and "2 Shorts." in out
    assert (lcfg.library / SERIES / "short-links.txt").is_file()


def test_playlist_settings(tmp_path, cfg):
    text = (cfg.root / "ghost.toml").read_text()
    path = tmp_path / "ghost.toml"
    path.write_text(text + '\n[playlists]\nfill = true\nprivacy = "unlisted"\n[playlists.titles]\n"football_gm/run" = "Run"\n')
    loaded = config.load(path)
    assert loaded.fill_playlists and loaded.playlist_privacy == "unlisted" and loaded.playlist_titles == {SERIES: "Run"}
    assert playlists.title(loaded, SERIES) == "Run" and playlists.title(loaded, "football_gm/x") == "AI Plays Football GM: x"
    path.write_text(text + '\n[playlists]\nprivacy = "secret"\n')
    with pytest.raises(GhostError, match="privacy"):
        config.load(path)
    assert not cfg.fill_playlists


def test_the_repo_settings_have_a_playlist_title_for_every_series():
    from pathlib import Path

    repo = config.load(Path(__file__).parents[1] / "ghost.toml")
    assert repo.fill_playlists and set(repo.series_order) <= set(repo.playlist_titles)
    assert all(len(t) <= 150 for t in repo.playlist_titles.values())


def test_playlist_requests_are_valid_for_the_real_google_client(lcfg):
    """Runs the real client library against canned responses, so wrong names or fields fail."""
    from googleapiclient.discovery import build
    from googleapiclient.http import HttpMockSequence

    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2), long=False)
    for n, vid in ((1, "a"), (2, "b")):
        v = store.videos[f"{SERIES}/season-0{n}/short"]
        v.status, v.video_id = "uploaded", vid
    http = HttpMockSequence(
        [
            ({"status": "200"}, '{"items": []}'),  # playlists.list mine
            ({"status": "200"}, '{"id": "PLnew"}'),  # playlists.insert
            ({"status": "200"}, "{}"),  # playlistItems.insert a
            ({"status": "200"}, "{}"),  # playlistItems.insert b
            ({"status": "200"}, "{}"),  # videos.update
        ]
    )
    yt = build("youtube", "v3", http=http, static_discovery=True)
    lists = playlists.Playlists(yt, lcfg, store)
    ordered = cli.queue(lcfg, list(store.videos.values()))
    assert lists.fill(SERIES, ordered) == 2
    item = {"id": "a", "snippet": {"title": "T", "description": "old", "tags": ["t"], "categoryId": "20", "localized": {}}}
    youtube.set_description(yt, item, "new")
    seq = http.request_sequence
    assert "mine=true" in seq[0][0] and "part=snippet" in seq[0][0]
    assert seq[1][1] == "POST" and "part=snippet%2Cstatus" in seq[1][0]
    assert json.loads(seq[1][2]) == {
        "snippet": {"title": "Run: AI Plays Football GM", "description": playlists.describe(lcfg, SERIES)},
        "status": {"privacyStatus": "public"},
    }
    assert json.loads(seq[3][2]) == {
        "snippet": {"playlistId": "PLnew", "resourceId": {"kind": "youtube#video", "videoId": "b"}, "position": 1}
    }
    assert seq[4][1] == "PUT" and "part=snippet" in seq[4][0]
    assert json.loads(seq[4][2]) == {"id": "a", "snippet": {"title": "T", "description": "new", "tags": ["t"], "categoryId": "20"}}


def backfill(lcfg, store, yt, n=3):
    series(lcfg, store, shorts=range(1, n + 1), long=False)
    uploaded(lcfg, store, yt, [(f"{SERIES}/season-{i:02d}/short", f"s{i}") for i in range(1, n + 1)])


def test_a_new_playlist_refusing_its_first_video_as_already_there_is_tried_again(lcfg, monkeypatch, capsys):
    # What YouTube said on the first add to a brand-new playlist: alreadyExists, with the playlist still empty.
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt)
    yt.hiccups = [("alreadyExists", False), ("alreadyExists", False)]
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert list(yt.lists) == ["PL1"] and yt.lists["PL1"]["items"] == ["s1", "s2", "s3"]
    assert "3 videos added to playlists." in capsys.readouterr().out


def test_an_add_that_went_through_despite_the_error_is_not_added_twice(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt)
    yt.hiccups = [("alreadyExists", True), ("videoAlreadyInPlaylist", True)]
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert yt.lists["PL1"]["items"] == ["s1", "s2", "s3"]
    out = capsys.readouterr().out
    assert out.count("already there:") == 2 and "1 video added to playlists." in out


def test_a_video_youtube_keeps_refusing_is_skipped_and_a_rerun_adds_it_to_the_same_playlist(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt)
    yt.hiccups = [("alreadyExists", False)] * 5
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert yt.lists["PL1"]["items"] == ["s2", "s3"]
    out = capsys.readouterr().out
    assert "Season 1 was not added" in out and "1 video couldn't be added" in out
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert list(yt.lists) == ["PL1"] and yt.lists["PL1"]["items"] == ["s1", "s2", "s3"]


def test_another_refusal_is_not_tried_again(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt, n=2)
    yt.hiccups = [("playlistOperationUnsupported", False)]
    plug(monkeypatch, yt)
    monkeypatch.setattr(playlists, "TRY_AGAIN", ())
    real = http_error

    def refuse(status, reason):
        return real(403 if reason == "playlistOperationUnsupported" else status, reason)

    monkeypatch.setattr(sys.modules[__name__], "http_error", refuse)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    assert yt.lists["PL1"]["items"] == ["s2"] and not yt.hiccups
    assert "Season 1 was not added" in capsys.readouterr().out


QUOTA = ("quotaExceeded", False, 403)


def daily_run(lcfg, store, yt, monkeypatch):
    plug(monkeypatch, yt)
    cli.do_upload(lcfg, store, private=False, limit=10, dry_run=False, shorts_only=True, browser=False)


def test_the_daily_upload_fills_in_playlists_after_its_uploads_and_thumbnails(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt, n=2)  # up before playlists existed
    for v in store.videos.values():
        v.thumbnail_set = True
    add(lcfg, store, f"{SERIES}/season-03/short", title="Season 3")
    daily_run(lcfg, store, yt, monkeypatch)
    assert yt.lists["PL1"]["items"] == ["s1", "s2", "vid1"]
    assert yt.log == [("video", "vid1"), ("playlist", "vid1"), ("thumbnail", "vid1"), ("playlist", "s1"), ("playlist", "s2")]
    assert "Added 2 videos already on YouTube to their playlists." in capsys.readouterr().out
    daily_run(lcfg, store, yt, monkeypatch)
    assert len(yt.adds) == 3 and "Nothing to upload." in capsys.readouterr().out


def test_a_day_with_nothing_to_upload_still_fills_in_playlists(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt, n=2)
    for v in store.videos.values():
        v.thumbnail_set = True
    daily_run(lcfg, store, yt, monkeypatch)
    assert yt.lists["PL1"]["items"] == ["s1", "s2"] and "Nothing to upload." in capsys.readouterr().out


def test_when_the_quota_runs_out_the_daily_upload_stops_filling_and_the_next_one_goes_on(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt, n=4)
    for v in store.videos.values():
        v.thumbnail_set = True
    calls = {"n": 0}
    real = ListTube.playlistItems

    def quota_after_one(self):
        items = real(self)

        def insert(**k):
            calls["n"] += 1
            if calls["n"] == 2:
                return Refused(http_error(403, "quotaExceeded"))
            return items.insert(**k)

        return SimpleNamespace(list=items.list, insert=insert)

    monkeypatch.setattr(ListTube, "playlistItems", quota_after_one)
    daily_run(lcfg, store, yt, monkeypatch)
    out = capsys.readouterr().out
    # One went in, then the quota ran out: nothing more was tried.
    assert yt.lists["PL1"]["items"] == ["s1"] and calls["n"] == 2
    assert "quota ran out, so the rest of the playlists are filled on the next ghost upload" in out
    daily_run(lcfg, store, yt, monkeypatch)
    assert list(yt.lists) == ["PL1"] and yt.lists["PL1"]["items"] == ["s1", "s2", "s3", "s4"]


def test_the_quota_running_out_never_stops_an_upload(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    series(lcfg, store, shorts=(1, 2, 3), long=False)
    yt = ListTube()
    yt.hiccups = [QUOTA]
    plug(monkeypatch, yt)
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    assert len(yt.inserted) == 3 and yt.tries == 1 and not yt.lists["PL1"]["items"]
    out = capsys.readouterr().out
    assert out.count("today's YouTube quota ran out") == 1 and "filled on the next ghost upload" in out
    cli.do_upload(lcfg, store, private=False, limit=None, dry_run=False)
    assert yt.lists["PL1"]["items"] == ["vid1", "vid2", "vid3"]


def test_ghost_playlists_stops_cleanly_when_the_quota_runs_out(lcfg, monkeypatch, capsys):
    store = Store(lcfg.library)
    yt = ListTube()
    backfill(lcfg, store, yt, n=3)
    plug(monkeypatch, yt)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=True, browser=True)
    capsys.readouterr()
    real = ListTube.playlistItems
    calls = {"n": 0}

    def quota_after_one(self):
        items = real(self)

        def insert(**k):
            calls["n"] += 1
            if calls["n"] == 2:
                return Refused(http_error(403, "quotaExceeded"))
            return items.insert(**k)

        return SimpleNamespace(list=items.list, insert=insert)

    monkeypatch.setattr(ListTube, "playlistItems", quota_after_one)
    cli.do_playlists(lcfg, store, None, add_links=False, dry_run=False, browser=True)
    out = capsys.readouterr().out
    assert yt.lists["PL1"]["items"] == ["s1"] and calls["n"] == 2
    assert "1 video added to playlists." in out and "quota ran out, so the rest wait" in out
