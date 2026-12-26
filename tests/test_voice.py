import pytest

from ghostcontroller import games, report
from ghostcontroller.voice import Narrator, speakable


@pytest.mark.parametrize(
    "written, said",
    [
        ("It cost $790k, not $1.32M.", "It cost 790 thousand dollars, not 1.32 million dollars."),
        ("under a $200M cap", "under a 200 million dollar cap"),
        ("They went 12-5.", "They went 12 and 5."),
        ("a 12-5 record", "a 12 and 5 record"),
        ("beat Dallas 10-3", "beat Dallas 10 to 3"),
        ("12-4-1", "12, 4 and 1"),
        ("a 36-year-old in 2026-27", "a 36-year-old in 2026-27"),
        ("the #1 QB vs. a WR", "the number 1 quarterback versus a wide receiver"),
    ],
)
def test_text_is_spelled_out_for_the_voice(written, said):
    assert speakable(written, games.get("football_gm").spoken) == said


def test_speech_is_made_once(cfg, monkeypatch):
    first = Narrator(cfg).say("Hello there")
    monkeypatch.setattr(Narrator, "_speak", lambda *a: pytest.fail("made again"))
    assert Narrator(cfg).say("Hello there") == first
    cfg.voice = "am_michael"
    with pytest.raises(pytest.fail.Exception):
        Narrator(cfg).say("Hello there")


def test_result_is_spoken_as_a_record(write_season):
    s = report.load(write_season(wins=14, losses=3, playoffs="champion", summary="A good year."))
    assert games.get("football_gm").result_beat(s).script == "Atlanta finished 14 and 3, won the championship. A good year."
