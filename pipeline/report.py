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


def _sentence(*parts: str) -> str:
    return " ".join(part for part in parts if part)


def _classify(comment: dict, entries: list[dict], record: dict | None, verdict: dict | None) -> tuple[str, str]:
    """Return (section, line body) for one comment."""
    note = (record or {}).get("note", "")
    status = (record or {}).get("status") or ("planned" if entries else None)
    reviewer_note = (verdict or {}).get("note", "")
    reviewer = f"Reviewer: {reviewer_note}" if reviewer_note else ""

    if status == "planned" and entries:
        actions = "; ".join(_action(entry) for entry in entries)
        body = _sentence(f"{actions}.", f"Note: {note}" if note else "", reviewer)
        if (verdict or {}).get("verdict") == "not_done":
            return "left", _sentence("reviewer found it not done.", reviewer_note, f"Planned: {actions}.")
        needs_check = any(entry.get("confidence") == "check" for entry in entries)
        if needs_check or (verdict or {}).get("verdict") == "check":
            return "check", body
        return "done", body
    if status in LEFT_REASONS:
        return "left", _sentence(f"{LEFT_REASONS[status]}.", note)
    return "left", _sentence("not handled.", note)


def build_report(video_id: str, plan: dict, comments: list[dict], review: dict | None = None) -> str:
    sections: dict[str, list[str]] = {"done": [], "check": [], "left": []}
    for comment in sorted(comments, key=lambda c: c["time_s"]):
        entries = [e for e in plan.get("entries", []) if e.get("comment_id") == comment["id"]]
        section, body = _classify(comment, entries, plan.get("comments", {}).get(comment["id"]),
                                  (review or {}).get(comment["id"]))
        sections[section].append(f'- **{format_time(comment["time_s"])}** "{comment["text"]}": {body}')

    def block(title: str, lines: list[str]) -> str:
        return f"## {title}\n\n" + ("\n".join(lines) if lines else "None.") + "\n"

    summary = (f"{len(comments)} comments: {len(sections['done'])} done, "
               f"{len(sections['check'])} to check, {len(sections['left'])} left for you")
    return "\n".join([
        f"# Report: {video_id}\n",
        f"{summary}\n",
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
    except (FileNotFoundError, ValueError) as error:
        print(f"cannot build the report: {error}")
        return 1
    job.report.write_text(build_report(job.root.name, plan, comments, review), encoding="utf-8")
    print(f"report written to {job.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
