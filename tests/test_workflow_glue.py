"""The small commands the workflow runs between agents."""

from pipeline import plan as plan_module
from pipeline import report as report_module
from pipeline.job import create_job, read_json, write_json
from pipeline.report import overlay_build

COMMENTS = [
    {"id": "c1", "time_s": 134.0, "end_s": None, "text": "lower third", "author": "Lead",
     "replies": [], "has_drawing": False, "done": False},
    {"id": "c2", "time_s": 200.0, "end_s": None, "text": "apply the course look", "author": "Lead",
     "replies": [], "has_drawing": False, "done": False},
]
ASSETS = [{"id": "mogrt/lt.mogrt", "kind": "mogrt", "path": "D:/lib/mogrt/lt.mogrt", "name": "lt", "use_when": ""},
          {"id": "luts/course.cube", "kind": "lut", "path": "D:/lib/luts/course.cube", "name": "course", "use_when": ""}]
TIMELINE = {"name": "cut", "fps": 25.0, "duration_s": 600.0, "tracks": []}
TRIAGE = {"entries": [], "comments": {"c1": {"status": "planned", "note": "", "lanes": ["graphics"]},
                                      "c2": {"status": "planned", "note": "", "lanes": ["colour"]}}}
GRAPHICS = [{"id": "g1", "comment_id": "c1", "lane": "graphics", "op": "place_mogrt", "start_s": 134.0,
             "end_s": 139.0, "asset_id": "mogrt/lt.mogrt", "params": {}, "confidence": "sure"}]
COLOUR = [{"id": "l1", "comment_id": "c2", "lane": "colour", "op": "apply_lut", "start_s": 0.0,
           "end_s": 600.0, "asset_id": "luts/course.cube", "params": {}, "confidence": "sure"}]


def make_job(tmp_path, lanes):
    job = create_job(tmp_path / "my jobs", "فيزياء 07")
    write_json(job.comments, COMMENTS)
    write_json(job.assets, ASSETS)
    write_json(job.timeline, TIMELINE)
    write_json(job.plan, TRIAGE)
    (job.root / "lanes").mkdir()
    for lane, entries in lanes.items():
        write_json(job.root / "lanes" / f"{lane}.json", entries)
    return job


def test_merge_puts_every_lane_file_into_the_plan(tmp_path, capsys):
    job = make_job(tmp_path, {"graphics": GRAPHICS, "colour": COLOUR})
    assert plan_module.main(["merge", str(job.root)]) == 0
    assert [e["id"] for e in read_json(job.plan)["entries"]] == ["l1", "g1"] or \
           [e["id"] for e in read_json(job.plan)["entries"]] == ["g1", "l1"]
    assert "2 edits" in capsys.readouterr().out


def test_merge_twice_does_not_duplicate(tmp_path):
    job = make_job(tmp_path, {"graphics": GRAPHICS, "colour": COLOUR})
    plan_module.main(["merge", str(job.root)])
    plan_module.main(["merge", str(job.root)])
    assert len(read_json(job.plan)["entries"]) == 2


def test_merge_refuses_an_invalid_result_and_leaves_the_plan_alone(tmp_path, capsys):
    job = make_job(tmp_path, {"graphics": GRAPHICS})          # c2 is planned but nothing answers it
    assert plan_module.main(["merge", str(job.root)]) == 1
    assert read_json(job.plan) == TRIAGE
    assert "comment c2: status is planned but no entry answers it" in capsys.readouterr().out


def test_merge_names_a_lane_file_that_is_not_a_list_of_entries(tmp_path, capsys):
    job = make_job(tmp_path, {"graphics": {"oops": 1}, "colour": COLOUR})
    assert plan_module.main(["merge", str(job.root)]) == 1
    assert "graphics.json" in capsys.readouterr().out


def test_merge_ignores_a_file_named_after_no_lane(tmp_path, capsys):
    job = make_job(tmp_path, {"graphics": GRAPHICS, "colour": COLOUR, "notes": []})
    assert plan_module.main(["merge", str(job.root)]) == 0


def test_check_lists_problems_without_changing_anything(tmp_path, capsys):
    job = make_job(tmp_path, {})
    assert plan_module.main(["check", str(job.root)]) == 1
    assert "comment c1: status is planned but no entry answers it" in capsys.readouterr().out
    assert read_json(job.plan) == TRIAGE


def test_check_explains_a_missing_file(tmp_path, capsys):
    job = create_job(tmp_path, "v1")
    assert plan_module.main(["check", str(job.root)]) == 1
    out = capsys.readouterr().out
    assert "plan.json is missing" in out and "Traceback" not in out


def test_overlay_marks_manual_and_failed_edits_as_not_done():
    build = {"steps": [{"n": 1, "action": "place_mogrt", "entry_ids": ["g1"]}],
             "manual": [{"entry_id": "l1", "label": "Look: course", "start_s": 0.0, "end_s": 600.0, "reason": "apply X"}]}
    result = {"steps": [{"n": 1, "ok": False, "note": "track is locked"}]}
    plan = {"entries": GRAPHICS + COLOUR, "comments": {}}
    overlay = overlay_build(plan, build, result, None)
    assert overlay == {"c1": {"verdict": "not_done", "note": "could not be written into the timeline: track is locked"},
                       "c2": {"verdict": "marker", "note": "apply X"}}


def test_overlay_keeps_the_reviewer_note_next_to_the_build_note():
    build = {"steps": [], "manual": [{"entry_id": "l1", "label": "Look: course", "start_s": 0.0, "end_s": 600.0, "reason": "apply X"}]}
    plan = {"entries": COLOUR, "comments": {}}
    overlay = overlay_build(plan, build, None, {"c2": {"verdict": "check", "note": "grade looks warm"},
                                                "c9": {"verdict": "check", "note": "kept"}})
    assert overlay["c2"] == {"verdict": "marker", "note": "apply X", "reviewer_note": "grade looks warm"}
    assert overlay["c9"] == {"verdict": "check", "note": "kept"}


def test_step_missing_from_the_build_result_counts_as_not_done():
    build = {"steps": [{"n": 1, "action": "place_mogrt", "entry_ids": ["g1"]}], "manual": []}
    overlay = overlay_build({"entries": GRAPHICS, "comments": {}}, build, {"steps": []}, None)
    assert overlay["c1"]["verdict"] == "not_done"


def test_report_main_puts_unbuilt_edits_under_left_for_you(tmp_path):
    job = make_job(tmp_path, {"graphics": GRAPHICS, "colour": COLOUR})
    plan_module.main(["merge", str(job.root)])
    write_json(job.root / "build.json", {
        "steps": [{"n": 1, "action": "place_mogrt", "entry_ids": ["g1"]}],
        "manual": [{"entry_id": "l1", "label": "Look: course", "start_s": 0.0, "end_s": 600.0, "reason": "apply D:/lib/luts/course.cube"}]})
    write_json(job.root / "build-result.json", {"steps": [{"n": 1, "ok": True, "note": ""}]})
    assert report_module.main([str(job.root)]) == 0
    text = job.report.read_text(encoding="utf-8")
    assert text.index("## Done\n") < text.index("lower third") < text.index("## Done, please check")
    assert text.index("## Left for you") < text.index("apply the course look")
    assert "Marker on the timeline: apply D:/lib/luts/course.cube" in text
    assert "2 comments: 1 done, 0 to check, 1 left for you" in text


def test_report_before_the_build_ran_says_nothing_is_applied_yet(tmp_path):
    job = make_job(tmp_path, {"graphics": GRAPHICS, "colour": COLOUR})
    plan_module.main(["merge", str(job.root)])
    assert report_module.main([str(job.root)]) == 0
    assert "Not applied yet" in job.report.read_text(encoding="utf-8")
