"""The whole script chain in order, with a stand-in for Premiere and hand-written agent output.

What this covers: every command /revise runs, in the order it runs them, on one job folder.
What it does not cover: the agents' judgement, and the real Premiere panel.
"""

import asyncio

import pytest

from pipeline import assets, bridge, comments, compile as compile_module, plan, report
from pipeline.job import create_job, read_json, write_json
from tests.standin_panel import serve_one_request

PORT = 47621


def with_panel(command_argv, fail_steps=frozenset()):
    async def scenario():
        panel = asyncio.create_task(serve_one_request(PORT, fail_steps=fail_steps))
        try:
            return await asyncio.to_thread(bridge.main, command_argv + ["--port", str(PORT), "--wait", "5"])
        finally:
            panel.cancel()

    return asyncio.run(scenario())


def comment(cid, time_s, text, end_s=None):
    return {"id": cid, "time_s": time_s, "end_s": end_s, "text": text, "author": "Lead",
            "replies": [], "has_drawing": False, "done": False}


def edit(eid, cid, lane, op, start, end=None, asset=None, confidence="sure", **params):
    return {"id": eid, "comment_id": cid, "lane": lane, "op": op, "start_s": start, "end_s": end,
            "asset_id": asset, "params": params, "confidence": confidence}


@pytest.fixture
def job(tmp_path):
    library = tmp_path / "مكتبة الأصول"
    for rel in ("mogrt/lower third.mogrt", "boards/فيزياء/board 01.png", "sfx/whoosh.wav", "luts/course.cube"):
        (library / rel).parent.mkdir(parents=True, exist_ok=True)
        (library / rel).write_bytes(b"")
    job = create_job(tmp_path / "my jobs", "فيزياء 07")
    assert assets.main([str(library), str(job.assets)]) == 0

    # What the comment-intake agent would write.
    write_json(job.comments, [
        comment("c2", 134.0, "lower third: د. أحمد"),
        comment("c1", 30.0, "cut the repeated sentence", end_s=42.0),
        comment("c3", 200.0, "ضع صورة السبورة هنا مع صوت"),
        comment("c4", 300.0, "apply the course look to everything"),
        comment("c5", 400.0, "make this part pop"),
        comment("c6", 500.0, "add the atom animation"),
    ])
    return job


def write_agent_output(job):
    # What triage would write.
    write_json(job.plan, {"entries": [], "comments": {
        "c1": {"status": "planned", "note": "", "lanes": ["cuts"]},
        "c2": {"status": "planned", "note": "", "lanes": ["graphics"]},
        "c3": {"status": "planned", "note": "", "lanes": ["graphics", "sound"]},
        "c4": {"status": "planned", "note": "", "lanes": ["colour"]},
        "c5": {"status": "human_only", "note": "a matter of taste", "lanes": []},
        "c6": {"status": "asset_missing", "note": "no atom animation in the library", "lanes": []}}})
    # What the lane agents would write. Times are on the first cut.
    (job.root / "lanes").mkdir()
    write_json(job.root / "lanes" / "cuts.json", [edit("k1", "c1", "cuts", "remove_range", 30.0, 42.0)])
    write_json(job.root / "lanes" / "graphics.json", [
        edit("g1", "c2", "graphics", "place_mogrt", 134.0, 139.0, "mogrt/lower third.mogrt", text={"1": "د. أحمد"}),
        edit("g2", "c3", "graphics", "place_image", 200.0, 210.0, "boards/فيزياء/board 01.png", confidence="check")])
    write_json(job.root / "lanes" / "sound.json", [edit("s1", "c3", "sound", "place_sound", 200.0, None, "sfx/whoosh.wav")])
    write_json(job.root / "lanes" / "colour.json", [edit("l1", "c4", "colour", "apply_lut", 0.0, 600.0, "luts/course.cube")])


def test_whole_job_from_comments_to_report(job):
    assert with_panel(["read", str(job.root)]) == 0
    duration = read_json(job.timeline)["duration_s"]
    assert comments.main(["check", str(job.root), str(duration)]) == 0
    assert [c["id"] for c in read_json(job.comments)] == ["c1", "c2", "c3", "c4", "c5", "c6"]

    write_agent_output(job)
    assert plan.main(["merge", str(job.root)]) == 0
    assert compile_module.main([str(job.root)]) == 0

    build = read_json(job.root / "build.json")
    assert [s["action"] for s in build["steps"]] == ["remove_range", "place_mogrt", "place_clip", "place_audio"]
    # 12 seconds were cut before these, so they land 12 seconds earlier.
    assert [s["start_s"] for s in build["steps"][1:]] == [122.0, 188.0, 188.0]
    assert build["steps"][1]["params"] == {"text": {"1": "د. أحمد"}}
    assert build["steps"][2]["path"].endswith("board 01.png")
    assert [m["entry_id"] for m in build["manual"]] == ["l1"]

    assert with_panel(["apply", str(job.root)]) == 0
    assert all(step["ok"] for step in read_json(job.root / "build-result.json")["steps"])
    assert with_panel(["preview", str(job.root)]) == 1          # stand-in has no preview; the job carries on

    # What the reviewer would write.
    write_json(job.root / "review.json", {"c1": {"verdict": "ok", "note": ""},
                                          "c2": {"verdict": "check", "note": "title sits low on the board"}})
    assert report.main([str(job.root)]) == 0
    text = job.report.read_text(encoding="utf-8")

    done, check, left = text.index("## Done\n"), text.index("## Done, please check"), text.index("## Left for you")
    assert done < text.index("cut the repeated sentence") < check
    assert check < text.index("lower third: د. أحمد") < left          # reviewer asked for a look
    assert check < text.index("ضع صورة السبورة هنا مع صوت") < left    # the agent was unsure
    assert left < text.index("apply the course look to everything")   # looks are applied by hand
    assert left < text.index("make this part pop")
    assert left < text.index("add the atom animation")
    assert "6 comments: 1 done, 2 to check, 3 left for you" in text
    assert "Not applied in Premiere yet" not in text
    assert "title sits low on the board" in text and "no atom animation in the library" in text


def test_a_step_premiere_refuses_is_never_reported_as_done(job):
    with_panel(["read", str(job.root)])
    write_agent_output(job)
    plan.main(["merge", str(job.root)])
    compile_module.main([str(job.root)])
    assert with_panel(["apply", str(job.root)], fail_steps={2}) == 0   # step 2 is the lower third
    report.main([str(job.root)])
    text = job.report.read_text(encoding="utf-8")
    assert text.index("## Left for you") < text.index("lower third: د. أحمد")
    assert "Premiere could not do it: stand-in refused this step" in text


def test_report_before_applying_says_so(job):
    with_panel(["read", str(job.root)])
    write_agent_output(job)
    plan.main(["merge", str(job.root)])
    compile_module.main([str(job.root)])
    report.main([str(job.root)])
    assert "Not applied in Premiere yet" in job.report.read_text(encoding="utf-8")
