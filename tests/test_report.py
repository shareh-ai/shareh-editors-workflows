from pipeline.report import build_report, format_time


def comment(cid, time_s, text):
    return {"id": cid, "time_s": time_s, "end_s": None, "text": text, "author": "Lead",
            "replies": [], "has_drawing": False, "done": False}


def entry(eid, cid, lane, op, confidence="sure", asset="a/b.mogrt", start=134.0, note=None):
    made = {"id": eid, "comment_id": cid, "lane": lane, "op": op, "start_s": start, "end_s": start + 5,
            "asset_id": asset, "params": {}, "confidence": confidence}
    if note is not None:
        made["note"] = note
    return made


COMMENTS = [comment("c1", 134.0, "lower third: Dr. Ahmed"), comment("c2", 200.0, "cut the cough"),
            comment("c3", 3725.0, "make this pop"), comment("c4", 40.0, "add the atom shot"),
            comment("c5", 50.0, "ضع صورة السبورة")]
PLAN = {
    "entries": [entry("e1", "c1", "graphics", "place_image", asset="boards/title.png"),
                entry("e2", "c2", "cuts", "remove_range", confidence="check", asset=None, start=200.0,
                      note="check the breath after the cut"),
                entry("e3", "c5", "graphics", "place_image", asset="boards/b1.png", start=50.0),
                entry("e4", "c5", "sound", "place_sound", asset="sfx/pop.wav", start=50.0)],
    "comments": {"c1": {"status": "planned", "note": "triage reasoning the editor does not need"},
                 "c2": {"status": "planned", "note": ""},
                 "c3": {"status": "human_only", "note": "a matter of taste"},
                 "c4": {"status": "asset_missing", "note": "no atom shot in the shots folder"},
                 "c5": {"status": "planned", "note": ""}},
}


def lines_for(report, text):
    """The comment's line and the indented lines under it."""
    lines = report.splitlines()
    start = next(i for i, line in enumerate(lines) if text in line)
    block = [lines[start]]
    for line in lines[start + 1:]:
        if not line.startswith("  - "):
            break
        block.append(line)
    return block


def test_format_time():
    assert format_time(134.0) == "02:14"
    assert format_time(3725.4) == "1:02:05"


def test_every_comment_appears_exactly_once():
    report = build_report("physics-07", PLAN, COMMENTS)
    for c in COMMENTS:
        assert report.count(c["text"]) == 1


def test_comments_are_sorted_into_the_three_sections():
    report = build_report("physics-07", PLAN, COMMENTS)
    done = report.index("## Done\n")
    check = report.index("## Done, please check")
    left = report.index("## Left for you")
    assert done < report.index("lower third: Dr. Ahmed") < check
    assert done < report.index("ضع صورة السبورة") < check
    assert check < report.index("cut the cough") < left
    assert left < report.index("make this pop")
    assert left < report.index("add the atom shot")


def test_a_done_comment_is_two_short_lines():
    report = build_report("physics-07", PLAN, COMMENTS)
    assert lines_for(report, "lower third: Dr. Ahmed") == [
        '- **02:14** "lower third: Dr. Ahmed"',
        "  - Did: placed image `boards/title.png`"]
    assert lines_for(report, "ضع صورة السبورة")[1] == "  - Did: placed image `boards/b1.png`; placed sound `sfx/pop.wav`"


def test_triage_reasoning_is_left_out_of_planned_comments():
    assert "triage reasoning" not in build_report("physics-07", PLAN, COMMENTS)


def test_an_agents_note_on_an_edit_is_shown_under_it():
    report = build_report("physics-07", PLAN, COMMENTS)
    assert lines_for(report, "cut the cough") == [
        '- **03:20** "cut the cough"',
        "  - Did: removed 03:20 to 03:25",
        "  - Note: check the breath after the cut"]


def test_left_for_you_says_why_in_one_line():
    report = build_report("physics-07", PLAN, COMMENTS)
    assert lines_for(report, "add the atom shot")[1] == "  - Asset missing: no atom shot in the shots folder"
    assert lines_for(report, "make this pop")[1] == "  - For an editor: a matter of taste"
    plan = {"entries": [], "comments": {"c1": {"status": "unclear", "note": "which title?"}}}
    assert lines_for(build_report("v", plan, COMMENTS[:1]), "lower third")[1] == "  - Unclear: which title?"


def test_summary_counts():
    report = build_report("physics-07", PLAN, COMMENTS)
    assert "5 comments: 2 done, 1 to check, 2 left for you" in report


def test_reviewer_check_moves_a_comment_and_adds_one_line():
    review = {"c1": {"verdict": "check", "note": "title overlaps the board picture"}}
    report = build_report("physics-07", PLAN, COMMENTS, review)
    assert report.index("## Done, please check") < report.index("lower third: Dr. Ahmed") < report.index("## Left for you")
    assert lines_for(report, "lower third: Dr. Ahmed")[-1] == "  - Reviewer: title overlaps the board picture"


def test_reviewer_ok_adds_nothing():
    review = {"c1": {"verdict": "ok", "note": "looks right"}}
    assert len(lines_for(build_report("physics-07", PLAN, COMMENTS, review), "lower third: Dr. Ahmed")) == 2


def test_not_done_goes_to_left_for_you_with_what_was_planned():
    review = {"c5": {"verdict": "not_done", "note": "image is off screen"}}
    report = build_report("physics-07", PLAN, COMMENTS, review)
    assert report.index("## Left for you") < report.index("ضع صورة السبورة")
    assert lines_for(report, "ضع صورة السبورة")[1:] == [
        "  - Not done: image is off screen",
        "  - Planned: placed image `boards/b1.png`; placed sound `sfx/pop.wav`"]
    assert "5 comments: 1 done, 1 to check, 3 left for you" in report


def test_marker_goes_to_left_for_you_with_the_instruction_and_any_reviewer_doubt():
    review = {"c1": {"verdict": "marker", "note": "place D:/lib/lt.mogrt from 02:14 to 02:19; text: Name = Dr. Ahmed",
                     "reviewer_note": "the title is missing from the text"}}
    report = build_report("physics-07", PLAN, COMMENTS, review)
    assert lines_for(report, "lower third: Dr. Ahmed")[1:] == [
        "  - Marker on the timeline: place D:/lib/lt.mogrt from 02:14 to 02:19; text: Name = Dr. Ahmed",
        "  - Reviewer: the title is missing from the text"]


def test_comment_missing_from_the_plan_is_left_for_the_editor():
    report = build_report("v", {"entries": [], "comments": {}}, COMMENTS[:1])
    assert report.index("## Left for you") < report.index("lower third: Dr. Ahmed")
    assert lines_for(report, "lower third: Dr. Ahmed")[1] == "  - Not handled"


def test_empty_sections_say_none():
    report = build_report("v", {"entries": [], "comments": {}}, [])
    assert report.count("None.") == 3


def test_an_agents_note_is_also_shown_under_a_marker():
    plan = {"entries": [entry("e1", "c1", "graphics", "place_mogrt", confidence="check", note="field names not known")],
            "comments": {"c1": {"status": "planned", "note": ""}}}
    review = {"c1": {"verdict": "marker", "note": "place D:/lib/lt.mogrt from 02:14 to 02:19"}}
    assert lines_for(build_report("v", plan, COMMENTS[:1], review), "lower third")[1:] == [
        "  - Marker on the timeline: place D:/lib/lt.mogrt from 02:14 to 02:19",
        "  - Note: field names not known"]
