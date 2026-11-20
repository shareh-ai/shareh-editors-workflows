import pytest

from pipeline.comments import main, normalize_comments, parse_timecode, validate_comments
from pipeline.job import create_job, read_json, write_json


def comment(**changes):
    base = {"id": "c1", "time_s": 134.0, "end_s": None, "text": "add lower third", "author": "Lead",
            "replies": [], "has_drawing": False, "done": False}
    return {**base, **changes}


@pytest.mark.parametrize("text, fps, seconds", [
    ("00:02:14:00", 25, 134.0),
    ("00:02:14:12", 24, 134.5),
    ("00:02:14;15", 30, 134.5),
    ("00:02:14.500", 25, 134.5),
    ("02:14", 25, 134.0),
    ("1:02:14", 25, 3734.0),
    ("134.5", 25, 134.5),
    (" 134 ", 25, 134.0),
])
def test_parse_timecode(text, fps, seconds):
    assert parse_timecode(text, fps) == pytest.approx(seconds)


@pytest.mark.parametrize("text", ["", "soon", "00:61:00", "00:00:10:30", "-5", "1:2:3:4:5"])
def test_parse_timecode_rejects_nonsense(text):
    with pytest.raises(ValueError):
        parse_timecode(text, 25)


def test_valid_comments_have_no_errors():
    assert validate_comments([comment(), comment(id="c2", time_s=10.0, end_s=12.0)], 600.0) == []


def test_comment_past_the_end_of_the_video_is_reported():
    assert validate_comments([comment(time_s=700.0)], 600.0) == [
        "comment c1: is at 700.0s, the video ends at 600.0s"]


def test_empty_text_duplicate_id_and_bad_range_are_reported():
    errors = validate_comments([comment(text="  "), comment(end_s=100.0)], 600.0)
    assert "comment c1: has no text" in errors
    assert "comment c1: id used more than once" in errors
    assert "comment c1: ends at 100.0s before it starts at 134.0s" in errors


@pytest.mark.parametrize("bad", [None, {"c1": {}}, ["c1"], [None], [comment(time_s="2:14")],
                                 [comment(replies="ok")], [comment(id=7)], [{"id": "c1"}],
                                 [comment(time_s=float("nan"))], [comment(has_drawing="yes")]])
def test_malformed_comments_are_reported_not_raised(bad):
    errors = validate_comments(bad, 600.0)
    assert errors and all(isinstance(e, str) for e in errors)


def test_duration_may_be_unknown():
    assert validate_comments([comment(time_s=99999.0)], None) == []


def test_normalize_sorts_by_time_and_keeps_arabic():
    out = normalize_comments([comment(id="b", time_s=20.0, text="قص هنا"), comment(id="a", time_s=5.0)])
    assert [c["id"] for c in out] == ["a", "b"]
    assert out[1]["text"] == "قص هنا"


def test_main_check_passes_and_rewrites_sorted(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    write_json(job.comments, [comment(id="b", time_s=20.0), comment(id="a", time_s=5.0)])
    assert main(["check", str(job.root)]) == 0
    assert [c["id"] for c in read_json(job.comments)] == ["a", "b"]
    assert "2 comments" in capsys.readouterr().out


def test_main_check_lists_every_problem_and_fails(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    write_json(job.comments, [comment(text="")])
    assert main(["check", str(job.root)]) == 1
    assert "comment c1: has no text" in capsys.readouterr().out


def test_main_check_explains_a_missing_or_empty_file(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    assert main(["check", str(job.root)]) == 1
    assert "comments.json" in capsys.readouterr().out
    write_json(job.comments, [])
    assert main(["check", str(job.root)]) == 1
    assert "no comments" in capsys.readouterr().out
