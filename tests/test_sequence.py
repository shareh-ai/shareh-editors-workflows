"""Writing a timeline from scratch, and the two things built on it: YouTube joins and reels."""

import xml.etree.ElementTree as ET

import pytest

from pipeline.reels import build_reel
from pipeline.sequence import write_sequence
from pipeline.xmeml import read_timeline
from pipeline.youtube import build_joined

A = {"path": "D:/final/درس 01.mp4", "fps": 25.0, "width": 1920, "height": 1080, "duration_s": 100.0, "audio_channels": 2}
B = {"path": "D:/final/lesson 02.mp4", "fps": 25.0, "width": 1280, "height": 720, "duration_s": 50.0, "audio_channels": 2}


def info_for(path):
    return {A["path"]: A, B["path"]: B}[str(path).replace("\\", "/")]


def scales(xml_path):
    values = []
    for item in ET.parse(xml_path).getroot().find("sequence/media/video").iter("clipitem"):
        value = [p.findtext("value") for p in item.iter("parameter") if p.findtext("parameterid") == "scale"]
        values.append(float(value[0]) if value else None)
    return values


def test_write_sequence_places_video_and_both_audio_channels(tmp_path):
    out = tmp_path / "seq.xml"
    write_sequence(out, "Test", 25.0, 1920, 1080,
                   video=[{"path": A["path"], "start_s": 0.0, "end_s": 10.0, "source_in_s": 5.0, "size": (1920, 1080)},
                          {"path": B["path"], "start_s": 10.0, "end_s": 14.0, "source_in_s": 0.0, "size": (1280, 720)}],
                   audio=[{"path": A["path"], "start_s": 0.0, "end_s": 14.0, "source_in_s": 5.0, "channels": 2}])
    timeline = read_timeline(out)
    assert timeline["name"] == "Test" and timeline["duration_s"] == 14.0
    assert [(t["id"], len(t["clips"])) for t in timeline["tracks"]] == [("V1", 2), ("A1", 1), ("A2", 1)]
    first = timeline["tracks"][0]["clips"][0]
    assert (first["start_s"], first["end_s"], first["source_in_s"], first["source_out_s"]) == (0.0, 10.0, 5.0, 15.0)
    assert first["source_path"] == A["path"]
    assert scales(out) == [None, 150.0]                    # the smaller picture is scaled to fit


def test_write_sequence_describes_each_file_once(tmp_path):
    out = tmp_path / "seq.xml"
    write_sequence(out, "Test", 25.0, 1920, 1080,
                   video=[{"path": A["path"], "start_s": 0.0, "end_s": 5.0, "source_in_s": 0.0},
                          {"path": A["path"], "start_s": 5.0, "end_s": 9.0, "source_in_s": 20.0}],
                   audio=[{"path": A["path"], "start_s": 0.0, "end_s": 9.0, "source_in_s": 0.0, "channels": 1}])
    files = [f for f in ET.parse(out).getroot().iter("file") if f.find("pathurl") is not None]
    assert len(files) == 1
    assert len(read_timeline(out)["tracks"]) == 2          # mono: one audio track


def test_spare_sound_goes_on_its_own_tracks_switched_off(tmp_path):
    out = tmp_path / "seq.xml"
    zoom = "D:/raw/zoom.wav"
    write_sequence(out, "Test", 25.0, 1920, 1080,
                   video=[{"path": A["path"], "start_s": 0.0, "end_s": 10.0, "source_in_s": 5.0}],
                   audio=[{"path": zoom, "start_s": 0.0, "end_s": 10.0, "source_in_s": 2.0, "channels": 1,
                           "picture": False}],
                   spare_audio=[{"path": A["path"], "start_s": 0.0, "end_s": 10.0, "source_in_s": 5.0, "channels": 2}])
    timeline = read_timeline(out)
    assert [t["id"] for t in timeline["tracks"]] == ["V1", "A1", "A2", "A3"]
    assert [t["clips"][0]["source_path"] for t in timeline["tracks"]] == [A["path"], zoom, A["path"], A["path"]]
    tracks = ET.parse(out).getroot().find("sequence/media/audio").findall("track")
    assert [t.find("clipitem").findtext("enabled") for t in tracks] == ["TRUE", "FALSE", "FALSE"]
    zoom_file = next(f for f in ET.parse(out).getroot().iter("file") if f.findtext("name") == "zoom.wav")
    assert zoom_file.find("media/video") is None and zoom_file.findtext("media/audio/channelcount") == "1"


def test_write_sequence_refuses_overlapping_clips_on_the_track(tmp_path):
    with pytest.raises(ValueError, match="overlap"):
        write_sequence(tmp_path / "x.xml", "T", 25.0, 1920, 1080,
                       video=[{"path": A["path"], "start_s": 0.0, "end_s": 5.0, "source_in_s": 0.0},
                              {"path": A["path"], "start_s": 4.0, "end_s": 9.0, "source_in_s": 0.0}], audio=[])


def test_youtube_join_puts_the_videos_back_to_back_in_the_order_given(tmp_path):
    out = tmp_path / "youtube.xml"
    summary = build_joined([A["path"], B["path"]], out, "Physics double", info_for)
    timeline = read_timeline(out)
    assert timeline["duration_s"] == 150.0 and timeline["fps"] == 25.0
    video = timeline["tracks"][0]["clips"]
    assert [(c["start_s"], c["end_s"], c["source_path"]) for c in video] == [
        (0.0, 100.0, A["path"]), (100.0, 150.0, B["path"])]
    assert [len(t["clips"]) for t in timeline["tracks"]] == [2, 2, 2]
    assert scales(out) == [None, 150.0]                    # the second video is smaller than the first
    assert summary == {"videos": 2, "duration_s": 150.0, "joins_at_s": [100.0], "size": (1920, 1080),
                       "notes": ["lesson 02.mp4 is 1280x720, scaled to fit 1920x1080"]}


def test_youtube_join_notes_a_different_frame_rate(tmp_path):
    other = dict(B, fps=30.0)
    summary = build_joined([A["path"], B["path"]], tmp_path / "y.xml", "x",
                           lambda p: other if "02" in str(p) else A)
    assert any("30 fps" in note and "25 fps" in note for note in summary["notes"])


def test_youtube_join_needs_at_least_two_videos(tmp_path):
    with pytest.raises(ValueError, match="two"):
        build_joined([A["path"]], tmp_path / "y.xml", "x", info_for)


def test_reel_is_vertical_and_fills_the_height(tmp_path):
    out = tmp_path / "reel.xml"
    build_reel(A["path"], 30.0, 75.0, out, "Why the sky is blue", info_for)
    root = ET.parse(out).getroot()
    base = "sequence/media/video/format/samplecharacteristics/"
    assert (root.findtext(base + "width"), root.findtext(base + "height")) == ("1080", "1920")
    timeline = read_timeline(out)
    assert timeline["name"] == "Why the sky is blue" and timeline["duration_s"] == 45.0
    clip = timeline["tracks"][0]["clips"][0]
    assert (clip["source_in_s"], clip["source_out_s"]) == (30.0, 75.0)
    assert scales(out) == [pytest.approx(177.78, abs=0.01)]     # 1920 / 1080: the picture fills the height


def test_reel_outside_the_video_is_refused(tmp_path):
    with pytest.raises(ValueError, match="ends at"):
        build_reel(A["path"], 90.0, 120.0, tmp_path / "r.xml", "x", info_for)
    with pytest.raises(ValueError, match="longer than"):
        build_reel(A["path"], 0.0, 100.0, tmp_path / "r.xml", "x", info_for, max_s=90.0)
