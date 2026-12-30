import json
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from googleapiclient.errors import HttpError

from ghostcontroller import cli, youtube
from ghostcontroller.config import GhostError
from ghostcontroller.store import Store, Video

UTC = timezone.utc
TODAY = date(2027, 1, 10)


class Call:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result


class FakeAnalytics:
    def __init__(self, rows=(), errors=()):
        self.rows, self.errors, self.queries = list(rows), list(errors), []

    def reports(self):
        def query(**k):
            self.queries.append(k)
            if self.errors:
                raise self.errors.pop(0)
            names = ["video", *k["metrics"].split(",")]
            wanted = k["filters"].removeprefix("video==").split(",")
            rows = [[r["video"], *(r[n] for n in names[1:])] for r in self.rows if r["video"] in wanted]
            return Call({"columnHeaders": [{"name": n} for n in names], "rows": rows})

        return SimpleNamespace(query=query)


class StatsYouTube:
    """A channel whose videos have view counts."""

    def __init__(self, remote):
        self.remote = remote

    def channels(self):
        item = {"snippet": {"customUrl": "@ghostcontroller", "title": "x"}, "contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}
        return SimpleNamespace(list=lambda **k: Call({"items": [item]}))

    def videos(self):
        def list_(**k):
            assert "statistics" in k["part"]
            ids = k["id"].split(",")
            return Call({"items": [{"id": i, **self.remote[i]} for i in ids if i in self.remote]})

        return SimpleNamespace(list=list_)


def http_error(status, reason, message="no"):
    content = json.dumps({"error": {"message": message, "errors": [{"reason": reason}]}}).encode()
    return HttpError(SimpleNamespace(status=status, reason=reason), content)


def public(when, views, likes="1", comments="0"):
    stats = {"viewCount": views, "commentCount": comments}
    if likes is not None:
        stats["likeCount"] = likes
    return {"status": {"privacyStatus": "public"}, "snippet": {"publishedAt": when}, "statistics": stats}


@pytest.fixture
def channel(cfg, monkeypatch):
    store = Store(cfg.library)
    for n, kind in ((1, "short"), (2, "short"), (3, "long"), (4, "short"), (5, "short")):
        store.put(Video(f"k{n}", kind, f"Title {n}", "d", [], f"{n}.mp4", f"{n}.jpg", "f", status="uploaded", video_id=f"v{n}"))
    store.put(Video("k6", "short", "Not sent", "d", [], "6.mp4", "6.jpg", "f"))
    yt = StatsYouTube(
        {
            "v1": public("2027-01-04T17:00:00Z", "1200", "40", "3"),
            "v2": public("2027-01-05T17:00:00Z", "300", None),
            "v3": public("2027-01-09T16:00:00Z", "50"),
            "v4": {"status": {"privacyStatus": "private", "publishAt": "2027-01-11T17:00:00Z"}, "snippet": {}, "statistics": {}},
            # v5 was deleted from the channel.
        }
    )
    ya = FakeAnalytics(
        [
            {"video": "v1", "engagedViews": 900, "averageViewDuration": 31.4, "averageViewPercentage": 87.2},
            {"video": "v2", "engagedViews": 120, "averageViewDuration": 75, "averageViewPercentage": 110.6},
        ]
    )
    monkeypatch.setattr(youtube, "connect_analytics", lambda c, browser=True: (yt, ya))
    return SimpleNamespace(store=store, yt=yt, ya=ya)


def test_stats_show_each_public_video_newest_first(cfg, channel, capsys):
    cli.do_stats(cfg, channel.store, None, None, browser=False, today=TODAY)
    out = capsys.readouterr().out
    assert out.index("Title 3") < out.index("Title 2") < out.index("Title 1")
    assert "Title 4" not in out and "Title 5" not in out and "Not sent" not in out
    assert "1,200 views, 40 likes, 3 comments" in out
    assert "Average watched: 0:31 (87%), 900 engaged views" in out
    assert "Average watched: 1:15 (111%)" in out
    assert "300 views, hidden likes" in out  # the like count is hidden on that video
    assert "Full video, public since Sat Jan 09 2027  https://youtu.be/v3" in out
    assert "Watch numbers: not in Analytics yet" in out  # v3 is too new
    assert "Total for 3 videos: 1,550 views, 41 likes, 3 comments" in out
    assert "Not shown: 1 video not public yet, 1 no longer on the channel." in out


def test_stats_ask_analytics_for_the_whole_time_the_videos_were_public(cfg, channel):
    cli.do_stats(cfg, channel.store, None, None, browser=False, today=TODAY)
    (q,) = channel.ya.queries
    assert q["ids"] == "channel==MINE" and q["dimensions"] == "video"
    assert q["startDate"] == "2027-01-04" and q["endDate"] == "2027-01-10"
    assert q["filters"] == "video==v3,v2,v1"
    assert q["metrics"] == "engagedViews,averageViewDuration,averageViewPercentage"


def test_stats_limit_and_since(cfg, channel, capsys):
    cli.do_stats(cfg, channel.store, 1, None, browser=False, today=TODAY)
    out = capsys.readouterr().out
    assert "Title 3" in out and "Title 2" not in out and "Total for 1 video:" in out
    cli.do_stats(cfg, channel.store, None, date(2027, 1, 5), browser=False, today=TODAY)
    out = capsys.readouterr().out
    assert "Title 2" in out and "Title 1" not in out


def test_stats_with_nothing_uploaded(cfg, monkeypatch, capsys):
    monkeypatch.setattr(youtube, "connect_analytics", lambda c, browser=True: pytest.fail("signed in for nothing"))
    cli.do_stats(cfg, Store(cfg.library), None, None, browser=False)
    assert "No videos are on YouTube yet." in capsys.readouterr().out


def test_stats_before_any_video_is_public(cfg, channel, capsys):
    for v in ("v1", "v2", "v3"):
        channel.yt.remote[v]["status"]["privacyStatus"] = "private"
    cli.do_stats(cfg, channel.store, None, None, browser=False, today=TODAY)
    out = capsys.readouterr().out
    assert "No videos match." in out and "4 videos not public yet" in out and not channel.ya.queries


def test_stats_go_on_without_engaged_views_if_analytics_refuses_them(cfg, channel, capsys):
    channel.ya.errors.append(http_error(400, "badRequest", "Unknown identifier (engagedViews) given in field parameters.metrics."))
    cli.do_stats(cfg, channel.store, None, None, browser=False, today=TODAY)
    assert channel.ya.queries[1]["metrics"] == "averageViewDuration,averageViewPercentage"
    out = capsys.readouterr().out
    assert "Average watched: 0:31 (87%)\n" in out and "engaged" not in out


def test_analytics_api_turned_off_says_how_to_fix_it(cfg, channel):
    message = "YouTube Analytics API has not been used in project 123 before or it is disabled."
    channel.ya.errors.append(http_error(403, "accessNotConfigured", message))
    with pytest.raises(GhostError, match="YouTube Analytics API is not turned on"):
        cli.do_stats(cfg, channel.store, None, None, browser=False, today=TODAY)


def test_stats_ask_for_the_analytics_permission(cfg):
    cfg.client_secret.parent.mkdir(parents=True, exist_ok=True)
    cfg.client_secret.write_text(json.dumps({"installed": {}}))
    token = {"token": "t", "refresh_token": "r", "client_id": "c", "client_secret": "s", "scopes": youtube.SCOPES,
             "expiry": "2999-01-01T00:00:00Z"}
    cfg.token.write_text(json.dumps(token))
    with pytest.raises(GhostError, match="ghost auth"):
        youtube.connect_analytics(cfg, browser=False)
    token["scopes"] = [*youtube.SCOPES, youtube.ANALYTICS_SCOPE]
    cfg.token.write_text(json.dumps(token))
    yt, ya = youtube.connect_analytics(cfg, browser=False)
    assert hasattr(ya, "reports")
    youtube.connect(cfg, browser=False)  # uploads still work with the wider sign-in


def test_stats_requests_are_valid_for_the_real_google_client():
    """Runs the real client library against a canned response, so wrong names or fields fail."""
    from googleapiclient.discovery import build
    from googleapiclient.http import HttpMockSequence

    response = {
        "columnHeaders": [{"name": n} for n in ("video", *youtube.WATCH_METRICS)],
        "rows": [["a", 10, 30, 75.5]],
    }
    http = HttpMockSequence([({"status": "200"}, json.dumps(response))])
    ya = build("youtubeAnalytics", "v2", http=http, static_discovery=True)
    found = youtube.watch_numbers(ya, ["a", "b"], date(2027, 1, 1), date(2027, 1, 10))
    assert found == {"a": {"engagedViews": 10, "averageViewDuration": 30, "averageViewPercentage": 75.5}}
    uri = http.request_sequence[0][0]
    assert uri.startswith("https://youtubeanalytics.googleapis.com/v2/reports?")
    for part in ("ids=channel%3D%3DMINE", "startDate=2027-01-01", "endDate=2027-01-10", "filters=video%3D%3Da%2Cb", "dimensions=video"):
        assert part in uri
