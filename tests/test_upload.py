import json
import stat
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from googleapiclient.errors import HttpError

from ghostcontroller import cli, youtube
from ghostcontroller.config import GhostError
from ghostcontroller.schedule import next_free
from ghostcontroller.store import Store, Video

UTC = timezone.utc


class Call:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result

    def next_chunk(self):
        if isinstance(self.result, list):
            step = self.result.pop(0)
            if isinstance(step, Exception):
                raise step
            return None, step
        return None, self.result


class FakeYouTube:
    def __init__(self, handle="@ghostcontroller", insert=None, recent=(), processing="succeeded"):
        self.handle, self.insert_result, self.recent, self.processing = handle, insert, recent, processing
        self.inserted, self.thumbs, self.updated = [], [], []
        self.remote = {}  # video id -> status, for videos on the "channel"
        self.extra = {}  # video id -> other parts of it, like processingDetails, fileDetails or snippet
        self.listed = []  # the parts each videos.list asked for

    def channels(self):
        item = {"snippet": {"customUrl": self.handle, "title": "x"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}
        return SimpleNamespace(list=lambda **k: Call({"items": [item]}))

    def videos(self):
        def insert(**k):
            self.inserted.append(k["body"])
            if self.insert_result is not None:
                return Call(self.insert_result)
            vid = f"vid{len(self.inserted)}"
            self.remote[vid] = dict(k["body"]["status"])
            return Call({"id": vid})

        def list_(**k):
            self.listed.append(k["part"])
            ids = k["id"].split(",")
            items = []
            for i in ids:
                if i in self.remote:
                    item = {"id": i, "status": dict(self.remote[i]), "snippet": {},
                            "processingDetails": {"processingStatus": self.processing}}
                    items.append(item | self.extra.get(i, {}))
            return Call({"items": items})

        def update(**k):
            self.updated.append(k["body"])
            self.remote[k["body"]["id"]] = dict(k["body"]["status"])
            return Call({})

        return SimpleNamespace(insert=insert, list=list_, update=update)

    def thumbnails(self):
        return SimpleNamespace(set=lambda **k: (self.thumbs.append(k["videoId"]), Call({}))[1])

    def playlistItems(self):
        items = [{"snippet": {"title": t, "resourceId": {"videoId": i}}} for t, i in self.recent]
        return SimpleNamespace(list=lambda **k: Call({"items": items}))


def http_error(status, reason):
    content = json.dumps({"error": {"message": "no", "errors": [{"reason": reason}]}}).encode()
    return HttpError(SimpleNamespace(status=status, reason=reason), content)


@pytest.fixture
def store(cfg):
    s = Store(cfg.library)
    cfg.library.mkdir()
    for n in (1, 2):
        (cfg.library / f"{n}.mp4").write_bytes(b"video")
        (cfg.library / f"{n}.jpg").write_bytes(b"thumb")
        s.put(Video(f"k{n}", "short", f"Title {n}", "d", ["t"], f"{n}.mp4", f"{n}.jpg", "f"))
    return s


def send(yt, store, cfg, key="k1", when=None):
    youtube.upload(yt, store, cfg, store.videos[key], "UU", lambda: when, sleep=lambda s: None)


def test_scheduled_uploads_take_the_next_free_slots(cfg, store, monkeypatch):
    yt = FakeYouTube()
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert [b["status"]["privacyStatus"] for b in yt.inserted] == ["private", "private"]
    times = [b["status"]["publishAt"] for b in yt.inserted]
    assert len(set(times)) == 2 and times == sorted(times)
    saved = Store(cfg.library).videos.values()
    assert all(v.status == "uploaded" and v.thumbnail_set for v in saved)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert len(yt.inserted) == 2


def published(out):
    """What a dry run printed: title -> publish time."""
    rows = out.splitlines()
    return {t: datetime.strptime(w.strip()[:-4], "goes public %a %b %d %Y, %H:%M") for t, w in zip(rows[::2], rows[1::2], strict=True)}


def test_full_video_goes_out_after_every_short_of_its_series(cfg, monkeypatch, capsys):
    cfg.long_times = ["11:00"]
    cfg.short_times = ["12:00"]
    cfg.series_order = ["game/a", "game/b"]
    store = Store(cfg.library)
    cfg.library.mkdir()
    # The full video was made before the last Short, and series b before a.
    for key, kind in [("b/s1", "short"), ("a/s1", "short"), ("a/long", "long"), ("a/s2", "short"), ("b/long", "long")]:
        name = key.replace("/", "-")
        for ext in ("mp4", "jpg"):
            (cfg.library / f"{name}.{ext}").write_bytes(b"x")
        store.put(Video(f"game/{key}", kind, key, "d", ["t"], f"{name}.mp4", f"{name}.jpg", "f"))

    cli.do_upload(cfg, store, private=False, limit=None, dry_run=True)
    planned = published(capsys.readouterr().out)
    assert planned["a/s1"] < planned["a/s2"] < planned["a/long"]
    assert planned["b/s1"] < planned["b/long"]

    yt = FakeYouTube()
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    # A few at a time: the full video still knows about Shorts scheduled earlier.
    for _ in range(5):
        cli.do_upload(cfg, store, private=False, limit=1, dry_run=False)
    real = {v.title: v.publish_at for v in Store(cfg.library).videos.values()}
    assert max(real["a/s1"], real["a/s2"]) < real["a/long"] and real["b/s1"] < real["b/long"]
    assert real["a/long"] != real["b/long"]


def test_private_upload_has_no_publish_date(cfg, store):
    yt = FakeYouTube()
    send(yt, store, cfg)
    assert yt.inserted[0]["status"]["privacyStatus"] == "private" and "publishAt" not in yt.inserted[0]["status"]


def test_wrong_channel_is_refused():
    with pytest.raises(GhostError, match="ghost.toml says"):
        youtube.check_channel(FakeYouTube("@someoneelse"), "@GhostController")


def test_interrupted_upload_is_found_not_repeated(cfg, store):
    store.videos["k1"].status = "uploading"
    yt = FakeYouTube(recent=[("Title 1", "old")])
    yt.remote["old"] = {"privacyStatus": "private", "uploadStatus": "processed"}
    send(yt, store, cfg)
    assert not yt.inserted and store.videos["k1"].video_id == "old"


def hours_ago(n):
    return (datetime.now(UTC) - timedelta(hours=n)).strftime("%Y-%m-%dT%H:%M:%SZ")


def stuck(yt, vid, made=2, **status):
    """A copy left on the channel by an upload that stopped partway: YouTube got too little of the file to process it."""
    yt.remote[vid] = {"privacyStatus": "private", "uploadStatus": "uploaded", **status}
    yt.extra[vid] = {"snippet": {"publishedAt": hours_ago(made)}, "processingDetails": {"processingStatus": "processing"}}


def test_a_copy_left_by_a_stopped_upload_is_not_taken_as_finished(cfg, store, capsys):
    store.videos["k1"].status, store.videos["k1"].publish_at = "uploading", "2031-05-01T16:00:00+00:00"
    yt = FakeYouTube(recent=[("Title 1", "dead")])
    stuck(yt, "dead")
    send(yt, store, cfg)
    v = Store(cfg.library).videos["k1"]
    assert len(yt.inserted) == 1 and v.status == "uploaded" and v.video_id == "vid1"
    assert "https://youtu.be/dead" in capsys.readouterr().out  # named, so it can be deleted in Studio
    assert yt.listed == [youtube.CHECK_PARTS]


def test_a_copy_youtube_got_all_of_is_kept_while_it_processes(cfg, store):
    store.videos["k1"].status = "uploading"
    yt = FakeYouTube(recent=[("Title 1", "whole")])
    stuck(yt, "whole")
    yt.extra["whole"]["fileDetails"] = {"fileSize": str(len(b"video"))}
    send(yt, store, cfg)
    assert not yt.inserted and store.videos["k1"].video_id == "whole"


def test_a_stop_just_now_waits_rather_than_guess(cfg, store, monkeypatch):
    store.videos["k1"].status = "uploading"
    store.put(store.videos["k1"])
    yt = FakeYouTube(recent=[("Title 1", "new")])
    stuck(yt, "new", made=0.1)
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert [b["snippet"]["title"] for b in yt.inserted] == ["Title 2"]  # k1 neither sent again nor taken
    assert Store(cfg.library).videos["k1"].status == "uploading" and yt.thumbs == ["vid1"]


@pytest.mark.parametrize(
    "status, details, state",
    [
        ({"uploadStatus": "failed", "failureReason": "uploadAborted"}, {}, "redo"),
        ({"uploadStatus": "deleted"}, {}, "redo"),
        ({"uploadStatus": "uploaded"}, {"processingStatus": "failed", "processingFailureReason": "uploadFailed"}, "redo"),
        ({"uploadStatus": "uploaded"}, {"processingStatus": "terminated"}, "redo"),
        ({"uploadStatus": "rejected", "rejectionReason": "duplicate"}, {}, "refused"),
        ({"uploadStatus": "failed", "failureReason": "codec"}, {}, "refused"),
        ({"uploadStatus": "uploaded"}, {"processingStatus": "failed", "processingFailureReason": "transcodeFailed"}, "refused"),
        ({"uploadStatus": "processed"}, {"processingStatus": "succeeded"}, "done"),
        ({"uploadStatus": "uploaded"}, {"processingStatus": "succeeded"}, "done"),
    ],
)
def test_what_youtube_says_about_a_copy(status, details, state):
    assert youtube.received({"status": status, "processingDetails": details}, 5) == state


def test_a_refused_copy_is_kept_not_sent_again(cfg, store, capsys):
    store.videos["k1"].status = "uploading"
    yt = FakeYouTube(recent=[("Title 1", "no")])
    yt.remote["no"] = {"privacyStatus": "private", "uploadStatus": "rejected", "rejectionReason": "duplicate"}
    send(yt, store, cfg)
    assert not yt.inserted and store.videos["k1"].video_id == "no" and "duplicate" in capsys.readouterr().out


def test_sync_puts_back_in_line_a_video_taken_from_a_copy_that_never_finished(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch)
    # Taken as uploaded by an older ghost, from a copy left by an upload that stopped.
    stuck(yt, "dead")
    k2 = store.videos["k2"]
    k2.video_id, k2.publish_at, k2.thumbnail_set = "dead", "2031-05-01T16:00:00+00:00", True
    store.put(k2)
    cli.do_sync(cfg, store, reschedule=False, dry_run=True, browser=True)
    assert Store(cfg.library).videos["k2"].video_id == "dead"  # a dry run saves nothing
    cli.do_sync(cfg, store, reschedule=False, dry_run=False, browser=True)
    saved = Store(cfg.library).videos["k2"]
    assert (saved.status, saved.video_id, saved.publish_at, saved.thumbnail_set) == ("ready", "", "", False)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    again = Store(cfg.library).videos["k2"]
    assert len(yt.inserted) == 3 and again.video_id == "vid3" and again.thumbnail_set
    assert again.publish_at > Store(cfg.library).videos["k1"].publish_at


def test_one_stuck_short_holds_up_no_other_thumbnail(cfg, store):
    (cfg.library / "3.mp4").write_bytes(b"video")
    (cfg.library / "3.jpg").write_bytes(b"thumb")
    store.put(Video("k3", "long", "Full", "d", ["t"], "3.mp4", "3.jpg", "f"))
    yt = FakeYouTube()
    stuck(yt, "dead")
    stuck(yt, "slow", made=0.1)
    yt.remote["ok"] = {"privacyStatus": "private", "uploadStatus": "processed"}
    for key, vid in [("k1", "dead"), ("k2", "slow"), ("k3", "full")]:
        store.videos[key].status, store.videos[key].video_id = "uploaded", vid
    naps = []
    done = youtube.set_thumbnails(yt, store, list(store.videos.values()), wait=30, sleep=naps.append)
    assert [v.key for v in done] == ["k3"] and yt.thumbs == ["full"]  # the dead one is skipped at once
    assert sum(naps) == 30 and not store.videos["k2"].thumbnail_set
    yt.extra["slow"]["processingDetails"]["processingStatus"] = "succeeded"
    assert youtube.set_thumbnail(yt, store, store.videos["k2"]) and yt.thumbs == ["full", "slow"]


def test_dropped_connection_is_retried(cfg, store):
    send(FakeYouTube(insert=[ConnectionError(), http_error(503, "x"), {"id": "ok"}]), store, cfg)
    assert store.videos["k1"].video_id == "ok"


def test_quota_error_leaves_the_video_ready(cfg, store):
    with pytest.raises(GhostError, match="quota"):
        send(FakeYouTube(insert=[http_error(403, "quotaExceeded")]), store, cfg, when=datetime.now(UTC))
    v = Store(cfg.library).videos["k1"]
    assert v.status == "ready" and not v.publish_at


def test_sample_videos_cannot_be_uploaded(cfg, store):
    store.videos["k1"].sample = True
    with pytest.raises(GhostError, match="sample"):
        send(FakeYouTube(), store, cfg)


def test_thumbnail_waits_for_processing(cfg, store):
    yt = FakeYouTube(processing="processing")
    yt.remote["v"] = {"privacyStatus": "private", "uploadStatus": "uploaded"}
    yt.extra["v"] = {"fileDetails": {"fileSize": "5"}}
    store.videos["k1"].video_id = "v"
    assert not youtube.set_thumbnail(yt, store, store.videos["k1"], wait=30, sleep=lambda s: None)
    assert not yt.thumbs


def test_slots_follow_local_time_across_daylight_saving():
    now = datetime(2027, 3, 13, 18, 0, tzinfo=UTC)  # clocks change on March 14
    first = next_free(["12:00"], "America/New_York", set(), now)
    assert first == datetime(2027, 3, 14, 16, 0, tzinfo=UTC)
    assert next_free(["12:00"], "America/New_York", {first}, now) == datetime(2027, 3, 15, 16, 0, tzinfo=UTC)
    assert next_free(["Sat 11:00"], "America/New_York", set(), now) == datetime(2027, 3, 20, 15, 0, tzinfo=UTC)


@pytest.mark.parametrize("slot", ["noon", "Someday 11:00", "25:00"])
def test_bad_slots(slot):
    with pytest.raises(GhostError, match="should look like"):
        next_free([slot], "America/New_York", set(), datetime.now(UTC))


def test_login_file_checks(tmp_path):
    f = tmp_path / "client_secret.json"
    with pytest.raises(GhostError, match="not found"):
        youtube.check_client_file(f)
    f.write_text('{"web": {}}')
    with pytest.raises(GhostError, match="Desktop app"):
        youtube.check_client_file(f)


def test_token_is_private(tmp_path):
    youtube._write_private(tmp_path / "s" / "token.json", "{}")
    assert stat.S_IMODE((tmp_path / "s" / "token.json").stat().st_mode) == 0o600


@pytest.mark.parametrize(
    "path", ["secrets/client_secret.json", "secrets/token.json", "client_secret_123.apps.googleusercontent.com.json", "token.json"]
)
def test_git_ignores_login_files(path):
    root = Path(__file__).parents[1]
    assert subprocess.run(["git", "check-ignore", "-q", path], cwd=root).returncode == 0


def test_requests_are_valid_for_the_real_google_client(cfg, store):
    """Runs the real client library against canned responses, so wrong names or fields fail."""
    from googleapiclient.discovery import build
    from googleapiclient.http import HttpMockSequence

    channel = {"items": [{"snippet": {"customUrl": "@ghostcontroller"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]}
    http = HttpMockSequence(
        [
            ({"status": "200"}, json.dumps(channel)),
            ({"status": "200"}, '{"items": []}'),
            ({"status": "200", "location": "https://upload.example/1"}, ""),
            ({"status": "200"}, '{"id": "real1"}'),
            ({"status": "200"}, '{"items": [{"id": "real1", "processingDetails": {"processingStatus": "succeeded"}}]}'),
            ({"status": "200"}, "{}"),
        ]
    )
    yt = build("youtube", "v3", http=http, static_discovery=True)
    playlist = youtube.check_channel(yt, cfg.handle)
    v = store.videos["k1"]
    v.status = "uploading"
    youtube.upload(yt, store, cfg, v, playlist, lambda: datetime(2027, 1, 2, 17, tzinfo=UTC))
    assert v.video_id == "real1" and youtube.set_thumbnail(yt, store, v)
    uri, method, sent, _ = http.request_sequence[2]
    sent = json.loads(sent)
    assert method == "POST" and "uploadType=resumable" in uri and "part=snippet%2Cstatus" in uri
    assert sent["status"]["publishAt"] == "2027-01-02T17:00:00Z" and sent["status"]["privacyStatus"] == "private"


def test_shorts_only_leaves_full_videos_waiting(cfg, store, monkeypatch):
    (cfg.library / "3.mp4").write_bytes(b"video")
    (cfg.library / "3.jpg").write_bytes(b"thumb")
    store.put(Video("k3", "long", "Full", "d", ["t"], "3.mp4", "3.jpg", "f"))
    yt = FakeYouTube()
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    cli.do_upload(cfg, store, private=False, limit=10, dry_run=False, shorts_only=True)
    assert [b["snippet"]["title"] for b in yt.inserted] == ["Title 1", "Title 2"]
    assert store.videos["k3"].status == "ready"


def test_no_browser_stops_instead_of_signing_in(cfg, monkeypatch):
    cfg.client_secret.parent.mkdir(parents=True, exist_ok=True)
    cfg.client_secret.write_text(json.dumps({"installed": {}}))
    with pytest.raises(GhostError, match="ghost auth"):
        youtube.connect(cfg, browser=False)


def test_new_shorts_never_jump_ahead_of_scheduled_ones(cfg, store, monkeypatch):
    # k1 is already out late in the day; adding an earlier daily slot must not put k2 before it.
    store.videos["k1"].status, store.videos["k1"].publish_at = "uploaded", "2030-01-01T23:00:00+00:00"
    store.put(store.videos["k1"])
    cfg.short_times = ["09:00", "18:00"]
    yt = FakeYouTube()
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert yt.inserted[0]["status"]["publishAt"] > "2030-01-01T23:00:00Z"


def upload_two(cfg, store, monkeypatch, times=("12:00",)):
    cfg.short_times = list(times)
    yt = FakeYouTube()
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    return yt


def test_sync_reads_times_changed_in_studio(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch)
    yt.remote["vid1"]["publishAt"] = "2031-05-01T16:00:00Z"
    del yt.remote["vid2"]["publishAt"]  # taken off the schedule in Studio
    cli.do_sync(cfg, store, reschedule=False, dry_run=True, browser=True)
    assert Store(cfg.library).videos["k2"].publish_at  # a dry run saves nothing
    cli.do_sync(cfg, store, reschedule=False, dry_run=False, browser=True)
    saved = Store(cfg.library).videos
    assert saved["k1"].publish_at == "2031-05-01T16:00:00+00:00" and saved["k2"].publish_at == ""


def test_upload_places_new_videos_after_times_changed_in_studio(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch)
    yt.remote["vid2"]["publishAt"] = "2031-05-01T16:00:00Z"
    (cfg.library / "3.mp4").write_bytes(b"video")
    (cfg.library / "3.jpg").write_bytes(b"thumb")
    store.put(Video("k3", "short", "Title 3", "d", ["t"], "3.mp4", "3.jpg", "f"))
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert yt.inserted[-1]["status"]["publishAt"] > "2031-05-01T16:00:00Z"


def test_reschedule_moves_scheduled_videos_onto_the_new_times(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch, times=("12:00",))
    first, second = (datetime.fromisoformat(yt.remote[i]["publishAt"]) for i in ("vid1", "vid2"))
    cfg.short_times = ["12:00", "13:00"]
    cli.do_sync(cfg, store, reschedule=True, dry_run=True, browser=True)
    assert not yt.updated
    cli.do_sync(cfg, store, reschedule=True, dry_run=False, browser=True)
    moved = datetime.fromisoformat(Store(cfg.library).videos["k2"].publish_at)
    assert moved < second and moved > first
    # Only k2 changed, and everything else about its status was sent back as it was.
    assert [b["id"] for b in yt.updated] == ["vid2"]
    sent = yt.updated[0]["status"]
    assert sent["privacyStatus"] == "private" and sent["selfDeclaredMadeForKids"] is False
    assert sent["containsSyntheticMedia"] is False and datetime.fromisoformat(sent["publishAt"]) == moved
    cli.do_sync(cfg, store, reschedule=True, dry_run=False, browser=True)
    assert len(yt.updated) == 1


def test_reschedule_leaves_public_and_unscheduled_videos_alone(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch, times=("12:00",))
    yt.remote["vid1"]["privacyStatus"] = "public"
    del yt.remote["vid2"]["publishAt"]
    cfg.short_times = ["09:00", "12:00", "13:00"]
    cli.do_sync(cfg, store, reschedule=True, dry_run=False, browser=True)
    assert not yt.updated


def interrupted(cfg, store, when="2031-05-01T16:00:00+00:00"):
    """A third Short whose upload was stopped partway, after its time was picked."""
    (cfg.library / "3.mp4").write_bytes(b"video")
    (cfg.library / "3.jpg").write_bytes(b"thumb")
    v = Video("k3", "short", "Title 3", "d", ["t"], "3.mp4", "3.jpg", "f", status="uploading", publish_at=when)
    store.put(v)
    return v


def test_reschedule_ignores_the_time_of_an_upload_that_stopped_partway(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch)
    interrupted(cfg, store)
    cli.do_sync(cfg, store, reschedule=True, dry_run=True, browser=True)
    assert not yt.updated and Store(cfg.library).videos["k3"].publish_at  # a dry run saves nothing
    cli.do_sync(cfg, store, reschedule=True, dry_run=False, browser=True)
    assert not yt.updated  # nothing pushed after the stale time
    saved = Store(cfg.library).videos["k3"]
    assert saved.status == "uploading" and saved.publish_at == ""


def test_reschedule_takes_in_an_interrupted_upload_youtube_has(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch)
    second = datetime.fromisoformat(yt.remote["vid2"]["publishAt"])
    interrupted(cfg, store)
    yt.remote["vid9"] = {"privacyStatus": "private", "publishAt": "2031-05-01T16:00:00Z", "uploadStatus": "processed"}
    yt.recent = [("Title 3", "vid9")]
    cli.do_sync(cfg, store, reschedule=True, dry_run=False, browser=True)
    assert [b["id"] for b in yt.updated] == ["vid9"]  # moved up behind k2; k1 and k2 stay put
    saved = Store(cfg.library).videos["k3"]
    assert saved.status == "uploaded" and saved.video_id == "vid9"
    assert second < datetime.fromisoformat(saved.publish_at) < datetime(2031, 1, 1, tzinfo=UTC)


def test_upload_ignores_the_time_of_an_upload_that_stopped_partway(cfg, store, monkeypatch):
    store.videos["k2"].status, store.videos["k2"].publish_at = "uploading", "2031-05-01T16:00:00+00:00"
    store.put(store.videos["k2"])
    yt = FakeYouTube()
    monkeypatch.setattr(youtube, "connect", lambda c, browser=True, edit=False: yt)
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    times = [b["status"]["publishAt"] for b in yt.inserted]
    assert len(times) == 2 and all(t < "2031" for t in times)


def test_a_video_deleted_before_going_public_is_uploaded_again_in_its_time(cfg, store, monkeypatch):
    yt = upload_two(cfg, store, monkeypatch)
    second = yt.remote.pop("vid2")["publishAt"]  # deleted in Studio, such as a copy that never finished
    (cfg.library / "3.mp4").write_bytes(b"video")
    (cfg.library / "3.jpg").write_bytes(b"thumb")
    store.put(Video("k3", "short", "Title 3", "d", ["t"], "3.mp4", "3.jpg", "f"))
    cli.do_upload(cfg, store, private=False, limit=None, dry_run=False)
    assert [b["snippet"]["title"] for b in yt.inserted[2:]] == ["Title 2", "Title 3"]
    assert yt.inserted[2]["status"]["publishAt"] == second
    assert Store(cfg.library).videos["k2"].video_id == "vid3"


def test_a_video_gone_after_going_public_is_not_uploaded_again(cfg, store, monkeypatch, capsys):
    yt = upload_two(cfg, store, monkeypatch)
    yt.remote.pop("vid2")
    store.videos["k2"].publish_at = "2020-01-01T17:00:00+00:00"
    store.put(store.videos["k2"])
    cli.do_sync(cfg, store, reschedule=False, dry_run=False, browser=True)
    saved = Store(cfg.library).videos["k2"]
    assert saved.status == "uploaded" and saved.video_id == "vid2" and saved.publish_at == ""
    assert "won't be uploaded again" in capsys.readouterr().out


def test_reschedule_asks_for_permission_to_change_videos(cfg, monkeypatch):
    cfg.client_secret.parent.mkdir(parents=True, exist_ok=True)
    cfg.client_secret.write_text(json.dumps({"installed": {}}))
    token = {"token": "t", "refresh_token": "r", "client_id": "c", "client_secret": "s", "scopes": youtube.SCOPES,
             "expiry": "2999-01-01T00:00:00Z"}
    cfg.token.write_text(json.dumps(token))
    youtube.connect(cfg, browser=False)  # enough for uploading
    with pytest.raises(GhostError, match="ghost auth"):
        youtube.connect(cfg, browser=False, edit=True)


def test_sync_requests_are_valid_for_the_real_google_client(cfg):
    from googleapiclient.discovery import build
    from googleapiclient.http import HttpMockSequence

    status = {"privacyStatus": "private", "publishAt": "2027-01-02T17:00:00Z", "uploadStatus": "processed",
              "selfDeclaredMadeForKids": False, "madeForKids": False, "embeddable": True}
    http = HttpMockSequence(
        [({"status": "200"}, json.dumps({"items": [{"id": "a", "status": status, "snippet": {}}]})), ({"status": "200"}, "{}")]
    )
    yt = build("youtube", "v3", http=http, static_discovery=True)
    found = youtube.fetch(yt, ["a", "b"])
    assert youtube.published_at(found["a"]) == datetime(2027, 1, 2, 17, tzinfo=UTC) and "b" not in found
    youtube.set_publish_time(yt, cfg, found["a"], datetime(2027, 1, 3, 20, tzinfo=UTC))
    uri, method, sent, _ = http.request_sequence[1]
    assert "id=a%2Cb" in http.request_sequence[0][0] and method == "PUT" and "part=status" in uri
    sent = json.loads(sent)
    assert sent == {"id": "a", "status": {"privacyStatus": "private", "embeddable": True, "selfDeclaredMadeForKids": False,
                                          "publishAt": "2027-01-03T20:00:00Z"}}


def test_a_full_video_gets_longer_to_process_before_it_counts_as_stuck():
    item = {"status": {"uploadStatus": "uploaded"}, "snippet": {"publishedAt": hours_ago(3)}}
    assert youtube.received(item, 5, "short") == "redo" and youtube.received(item, 5, "long") == "waiting"
