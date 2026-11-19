"""An agent writes plan.json by hand, so validate_plan must report anything, never crash."""

import json

import pytest

from pipeline.plan import merge_lane, validate_plan

ASSETS = {"mogrt/lower-third.mogrt"}
IDS = {"c3", "c4"}


def entry(**changes):
    base = {"id": "e1", "comment_id": "c3", "lane": "graphics", "op": "place_mogrt",
            "start_s": 134.0, "end_s": 139.0, "asset_id": "mogrt/lower-third.mogrt",
            "params": {}, "confidence": "sure"}
    return {**base, **changes}


def plan(entries=None, comments=None):
    return {"entries": [entry()] if entries is None else entries,
            "comments": {"c3": {"status": "planned", "note": ""},
                         "c4": {"status": "unclear", "note": ""}} if comments is None else comments}


MALFORMED = [
    None,
    [],
    "plan",
    {"entries": None, "comments": {}},
    {"entries": {"e1": {}}, "comments": {}},
    plan(entries=["e1"]),
    plan(entries=[None]),
    plan(entries=[entry(start_s="134")]),
    plan(entries=[entry(start_s=None)]),
    plan(entries=[entry(end_s="139")]),
    plan(entries=[entry(id=["e1"])]),
    plan(entries=[entry(comment_id=["c3"])]),
    plan(entries=[entry(lane=["graphics"])]),
    plan(entries=[entry(op=["place_mogrt"])]),
    plan(entries=[entry(asset_id=["a"])]),
    plan(entries=[entry(params="text")]),
    plan(entries=[entry(confidence=None)]),
    plan(comments=None) | {"comments": None},
    plan(comments=["c3"]),
    plan(comments={"c3": "planned", "c4": None}),
]


@pytest.mark.parametrize("bad", MALFORMED)
def test_malformed_plan_is_reported_not_raised(bad):
    errors = validate_plan(bad, IDS, ASSETS, 600.0)
    assert errors and all(isinstance(e, str) for e in errors)


def test_wrong_type_names_the_field():
    assert "entry e1: field start_s must be a number" in validate_plan(
        plan(entries=[entry(start_s="134")]), IDS, ASSETS, 600.0)


def test_nan_and_true_are_not_times():
    nan_plan = json.loads(json.dumps(plan()).replace("134.0", "NaN"))
    assert "entry e1: field start_s must be a number" in validate_plan(nan_plan, IDS, ASSETS, 600.0)
    assert "entry e1: field start_s must be a number" in validate_plan(
        plan(entries=[entry(start_s=True)]), IDS, ASSETS, 600.0)
    assert "entry e1: field end_s must be a number or empty" in validate_plan(
        plan(entries=[entry(end_s=float("inf"))]), IDS, ASSETS, 600.0)


def test_remove_range_needs_an_end():
    cut = entry(lane="cuts", op="remove_range", asset_id=None, end_s=None)
    assert "entry e1 (comment c3): op remove_range needs an end time" in validate_plan(
        plan(entries=[cut]), IDS, ASSETS, 600.0)


def test_good_entries_are_still_checked_next_to_a_broken_one():
    errors = validate_plan(plan(entries=[None, entry(start_s=700.0, end_s=None)]), IDS, ASSETS, 600.0)
    assert "entry #1: must be an object" in errors
    assert "entry e1 (comment c3): starts at 700.0s, timeline ends at 600.0s" in errors


@pytest.mark.parametrize("bad_plan, new", [
    ({"entries": None, "comments": {}}, []),
    ({"entries": ["e1"], "comments": {}}, []),
    (None, []),
    (plan(), {"id": "s1"}),
    (plan(), ["s1"]),
])
def test_merge_lane_rejects_malformed_input_with_value_error(bad_plan, new):
    with pytest.raises(ValueError):
        merge_lane(bad_plan, "sound", new)
