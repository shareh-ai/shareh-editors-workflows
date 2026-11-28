import pytest

from pipeline import video
from pipeline.job import read_json, write_json
from pipeline.video import (create_video, finish_round, latest_timeline, open_video, raw_files,
                            scan_assets, start_round, status)


@pytest.fixture
def vid(tmp_path):
    return create_video(tmp_path / "my videos", "فيزياء 07")


def test_create_video_makes_the_folders_and_a_notes_file_to_fill(vid):
    assert sorted(p.name for p in vid.iterdir()) == [
        ".work", "1-raw", "2-assets", "3-notes.md", "4-comments", "5-final", "out"]
    notes = (vid / "3-notes.md").read_text(encoding="utf-8")
    assert "Instructor name" in notes and "Title on screen" in notes


def test_create_video_refuses_an_existing_name(vid):
    with pytest.raises(FileExistsError):
        create_video(vid.parent, "فيزياء 07")


def test_open_video_refuses_a_folder_that_is_not_a_video(tmp_path):
    with pytest.raises(FileNotFoundError, match="not a video folder"):
        open_video(tmp_path)


def test_raw_files_lists_videos_in_name_order_and_ignores_the_rest(vid):
    for name in ("cam B.MP4", "cam A.mov", "notes.txt", "sound.wav"):
        (vid / "1-raw" / name).write_bytes(b"")
    assert [p.name for p in raw_files(vid)] == ["cam A.mov", "cam B.MP4"]


def test_status_walks_through_the_stages(vid):
    assert status(vid)["stage"] == "waiting for raw footage"
    (vid / "1-raw" / "cam A.mp4").write_bytes(b"")
    assert status(vid)["stage"] == "ready for the first cut"
    (vid / "out" / "first-cut.xml").write_text("<xmeml/>", encoding="utf-8")
    assert status(vid)["stage"] == "first cut done, waiting for comments"
    (vid / "out" / "round-1.xml").write_text("<xmeml/>", encoding="utf-8")
    assert status(vid) == {"name": "فيزياء 07", "stage": "round 1 done", "raw": ["cam A.mp4"],
                           "rounds": 1, "latest": "round-1.xml", "final": []}
    (vid / "5-final" / "final.mp4").write_bytes(b"")
    assert status(vid)["stage"] == "final render in place" and status(vid)["final"] == ["final.mp4"]


def test_latest_timeline_is_the_highest_round_else_the_first_cut(vid):
    assert latest_timeline(vid) is None
    (vid / "out" / "first-cut.xml").write_text("a", encoding="utf-8")
    assert latest_timeline(vid).name == "first-cut.xml"
    for n in (1, 2, 10):
        (vid / "out" / f"round-{n}.xml").write_text("a", encoding="utf-8")
    assert latest_timeline(vid).name == "round-10.xml"


def test_start_round_needs_a_timeline_and_numbers_rounds(vid):
    with pytest.raises(FileNotFoundError, match="first cut"):
        start_round(vid)
    (vid / "out" / "first-cut.xml").write_text("a", encoding="utf-8")
    job = start_round(vid)
    assert job == vid / ".work" / "round-1" and job.is_dir()
    assert read_json(job / "round.json") == {"round": 1, "based_on": "first-cut.xml"}
    with pytest.raises(FileExistsError, match="round 1 was started"):
        start_round(vid)


def test_finish_round_hands_the_timeline_and_report_to_the_editor(vid):
    (vid / "out" / "first-cut.xml").write_text("a", encoding="utf-8")
    job = start_round(vid)
    (job / "round-1 - Claude.xml").write_text("<xmeml>new</xmeml>", encoding="utf-8")
    (job / "report.md").write_text("# Report", encoding="utf-8")
    assert [p.name for p in finish_round(vid, 1)] == ["round-1.xml", "round-1-report.md"]
    assert (vid / "out" / "round-1.xml").read_text(encoding="utf-8") == "<xmeml>new</xmeml>"
    assert latest_timeline(vid).name == "round-1.xml"
    (job / "reference-review.md").write_text("# Against the reference", encoding="utf-8")
    assert [p.name for p in finish_round(vid, 1)][-1] == "round-1-reference-review.md"
    job2 = start_round(vid)
    assert read_json(job2 / "round.json") == {"round": 2, "based_on": "round-1.xml"}


def test_finish_round_without_a_written_timeline_explains(vid):
    (vid / "out" / "first-cut.xml").write_text("a", encoding="utf-8")
    start_round(vid)
    with pytest.raises(FileNotFoundError, match="has not written its timeline"):
        finish_round(vid, 1)


def test_assets_combine_the_shared_library_and_this_videos_own(vid, tmp_path):
    library = tmp_path / "مكتبة"
    (library / "sfx").mkdir(parents=True)
    (library / "sfx" / "whoosh.wav").write_bytes(b"")
    (vid / "2-assets" / "boards").mkdir()
    (vid / "2-assets" / "boards" / "board 01.png").write_bytes(b"")
    previous = [{"id": "sfx/whoosh.wav", "use_when": "on transitions"}]
    catalog = scan_assets(library, vid, previous)
    own = [a for a in catalog if not a["id"].startswith("house/")]
    assert [(a["id"], a["kind"]) for a in own] == [("sfx/whoosh.wav", "sound"), ("video/boards/board 01.png", "image")]
    assert own[0]["use_when"] == "on transitions"
    assert own[1]["path"] == str(vid / "2-assets" / "boards" / "board 01.png")
    # The house style's own assets come along, each with a note on when to use it.
    house = {a["id"]: a for a in catalog if a["id"].startswith("house/")}
    assert {"house/board/board-plate.png", "house/sfx/whoosh.wav", "house/sfx/pop.wav"} <= set(house)
    assert all(a["use_when"] for a in house.values())


def test_main_new_status_and_list(tmp_path, capsys):
    root = tmp_path / "videos"
    assert video.main(["new", str(root), "physics-07"]) == 0
    assert "1-raw" in capsys.readouterr().out
    assert video.main(["new", str(root), "physics-07"]) == 1
    assert "already exists" in capsys.readouterr().out
    assert video.main(["status", str(root / "physics-07")]) == 0
    assert "waiting for raw footage" in capsys.readouterr().out
    create_video(root, "chem-02")
    assert video.main(["list", str(root)]) == 0
    out = capsys.readouterr().out
    assert "chem-02" in out and "physics-07" in out
    assert video.main(["status", str(tmp_path)]) == 1
