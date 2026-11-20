from pathlib import Path

import pytest

from pipeline.config import load_config
from pipeline.style import parse_loudness, parse_scene_times, shot_stats

SHOWINFO = """
[Parsed_showinfo_1 @ 000001] n:   0 pts:  96096 pts_time:4.004   duration:1001 fmt:yuv420p
[Parsed_showinfo_1 @ 000001] n:   1 pts: 300300 pts_time:12.5125 duration:1001 fmt:yuv420p
frame=    2 fps=0.0 q=-0.0 size=N/A time=00:00:30.03
[Parsed_showinfo_1 @ 000001] n:   2 pts: 600600 pts_time:25 duration:1001
"""

EBUR = """
[Parsed_ebur128_0 @ 0000] t: 29.9  TARGET:-23 LUFS    M: -18.2 S: -17.9     I: -17.5 LUFS       LRA:   4.1 LU
[Parsed_ebur128_0 @ 0000] Summary:

  Integrated loudness:
    I:         -16.8 LUFS
    Threshold: -27.0 LUFS

  Loudness range:
    LRA:         5.3 LU
"""


def test_scene_times_are_read_from_ffmpegs_output():
    assert parse_scene_times(SHOWINFO) == [4.004, 12.5125, 25.0]


def test_loudness_is_the_summary_value_not_a_running_one():
    assert parse_loudness(EBUR) == {"integrated_lufs": -16.8, "range_lu": 5.3}


def test_loudness_missing_is_none():
    assert parse_loudness("no audio here") == {"integrated_lufs": None, "range_lu": None}


def test_shot_stats_count_the_shots_between_changes():
    stats = shot_stats([4.0, 12.0, 25.0], duration_s=30.0)
    assert stats == {"shots": 4, "average_shot_s": 7.5, "shortest_shot_s": 4.0, "longest_shot_s": 13.0,
                     "changes_per_minute": 6.0}


def test_shot_stats_of_a_video_with_no_changes():
    assert shot_stats([], 30.0) == {"shots": 1, "average_shot_s": 30.0, "shortest_shot_s": 30.0,
                                    "longest_shot_s": 30.0, "changes_per_minute": 0.0}


def test_config_calls_the_working_folder_videos_dir(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"asset_library": "D:/lib", "videos_dir": "D:/videos", "language": "ar"}', encoding="utf-8")
    assert load_config(path).videos_dir == Path("D:/videos")
    path.write_text('{"asset_library": "D:/lib", "jobs_dir": "D:/old name", "language": "ar"}', encoding="utf-8")
    assert load_config(path).videos_dir == Path("D:/old name")
    path.write_text('{"asset_library": "D:/lib", "language": "ar"}', encoding="utf-8")
    with pytest.raises(ValueError, match="videos_dir"):
        load_config(path)


def test_main_creates_the_style_folders_it_writes_into(tmp_path, monkeypatch, capsys):
    from pipeline import style
    reference = tmp_path / "ref one.mp4"
    reference.write_bytes(b"")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(style, "measure", lambda video, frames_dir: {
        "shots": 3, "average_shot_s": 7.5, "integrated_lufs": -16.0, "frames": []})
    assert style.main(["measure", str(reference)]) == 0
    assert (tmp_path / "style" / "measurements" / "ref one.json").is_file()
    assert style.main(["measure", str(tmp_path / "missing.mp4")]) == 1
    assert "cannot find" in capsys.readouterr().out
