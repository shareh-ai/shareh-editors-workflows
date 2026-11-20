"""The whole script chain in order, on one job, with hand-written agent output.

What this covers: every command /revise runs, in the order it runs them, from the first cut's
XML timeline to the new XML timeline and the report.
What it does not cover: the agents' judgement, and how Premiere imports the result.
"""

import wave
import xml.etree.ElementTree as ET

import pytest

from pipeline import assets, comments, compile as compile_module, plan, report, xmeml
from pipeline.job import create_job, read_json, write_json
from tests.test_xmeml import FIRST_CUT


def comment(cid, time_s, text, end_s=None):
    return {"id": cid, "time_s": time_s, "end_s": end_s, "text": text, "author": "Lead",
            "replies": [], "has_drawing": False, "done": False}


def edit(eid, cid, lane, op, start, end=None, asset=None, confidence="sure", **params):
    return {"id": eid, "comment_id": cid, "lane": lane, "op": op, "start_s": start, "end_s": end,
            "asset_id": asset, "params": params, "confidence": confidence}


@pytest.fixture
def job(tmp_path):
    library = tmp_path / "مكتبة الأصول"
    for rel in ("mogrt/lower third.mogrt", "boards/فيزياء/board 01.png", "luts/course.cube"):
        (library / rel).parent.mkdir(parents=True, exist_ok=True)
        (library / rel).write_bytes(b"")
    (library / "sfx").mkdir()
    with wave.open(str(library / "sfx" / "whoosh.wav"), "wb") as sound:      # 1.5 seconds of silence
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(16000)
        sound.writeframes(b"\x00\x00" * 24000)

    first_cut = tmp_path / "from the editor" / "فيزياء 07 first cut.xml"
    first_cut.parent.mkdir()
    first_cut.write_text(FIRST_CUT, encoding="utf-8")

    job = create_job(tmp_path / "my jobs", "فيزياء 07")
    assert assets.main([str(library), str(job.assets)]) == 0
    assert xmeml.main(["read", str(job.root), str(first_cut)]) == 0

    # What the comment-intake agent would write.
    write_json(job.comments, [
        comment("c2", 30.0, "lower third: د. أحمد"),
        comment("c1", 10.0, "cut the repeated sentence", end_s=14.0),
        comment("c3", 45.0, "ضع صورة السبورة هنا مع صوت"),
        comment("c4", 20.0, "apply the course look to everything"),
        comment("c5", 50.0, "make this part pop"),
        comment("c6", 55.0, "add the atom animation"),
    ])
    return job


def write_agent_output(job):
    write_json(job.plan, {"entries": [], "comments": {
        "c1": {"status": "planned", "note": "", "lanes": ["cuts"]},
        "c2": {"status": "planned", "note": "", "lanes": ["graphics"]},
        "c3": {"status": "planned", "note": "", "lanes": ["graphics", "sound"]},
        "c4": {"status": "planned", "note": "", "lanes": ["colour"]},
        "c5": {"status": "human_only", "note": "a matter of taste", "lanes": []},
        "c6": {"status": "asset_missing", "note": "no atom animation in the library", "lanes": []}}})
    (job.root / "lanes").mkdir()
    # Times are on the first cut. The cut removes 10s-14s.
    write_json(job.root / "lanes" / "cuts.json", [edit("k1", "c1", "cuts", "remove_range", 10.0, 14.0)])
    write_json(job.root / "lanes" / "graphics.json", [
        edit("g1", "c2", "graphics", "place_mogrt", 30.0, 35.0, "mogrt/lower third.mogrt", text={"Name": "د. أحمد"}),
        edit("g2", "c3", "graphics", "place_image", 45.0, 50.0, "boards/فيزياء/board 01.png", confidence="check")])
    write_json(job.root / "lanes" / "sound.json", [edit("s1", "c3", "sound", "place_sound", 45.0, None, "sfx/whoosh.wav")])
    write_json(job.root / "lanes" / "colour.json", [edit("l1", "c4", "colour", "apply_lut", 0.0, 60.0, "luts/course.cube")])


def frames(root, kind):
    return [[(int(i.findtext("start")), int(i.findtext("end"))) for i in track.findall("clipitem")]
            for track in root.find("sequence/media").find(kind).findall("track")]


def test_whole_job_from_first_cut_to_new_timeline_and_report(job):
    assert read_json(job.timeline)["duration_s"] == 60.0
    assert comments.main(["check", str(job.root), "60.0"]) == 0
    write_agent_output(job)
    assert plan.main(["merge", str(job.root)]) == 0
    assert compile_module.main([str(job.root)]) == 0
    assert xmeml.main(["apply", str(job.root)]) == 0

    out = job.root / "فيزياء 07 - Claude.xml"
    root = ET.parse(out).getroot()
    video, audio = frames(root, "video"), frames(root, "audio")
    # The cut is made in the editor's own tracks: 4 seconds gone, the clip split, the rest moved up.
    assert video[0] == [(0, 250), (250, 900), (900, 1400)]
    assert audio[0] == [(0, 250), (250, 900)]
    # The board picture sits on a new track, 4 seconds earlier than on the first cut (45s -> 41s).
    assert video[1] == [(1025, 1150)]
    # The sound plays whole (1.5s) on a new audio track at the same moment.
    assert audio[1] == [(1025, 1063)]
    # What the file cannot carry is a marker at the right moment, with what to do.
    markers = {m.findtext("name"): m for m in root.findall("sequence/marker")}
    assert set(markers) == {"MOGRT: lower third", "Look: course"}
    assert markers["MOGRT: lower third"].findtext("in") == "650"            # 30s -> 26s
    assert "Name = د. أحمد" in markers["MOGRT: lower third"].findtext("comment")
    assert read_json(job.root / "result-timeline.json")["duration_s"] == 56.0

    # What the reviewer would write.
    write_json(job.root / "review.json", {"c1": {"verdict": "ok", "note": ""}})
    assert report.main([str(job.root)]) == 0
    text = job.report.read_text(encoding="utf-8")
    done, check, left = text.index("## Done\n"), text.index("## Done, please check"), text.index("## Left for you")
    assert done < text.index("cut the repeated sentence") < check
    assert check < text.index("ضع صورة السبورة هنا مع صوت") < left    # the agent was unsure
    assert left < text.index("lower third: د. أحمد")                  # marker: the editor drops the MOGRT
    assert left < text.index("apply the course look to everything")   # marker: the editor applies the look
    assert left < text.index("make this part pop")
    assert left < text.index("add the atom animation")
    assert "6 comments: 1 done, 1 to check, 4 left for you" in text
    assert "Not applied yet" not in text
    assert "place " in text and "lower third.mogrt" in text


def test_the_first_cut_file_is_never_changed(job):
    kept = (job.root / "first-cut.xml").read_text(encoding="utf-8")
    write_agent_output(job)
    plan.main(["merge", str(job.root)])
    compile_module.main([str(job.root)])
    xmeml.main(["apply", str(job.root)])
    assert (job.root / "first-cut.xml").read_text(encoding="utf-8") == kept == FIRST_CUT


def test_report_before_applying_says_so(job):
    write_agent_output(job)
    plan.main(["merge", str(job.root)])
    compile_module.main([str(job.root)])
    report.main([str(job.root)])
    assert "Not applied yet" in job.report.read_text(encoding="utf-8")


def test_apply_without_a_first_cut_explains_itself(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    write_json(job.root / "build.json", {"steps": [], "manual": [], "removed_s": 0})
    assert xmeml.main(["apply", str(job.root)]) == 1
    out = capsys.readouterr().out
    assert "first-cut.xml" in out and "Traceback" not in out
