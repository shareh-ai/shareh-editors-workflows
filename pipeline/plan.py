"""The edit plan: the only way an agent expresses an edit.

Agents write entries; the build script turns them into the Premiere project.
"""

import copy

LANES = ("cuts", "graphics", "sound", "colour")

OPS: dict[str, set[str]] = {
    "cuts": {"remove_range", "trim", "switch_camera"},
    "graphics": {"place_mogrt", "place_image", "place_shot"},
    "sound": {"place_sound", "set_gain"},
    "colour": {"apply_lut"},
}

NO_ASSET_OPS = {"remove_range", "trim", "switch_camera", "set_gain"}
STATUSES = ("planned", "asset_missing", "unclear", "human_only")
CONFIDENCES = ("sure", "check")
FIELDS = ("id", "comment_id", "lane", "op", "start_s", "end_s", "asset_id", "params", "confidence")


def _entry_errors(entry: dict, position: int, seen: set[str], comment_ids: set[str],
                  asset_ids: set[str], duration_s: float) -> list[str]:
    name = f"entry {entry['id']}" if "id" in entry else f"entry #{position}"
    missing = [f"{name}: field {field} is missing" for field in FIELDS if field not in entry]
    if missing:
        return missing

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
    if end is not None:
        if end < start:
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


def validate_plan(plan: dict, comment_ids: set[str], asset_ids: set[str], duration_s: float) -> list[str]:
    """Return every problem in the plan as a readable sentence. Empty means valid."""
    entries = plan.get("entries", [])
    statuses = plan.get("comments", {})
    errors: list[str] = []
    seen: set[str] = set()
    for position, entry in enumerate(entries, start=1):
        errors.extend(_entry_errors(entry, position, seen, comment_ids, asset_ids, duration_s))

    answered = {entry.get("comment_id") for entry in entries}
    for comment_id in sorted(comment_ids | set(statuses)):
        if comment_id not in comment_ids:
            errors.append(f"comment {comment_id}: no such comment")
            continue
        if comment_id not in statuses:
            if comment_id not in answered:
                errors.append(f"comment {comment_id}: not accounted for")
            continue
        status = statuses[comment_id].get("status")
        if status not in STATUSES:
            errors.append(f"comment {comment_id}: status {status} is not one of {', '.join(STATUSES)}")
        elif status == "planned" and comment_id not in answered:
            errors.append(f"comment {comment_id}: status is planned but no entry answers it")
    return errors


def merge_lane(plan: dict, lane: str, entries: list[dict]) -> dict:
    """Return a new plan where this lane's entries are replaced and every other lane is untouched."""
    if lane not in OPS:
        raise ValueError(f"lane {lane} is not one of {', '.join(LANES)}")
    for entry in entries:
        if entry.get("lane") != lane:
            raise ValueError(f"entry {entry.get('id')} belongs to lane {entry.get('lane')}, not {lane}")
    merged = copy.deepcopy(plan)
    kept = [entry for entry in merged.get("entries", []) if entry.get("lane") != lane]
    merged["entries"] = kept + copy.deepcopy(entries)
    return merged
