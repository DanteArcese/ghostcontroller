import json

import pytest

from ghostcontroller import games, report
from ghostcontroller.config import GhostError


def test_reads_a_season(write_season):
    s = report.load(write_season(final=True))
    assert s.key == "football_gm/run/season-01"
    assert s.final and s.events[0].media.focus == (0, 0, 0.5, 0.5)


def test_lists_every_problem_at_once(write_season):
    path = write_season(events=[{"type": "trade"}, {"type": "x", "headline": "Y", "importance": 99, "media": "gone.png"}])
    with pytest.raises(GhostError) as e:
        report.load(path)
    for part in ("event 1: headline is missing", "event 2: importance", "gone.png"):
        assert part in str(e.value)


@pytest.mark.parametrize("name", ["../../../secrets/token.png", "/etc/hostname.png"])
def test_media_cannot_leave_the_report_folder(write_season, name):
    with pytest.raises(GhostError, match="inside the report's folder"):
        report.load(write_season(events=[{"type": "a", "headline": "b", "media": name}]))


def test_series_id_cannot_be_a_path(write_season):
    path = write_season()
    raw = json.loads(path.read_text())
    raw["series"]["id"] = "../../x"
    path.write_text(json.dumps(raw))
    with pytest.raises(GhostError, match="series.id"):
        report.load(path)


def test_one_bad_report_does_not_hide_the_others(write_season, tmp_path):
    write_season(1)
    write_season(2).write_text("{oops")
    seasons, errors = report.find([tmp_path / "inbox"])
    assert [s.number for s in seasons] == [1] and len(errors) == 1


def test_football_checks_its_own_fields(write_season):
    s = report.load(write_season(playoffs="nearly"))
    assert "result.playoffs" in games.get("football_gm").problems(s)[0]


@pytest.mark.parametrize(
    ("playoffs", "title"),
    [
        ("champion", "AI Went 8-9 and Won the Championship | Football GM Season 1"),
        ("missed", "AI Went 8-9 and Missed the Playoffs | Football GM Season 1"),
        ("round_1", "AI Went 8-9, Then Lost in Round 1 | Football GM Season 1"),
        ("final", "AI Went 8-9, Then Lost in the Final | Football GM Season 1"),
    ],
)
def test_short_titles(write_season, playoffs, title):
    s = report.load(write_season(playoffs=playoffs))
    assert games.get("football_gm").short_title(s) == title


def test_unknown_game():
    with pytest.raises(GhostError, match="No game module"):
        games.get("checkers")
