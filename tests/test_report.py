from pipeline.report import build_report, format_time


def comment(cid, time_s, text):
    return {"id": cid, "time_s": time_s, "end_s": None, "text": text, "author": "Lead",
            "replies": [], "has_drawing": False, "done": False}


def entry(eid, cid, lane, op, confidence="sure", asset="a/b.mogrt", start=134.0):
    return {"id": eid, "comment_id": cid, "lane": lane, "op": op, "start_s": start, "end_s": start + 5,
            "asset_id": asset, "params": {}, "confidence": confidence}


COMMENTS = [comment("c1", 134.0, "lower third: Dr. Ahmed"), comment("c2", 200.0, "cut the cough"),
            comment("c3", 3725.0, "make this pop"), comment("c4", 40.0, "add the atom shot"),
            comment("c5", 50.0, "ضع صورة السبورة")]
PLAN = {
    "entries": [entry("e1", "c1", "graphics", "place_mogrt"),
                entry("e2", "c2", "cuts", "remove_range", confidence="check", asset=None, start=200.0),
                entry("e3", "c5", "graphics", "place_image", asset="boards/b1.png", start=50.0),
                entry("e4", "c5", "sound", "place_sound", asset="sfx/pop.wav", start=50.0)],
    "comments": {"c1": {"status": "planned", "note": ""},
                 "c2": {"status": "planned", "note": "check the breath after"},
                 "c3": {"status": "human_only", "note": "a matter of taste"},
                 "c4": {"status": "asset_missing", "note": "no atom shot in the shots folder"},
                 "c5": {"status": "planned", "note": ""}},
}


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


def test_lines_say_what_was_done_and_why_not():
    report = build_report("physics-07", PLAN, COMMENTS)
    assert '- **02:14** "lower third: Dr. Ahmed": placed motion graphic `a/b.mogrt`' in report
    assert "placed image `boards/b1.png`; placed sound `sfx/pop.wav`" in report
    assert "removed 03:20 to 03:25. Note: check the breath after" in report
    assert '"add the atom shot": asset missing. no atom shot in the shots folder' in report
    assert '"make this pop": for an editor. a matter of taste' in report


def test_summary_counts():
    report = build_report("physics-07", PLAN, COMMENTS)
    assert "5 comments: 2 done, 1 to check, 2 left for you" in report


def test_reviewer_verdict_moves_a_comment_and_adds_its_note():
    review = {"c1": {"verdict": "check", "note": "title overlaps the board picture"},
              "c5": {"verdict": "not_done", "note": "image is off screen"}}
    report = build_report("physics-07", PLAN, COMMENTS, review)
    assert report.index("## Done, please check") < report.index("lower third: Dr. Ahmed") < report.index("## Left for you")
    assert "Reviewer: title overlaps the board picture" in report
    assert report.index("## Left for you") < report.index("ضع صورة السبورة")
    assert "5 comments: 0 done, 2 to check, 3 left for you" in report


def test_comment_missing_from_the_plan_is_left_for_the_editor():
    report = build_report("v", {"entries": [], "comments": {}}, COMMENTS[:1])
    assert report.index("## Left for you") < report.index("lower third: Dr. Ahmed")
    assert "not handled" in report


def test_empty_sections_say_none():
    report = build_report("v", {"entries": [], "comments": {}}, [])
    assert report.count("None.") == 3
