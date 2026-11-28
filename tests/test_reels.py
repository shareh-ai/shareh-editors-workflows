"""Reels: finished vertical videos, the presenter framed, boards and banners shown whole, captions burned in."""

import json
import subprocess

import numpy as np
import pytest

from pipeline import reels
from pipeline.reels import (ass, caption_lines, crop_left, filter_graph, has_banner, plan_picture, segments, srt,
                            subject_x)


def frame(w=192, h=108, colour=(60, 90, 130)):
    return np.zeros((h, w, 3), np.float32) + np.array(colour, np.float32)


def test_a_yellow_banner_low_in_the_frame_is_seen_and_the_shirt_or_the_sign_is_not():
    banner = frame()
    banner[85:100, 40:140] = (254, 219, 43)
    assert has_banner(banner)
    shirt = frame()
    shirt[60:108, 70:120] = (235, 215, 140)            # the presenter's paler yellow shirt
    assert not has_banner(shirt)
    sign = frame()
    sign[5:30, 20:170] = (254, 219, 43)                # the set's sign, at the top
    assert not has_banner(sign)


def test_moments_are_grouped_into_shots_and_a_flash_is_not_a_shot():
    kinds = ["centre"] * 8 + [None] + ["centre"] * 4 + [None] * 6 + ["wide"] * 5
    assert segments(kinds) == [(0, 13, "centre"), (13, 19, None), (19, 24, "wide")]
    assert segments([None, "centre", "centre", "centre"]) == [(0, 4, "centre")]


def test_the_crop_centres_the_presenter_and_stays_inside_the_frame():
    assert crop_left(0.5, 1280, 720) == 438            # a 405 px wide crop of a 1280 px frame
    assert crop_left(0.0, 1280, 720) == 0
    assert crop_left(1.0, 1280, 720) == 1280 - 405


def test_the_presenter_is_found_where_the_picture_moves():
    rng = np.random.default_rng(1)
    frames = np.zeros((8, 108, 192), np.float32) + 80
    for f in frames:
        f[30:100, 130:160] = rng.uniform(0, 255, (70, 30))          # someone moving, right of centre
    assert subject_x(frames) == pytest.approx(145 / 191, abs=0.05)
    assert subject_x(np.zeros((8, 108, 192), np.float32)) is None


def test_the_presenter_is_cropped_and_a_board_or_a_banner_is_shown_whole():
    presenter = frame()
    presenter[20:100, 80:110] = 200
    board = frame(colour=(20, 20, 40))
    board[10:98, 10:182] = (40, 50, 70)
    with_banner = presenter.copy()
    with_banner[85:100, 40:140] = (254, 219, 43)
    frames = np.stack([presenter] * 8 + [board] * 6 + [with_banner] * 4 + [presenter] * 4)
    references = {"centre": reels._shrink(presenter.mean(axis=2), (64, 36))}
    plan = plan_picture(frames, references, 5.4)
    assert [(p["kind"], p["start_s"], p["end_s"]) for p in plan] == [("crop", 0.0, 2.0), ("fit", 2.0, 4.5),
                                                                     ("crop", 4.5, 5.4)]


def test_captions_come_two_or_three_words_at_a_time_and_never_overlap():
    words = [{"word": w, "start_s": 10 + i * 0.3, "end_s": 10 + i * 0.3 + 0.25} for i, w in enumerate(
        "تخيل مثلا لو جبنا اضخم حفار".split())]
    words.append({"word": "العالم", "start_s": 13.0, "end_s": 13.4})             # after a pause
    lines = caption_lines(words, 10.0, 14.0)
    assert [l["text"] for l in lines] == ["تخيل مثلا لو", "جبنا اضخم حفار", "العالم"]
    assert all(a["end_s"] <= b["start_s"] for a, b in zip(lines, lines[1:]))
    assert lines[0]["start_s"] == 0.0 and lines[-1]["start_s"] == pytest.approx(3.0)
    assert "00:00:00,000 --> " in srt(lines) and "تخيل مثلا لو" in srt(lines)
    text = ass(lines)
    assert "PlayResX: 1080" in text and "PlayResY: 1920" in text and "Dialogue: 0,0:00:03.00" in text


def test_the_filter_graph_switches_between_crop_and_whole_picture():
    plan = [{"start_s": 0.0, "end_s": 2.0, "kind": "crop", "x": 0.3},
            {"start_s": 2.0, "end_s": 4.0, "kind": "fit", "x": None},
            {"start_s": 4.0, "end_s": 6.0, "kind": "crop", "x": 0.7}]
    graph = filter_graph(plan, 1280, 720, None)
    assert "crop=404:720" in graph and "scale=1080:1920" in graph
    assert f",{crop_left(0.3, 1280, 720)}," in graph and f",{crop_left(0.7, 1280, 720)}," in graph
    assert "enable='between(t,2.000,3.999)'" in graph


def test_a_reel_is_rendered_vertical_with_its_captions(tmp_path):
    source = tmp_path / "final.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-shortest", "-c:v", "libx264",
                    "-c:a", "aac", str(source)], check=True)
    plan = [{"start_s": 0.0, "end_s": 1.0, "kind": "crop", "x": 0.5},
            {"start_s": 1.0, "end_s": 2.0, "kind": "fit", "x": None}]
    lines = [{"start_s": 0.2, "end_s": 1.5, "text": "تجربة الترجمة"}]
    info = {"width": 1280, "height": 720, "fps": 25.0, "audio_channels": 2}
    out = reels.render_reel(source, 0.5, 2.5, plan, lines, tmp_path / "out" / "01 reel.mp4", info)
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height",
                                       "-show_entries", "format=duration", "-of", "json", str(out)],
                                      capture_output=True, text=True).stdout)
    video = [s for s in probe["streams"] if s["codec_type"] == "video"][0]
    assert (video["width"], video["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in probe["streams"])
    assert float(probe["format"]["duration"]) == pytest.approx(2.0, abs=0.1)


def test_the_command_writes_captions_then_renders(tmp_path, monkeypatch):
    root = tmp_path / "v"
    for folder in ("1-raw", "5-final", "out", ".work/reels", ".work/transcripts"):
        (root / folder).mkdir(parents=True)
    final = root / "5-final" / "final.mp4"
    final.write_bytes(b"x")
    words = [{"word": w, "start_s": 1.0 + i * 0.4, "end_s": 1.3 + i * 0.4} for i, w in enumerate("a b c d e f".split())]
    (root / ".work" / "transcripts" / "final.json").write_text(json.dumps({"segments": [{"words": words}]}), "utf-8")
    (root / ".work" / "reels" / "picks.json").write_text(json.dumps([{"title": "one: two", "start_s": 1.1, "end_s": 3.1}]),
                                                          "utf-8")
    monkeypatch.setattr(reels, "open_video", lambda p: p)
    monkeypatch.setattr(reels, "probe_video", lambda p: {"duration_s": 10.0, "width": 1280, "height": 720, "fps": 25.0,
                                                         "audio_channels": 2})
    assert reels.main(["captions", str(root)]) == 0
    caps = json.loads((root / ".work" / "reels" / "01-captions.json").read_text("utf-8"))
    assert caps["start_s"] == pytest.approx(0.85) and caps["lines"][0]["text"] == "a b c"
    rendered = []
    monkeypatch.setattr(reels, "_frames", lambda v, s, n: np.stack([frame()] * 8))
    monkeypatch.setattr(reels, "render_reel", lambda v, s, e, plan, lines, out, info: rendered.append((out, lines)) or out)
    monkeypatch.setattr("pipeline.firstcut.house_angles", lambda: {})
    assert reels.main(["render", str(root)]) == 0
    assert rendered[0][0].name == "01 one  two.mp4" and rendered[0][1] == caps["lines"]
    assert (root / "out" / "reels" / "01 one  two.srt").read_text("utf-8").startswith("1\n")
    assert "1080x1920 MP4" in (root / "out" / "reels" / "reels.md").read_text("utf-8")
