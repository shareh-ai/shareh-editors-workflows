import pytest

from pipeline.compile import compile_plan, merge_ranges, precise_time, remap_time

ASSETS = [
    {"id": "mogrt/lower-third.mogrt", "kind": "mogrt", "path": "D:/lib/mogrt/lower-third.mogrt", "name": "lower-third", "use_when": ""},
    {"id": "sfx/whoosh.wav", "kind": "sound", "path": "D:/lib/sfx/whoosh.wav", "name": "whoosh", "use_when": ""},
    {"id": "boards/b1.png", "kind": "image", "path": "D:/lib/boards/b1.png", "name": "b1", "use_when": ""},
    {"id": "luts/course.cube", "kind": "lut", "path": "D:/lib/luts/course.cube", "name": "course", "use_when": ""},
]


def entry(eid, lane, op, start, end=None, asset=None, **params):
    return {"id": eid, "comment_id": "c1", "lane": lane, "op": op, "start_s": start, "end_s": end,
            "asset_id": asset, "params": params, "confidence": "sure"}


def plan(*entries):
    return {"entries": list(entries), "comments": {"c1": {"status": "planned", "note": ""}}}


def test_merge_ranges_joins_overlaps_and_sorts():
    assert merge_ranges([(50.0, 60.0), (10.0, 20.0), (15.0, 25.0), (60.0, 61.0)]) == [(10.0, 25.0), (50.0, 61.0)]


@pytest.mark.parametrize("t, expected", [(5.0, 5.0), (10.0, 10.0), (25.0, 10.0), (40.0, 25.0), (100.0, 74.0)])
def test_remap_time_subtracts_everything_removed_before_it(t, expected):
    assert remap_time(t, [(10.0, 25.0), (50.0, 61.0)]) == expected


def test_remap_time_inside_a_removed_range_is_none():
    assert remap_time(12.0, [(10.0, 25.0)]) is None


def test_precise_time_shows_hours_only_when_needed():
    assert precise_time(3725.456) == "1:02:05.46"
    assert precise_time(5.0) == "00:05.00"


def test_cuts_come_first_from_the_end_backwards():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 10.0, 20.0),
                               entry("k2", "cuts", "trim", 50.0, 60.0),
                               entry("g1", "graphics", "place_image", 5.0, 8.0, "boards/b1.png")), ASSETS)
    assert [(s["action"], s["start_s"], s["end_s"]) for s in result["steps"][:2]] == [
        ("remove_range", 50.0, 60.0), ("remove_range", 10.0, 20.0)]
    assert result["steps"][2]["action"] == "place_clip"
    assert [s["n"] for s in result["steps"]] == [1, 2, 3]


def test_overlapping_cuts_become_one_removal_naming_both_entries():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 10.0, 20.0),
                               entry("k2", "cuts", "remove_range", 15.0, 25.0)), ASSETS)
    assert len(result["steps"]) == 1
    assert result["steps"][0]["start_s"] == 10.0 and result["steps"][0]["end_s"] == 25.0
    assert result["steps"][0]["entry_ids"] == ["k1", "k2"]


def test_placements_are_shifted_by_the_cuts_before_them():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 10.0, 20.0),
                               entry("g1", "graphics", "place_image", 134.0, 139.0, "boards/b1.png")), ASSETS)
    assert result["steps"][1] == {"n": 2, "action": "place_clip", "entry_ids": ["g1"], "start_s": 124.0,
                                  "end_s": 129.0, "path": "D:/lib/boards/b1.png", "track": "graphics", "params": {}}


def test_sound_keeps_its_volume_setting():
    result = compile_plan(plan(entry("s1", "sound", "place_sound", 5.0, None, "sfx/whoosh.wav", gain_db=-6)), ASSETS)
    assert result["steps"][0]["action"] == "place_audio"
    assert result["steps"][0]["track"] == "sound" and result["steps"][0]["params"] == {"gain_db": -6}


def test_placement_that_ends_inside_a_cut_is_shortened_to_the_cut():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 20.0, 30.0),
                               entry("g1", "graphics", "place_image", 15.0, 25.0, "boards/b1.png")), ASSETS)
    assert (result["steps"][1]["start_s"], result["steps"][1]["end_s"]) == (15.0, 20.0)


def test_placement_starting_inside_a_cut_is_left_for_the_editor_without_a_marker():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 20.0, 30.0),
                               entry("g1", "graphics", "place_image", 25.0, 28.0, "boards/b1.png")), ASSETS)
    assert [s["action"] for s in result["steps"]] == ["remove_range"]
    assert result["manual"] == [{"entry_id": "g1", "reason": "starts inside a part that was cut out"}]


def test_motion_graphic_becomes_a_marker_with_its_text():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 10.0, 20.0),
                               entry("g1", "graphics", "place_mogrt", 134.0, 139.0, "mogrt/lower-third.mogrt",
                                     text={"Name": "د. أحمد", "Title": "Physics"})), ASSETS)
    assert [s["action"] for s in result["steps"]] == ["remove_range"]
    assert result["manual"] == [{
        "entry_id": "g1", "start_s": 124.0, "end_s": 129.0, "label": "MOGRT: lower-third",
        "reason": "place D:/lib/mogrt/lower-third.mogrt from 02:04 to 02:09; text: Name = د. أحمد, Title = Physics"}]


def test_look_camera_and_volume_become_markers():
    result = compile_plan(plan(entry("k1", "cuts", "switch_camera", 10.0, 20.0, None, camera="B"),
                               entry("l1", "colour", "apply_lut", 0.0, 600.0, "luts/course.cube"),
                               entry("s1", "sound", "set_gain", 30.0, 40.0, None, gain_db=-6)), ASSETS)
    assert result["steps"] == []
    assert result["manual"] == [
        {"entry_id": "k1", "start_s": 10.0, "end_s": 20.0, "label": "Camera: B",
         "reason": "switch to camera B from 00:10 to 00:20"},
        {"entry_id": "l1", "start_s": 0.0, "end_s": 600.0, "label": "Look: course",
         "reason": "apply D:/lib/luts/course.cube from 00:00 to 10:00"},
        {"entry_id": "s1", "start_s": 30.0, "end_s": 40.0, "label": "Volume: -6 dB",
         "reason": "change the volume by -6 dB from 00:30 to 00:40"}]


def test_marker_times_are_on_the_new_timeline():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 0.0, 5.0),
                               entry("l1", "colour", "apply_lut", 65.0, 125.0, "luts/course.cube")), ASSETS)
    assert (result["manual"][0]["start_s"], result["manual"][0]["end_s"]) == (60.0, 120.0)
    assert "from 01:00 to 02:00" in result["manual"][0]["reason"]


def test_asset_missing_from_the_catalog_is_an_error():
    with pytest.raises(ValueError, match="g1.*boards/nope.png"):
        compile_plan(plan(entry("g1", "graphics", "place_image", 5.0, 8.0, "boards/nope.png")), ASSETS)


def test_total_removed_is_reported():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 10.0, 20.0),
                               entry("k2", "cuts", "remove_range", 50.0, 61.0)), ASSETS)
    assert result["removed_s"] == 21.0


def test_without_automatic_cuts_the_cuts_are_markers_and_nothing_shifts():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 30.2, 42.1),
                               entry("g1", "graphics", "place_image", 134.0, 139.0, "boards/b1.png")),
                          ASSETS, apply_cuts=False)
    assert [(s["action"], s["start_s"], s["end_s"]) for s in result["steps"]] == [("place_clip", 134.0, 139.0)]
    assert result["manual"] == [{"entry_id": "k1", "start_s": 30.2, "end_s": 42.1, "label": "Cut",
                                 "reason": "remove 00:30.20 to 00:42.10 and close the gap"}]
    assert result["removed_s"] == 0.0


def test_without_automatic_cuts_an_edit_inside_a_planned_cut_is_still_held_back():
    result = compile_plan(plan(entry("k1", "cuts", "remove_range", 20.0, 30.0),
                               entry("g1", "graphics", "place_image", 25.0, 28.0, "boards/b1.png")),
                          ASSETS, apply_cuts=False)
    assert result["steps"] == []
    assert {"entry_id": "g1", "reason": "starts inside a part that was cut out"} in result["manual"]
