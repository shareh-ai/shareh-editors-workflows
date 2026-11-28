"""The edit plan: the only way an agent expresses an edit.

Agents write entries; the build script turns them into the Premiere project.
"""

import copy
import math
import sys
from pathlib import Path

from pipeline.job import open_job, read_json, utf8_stdout, write_json

LANES = ("cuts", "graphics", "sound", "colour")

OPS: dict[str, set[str]] = {
    "cuts": {"remove_range", "trim", "switch_camera"},
    "graphics": {"place_mogrt", "place_image", "place_shot", "place_board", "place_title"},
    "sound": {"place_sound", "set_gain"},
    "colour": {"apply_lut"},
}

NO_ASSET_OPS = {"remove_range", "trim", "switch_camera", "set_gain", "place_board", "place_title"}
NEEDS_END_OPS_DRAWN = {"place_board", "place_title"}     # a drawn picture has no length of its own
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
    if "note" in entry and not isinstance(entry["note"], str):
        errors.append(f"{name}: field note must be text")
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
        if op in NEEDS_END_OPS or op in NEEDS_END_OPS_DRAWN:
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

    errors += _drawn_errors(who, op, entry.get("params"), asset_ids)
    if entry["confidence"] not in CONFIDENCES:
        errors.append(f"{who}: confidence {entry['confidence']} is not {' or '.join(CONFIDENCES)}")
    return errors


def _drawn_errors(who: str, op: str, params: object, asset_ids: set[str]) -> list[str]:
    """A board state or a title is drawn by the round: check its description before anything is drawn."""
    if op not in ("place_board", "place_title"):
        return []
    if not isinstance(params, dict):
        return [f"{who}: {op} needs params describing what to draw"]
    errors = []
    if op == "place_title":
        style = params.get("style", "banner")
        if style == "tags":
            items = params.get("items")
            if not isinstance(items, list) or not items or not all(isinstance(i, str) and i.strip() for i in items):
                errors.append(f"{who}: a tags title needs items, a list of the terms")
            elif len(items) > len(TAG_SLOTS):
                errors.append(f"{who}: a run holds at most three tags, one per slot; start a new run")
            slots = params.get("slots")
            if slots is not None and (not isinstance(slots, list) or len(set(slots)) != len(slots)
                                      or not set(slots) <= set(TAG_SLOTS)
                                      or (isinstance(items, list) and len(slots) < len(items))):
                errors.append(f"{who}: slots must list right, middle and left, each once, one per tag")
            elif slots and slots[0] != "right":
                errors.append(f"{who}: the first tag of a run goes in the right slot")
        elif not isinstance(params.get("text"), str) or not params["text"].strip():
            errors.append(f"{who}: a title needs its text")
    else:
        pictures, texts = params.get("pictures", []), params.get("texts", [])
        if not isinstance(pictures, list) or not isinstance(texts, list):
            errors.append(f"{who}: a board's pictures and texts must be lists")
            return errors
        layout_errors, has_layout_content = _layout_errors(who, params, asset_ids)
        errors += layout_errors
        if not pictures and not texts and not has_layout_content:
            errors.append(f"{who}: a board state needs at least one picture or text")
        for picture in pictures:
            if not isinstance(picture, dict) or picture.get("asset_id") not in asset_ids:
                errors.append(f"{who}: board picture {picture.get('asset_id') if isinstance(picture, dict) else picture!r} "
                              f"is not in the catalog")
        for text in texts:
            if not isinstance(text, dict) or not isinstance(text.get("text"), str) or not text["text"].strip():
                errors.append(f"{who}: every board text needs its text")
    return errors


TAG_SLOTS = ("right", "middle", "left")
LAYOUTS = ("tree", "definition", "list")
HEADING_COLOURS = ("green", "lime", "gold")


def _texts(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def _layout_errors(who: str, params: dict, asset_ids: set[str]) -> tuple[list[str], bool]:
    """A text board (tree, definition, list): check it, and say whether it holds anything to draw."""
    layout = params.get("layout")
    if layout is None:
        return [], False
    if layout not in LAYOUTS:
        return [f"{who}: layout {layout} is not one of {', '.join(LAYOUTS)}"], False
    errors = []
    heading = params.get("heading")
    if heading is not None and (not isinstance(heading, str) or not heading.strip()):
        errors.append(f"{who}: a board's heading must be text")
    if params.get("heading_colour", "green") not in HEADING_COLOURS:
        errors.append(f"{who}: heading_colour must be one of {', '.join(HEADING_COLOURS)}")
    if "keys" in params and not _texts(params["keys"]):
        errors.append(f"{who}: keys must be a list of the words to colour")
    content = bool(heading)
    if layout == "tree":
        branches = params.get("branches", [])
        slots = params.get("slots", 3)
        if slots not in (2, 3):
            errors.append(f"{who}: a tree has 2 or 3 branches: slots must be 2 or 3")
            slots = 3
        if not isinstance(branches, list):
            return errors + [f"{who}: a tree's branches must be a list"], content
        if len(branches) > slots:
            errors.append(f"{who}: a tree with {slots} slots holds at most {slots} branches")
        for branch in branches:
            if not isinstance(branch, dict) or not isinstance(branch.get("text"), str) or not branch["text"].strip():
                errors.append(f"{who}: every branch needs its text")
                continue
            if branch.get("picture") is not None and branch["picture"] not in asset_ids:
                errors.append(f"{who}: branch picture {branch['picture']} is not in the catalog")
            if "keys" in branch and not _texts(branch["keys"]):
                errors.append(f"{who}: a branch's keys must be a list of the words to colour")
        content = content or bool(branches)
    elif layout == "definition":
        lines, relation = params.get("lines", []), params.get("relation")
        if not isinstance(lines, list) or not all(isinstance(v, str) and v.strip() for v in lines):
            errors.append(f"{who}: a definition's lines must be a list of text")
            lines = []
        if relation is not None and (not isinstance(relation, dict) or not all(
                isinstance(relation.get(k), str) and relation[k].strip() for k in ("from", "to") if k in relation)
                or not (relation.get("from") or relation.get("to"))):
            errors.append(f"{who}: a relation is {{\"from\": text, \"to\": text, \"circle\"?: true}}")
        if len(lines) > (3 if relation else 4):
            errors.append(f"{who}: a definition holds at most {3 if relation else 4} lines"
                          f"{' with a relation under them' if relation else ''}: it would run off the slate")
        content = content or bool(lines) or bool(relation)
    else:
        items = params.get("items", [])
        if not isinstance(items, list) or not all(isinstance(v, str) and v.strip() for v in items):
            errors.append(f"{who}: a list's items must be a list of text")
            items = []
        if len(items) > 6:
            errors.append(f"{who}: a list holds at most 6 lines: it would run off the slate")
        content = content or bool(items)
    return errors, content


def _title_collisions(entries: list) -> list[str]:
    """Banners and tags share the band at the bottom of the frame (a banner's bottom edge at 88-93 %, the
    tag slots at 78-89 %): two titles up at once would cover each other."""
    titles = sorted((e for e in entries if isinstance(e, dict) and e.get("op") == "place_title"
                     and _is_time(e.get("start_s")) and _is_time(e.get("end_s"))), key=lambda e: e["start_s"])
    errors = []
    for i, a in enumerate(titles):
        for b in titles[i + 1:]:
            if b["start_s"] >= a["end_s"] - 0.02:
                break
            errors.append(f"entry {b.get('id')} (comment {b.get('comment_id')}): starts at {b['start_s']}s while "
                          f"{a.get('id')} is still up (to {a['end_s']}s): banners and tags share the bottom of the "
                          f"frame, so only one title (or one run of tags) can be up at a time")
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

    errors.extend(_title_collisions(entries))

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


def _load(job) -> tuple[dict, set[str], set[str], float]:
    plan = read_json(job.plan)
    comment_ids = {c["id"] for c in read_json(job.comments)}
    asset_ids = {a["id"] for a in read_json(job.assets)}
    duration_s = float(read_json(job.timeline)["duration_s"])
    return plan, comment_ids, asset_ids, duration_s


def main(argv: list[str]) -> int:
    """merge: fold each lane agent's file into plan.json, if the result is valid. check: only validate."""
    utf8_stdout()
    if len(argv) != 2 or argv[0] not in ("merge", "check"):
        print("usage: python -m pipeline.plan merge|check <job_root>")
        return 2
    try:
        job = open_job(Path(argv[1]))
        plan, comment_ids, asset_ids, duration_s = _load(job)
    except FileNotFoundError as error:
        print(f"cannot read the job: {Path(error.filename).name if error.filename else error} is missing")
        return 1
    except (ValueError, KeyError, TypeError) as error:
        print(f"cannot read the job: {error}")
        return 1

    if argv[0] == "merge":
        for lane in LANES:
            lane_file = job.root / "lanes" / f"{lane}.json"
            if not lane_file.is_file():
                continue
            try:
                plan = merge_lane(plan, lane, read_json(lane_file))
            except ValueError as error:
                print(f"{lane_file}: {error}")
                return 1

    errors = validate_plan(plan, comment_ids, asset_ids, duration_s)
    if errors:
        print("\n".join(errors))
        return 1
    if argv[0] == "merge":
        write_json(job.plan, plan)
    print(f"plan is valid: {len(plan['entries'])} edits for {len(comment_ids)} comments")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
