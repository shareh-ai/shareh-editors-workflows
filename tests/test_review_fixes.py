"""Defects found by the fresh review of the timeline code. Each test failed before its fix."""

import xml.etree.ElementTree as ET

import pytest

from pipeline.compile import compile_plan
from pipeline.firstcut import source_notes, spoken_spans
from pipeline.sequence import write_sequence
from pipeline.xmeml import apply_build, decode_pathurl, encode_pathurl, new_timeline, read_timeline

CAM1, CAM2 = "D:/raw/cam 1.mp4", "D:/raw/cam 2.mp4"


def step(n, action, start, end=None, path=None, **params):
    return {"n": n, "action": action, "entry_ids": [f"e{n}"], "start_s": start, "end_s": end,
            "path": path, "track": "x", "params": params}


def build(*steps):
    return {"steps": list(steps), "manual": [], "removed_s": 0.0}


def no_probe(path):
    return None


def two_camera_cut(tmp_path):
    out = tmp_path / "first cut.xml"
    write_sequence(out, "Cut", 25.0, 1920, 1080,
                   video=[{"path": CAM1, "start_s": 0.0, "end_s": 8.0, "source_in_s": 0.0},
                          {"path": CAM2, "start_s": 8.0, "end_s": 16.0, "source_in_s": 8.0},
                          {"path": CAM1, "start_s": 16.0, "end_s": 30.0, "source_in_s": 16.0}],
                   audio=[{"path": CAM1, "start_s": 0.0, "end_s": 30.0, "source_in_s": 0.0, "channels": 2}])
    return out


def test_removing_the_clip_that_describes_a_file_keeps_the_file_for_the_others(tmp_path):
    out = tmp_path / "out.xml"
    apply_build(two_camera_cut(tmp_path), build(step(1, "remove_range", 0.0, 8.0)), out, no_probe)
    timeline = read_timeline(out)
    assert [c["source_path"] for c in timeline["tracks"][0]["clips"]] == [CAM2, CAM1]
    assert all(c["source_path"] == CAM1 for track in timeline["tracks"][1:] for c in track["clips"])


def test_a_second_round_does_not_reuse_the_first_rounds_ids(tmp_path):
    first, second = tmp_path / "round 1.xml", tmp_path / "round 2.xml"
    size = lambda path: (1920, 1080)
    apply_build(two_camera_cut(tmp_path), build(step(1, "place_clip", 2.0, 4.0, "D:/lib/board A.png")), first, no_probe, size)
    apply_build(first, build(step(1, "place_clip", 6.0, 8.0, "D:/lib/board B.png"),
                             step(2, "place_clip", 10.0, 12.0, "D:/lib/board A.png")), second, no_probe, size)
    root = ET.parse(second).getroot()
    ids = [item.get("id") for item in root.iter("clipitem")]
    assert len(ids) == len(set(ids))
    described = [f.get("id") for f in root.iter("file") if f.find("pathurl") is not None]
    assert len(described) == len(set(described))
    placed = [c["source_path"] for track in read_timeline(second)["tracks"][1:3] for c in track["clips"]
              if c["source_path"].endswith(".png")]
    assert sorted(placed) == ["D:/lib/board A.png", "D:/lib/board A.png", "D:/lib/board B.png"]
    assert len([f for f in root.iter("file") if f.findtext("pathurl", "").endswith("board%20A.png")]) == 1


@pytest.mark.parametrize("fps, seconds", [(29.97, 3600.0), (23.976, 600.0), (59.9957, 295.0), (29.83, 600.0), (25.0, 10.0)])
def test_a_timeline_reads_back_as_long_as_it_was_written(tmp_path, fps, seconds):
    whole = tmp_path / "whole.xml"
    new_timeline(CAM1, whole, name="x", fps=fps, duration_s=seconds, width=1920, height=1080)
    assert read_timeline(whole)["duration_s"] == pytest.approx(seconds, abs=0.03)
    made = tmp_path / "made.xml"
    write_sequence(made, "x", fps, 1920, 1080,
                   video=[{"path": CAM1, "start_s": 0.0, "end_s": seconds, "source_in_s": 0.0}], audio=[])
    assert read_timeline(made)["duration_s"] == pytest.approx(seconds, abs=0.03)


def test_true_ntsc_rates_are_marked_ntsc_and_odd_rates_are_not(tmp_path):
    for fps, expected in ((29.97, "TRUE"), (23.976, "TRUE"), (59.94, "TRUE"), (29.83, "FALSE"), (25.0, "FALSE")):
        path = tmp_path / f"{fps}.xml"
        new_timeline(CAM1, path, name="x", fps=fps, duration_s=10.0, width=1920, height=1080)
        assert ET.parse(path).getroot().findtext("sequence/rate/ntsc") == expected


WITH_TRANSITION = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4"><sequence id="s"><name>T</name><duration>1000</duration>
<rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate><media><video><track>
<clipitem id="a"><name>a</name><start>0</start><end>-1</end><in>0</in><out>300</out>
  <file id="f1"><name>a.mp4</name><pathurl>file://localhost/D%3A/raw/a.mp4</pathurl></file></clipitem>
<transitionitem><start>288</start><end>312</end></transitionitem>
<clipitem id="b"><name>b</name><start>-1</start><end>1000</end><in>100</in><out>800</out>
  <file id="f2"><name>b.mp4</name><pathurl>file://localhost/D%3A/raw/b.mp4</pathurl></file></clipitem>
</track></video></media></sequence></xmeml>
"""


def test_clips_beside_a_transition_are_read_at_their_true_join(tmp_path):
    path = tmp_path / "t.xml"
    path.write_text(WITH_TRANSITION, encoding="utf-8")
    a, b = read_timeline(path)["tracks"][0]["clips"]
    assert (a["start_s"], a["end_s"]) == (0.0, 12.0)            # 300 frames long
    assert (b["start_s"], b["end_s"]) == (12.0, 40.0)           # 700 frames long, ending at 1000


def test_a_cut_far_from_a_transition_is_made(tmp_path):
    path, out = tmp_path / "t.xml", tmp_path / "out.xml"
    path.write_text(WITH_TRANSITION, encoding="utf-8")
    apply_build(path, build(step(1, "remove_range", 30.0, 34.0)), out, no_probe)       # frames 750-850, inside b
    timeline = read_timeline(out)
    assert timeline["duration_s"] == 36.0
    assert [(c["start_s"], c["end_s"]) for c in timeline["tracks"][0]["clips"]] == [(0.0, 12.0), (12.0, 30.0), (30.0, 36.0)]


def test_a_cut_before_a_transition_moves_it_along(tmp_path):
    path, out = tmp_path / "t.xml", tmp_path / "out.xml"
    path.write_text(WITH_TRANSITION, encoding="utf-8")
    apply_build(path, build(step(1, "remove_range", 2.0, 4.0)), out, no_probe)         # frames 50-100, inside a
    root = ET.parse(out).getroot()
    transition = root.find(".//transitionitem")
    assert (transition.findtext("start"), transition.findtext("end")) == ("238", "262")
    assert [(c["start_s"], c["end_s"]) for c in read_timeline(out)["tracks"][0]["clips"]] == [
        (0.0, 2.0), (2.0, 10.0), (10.0, 38.0)]


def test_a_cut_through_the_transition_is_still_refused(tmp_path):
    path = tmp_path / "t.xml"
    path.write_text(WITH_TRANSITION, encoding="utf-8")
    with pytest.raises(ValueError, match="transition"):
        apply_build(path, build(step(1, "remove_range", 11.0, 13.0)), tmp_path / "out.xml", no_probe)


def entry(eid, lane, op, start, end=None, asset=None):
    return {"id": eid, "comment_id": "c1", "lane": lane, "op": op, "start_s": start, "end_s": end,
            "asset_id": asset, "params": {}, "confidence": "sure"}


def test_times_after_many_cuts_land_on_the_same_frame_the_timeline_writer_uses():
    fps = 30000 / 1001
    cuts = [(10.013 + 20 * k, 13.027 + 20 * k) for k in range(40)]
    plan = {"entries": [entry(f"k{i}", "cuts", "remove_range", a, b) for i, (a, b) in enumerate(cuts)]
            + [entry("g1", "graphics", "place_image", 815.0, 818.0, "b.png")], "comments": {}}
    assets = [{"id": "b.png", "kind": "image", "path": "D:/b.png", "name": "b", "use_when": ""}]
    result = compile_plan(plan, assets, fps=fps)
    removed_frames = sum(round(s["end_s"] * fps) - round(s["start_s"] * fps)
                         for s in result["steps"] if s["action"] == "remove_range")
    placed = next(s for s in result["steps"] if s["action"] == "place_clip")
    assert round(placed["start_s"] * fps) == round(815.0 * fps) - removed_frames


def test_a_cut_shorter_than_a_frame_is_not_a_cut(tmp_path):
    out = tmp_path / "out.xml"
    result = apply_build(two_camera_cut(tmp_path), build(step(1, "remove_range", 20.0, 20.01)), out, no_probe)
    assert result["steps"] == [{"n": 1, "ok": False, "note": "shorter than one frame: nothing to cut"}]
    assert len(read_timeline(out)["tracks"][0]["clips"]) == 3


def test_relative_paths_become_absolute_in_the_timeline(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    url = encode_pathurl("videos/x/1-raw/a b.mp4")
    assert url.startswith("file://localhost/") and url.endswith("/videos/x/1-raw/a%20b.mp4")
    assert decode_pathurl(url).replace("\\", "/").lower() == str(tmp_path / "videos/x/1-raw/a b.mp4").replace("\\", "/").lower()


def test_network_share_paths_round_trip():
    url = encode_pathurl("\\\\server\\share\\درس\\a b.mp4")
    assert url == "file://server/share/%D8%AF%D8%B1%D8%B3/a%20b.mp4"
    assert decode_pathurl(url) == "//server/share/درس/a b.mp4"
    assert decode_pathurl("file://localhost//server/share/a.mp4") == "//server/share/a.mp4"


def test_speech_without_word_times_still_counts_as_speech():
    transcript = {"segments": [
        {"start_s": 5.0, "end_s": 9.0, "text": "whole sentence, no word times", "words": []},
        {"start_s": 20.0, "end_s": 21.0, "text": "two words", "words": [
            {"start_s": 20.0, "end_s": 20.4, "word": "two"}, {"start_s": 20.5, "end_s": 21.0, "word": "words"}]}]}
    assert spoken_spans(transcript) == [
        {"start_s": 5.0, "end_s": 9.0, "word": "whole sentence, no word times"},
        {"start_s": 20.0, "end_s": 20.4, "word": "two"}, {"start_s": 20.5, "end_s": 21.0, "word": "words"}]


def test_cameras_that_differ_from_the_first_are_pointed_out():
    sources = [{"path": "D:/raw/cam A.mp4", "fps": 25.0, "size": [1920, 1080]},
               {"path": "D:/raw/cam B.mp4", "fps": 30.0, "size": [1920, 1080]},
               {"path": "D:/raw/cam C.mp4", "fps": 25.0, "size": [3840, 2160]}]
    assert source_notes(sources) == [
        "cam B.mp4 is 30 fps and the cut is 25 fps: check its motion and that it stays in sync",
        "cam C.mp4 is 3840x2160, scaled to fit 1920x1080"]
    assert source_notes(sources[:1]) == []
