import json
import plistlib
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from test_stats import NOW, channel  # noqa: F401  (channel is a fixture)

from ghostcontroller import cli, daily_stats, youtube
from ghostcontroller.config import GhostError


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(cfg, tmp_path, monkeypatch):
    """The project folder as a clone of a GitHub repo, with work in progress and a saved sign-in in it."""
    empty = tmp_path / "gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))  # no name or email, like a fresh Mac
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("LC_ALL", "C")  # launchd may start the job with no language set
    remote = tmp_path / "github.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
    root = cfg.root
    git(root, "init", "-q", "-b", "main")
    (root / ".gitignore").write_text("secrets/\nlibrary/\ngithub.git/\ngitconfig\n")
    git(root, "add", ".gitignore", "ghost.toml")
    git(root, "-c", "user.name=Dante", "-c", "user.email=d@example.com", "commit", "-q", "-m", "Start")
    git(root, "remote", "add", "origin", str(remote))
    git(root, "push", "-q", "origin", "main")
    (root / "ghost.toml").write_text((root / "ghost.toml").read_text() + "\n# not committed yet\n")
    (root / "secrets").mkdir(exist_ok=True)
    (root / "secrets" / "token.json").write_text('{"refresh_token": "secret"}')
    return SimpleNamespace(root=root, remote=remote, main=git(root, "rev-parse", "main"))


def on_github(repo, path):
    return git(repo.remote, "show", f"stats:{path}")


def test_daily_stats_go_to_their_own_branch_and_nothing_else_changes(cfg, channel, repo, capsys):  # noqa: F811
    channel.store.videos["k1"].title = "Pokémon: the first gym"
    assert daily_stats.run(cfg, channel.store, now=NOW) == 0
    files = git(repo.remote, "ls-tree", "-r", "--name-only", "stats").split("\n")
    assert sorted(files) == ["README.md", "days/2027-01-10.json", "days/2027-01-10.txt", "latest.json", "latest.txt", "status.json"]
    status = json.loads(on_github(repo, "status.json"))
    assert status == {"format": 1, "ok": True, "ran_at": "2027-01-10T15:00:00Z", "day": "2027-01-10", "error": None}
    latest = json.loads(on_github(repo, "latest.json"))
    assert latest == json.loads(on_github(repo, "days/2027-01-10.json"))
    assert [v["title"] for v in latest["videos"]] == ["Title 3", "Title 2", "Pokémon: the first gym"]
    assert "Total for 3 videos: 1,550 views" in on_github(repo, "latest.txt")
    assert "Saved to the stats branch" in capsys.readouterr().out
    # main, the checked-out files and the work in progress are as they were.
    assert git(repo.root, "rev-parse", "HEAD") == git(repo.remote, "rev-parse", "main") == repo.main
    assert git(repo.root, "status", "--porcelain") == "M ghost.toml"
    # The stats branch shares no history with main.
    assert subprocess.run(["git", "-C", str(repo.root), "merge-base", "main", "stats"], capture_output=True).returncode == 1
    assert git(repo.remote, "log", "--format=%an %s", "stats") == "ghost daily-stats Stats for Jan 10 2027"


def test_each_day_adds_to_the_branch(cfg, channel, repo):  # noqa: F811
    daily_stats.run(cfg, channel.store, now=NOW)
    channel.yt.remote["v1"]["statistics"]["viewCount"] = "1500"
    assert daily_stats.run(cfg, channel.store, now=NOW + timedelta(days=1)) == 0
    assert json.loads(on_github(repo, "days/2027-01-10.json"))["videos"][2]["views"] == 1200
    assert json.loads(on_github(repo, "days/2027-01-11.json"))["videos"][2]["views"] == 1500
    assert json.loads(on_github(repo, "latest.json"))["videos"][2]["views"] == 1500
    assert git(repo.remote, "rev-list", "--count", "stats") == "2"


def test_a_failed_run_is_recorded_and_keeps_the_last_numbers(cfg, channel, repo, monkeypatch, capsys):  # noqa: F811
    daily_stats.run(cfg, channel.store, now=NOW)

    def expired(c, browser=True):
        assert not browser  # nobody is there to sign in
        raise GhostError("The YouTube sign-in has expired. Run: ghost auth")

    monkeypatch.setattr(youtube, "connect_analytics", expired)
    assert daily_stats.run(cfg, channel.store, now=NOW + timedelta(days=1)) == 1
    status = json.loads(on_github(repo, "status.json"))
    assert status["ok"] is False and status["day"] == "2027-01-11" and "ghost auth" in status["error"]
    assert json.loads(on_github(repo, "latest.json"))["made_at"] == "2027-01-10T15:00:00Z"
    assert "2027-01-11" not in git(repo.remote, "ls-tree", "-r", "--name-only", "stats")
    assert "ghost auth" in capsys.readouterr().err


def test_a_failed_push_goes_up_with_the_next_run(cfg, channel, repo):  # noqa: F811
    git(repo.root, "remote", "set-url", "origin", str(repo.root / "nowhere.git"))
    assert daily_stats.run(cfg, channel.store, now=NOW) == 1
    git(repo.root, "remote", "set-url", "origin", str(repo.remote))
    assert daily_stats.run(cfg, channel.store, now=NOW + timedelta(days=1)) == 0
    assert git(repo.remote, "rev-list", "--count", "stats") == "2"
    assert "days/2027-01-10.json" in git(repo.remote, "ls-tree", "-r", "--name-only", "stats")


def test_dry_run_saves_nothing(cfg, channel, repo, capsys):  # noqa: F811
    assert daily_stats.run(cfg, channel.store, now=NOW, dry_run=True) == 0
    assert "Title 3" in capsys.readouterr().out
    assert not git(repo.root, "branch", "--list", "stats")


def test_stats_branch_checked_out_stops_the_run(cfg, channel, repo):  # noqa: F811
    git(repo.root, "checkout", "-q", "--orphan", "stats")
    with pytest.raises(GhostError, match="git switch main"):
        daily_stats.run(cfg, channel.store, now=NOW)


def test_stats_json(cfg, channel, tmp_path):  # noqa: F811
    out = tmp_path / "stats.json"
    cli.do_stats(cfg, channel.store, None, None, browser=False, now=NOW, json_file=out)
    data = json.loads(out.read_text())
    assert data["made_at"] == "2027-01-10T15:00:00Z" and data["analytics_through"] == "2027-01-10"
    first, second, third = data["videos"]
    assert first["video_id"] == "v3" and first["kind"] == "long" and first["public_since"] == "2027-01-09T16:00:00Z"
    assert first["engaged_views"] is None and first["average_view_seconds"] is None  # not in Analytics yet
    assert second["likes"] is None  # hidden
    assert third == {
        "video_id": "v1",
        "url": "https://youtu.be/v1",
        "title": "Title 1",
        "kind": "short",
        "series": "k1",
        "public_since": "2027-01-04T17:00:00Z",
        "views": 1200,
        "likes": 40,
        "comments": 3,
        "average_view_seconds": 31.4,
        "average_view_percent": 87.2,
        "engaged_views": 900,
    }
    assert data["totals"] == {"videos": 3, "views": 1550, "likes": 41, "comments": 3}
    assert data["not_public_yet"] == 1 and data["no_longer_on_channel"] == 1


def test_stats_json_with_nothing_uploaded(cfg, tmp_path):
    from ghostcontroller.store import Store

    out = tmp_path / "stats.json"
    cli.do_stats(cfg, Store(cfg.library), None, None, browser=False, now=NOW, json_file=out)
    data = json.loads(out.read_text())
    assert data["videos"] == [] and data["totals"]["videos"] == 0 and data["analytics_through"] is None


def test_launch_agent(cfg, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    calls = []
    monkeypatch.setattr(daily_stats, "_launchctl", lambda *a, check=True: calls.append(a))
    cli.main(["--config", str(cfg.root / "ghost.toml"), "daily-stats", "--install"])
    path = tmp_path / "home" / "Library" / "LaunchAgents" / "com.ghostcontroller.stats.plist"
    job = plistlib.loads(path.read_bytes())
    assert job["StartCalendarInterval"] == {"Hour": 10, "Minute": 0}
    assert job["ProgramArguments"][1:] == ["-m", "ghostcontroller.cli", "--config", str(cfg.root / "ghost.toml"), "daily-stats"]
    assert job["WorkingDirectory"] == str(cfg.root)
    assert "/opt/homebrew/bin" in job["EnvironmentVariables"]["PATH"]
    assert job["StandardOutPath"].endswith("Library/Logs/ghostcontroller-stats.log")
    assert [c[0] for c in calls] == ["bootout", "bootstrap"] and calls[1][-1] == str(path)

    cli.main(["--config", str(cfg.root / "ghost.toml"), "daily-stats", "--install", "--at", "9:30"])
    assert plistlib.loads(path.read_bytes())["StartCalendarInterval"] == {"Hour": 9, "Minute": 30}
    cli.main(["--config", str(cfg.root / "ghost.toml"), "daily-stats", "--remove"])
    assert not path.exists()


def test_launch_agent_time_must_be_a_time():
    with pytest.raises(GhostError, match="like"):
        daily_stats.plist(daily_stats.Path("ghost.toml"), "25:00")
