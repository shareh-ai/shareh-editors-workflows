"""The editor's report: every comment, and what happened to it."""

import sys
from pathlib import Path

from pipeline.job import open_job, read_json, utf8_stdout

LEFT_REASONS = {"asset_missing": "asset missing", "unclear": "unclear", "human_only": "for an editor"}


def format_time(seconds: float) -> str:
    total = int(seconds)
    hours, minutes, secs = total // 3600, (total % 3600) // 60, total % 60
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def _action(entry: dict) -> str:
    op, asset = entry["op"], entry.get("asset_id")
    start = format_time(entry["start_s"])
    span = f"{start} to {format_time(entry['end_s'])}" if entry.get("end_s") is not None else start
    return {
        "place_mogrt": f"placed motion graphic `{asset}`",
        "place_image": f"placed image `{asset}`",
        "place_shot": f"placed shot `{asset}`",
        "place_sound": f"placed sound `{asset}`",
        "apply_lut": f"applied look `{asset}`",
        "set_gain": f"changed volume at {span}",
        "remove_range": f"removed {span}",
        "trim": f"trimmed at {start}",
        "switch_camera": f"switched camera at {span}",
    }.get(op, f"{op} at {start}")


def _classify(entries: list[dict], record: dict | None, verdict: dict | None) -> tuple[str, list[str]]:
    """Return (section, lines to show under the comment) for one comment."""
    record, verdict = record or {}, verdict or {}
    status = record.get("status") or ("planned" if entries else None)
    reviewer = [f"Reviewer: {verdict['reviewer_note']}"] if verdict.get("reviewer_note") else []

    if status == "planned" and entries:
        actions = "; ".join(_action(entry) for entry in entries)
        notes = [entry["note"] for entry in entries if isinstance(entry.get("note"), str) and entry["note"].strip()]
        agent_note = [f"Note: {'; '.join(notes)}"] if notes else []
        if verdict.get("verdict") == "marker":
            return "left", [f"Marker on the timeline: {verdict.get('note', '')}"] + agent_note + reviewer
        if verdict.get("verdict") == "not_done":
            return "left", [f"Not done: {verdict.get('note', '')}", f"Planned: {actions}"] + agent_note + reviewer
        lines = [f"Did: {actions}"] + agent_note
        if verdict.get("verdict") == "check" and verdict.get("note"):
            lines.append(f"Reviewer: {verdict['note']}")
        needs_check = any(entry.get("confidence") == "check" for entry in entries)
        return ("check" if needs_check or verdict.get("verdict") == "check" else "done"), lines
    if status in LEFT_REASONS:
        reason = LEFT_REASONS[status].capitalize()
        return "left", [f"{reason}: {record['note']}" if record.get("note") else reason]
    return "left", ["Not handled"]


def overlay_build(plan: dict, build: dict | None, build_result: dict | None, review: dict | None) -> dict:
    """Fold what Premiere could not do into the reviewer's verdicts, so no unbuilt edit reads as done."""
    owner = {entry["id"]: entry["comment_id"] for entry in plan.get("entries", [])}
    failures: dict[str, list[str]] = {}
    markers: dict[str, list[str]] = {}
    if build is not None:
        for item in build.get("manual", []):
            target = markers if item.get("label") else failures
            target.setdefault(owner.get(item["entry_id"]), []).append(item["reason"])
        if build_result is not None:
            results = {step.get("n"): step for step in build_result.get("steps", []) if isinstance(step, dict)}
            for step in build.get("steps", []):
                result = results.get(step["n"])
                if result is not None and result.get("ok"):
                    continue
                note = (result or {}).get("note") or "no result was recorded for this edit"
                for entry_id in step["entry_ids"]:
                    failures.setdefault(owner.get(entry_id), []).append(
                        f"could not be written into the timeline: {note}")

    merged = dict(review or {})
    for comment_id in set(failures) | set(markers):
        if comment_id is None:
            continue
        reviewed = merged.get(comment_id) or {}
        notes = failures.get(comment_id, []) + markers.get(comment_id, [])
        folded = {"verdict": "not_done" if comment_id in failures else "marker", "note": "; ".join(notes)}
        if reviewed.get("verdict") in ("check", "not_done") and reviewed.get("note"):
            folded["reviewer_note"] = reviewed["note"]
        merged[comment_id] = folded
    return merged


def build_report(video_id: str, plan: dict, comments: list[dict], review: dict | None = None,
                 notice: str = "") -> str:
    sections: dict[str, list[str]] = {"done": [], "check": [], "left": []}
    for comment in sorted(comments, key=lambda c: c["time_s"]):
        entries = [e for e in plan.get("entries", []) if e.get("comment_id") == comment["id"]]
        section, lines = _classify(entries, plan.get("comments", {}).get(comment["id"]),
                                   (review or {}).get(comment["id"]))
        sections[section].append("\n".join(
            [f'- **{format_time(comment["time_s"])}** "{comment["text"]}"'] + [f"  - {line}" for line in lines]))

    def block(title: str, lines: list[str]) -> str:
        return f"## {title}\n\n" + ("\n".join(lines) if lines else "None.") + "\n"

    summary = (f"{len(comments)} comments: {len(sections['done'])} done, "
               f"{len(sections['check'])} to check, {len(sections['left'])} left for you")
    return "\n".join([
        f"# Report: {video_id}\n",
        f"{summary}\n",
        *([f"{notice}\n"] if notice else []),
        block("Done", sections["done"]),
        block("Done, please check", sections["check"]),
        block("Left for you", sections["left"]),
    ])


def main(argv: list[str]) -> int:
    utf8_stdout()
    if len(argv) != 1:
        print("usage: python -m pipeline.report <job_root>")
        return 2
    try:
        job = open_job(Path(argv[0]))
        plan, comments = read_json(job.plan), read_json(job.comments)
        review_path = job.root / "review.json"
        review = read_json(review_path) if review_path.is_file() else None
        build_path, result_path = job.root / "build.json", job.root / "build-result.json"
        build = read_json(build_path) if build_path.is_file() else None
        build_result = read_json(result_path) if result_path.is_file() else None
        review = overlay_build(plan, build, build_result, review)
    except (FileNotFoundError, ValueError, KeyError, TypeError) as error:
        print(f"cannot build the report: {error}")
        return 1
    notice = "" if build_result is not None else "Not applied yet: this report shows the plan only."
    job.report.write_text(build_report(job.root.name, plan, comments, review, notice), encoding="utf-8")
    print(f"report written to {job.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
