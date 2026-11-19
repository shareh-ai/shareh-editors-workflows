"""The edit plan: the only way an agent expresses an edit.

Agents write entries; the build script turns them into the Premiere project.
"""

import copy
import math

LANES = ("cuts", "graphics", "sound", "colour")

OPS: dict[str, set[str]] = {
    "cuts": {"remove_range", "trim", "switch_camera"},
    "graphics": {"place_mogrt", "place_image", "place_shot"},
    "sound": {"place_sound", "set_gain"},
    "colour": {"apply_lut"},
}

NO_ASSET_OPS = {"remove_range", "trim", "switch_camera", "set_gain"}
NEEDS_END_OPS = {"remove_range"}
STATUSES = ("planned", "asset_missing", "unclear", "human_only")
CONFIDENCES = ("sure", "check")
FIELDS = ("id", "comment_id", "lane", "op", "start_s", "end_s", "asset_id", "params", "confidence")


def _is_time(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _type_errors(entry: dict, name: str) -> list[str]:
    errors = []
    for field in ("comment_id", "lane", "op", "confidence"):
        if not isinstance(entry[field], str):
            errors.append(f"{name}: field {field} must be text")
    if not _is_time(entry["start_s"]):
        errors.append(f"{name}: field start_s must be a number")
    if entry["end_s"] is not None and not _is_time(entry["end_s"]):
        errors.append(f"{name}: field end_s must be a number or empty")
    if entry["asset_id"] is not None and not isinstance(entry["asset_id"], str):
        errors.append(f"{name}: field asset_id must be text or empty")
    if not isinstance(entry["params"], dict):
        errors.append(f"{name}: field params must be an object")
    return errors


def _entry_errors(entry: object, position: int, seen: set[str], comment_ids: set[str],
                  asset_ids: set[str], duration_s: float) -> list[str]:
    if not isinstance(entry, dict):
        return [f"entry #{position}: must be an object"]
    has_id = isinstance(entry.get("id"), str)
    name = f"entry {entry['id']}" if has_id else f"entry #{position}"
    if "id" in entry and not has_id:
        return [f"{name}: field id must be text"]
    missing = [f"{name}: field {field} is missing" for field in FIELDS if field not in entry]
    if missing:
        return missing
    wrong_types = _type_errors(entry, name)
    if wrong_types:
        return wrong_types

    errors = []
    if entry["id"] in seen:
        errors.append(f"{name}: id used more than once")
    seen.add(entry["id"])

    who = f"{name} (comment {entry['comment_id']})"
    if entry["comment_id"] not in comment_ids:
        errors.append(f"{who}: no such comment")

    lane, op = entry["lane"], entry["op"]
    if lane not in OPS:
        errors.append(f"{who}: lane {lane} is not one of {', '.join(LANES)}")
    elif op not in OPS[lane]:
        errors.append(f"{who}: op {op} is not allowed in lane {lane}")

    start, end = entry["start_s"], entry["end_s"]
    if start < 0:
        errors.append(f"{who}: starts at {start}s, before the timeline begins")
    elif start > duration_s:
        errors.append(f"{who}: starts at {start}s, timeline ends at {duration_s}s")
    if end is None:
        if op in NEEDS_END_OPS:
            errors.append(f"{who}: op {op} needs an end time")
    elif end < start:
        errors.append(f"{who}: ends at {end}s before it starts at {start}s")
    elif end > duration_s and start <= duration_s:
        errors.append(f"{who}: ends at {end}s, timeline ends at {duration_s}s")

    asset = entry["asset_id"]
    if asset is None:
        if op not in NO_ASSET_OPS:
            errors.append(f"{who}: op {op} needs an asset")
    elif asset not in asset_ids:
        errors.append(f"{who}: asset {asset} is not in the catalog")

    if entry["confidence"] not in CONFIDENCES:
        errors.append(f"{who}: confidence {entry['confidence']} is not {' or '.join(CONFIDENCES)}")
    return errors


def validate_plan(plan: object, comment_ids: set[str], asset_ids: set[str], duration_s: float) -> list[str]:
    """Return every problem in the plan as a readable sentence. Empty means valid.

    The plan is written by agents, so any shape of input is reported, never raised.
    """
    if not isinstance(plan, dict):
        return ["plan: must be an object with entries and comments"]
    errors: list[str] = []
    entries = plan.get("entries", [])
    if not isinstance(entries, list):
        errors.append("plan: entries must be a list")
        entries = []
    statuses = plan.get("comments", {})
    if not isinstance(statuses, dict):
        errors.append("plan: comments must be an object keyed by comment id")
        statuses = {}

    seen: set[str] = set()
    for position, entry in enumerate(entries, start=1):
        errors.extend(_entry_errors(entry, position, seen, comment_ids, asset_ids, duration_s))

    answered = {entry["comment_id"] for entry in entries
                if isinstance(entry, dict) and isinstance(entry.get("comment_id"), str)}
    for comment_id in sorted(set(comment_ids) | set(statuses), key=str):
        if comment_id not in comment_ids:
            errors.append(f"comment {comment_id}: no such comment")
            continue
        if comment_id not in statuses:
            if comment_id not in answered:
                errors.append(f"comment {comment_id}: not accounted for")
            continue
        record = statuses[comment_id]
        if not isinstance(record, dict):
            errors.append(f"comment {comment_id}: must be an object with status and note")
            continue
        status = record.get("status")
        if status not in STATUSES:
            errors.append(f"comment {comment_id}: status {status} is not one of {', '.join(STATUSES)}")
        elif status == "planned" and comment_id not in answered:
            errors.append(f"comment {comment_id}: status is planned but no entry answers it")
    return errors


def merge_lane(plan: dict, lane: str, entries: list[dict]) -> dict:
    """Return a new plan where this lane's entries are replaced and every other lane is untouched."""
    if lane not in OPS:
        raise ValueError(f"lane {lane} is not one of {', '.join(LANES)}")
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object with entries and comments")
    existing = plan.get("entries", [])
    if not isinstance(existing, list) or not all(isinstance(entry, dict) for entry in existing):
        raise ValueError("plan entries must be a list of objects")
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise ValueError(f"new entries for lane {lane} must be a list of objects")
    for entry in entries:
        if entry.get("lane") != lane:
            raise ValueError(f"entry {entry.get('id')} belongs to lane {entry.get('lane')}, not {lane}")
    merged = copy.deepcopy(plan)
    kept = [entry for entry in merged["entries"] if entry.get("lane") != lane] if "entries" in merged else []
    merged["entries"] = kept + copy.deepcopy(entries)
    return merged
