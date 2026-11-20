"""Review comments: the checked, uniform form every later step reads.

The intake agent turns whatever the editor exported from frame.io into comments.json.
This module checks that result, so a misread export is caught before any edit is planned.
"""

import math
import sys
from pathlib import Path

from pipeline.job import open_job, read_json, utf8_stdout, write_json

FIELDS = ("id", "time_s", "end_s", "text", "author", "replies", "has_drawing", "done")


def parse_timecode(text: str, fps: float) -> float:
    """Turn 00:02:14:12, 00:02:14.5, 02:14 or plain seconds into seconds."""
    cleaned = str(text).strip().replace(";", ":")
    if not cleaned:
        raise ValueError("empty time")
    parts = cleaned.split(":")
    try:
        if len(parts) == 1:
            hours, minutes, seconds, frames = 0, 0, float(parts[0]), 0
        elif len(parts) == 2:
            hours, minutes, seconds, frames = 0, int(parts[0]), float(parts[1]), 0
        elif len(parts) == 3:
            hours, minutes, seconds, frames = int(parts[0]), int(parts[1]), float(parts[2]), 0
        elif len(parts) == 4:
            hours, minutes, seconds, frames = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])
        else:
            raise ValueError
    except ValueError:
        raise ValueError(f"cannot read {text!r} as a time") from None
    in_range = (hours >= 0 and minutes >= 0 and seconds >= 0 and math.isfinite(seconds)
                and 0 <= frames < fps and (len(parts) == 1 or (minutes < 60 and seconds < 60)))
    if not in_range:
        raise ValueError(f"cannot read {text!r} as a time")
    return hours * 3600 + minutes * 60 + seconds + frames / fps


def _is_time(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _comment_errors(comment: object, position: int, seen: set[str], duration_s: float | None) -> list[str]:
    if not isinstance(comment, dict):
        return [f"comment #{position}: must be an object"]
    if not isinstance(comment.get("id"), str):
        return [f"comment #{position}: field id must be text"]
    name = f"comment {comment['id']}"
    missing = [f"{name}: field {field} is missing" for field in FIELDS if field not in comment]
    if missing:
        return missing

    errors = []
    if not _is_time(comment["time_s"]) or comment["time_s"] < 0:
        errors.append(f"{name}: field time_s must be a number of seconds")
    if comment["end_s"] is not None and not _is_time(comment["end_s"]):
        errors.append(f"{name}: field end_s must be a number of seconds or empty")
    for field in ("text", "author"):
        if not isinstance(comment[field], str):
            errors.append(f"{name}: field {field} must be text")
    if not isinstance(comment["replies"], list) or not all(isinstance(r, str) for r in comment["replies"]):
        errors.append(f"{name}: field replies must be a list of text")
    for field in ("has_drawing", "done"):
        if not isinstance(comment[field], bool):
            errors.append(f"{name}: field {field} must be true or false")
    if errors:
        return errors

    if comment["id"] in seen:
        errors.append(f"{name}: id used more than once")
    seen.add(comment["id"])
    if not comment["text"].strip():
        errors.append(f"{name}: has no text")
    start, end = comment["time_s"], comment["end_s"]
    if duration_s is not None and start > duration_s:
        errors.append(f"{name}: is at {start}s, the video ends at {duration_s}s")
    if end is not None and end < start:
        errors.append(f"{name}: ends at {end}s before it starts at {start}s")
    return errors


def validate_comments(comments: object, duration_s: float | None) -> list[str]:
    """Return every problem as a readable sentence. Empty means valid. Never raises."""
    if not isinstance(comments, list):
        return ["comments: must be a list of comments"]
    errors: list[str] = []
    seen: set[str] = set()
    for position, comment in enumerate(comments, start=1):
        errors.extend(_comment_errors(comment, position, seen, duration_s))
    return errors


def normalize_comments(comments: list[dict]) -> list[dict]:
    return sorted(comments, key=lambda comment: (comment["time_s"], comment["id"]))


def main(argv: list[str]) -> int:
    utf8_stdout()
    if len(argv) not in (2, 3) or argv[0] != "check":
        print("usage: python -m pipeline.comments check <job_root> [duration_seconds]")
        return 2
    try:
        job = open_job(Path(argv[1]))
        duration_s = float(argv[2]) if len(argv) == 3 else None
    except (FileNotFoundError, ValueError) as error:
        print(error)
        return 2
    if not job.comments.is_file():
        print(f"{job.comments} does not exist yet")
        return 1
    try:
        comments = read_json(job.comments)
    except ValueError:
        print(f"{job.comments} is not valid JSON")
        return 1
    errors = validate_comments(comments, duration_s)
    if errors:
        print("\n".join(errors))
        return 1
    if not comments:
        print("no comments found: check that the export holds the lead's comments")
        return 1
    write_json(job.comments, normalize_comments(comments))
    print(f"{len(comments)} comments ready")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
