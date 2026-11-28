"""The folder-based workflow in order: new video, first cut, a round of comments, a second round.

Agent output is written by hand. What this proves is that every command the shareh skills run
fits the next one, on one video folder.
"""

import xml.etree.ElementTree as ET

import pytest

from pipeline import comments, compile as compile_module, firstcut, plan, report, video, words, xmeml
from pipeline.job import read_json, write_json


def word(start, end, text):
    return {"start_s": start, "end_s": end, "word": text}


def segment(*spoken):
    return {"start_s": spoken[0]["start_s"], "end_s": spoken[-1]["end_s"],
            "text": " ".join(w["word"] for w in spoken), "words": list(spoken)}


@pytest.fixture
def made(tmp_path):
    """A video folder with two cameras lined up and the first one transcribed."""
    assert video.main(["new", str(tmp_path / "videos"), "فيزياء 07"]) == 0
    root = tmp_path / "videos" / "فيزياء 07"
    cam_a, cam_b = root / "1-raw" / "cam A.mp4", root / "1-raw" / "cam B.mp4"
    cam_a.write_bytes(b"")
    cam_b.write_bytes(b"")
    (root / "2-assets" / "board 01.png").write_bytes(b"")
    library = tmp_path / "مكتبة"
    (library / "mogrt").mkdir(parents=True)
    (library / "mogrt" / "lower third.mogrt").write_bytes(b"")

    work = root / ".work" / "first-cut"
    work.mkdir(parents=True)
    write_json(work / "sources.json", [
        {"path": str(cam_a), "offset_s": 0.0, "confidence": None, "duration_s": 60.0, "fps": 25.0,
         "size": [1920, 1080], "channels": 2},
        {"path": str(cam_b), "offset_s": 2.0, "confidence": 40.0, "duration_s": 70.0, "fps": 25.0,
         "size": [1920, 1080], "channels": 2}])
    (root / ".work" / "transcripts").mkdir()
    write_json(root / ".work" / "transcripts" / "cam A.json", {"source": str(cam_a), "language": "ar", "segments": [
        segment(word(5.0, 5.5, "مرحبا"), word(5.6, 6.0, "بكم")),
        segment(word(10.0, 10.4, "the"), word(10.5, 11.0, "force")),            # abandoned take
        segment(word(12.0, 12.4, "the"), word(12.5, 13.0, "force"), word(13.1, 14.0, "is")),
        segment(word(30.0, 30.5, "thank"), word(30.6, 31.0, "you"))]})
    return root, library


def first_cut(root, *build_args):
    assert firstcut.main(["pauses", str(root)]) == 0
    # What the takes agent would write: the abandoned "the force".
    write_json(root / ".work" / "first-cut" / "takes.json",
               [{"start_s": 10.0, "end_s": 12.0, "reason": "restart: 'the force' said again complete at 00:12"}])
    assert firstcut.main(["build", str(root), *build_args]) == 0


def test_first_cut_removes_pauses_and_takes_and_stays_on_one_camera_when_asked(made):
    root, _ = made
    first_cut(root, "--one-camera")
    timeline = xmeml.read_timeline(root / "out" / "first-cut.xml")
    # Kept: 4.75-6.25 (hello), 12.0-14.25 (the full sentence), 29.75-31.25 (thanks). 5.25 s in all.
    assert timeline["duration_s"] == pytest.approx(5.25, abs=0.05)      # whole frames at 25 fps
    shots = timeline["tracks"][0]["clips"]
    # The team's first cuts show one camera throughout; sync named no framing here, so the first one.
    assert [c["name"] for c in shots] == ["cam A.mp4", "cam A.mp4", "cam A.mp4"]
    assert all(c["name"] == "cam A.mp4" for c in timeline["tracks"][1]["clips"])   # sound from camera A
    text = (root / "out" / "first-cut-report.md").read_text(encoding="utf-8")
    assert "restart: 'the force' said again" in text and "2 cameras" in text
    assert "Picture: cam A.mp4 only" in text and "Other cameras, lined up in sources.json: cam B.mp4" in text
    assert video.status(root)["stage"] == "first cut done, waiting for comments"


def test_the_first_cut_shows_the_centred_camera_sync_found_or_the_one_named(made):
    root, _ = made
    sources = read_json(root / ".work" / "first-cut" / "sources.json")
    sources[0].update(angle="window", angle_score=0.85)
    sources[1].update(angle="centre", angle_score=0.94)
    write_json(root / ".work" / "first-cut" / "sources.json", sources)
    first_cut(root, "--one-camera")
    shots = xmeml.read_timeline(root / "out" / "first-cut.xml")["tracks"][0]["clips"]
    assert {c["name"] for c in shots} == {"cam B.mp4"}
    assert shots[1]["source_in_s"] == pytest.approx(14.0, abs=0.05)                    # 12.0 in camera A is 14.0 in camera B
    text = (root / "out" / "first-cut-report.md").read_text(encoding="utf-8")
    assert "Picture: cam B.mp4 (the centred medium shot) only" in text
    assert firstcut.main(["build", str(root), "--camera", "cam A.mp4", "--one-camera"]) == 0
    shots = xmeml.read_timeline(root / "out" / "first-cut.xml")["tracks"][0]["clips"]
    assert {c["name"] for c in shots} == {"cam A.mp4"}
    assert firstcut.main(["build", str(root), "--camera", "cam C"]) == 1


def test_with_the_sound_measured_every_silence_is_cut_to_a_breath_and_skipped_voices_are_reported(made, monkeypatch):
    import numpy as np

    root, _ = made
    voice = [(5.2, 6.0), (10.0, 11.0), (12.6, 14.0), (20.0, 21.0), (30.0, 31.0)]   # 20-21: no word was written
    env = np.full(6000, 0.001, dtype=np.float32)
    for a, b in voice:
        env[int(a * 100):int(b * 100)] = 0.1
    monkeypatch.setattr(firstcut, "_loudness", lambda path: env)
    asked = []
    monkeypatch.setattr(firstcut, "listen_words", lambda video, windows, language, model=None:
                        asked.extend(windows) or [[word(20.1, 20.9, "تاني")]])
    first_cut(root)

    assert asked == [(19.7, 21.3)]                                  # heard again, with a little around it
    assert read_json(root / ".work" / "first-cut" / "unheard.json")[0]["words"] == "تاني"
    cut = xmeml.read_timeline(root / "out" / "first-cut.xml")
    # Kept, each with 0.05 s of breath: 5.15-6.05, 12.55-14.05 (the take ended at 12.0, the voice
    # starts at 12.6), 19.95-21.05 and 29.95 to 0.7 s past the last word, as the team's cuts end.
    sound = cut["tracks"][1]["clips"]
    kept = [x for c in sound for x in (c["source_in_s"], c["source_out_s"])]
    assert kept == pytest.approx([5.15, 6.05, 12.55, 14.05, 19.95, 21.05, 29.95, 31.7], abs=0.041)   # to a frame
    assert cut["duration_s"] == pytest.approx(5.25, abs=0.1)
    text = (root / "out" / "first-cut-report.md").read_text(encoding="utf-8")
    assert "00:20 to 00:21 has a voice the transcript missed: 'تاني'" in text


def test_every_file_in_the_first_cut_states_its_whole_length(made):
    # Resolve showed frozen pictures when a file's length was taken from its first clip.
    root, _ = made
    zoom = root / "1-raw" / "zoom.wav"
    zoom.write_bytes(b"")
    write_json(root / ".work" / "first-cut" / "sound.json",
               {"path": str(zoom), "offset_s": -1.0, "confidence": 30.0, "duration_s": 80.0, "channels": 1})
    write_json(root / ".work" / "transcripts" / "zoom.json", {"source": str(zoom), "language": "ar", "segments": [
        segment(word(4.0, 6.0, "مرحبا")), segment(word(29.0, 31.0, "thank"))]})
    first_cut(root)
    xml = ET.parse(root / "out" / "first-cut.xml").getroot()
    lengths = {f.findtext("name"): f.findtext("duration") for f in xml.iter("file") if f.find("pathurl") is not None}
    assert lengths == {"cam A.mp4": "1500", "zoom.wav": "2000"}      # 60 and 80 s at 25 fps
    files = {f.get("id"): lengths[f.findtext("name")] for f in xml.iter("file") if f.find("pathurl") is not None}
    for item in xml.iter("clipitem"):
        assert item.findtext("duration") == files[item.find("file").get("id")]
    assert firstcut.main(["build", str(root), "--camera", "cam B.mp4"]) == 0
    xml = ET.parse(root / "out" / "first-cut.xml").getroot()
    lengths = {f.findtext("name"): f.findtext("duration") for f in xml.iter("file") if f.find("pathurl") is not None}
    assert lengths["cam B.mp4"] == "1750"                                  # 70 s, not the length of its clips


def test_a_sound_recorder_gives_the_words_and_the_sound_and_rounds_still_find_them(made):
    root, library = made
    zoom = root / "1-raw" / "zoom.wav"
    zoom.write_bytes(b"")
    # What sync writes: the recorder started 1 s after camera A, so its time = camera A time - 1.
    write_json(root / ".work" / "first-cut" / "sound.json",
               {"path": str(zoom), "offset_s": -1.0, "confidence": 30.0, "duration_s": 80.0, "channels": 1})
    transcripts = root / ".work" / "transcripts"
    write_json(transcripts / "zoom.json", {"source": str(zoom), "language": "ar", "segments": [
        segment(word(4.0, 4.5, "مرحبا"), word(4.6, 5.0, "بكم")),
        segment(word(11.0, 11.4, "the"), word(11.5, 12.0, "force"), word(12.1, 13.0, "is")),
        segment(word(29.0, 29.5, "thank"), word(29.6, 30.0, "you"))]})
    assert firstcut.main(["pauses", str(root)]) == 0
    # Camera A's transcript is now the recorder's words, on camera A's clock: the take at 10 s is gone.
    placed = read_json(transcripts / "cam A.json")
    assert placed["words_from"] == str(zoom) and placed["segments"][1]["start_s"] == 12.0
    assert firstcut.main(["build", str(root)]) == 0

    cut = xmeml.read_timeline(root / "out" / "first-cut.xml")
    assert [t["id"] for t in cut["tracks"]] == ["V1", "A1", "A2", "A3"]
    assert {c["name"] for c in cut["tracks"][1]["clips"]} == {"zoom.wav"}
    assert cut["tracks"][1]["clips"][0]["source_in_s"] == pytest.approx(3.75, abs=0.05)   # 4.75 on camera A
    assert {c["name"] for c in cut["tracks"][2]["clips"]} == {"cam A.mp4"}             # spare, switched off
    assert "Sound: zoom.wav on A1. cam A.mp4's own sound is kept on A2 and A3, switched off." in \
        (root / "out" / "first-cut-report.md").read_text(encoding="utf-8")

    # A round reads the words through A1, the recorder, without transcribing anything again.
    assert video.main(["start-round", str(root)]) == 0
    job = root / ".work" / "round-1"
    assert xmeml.main(["read", str(job), str(root / "out" / "first-cut.xml")]) == 0
    assert words.main(["map", str(root), str(job)]) == 0
    assert [s["text"] for s in read_json(job / "transcript.json")["segments"]] == ["مرحبا بكم", "the force is", "thank you"]


def run_round(root, library, number, round_comments, lanes):
    assert video.main(["start-round", str(root)]) == 0
    job = root / ".work" / f"round-{number}"
    assert video.main(["assets", str(root), str(library), str(root.parent / "catalog.json"), str(job / "assets.json")]) == 0
    based_on = read_json(job / "round.json")["based_on"]
    assert xmeml.main(["read", str(job), str(root / "out" / based_on)]) == 0
    assert words.main(["map", str(root), str(job)]) == 0
    write_json(job / "comments.json", round_comments)                       # the comment-intake agent
    assert comments.main(["check", str(job), str(read_json(job / "timeline.json")["duration_s"])]) == 0
    write_json(job / "plan.json", {"entries": [], "comments": {                 # the triage agent
        c["id"]: {"status": "planned", "note": "", "lanes": list(lanes)} for c in round_comments}})
    (job / "lanes").mkdir()
    for lane, entries in lanes.items():                                       # the lane agents
        write_json(job / "lanes" / f"{lane}.json", entries)
    assert plan.main(["merge", str(job)]) == 0
    assert compile_module.main([str(job)]) == 0
    assert xmeml.main(["apply", str(job)]) == 0
    assert report.main([str(job)]) == 0
    assert video.main(["finish-round", str(root), str(number)]) == 0
    return job


def a_comment(cid, time_s, text):
    return {"id": cid, "time_s": time_s, "end_s": None, "text": text, "author": "Lead",
            "replies": [], "has_drawing": False, "done": False}


def an_edit(eid, cid, lane, op, start, end, asset=None, **params):
    return {"id": eid, "comment_id": cid, "lane": lane, "op": op, "start_s": start, "end_s": end,
            "asset_id": asset, "params": params, "confidence": "sure"}


def test_a_round_builds_on_the_first_cut_and_the_next_round_builds_on_that(made):
    root, library = made
    first_cut(root)

    job = run_round(root, library, 1, [a_comment("c1", 2.0, "board picture here"), a_comment("c2", 0.5, "lower third")], {
        "graphics": [an_edit("g1", "c1", "graphics", "place_image", 2.0, 4.0, "video/board 01.png"),
                     an_edit("g2", "c2", "graphics", "place_mogrt", 0.0, 1.5, "mogrt/lower third.mogrt",
                             text={"Name": "د. أحمد"})]})
    # The words were moved onto the first cut without transcribing anything again.
    said = [s["text"] for s in read_json(job / "transcript.json")["segments"]]
    assert said == ["مرحبا بكم", "the force is", "thank you"]
    assert read_json(job / "transcript.json")["segments"][1]["start_s"] == pytest.approx(1.5, abs=0.05)
    # This video's own asset and the shared library are both in the catalog.
    assert {a["id"] for a in read_json(job / "assets.json") if not a["id"].startswith("house/")} == {"mogrt/lower third.mogrt", "video/board 01.png"}

    round_1 = xmeml.read_timeline(root / "out" / "round-1.xml")
    assert [t["id"] for t in round_1["tracks"]] == ["V1", "V2", "A1", "A2"]
    assert round_1["tracks"][1]["clips"][0]["source_path"].endswith("stills/board zero-one.png")   # Resolve-safe name
    markers = ET.parse(root / "out" / "round-1.xml").getroot().findall("sequence/marker")
    assert [m.findtext("name") for m in markers] == ["MOGRT: lower third"]
    assert "2 comments: 1 done, 0 to check, 1 left for you" in (root / "out" / "round-1-report.md").read_text(encoding="utf-8")
    assert video.status(root)["stage"] == "round 1 done"

    run_round(root, library, 2, [a_comment("c1", 4.0, "cut the thanks")], {
        "cuts": [an_edit("k1", "c1", "cuts", "remove_range", 3.75, 5.2)]})
    round_2 = xmeml.read_timeline(root / "out" / "round-2.xml")
    assert round_2["duration_s"] == pytest.approx(3.75, abs=0.1)
    assert round_2["name"].count("- Claude") == 1                        # not "- Claude - Claude"
    assert round_2["tracks"][1]["clips"][0]["source_path"].endswith("stills/board zero-one.png")   # Resolve-safe name   # round 1's work is still there
    assert len(ET.parse(root / "out" / "round-2.xml").getroot().findall("sequence/marker")) == 1
    assert video.status(root) == {"name": "فيزياء 07", "stage": "round 2 done", "raw": ["cam A.mp4", "cam B.mp4"],
                                  "rounds": 2, "latest": "round-2.xml", "final": []}


def test_a_round_cannot_start_before_the_first_cut(made, capsys):
    root, _ = made
    assert video.main(["start-round", str(root)]) == 1
    assert "first cut" in capsys.readouterr().out


def test_build_before_transcribing_explains(tmp_path, capsys):
    video.main(["new", str(tmp_path), "v1"])
    root = tmp_path / "v1"
    (root / ".work" / "first-cut").mkdir(parents=True)
    write_json(root / ".work" / "first-cut" / "sources.json", [
        {"path": str(root / "1-raw" / "a.mp4"), "offset_s": 0.0, "confidence": None, "duration_s": 60.0,
         "fps": 25.0, "size": [1920, 1080], "channels": 2}])
    assert firstcut.main(["build", str(root)]) == 1
    assert "a.mp4 is not transcribed yet" in capsys.readouterr().out
