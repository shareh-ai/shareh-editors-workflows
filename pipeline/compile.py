"""Turn the edit plan into the ordered list of actions the Premiere panel performs.

Agents write every time as it is on the first cut. Cuts shift everything after them,
so this step orders the work (cuts first, from the end backwards) and moves every
other edit to where it lands once the cuts are made.
"""

import sys
from pathlib import Path

from pipeline.job import open_job, read_json, utf8_stdout, write_json
from pipeline.report import format_time

Range = tuple[float, float]

# What the timeline file can carry. Everything else becomes a marker for the editor.
PLACEMENTS = {
    "place_image": ("place_clip", "graphics"),
    "place_shot": ("place_clip", "graphics"),
    "place_sound": ("place_audio", "sound"),
}
INSIDE_CUT = "starts inside a part that was cut out"


def precise_time(seconds: float) -> str:
    """A time exact enough to cut on: 00:30.20, or 1:02:05.46 past the hour."""
    hundredths = round(seconds * 100)
    hours, rest = divmod(hundredths, 360000)
    minutes, rest = divmod(rest, 6000)
    secs, cc = divmod(rest, 100)
    clock = f"{minutes:02d}:{secs:02d}.{cc:02d}"
    return f"{hours}:{clock}" if hours else clock


def merge_ranges(ranges: list[Range]) -> list[Range]:
    merged: list[Range] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def remap_time(t: float, removed: list[Range]) -> float | None:
    """Where a first-cut time lands after the removals. None if it was cut out."""
    shift = 0.0
    for start, end in removed:
        if t < start or t == start:
            break
        if t < end:
            return None
        shift += end - start
    return t - shift


def _span(start: float, end: float | None, removed: list[Range]) -> tuple[float, float | None] | None:
    """A first-cut span on the new timeline, shortened if it runs into a cut. None if it starts in one."""
    new_start = remap_time(start, removed)
    if new_start is None:
        return None
    if end is None:
        return new_start, None
    new_end = remap_time(end, removed)
    if new_end is None:
        cut_start = next(s for s, e in removed if s < end < e)
        new_end = remap_time(cut_start, removed)
    return new_start, new_end


def _between(span: tuple[float, float | None]) -> str:
    start, end = span
    return f"from {format_time(start)} to {format_time(end)}" if end is not None else f"at {format_time(start)}"


def compile_plan(plan: dict, assets: list[dict], apply_cuts: bool = True, fps: float | None = None) -> dict:
    """Return {"steps": [...], "manual": [...], "removed_s": float}. The plan must already be valid.

    With apply_cuts False, cuts become exact instructions for the editor and no other edit is
    shifted: every time stays as it is on the first cut.
    """
    paths = {asset["id"]: asset["path"] for asset in assets}
    entries = plan["entries"]
    for entry in entries:
        if entry["asset_id"] is not None and entry["asset_id"] not in paths:
            raise ValueError(f"entry {entry['id']}: asset {entry['asset_id']} is not in the catalog")

    def on_frame(t: float) -> float:
        # Cuts are made on whole frames. Snapping them here keeps every later time exact,
        # instead of drifting a little with each cut.
        return round(t * fps) / fps if fps else t

    cuts = [e for e in entries if e["op"] in ("remove_range", "trim") and e["end_s"] is not None]
    spans = {e["id"]: (on_frame(e["start_s"]), on_frame(e["end_s"])) for e in cuts}
    planned_cuts = merge_ranges(list(spans.values()))
    removed = planned_cuts if apply_cuts else []

    steps: list[dict] = []
    for start, end in reversed(removed):
        owners = [e["id"] for e in cuts if start <= spans[e["id"]][0] and spans[e["id"]][1] <= end]
        steps.append({"action": "remove_range", "entry_ids": owners, "start_s": start, "end_s": end})

    names = {asset["id"]: asset["name"] for asset in assets}
    manual: list[dict] = []

    def marker(entry: dict, span: tuple[float, float | None], label: str, reason: str) -> None:
        manual.append({"entry_id": entry["id"], "start_s": span[0], "end_s": span[1],
                       "label": label, "reason": reason})

    for entry in entries:
        op, params = entry["op"], entry["params"]
        if op == "remove_range" or (op == "trim" and entry["end_s"] is not None):
            if not apply_cuts:
                marker(entry, (entry["start_s"], entry["end_s"]), "Cut",
                       f"remove {precise_time(entry['start_s'])} to {precise_time(entry['end_s'])} and close the gap")
            continue
        span = _span(entry["start_s"], entry["end_s"], removed)
        if span is not None and remap_time(entry["start_s"], planned_cuts) is None:
            span = None
        if span is None:
            manual.append({"entry_id": entry["id"], "reason": INSIDE_CUT})
        elif op == "trim":
            marker(entry, span, "Trim", f"trim has no end time: trim by hand {_between(span)}")
        elif op == "switch_camera":
            camera = params.get("camera", "the other camera")
            marker(entry, span, f"Camera: {camera}", f"switch to camera {camera} {_between(span)}")
        elif op == "apply_lut":
            marker(entry, span, f"Look: {names[entry['asset_id']]}",
                   f"apply {paths[entry['asset_id']]} {_between(span)}")
        elif op == "set_gain":
            gain = params.get("gain_db", "?")
            marker(entry, span, f"Volume: {gain} dB", f"change the volume by {gain} dB {_between(span)}")
        elif op == "place_mogrt":
            text = params.get("text") if isinstance(params.get("text"), dict) else {}
            fields = "; text: " + ", ".join(f"{k} = {v}" for k, v in text.items()) if text else ""
            marker(entry, span, f"MOGRT: {names[entry['asset_id']]}",
                   f"place {paths[entry['asset_id']]} {_between(span)}{fields}")
        elif op in ("place_board", "place_title"):
            spec = dict(params)
            if op == "place_board":
                spec["pictures"] = [{**p, "path": paths.get(p.get("asset_id"))} for p in params.get("pictures", [])]
                if isinstance(params.get("branches"), list):           # a tree board's pictures under its branches
                    spec["branches"] = [{**b, "path": paths.get(b.get("picture"))} if isinstance(b, dict) and b.get("picture")
                                        else b for b in params["branches"]]
            steps.append({"action": "place_drawn", "kind": "board" if op == "place_board" else "title",
                          "entry_ids": [entry["id"]], "start_s": span[0], "end_s": span[1],
                          "path": None, "track": "graphics", "params": spec})
        else:
            action, track = PLACEMENTS[op]
            steps.append({"action": action, "entry_ids": [entry["id"]], "start_s": span[0], "end_s": span[1],
                          "path": paths.get(entry["asset_id"]), "track": track, "params": params})

    numbered = [{"n": n, **step} for n, step in enumerate(steps, start=1)]
    # Hand work that remains on an edit that was made ("animate the hole opening") goes in the
    # timeline as a marker too, so the editor finds it where it belongs, not only in the report.
    notes = []
    for entry in entries:
        if entry.get("confidence") == "check" and entry.get("note") and entry["op"] not in ("remove_range", "trim"):
            span = _span(entry["start_s"], entry["end_s"], removed)
            if span is not None:
                notes.append({"entry_id": entry["id"], "start_s": span[0], "end_s": span[1],
                              "label": "Check", "reason": entry["note"]})
    return {"steps": numbered, "manual": manual, "notes": notes,
            "removed_s": sum(end - start for start, end in removed)}


def main(argv: list[str]) -> int:
    utf8_stdout()
    apply_cuts = "--no-cuts" not in argv
    argv = [arg for arg in argv if arg != "--no-cuts"]
    if len(argv) != 1:
        print("usage: python -m pipeline.compile <job_root> [--no-cuts]")
        return 2
    try:
        job = open_job(Path(argv[0]))
        fps = read_json(job.timeline)["fps"] if job.timeline.is_file() else None
        result = compile_plan(read_json(job.plan), read_json(job.assets), apply_cuts, fps)
    except (FileNotFoundError, ValueError, KeyError, TypeError) as error:
        print(f"cannot compile the plan: {error}")
        return 1
    write_json(job.root / "build.json", result)
    print(f"{len(result['steps'])} edits for the timeline, {len(result['manual'])} left for the editor")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
