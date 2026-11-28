import copy

import pytest

from pipeline.plan import OPS, merge_lane, validate_plan

ASSETS = {"mogrt/lower-third.mogrt"}


@pytest.fixture
def valid_plan():
    return {
        "entries": [
            {"id": "e1", "comment_id": "c3", "lane": "graphics", "op": "place_mogrt",
             "start_s": 134.0, "end_s": 139.0, "asset_id": "mogrt/lower-third.mogrt",
             "params": {"text": {"name": "Dr. Ahmed"}}, "confidence": "sure"}
        ],
        "comments": {
            "c3": {"status": "planned", "note": ""},
            "c4": {"status": "unclear", "note": "which board picture?"},
        },
    }


def test_ops_are_fixed_per_lane():
    assert OPS == {
        "cuts": {"remove_range", "trim", "switch_camera"},
        "graphics": {"place_mogrt", "place_image", "place_shot", "place_board", "place_title"},
        "sound": {"place_sound", "set_gain"},
        "colour": {"apply_lut"},
    }


def test_valid_plan_has_no_errors(valid_plan):
    assert validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0) == []


def test_comment_with_no_entry_and_no_status_is_reported(valid_plan):
    errors = validate_plan(valid_plan, {"c3", "c4", "c5"}, ASSETS, 600.0)
    assert errors == ["comment c5: not accounted for"]


def test_planned_comment_without_entry_is_reported(valid_plan):
    valid_plan["entries"] = []
    assert "comment c3: status is planned but no entry answers it" in validate_plan(
        valid_plan, {"c3", "c4"}, ASSETS, 600.0)


def test_entry_past_end_of_timeline_is_reported(valid_plan):
    valid_plan["entries"][0]["start_s"] = 700.0
    valid_plan["entries"][0]["end_s"] = 705.0
    assert "entry e1 (comment c3): starts at 700.0s, timeline ends at 600.0s" in validate_plan(
        valid_plan, {"c3", "c4"}, ASSETS, 600.0)


def test_op_from_wrong_lane_is_reported(valid_plan):
    valid_plan["entries"][0]["op"] = "apply_lut"
    assert "entry e1 (comment c3): op apply_lut is not allowed in lane graphics" in validate_plan(
        valid_plan, {"c3", "c4"}, ASSETS, 600.0)


def test_unknown_asset_is_reported(valid_plan):
    assert "entry e1 (comment c3): asset mogrt/lower-third.mogrt is not in the catalog" in validate_plan(
        valid_plan, {"c3", "c4"}, set(), 600.0)


def test_end_before_start_and_duplicate_ids_are_reported(valid_plan):
    valid_plan["entries"].append(dict(valid_plan["entries"][0], end_s=100.0))
    errors = validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0)
    assert "entry e1: id used more than once" in errors
    assert "entry e1 (comment c3): ends at 100.0s before it starts at 134.0s" in errors


def test_entry_for_unknown_comment_is_reported(valid_plan):
    valid_plan["entries"][0]["comment_id"] = "c99"
    errors = validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0)
    assert "entry e1 (comment c99): no such comment" in errors


def test_bad_status_confidence_and_lane_are_reported(valid_plan):
    valid_plan["entries"][0]["confidence"] = "maybe"
    valid_plan["comments"]["c4"]["status"] = "later"
    errors = validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0)
    assert "entry e1 (comment c3): confidence maybe is not sure or check" in errors
    assert "comment c4: status later is not one of planned, asset_missing, unclear, human_only" in errors
    valid_plan["entries"][0]["lane"] = "magic"
    assert "entry e1 (comment c3): lane magic is not one of cuts, graphics, sound, colour" in validate_plan(
        valid_plan, {"c3", "c4"}, ASSETS, 600.0)


def test_entry_missing_a_field_is_reported_not_raised(valid_plan):
    del valid_plan["entries"][0]["start_s"]
    errors = validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0)
    assert "entry e1: field start_s is missing" in errors


def test_ops_that_need_no_asset_may_leave_it_empty(valid_plan):
    valid_plan["entries"].append({"id": "k1", "comment_id": "c3", "lane": "cuts", "op": "remove_range",
                                  "start_s": 10.0, "end_s": 20.0, "asset_id": None,
                                  "params": {}, "confidence": "sure"})
    assert validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0) == []


def test_placing_op_without_asset_is_reported(valid_plan):
    valid_plan["entries"][0]["asset_id"] = None
    assert "entry e1 (comment c3): op place_mogrt needs an asset" in validate_plan(
        valid_plan, {"c3", "c4"}, ASSETS, 600.0)


SOUND = [{"id": "s1", "comment_id": "c3", "lane": "sound", "op": "place_sound",
          "start_s": 134.0, "end_s": None, "asset_id": "sfx/whoosh.wav",
          "params": {}, "confidence": "sure"}]


def test_merge_lane_replaces_only_that_lane(valid_plan):
    merged = merge_lane(merge_lane(valid_plan, "sound", SOUND), "sound", SOUND)
    assert [e["id"] for e in merged["entries"]] == ["e1", "s1"]
    assert merged["comments"] == valid_plan["comments"]


def test_merge_lane_does_not_change_its_input(valid_plan):
    before = copy.deepcopy(valid_plan)
    merge_lane(valid_plan, "sound", SOUND)
    assert valid_plan == before


def test_merge_lane_rejects_entry_for_another_lane(valid_plan):
    with pytest.raises(ValueError):
        merge_lane(valid_plan, "sound", [valid_plan["entries"][0]])


def test_an_edit_may_carry_a_note_but_it_must_be_text(valid_plan):
    valid_plan["entries"][0]["note"] = "two templates could fit; picked the plain one"
    assert validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0) == []
    valid_plan["entries"][0]["note"] = ["not", "text"]
    assert "entry e1: field note must be text" in validate_plan(valid_plan, {"c3", "c4"}, ASSETS, 600.0)
